"""Obrir un estudi: llistar, llegir, agrupar, ordenar, orientar i classificar (secció 9.1, flux 10.1).

Tot passa en memòria. Res s'escriu al disc, i cap identificador real surt d'aquí: l'estudi
i les sèries reben pseudònims, i la capçalera passa per la llista blanca d'`anonymity`.
"""
from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

from muscledecode.io._model import Geometry, ImageVolume, SequenceClass, SeriesInfo, Study
from muscledecode.io.dicom.grouping import SliceGroup, group_slices
from muscledecode.io.dicom.orientation import (
    OrientationError,
    axcodes,
    dicom_affine_ras,
    slice_frame,
    to_closest_canonical,
)
from muscledecode.io.dicom.contrast import INDEX_MIN_T1, descripcio_diu_t1, index_greix_subcutani
from muscledecode.io.dicom.reader import is_dicom_file, read_slice
from muscledecode.io.dicom.sequence import admet_reserva_t1, classify_sequence
from muscledecode.io.dicom.sorting import (
    BlockInfo,
    Z_OVERLAP_FRAC,
    SortingError,
    body_area_profile,
    classify_overlaps,
    overlap_fraction,
    sort_by_normal,
)

# Termes definits de PatientPosition (DICOM PS3.3 C.7.3.1.1.2)
PATIENT_POSITIONS = frozenset({
    "HFP", "HFS", "HFDR", "HFDL", "FFDR", "FFDL", "FFP", "FFS",
    "LFP", "LFS", "RFP", "RFS", "AFDR", "AFDL", "PFDR", "PFDL",
})
_PARALLEL_COS = 0.999           # PROPOSTA: normals «iguals» si l'angle és < ~2,6°


class StudyReadError(Exception):
    """L'estudi no es pot obrir. `codi`: CARPETA_INEXISTENT, SENSE_DICOM, SENSE_SERIES, ORIENTACIO."""

    def __init__(self, codi: str, missatge: str) -> None:
        super().__init__(f"[{codi}] {missatge}")
        self.codi = codi


@dataclass(frozen=True)
class StudyRef:
    id_pseudonim: str
    path: Path                                   # carpeta de només lectura


@dataclass(frozen=True)
class ReadIncidence:
    """Incidència tècnica de lectura. Mai conté dades del pacient ni rutes."""

    codi: str
    abast: str                                   # pseudònim de sèrie, «volum_rebutjat_N» o «estudi»
    detall: str


@dataclass
class StudyReadResult:
    study: Study
    volumes: dict[str, ImageVolume]
    incidencies: list[ReadIncidence] = field(default_factory=list)
    series_repetides: list[tuple[str, str]] = field(default_factory=list)
    fitxers_llegits: int = 0
    fitxers_ignorats: int = 0                    # no DICOM, DICOMDIR, informes…
    anotacions: dict[str, Any] = field(default_factory=dict)   # id_regio → MuscleMask (només fonts sintètiques/expertes)
    referencies: dict[str, Any] = field(default_factory=dict)  # nom → màscara bool (greix_subcutani, fons…), si la font en té
    geometria_referencies: Any = None                          # Geometry de `referencies` (obligatòria si n'hi ha)


# ---------------------------------------------------------------------------------------------
# Llistar estudis
# ---------------------------------------------------------------------------------------------

def _iter_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            if not name.startswith("."):
                yield Path(dirpath) / name


def _has_dicom(folder: Path) -> bool:
    return any(is_dicom_file(p) for p in _iter_files(folder))


def list_studies(root: Path) -> list[StudyRef]:
    """Subcarpetes de `root` amb algun fitxer DICOM, amb un pseudònim cadascuna.

    Les carpetes buides (com sepn1) no es llisten. El pseudònim (`estudi_01`, …) segueix
    l'ordre alfabètic de les carpetes i no deriva de cap identificador del pacient.
    """
    root = Path(root)
    if not root.is_dir():
        raise StudyReadError("CARPETA_INEXISTENT", "la carpeta arrel no existeix o no és una carpeta")
    folders = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))
    out: list[StudyRef] = []
    for folder in folders:
        if _has_dicom(folder):
            out.append(StudyRef(id_pseudonim=f"estudi_{len(out) + 1:02d}", path=folder))
    return out


# ---------------------------------------------------------------------------------------------
# Construcció d'un volum
# ---------------------------------------------------------------------------------------------

@dataclass
class _Built:
    data: np.ndarray
    affine: np.ndarray
    orientacio_original: str
    patient_position: str
    header: dict[str, Any]
    sequence: SequenceClass
    step_mm: float
    rescale: tuple[float, float]
    rescale_variable: bool
    gruix_mm: Optional[float]
    posicio_absent: bool = False                     # PatientPosition buit (anonimitzat)
    sequencia_reserva: Optional[tuple[str, str]] = None   # (codi, detall) si la decideix contrast.py
    transformacions: list[str] = field(default_factory=list)


def _gruix(h: dict[str, Any]) -> Optional[float]:
    """`SliceThickness` en mm, o None si falta o és ≤ 0 (l'anonimització el posa a 0)."""
    g = _float(h, "SliceThickness")
    return g if g is not None and g > 0 else None


def _float(h: dict[str, Any], key: str) -> Optional[float]:
    v = h.get(key)
    if isinstance(v, list):
        v = v[0] if v else None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if np.isfinite(f) else None


def _build_volume(group: SliceGroup) -> _Built:
    first = group.talls[0].header
    try:
        _, _, normal = slice_frame(first["ImageOrientationPatient"])
    except OrientationError as exc:
        raise SortingError("GEOMETRIA_INVALIDA", str(exc)) from None
    positions = np.array([r.header["ImagePositionPatient"] for r in group.talls], dtype=float)
    if positions.ndim != 2 or positions.shape[1] != 3 or not np.all(np.isfinite(positions)):
        raise SortingError("GEOMETRIA_INVALIDA", "ImagePositionPatient ha de tenir 3 valors finits")
    order, step = sort_by_normal(positions, normal)
    if not np.isfinite(step):  # un sol tall
        step = _float(first, "SpacingBetweenSlices") or _float(first, "SliceThickness") or float("nan")
        if not (np.isfinite(step) and step > 0):
            raise SortingError("GEOMETRIA_ABSENT", "un sol tall sense SpacingBetweenSlices ni SliceThickness")
    talls = [group.talls[i] for i in order]

    positions_pp = {str(r.header.get("PatientPosition") or "").strip().upper() for r in talls}
    # Buit a tots els talls (anonimitzat): l'afí surt igual d'IOP/IPP, que són coordenades del
    # pacient; només es perd la comprovació creuada. S'obre amb POSICIO_PACIENT_ABSENT.
    # Desconegut o diferent dins de la sèrie: continua aturant el cas (falla en tancat).
    posicio_absent = positions_pp == {""}
    if not posicio_absent and (len(positions_pp) != 1 or next(iter(positions_pp)) not in PATIENT_POSITIONS):
        raise StudyReadError(
            "ORIENTACIO",
            "PatientPosition absent, desconegut o diferent dins d'una sèrie: no es pot verificar "
            "l'orientació (qc.error_orientacio)",
        )
    try:
        affine = dicom_affine_ras(first["ImageOrientationPatient"], talls[0].header["ImagePositionPatient"],
                                  first["PixelSpacing"], step)
    except OrientationError as exc:
        raise SortingError("GEOMETRIA_INVALIDA", str(exc)) from None
    data = np.stack([r.pixels for r in talls], axis=0)          # (z, y, x)
    original = axcodes(affine)
    data_c, affine_c = to_closest_canonical(data, affine)

    rescales = {(float(r.header.get("RescaleSlope", 1.0)), float(r.header.get("RescaleIntercept", 0.0)))
                for r in talls}
    header = dict(first)
    header["EchoTimes"] = list(group.echo_times_serie)
    gruixos = {_gruix(r.header) for r in talls}
    sequence = classify_sequence(header)
    reserva = None
    if (sequence is SequenceClass.DESCONEGUDA and original[2] in "SI"
            and descripcio_diu_t1(header.get("SeriesDescription"))
            and admet_reserva_t1(header) and all(admet_reserva_t1(r.header) for r in talls)):
        ps = header.get("PixelSpacing") or [float("nan")] * 2
        idx = index_greix_subcutani(data_c, float(np.sqrt(float(ps[0]) * float(ps[1]))))
        if idx is not None and idx >= INDEX_MIN_T1:
            sequence = SequenceClass.T1
            reserva = ("SEQUENCIA_PER_DESCRIPCIO",
                       f"les etiquetes no decideixen (TR/TE/TI absents o a 0): descripció «T1» i índex de "
                       f"greix subcutani {idx:.2f} ≥ {INDEX_MIN_T1}")
        else:
            reserva = ("SEQUENCIA_NO_VERIFICADA",
                       "la descripció diu T1, però el contrast no ho confirma "
                       f"(índex de greix subcutani {'no mesurable' if idx is None else f'{idx:.2f}'} "
                       f"< {INDEX_MIN_T1}): es deixa DESCONEGUDA")
    return _Built(
        data=data_c,
        affine=affine_c,
        orientacio_original=original,
        patient_position=next(iter(positions_pp)),
        header=header,
        sequence=sequence,
        step_mm=float(step),
        rescale=sorted(rescales)[0],
        rescale_variable=len(rescales) > 1,
        gruix_mm=gruixos.pop() if len(gruixos) == 1 else None,
        posicio_absent=posicio_absent,
        sequencia_reserva=reserva,
    )


def _parse_age(values: set[str]) -> Optional[float]:
    """PatientAge (`nnnY/M/W/D`) → anys. `None` si falta o no és coherent entre sèries."""
    ages = set()
    for v in values:
        m = re.fullmatch(r"(\d{3})([DWMY])", v.strip().upper())
        if not m:
            continue
        n, unit = int(m.group(1)), m.group(2)
        ages.add(round(n / {"Y": 1.0, "M": 12.0, "W": 52.1775, "D": 365.25}[unit], 4))
    return ages.pop() if len(ages) == 1 else None


# ---------------------------------------------------------------------------------------------
# Llegir un estudi
# ---------------------------------------------------------------------------------------------

def _encadena_blocs(built: list[_Built], same: list[int], blocks: list[BlockInfo],
                    repeated: list[tuple[int, int]], n_ref: np.ndarray,
                    incidencies: list[ReadIncidence], uids: list[str]) -> set[int]:
    """Blocs amb la z reiniciada: els encadena per continuïtat anatòmica.

    Mateixa lògica que `visor_casos.py` (P12): els blocs repetits van junts; l'ordre de cap a peus
    és el que fa més semblant la secció del cos al final d'un bloc i a l'inici del següent
    (|log(àrea_inici_següent / àrea_final_anterior)|, + 0,1 si el següent té més secció mitjana
    que l'anterior × 1,3: el tronc té més secció que les cames). Fins a 6 grups es proven totes les
    permutacions. En cas d'empat o de més grups es manté el bloqueig. Cada bloc va just a sota
    de l'anterior, al mateix espaiat: **la z entre blocs és estimada**. Es mou l'afí (traslació al
    llarg de la normal), mai les dades, i queda a `transformacions` i a la incidència `Z_ENCADENADA`.

    Retorna els índexs (dins de `same`) que s'han encadenat.
    """
    import math
    from itertools import permutations

    n = n_ref / np.linalg.norm(n_ref)
    pare = list(range(len(same)))

    def arrel(k: int) -> int:
        while pare[k] != k:
            k = pare[k]
        return k

    for a, c in repeated:
        pare[arrel(c)] = arrel(a)
    grups: dict[int, list[int]] = defaultdict(list)
    for k in range(len(same)):
        grups[arrel(k)].append(k)
    grups_l = list(grups.values())
    if not 2 <= len(grups_l) <= 6:
        return set()

    def extrems(k: int) -> tuple[float, float, float, float, float]:
        b = blocks[k]
        area = b.area_mm2[::-1]                       # de cap a peus (z decreixent)
        kk = max(1, min(3, len(area) // 4))
        top = float(b.z_mm.max() + b.step_mm / 2)
        bottom = float(b.z_mm.min() - b.step_mm / 2)
        return float(area[:kk].mean()), float(area[-kk:].mean()), float(area.mean()), top, bottom

    info = [extrems(g[0]) for g in grups_l]
    def cost(perm) -> float:
        c = 0.0
        for a, b in zip(perm, perm[1:]):
            c += abs(math.log(max(info[b][0], 1.0) / max(info[a][1], 1.0)))
            if info[b][2] > info[a][2] * 1.3:
                c += 0.1
        return c

    candidats = sorted((cost(p), p) for p in permutations(range(len(grups_l))))
    if math.isclose(candidats[0][0], candidats[1][0], abs_tol=1e-9):
        return set()
    ordre = candidats[0][1]

    cursor = None
    for pos, g in enumerate(ordre, start=1):
        off = 0.0 if cursor is None else cursor - info[g][3]
        cursor = info[g][4] + off
        for k in grups_l[g]:
            b = built[same[k]]
            if off != 0.0:
                b.affine = np.array(b.affine, dtype=float, copy=True)
                b.affine[:3, 3] += off * n
            b.transformacions.append(f"z_encadenada(posicio={pos}/{len(ordre)}, desplacament_mm={off:+.1f})")
            incidencies.append(ReadIncidence(
                "Z_ENCADENADA", uids[same[k]],
                f"z reiniciada entre blocs: bloc {pos} de {len(ordre)} de cap a peus per continuïtat de la "
                f"secció del cos; posició en z entre blocs estimada (desplaçament {off:+.1f} mm)"))
    return set(range(len(same)))


def read_study_detailed(ref: StudyRef) -> StudyReadResult:
    """Com `read_study`, però retorna també incidències, sèries repetides i recomptes."""
    root = Path(ref.path)
    if not root.is_dir():
        raise StudyReadError("CARPETA_INEXISTENT", "la carpeta de l'estudi no existeix")

    records, ignored = [], 0
    for path in _iter_files(root):
        rec = read_slice(path)
        if rec is None:
            ignored += 1
        else:
            records.append(rec)
    if not records:
        raise StudyReadError("SENSE_DICOM", "cap imatge DICOM llegible a la carpeta")

    incidencies: list[ReadIncidence] = []
    built: list[_Built] = []
    for n, group in enumerate(group_slices(records), start=1):
        abast = f"volum_rebutjat_{n}"
        if group.motiu_rebuig:
            incidencies.append(ReadIncidence(group.motiu_rebuig, abast,
                                             f"{len(group.talls)} talls: {group.detall_rebuig}"))
            continue
        try:
            built.append(_build_volume(group))
        except SortingError as exc:
            incidencies.append(ReadIncidence(exc.codi, abast, f"{len(group.talls)} talls: {exc}"))
    if not built:
        raise StudyReadError("SENSE_SERIES", "cap sèrie s'ha pogut construir; vegeu les incidències")

    # Ordre: seqüència i, dins de cada seqüència, de pelvis a peu (centre S decreixent).
    def centre_s(b: _Built) -> float:
        k = (b.data.shape[0] - 1) / 2
        return float((b.affine @ np.array([0.0, 0.0, k, 1.0]))[2])

    built.sort(key=lambda b: (b.sequence.value, -centre_s(b)))
    uids = [f"serie_{i + 1:02d}" for i in range(len(built))]

    # z reiniciada i sèries repetides, per seqüència i orientació
    restart: set[int] = set()
    repeated: list[tuple[str, str]] = []
    by_seq: dict[SequenceClass, list[int]] = defaultdict(list)
    for i, b in enumerate(built):
        by_seq[b.sequence].append(i)
    for idxs in by_seq.values():
        pending = list(idxs)
        while pending:
            ref_i = pending[0]
            n_ref = built[ref_i].affine[:3, 2] / np.linalg.norm(built[ref_i].affine[:3, 2])
            same = [i for i in pending
                    if abs(float(built[i].affine[:3, 2] @ n_ref)) / np.linalg.norm(built[i].affine[:3, 2])
                    > _PARALLEL_COS]
            pending = [i for i in pending if i not in same]
            if len(same) < 2:
                continue
            blocks = []
            for i in same:
                b = built[i]
                ks = np.arange(b.data.shape[0], dtype=float)
                centres = (b.affine[:3, :3] @ np.vstack([np.zeros_like(ks), np.zeros_like(ks), ks])).T + b.affine[:3, 3]
                z = centres @ n_ref
                o = np.argsort(z)
                px = float(np.linalg.norm(b.affine[:3, 0]) * np.linalg.norm(b.affine[:3, 1]))
                blocks.append(BlockInfo(z_mm=z[o], step_mm=b.step_mm,
                                        area_mm2=body_area_profile(b.data, px)[o]))
            r, rep, und = classify_overlaps(blocks)
            # No desplacem estacions independents, mapes ni adquisicions no axials.
            if (len(r) == len(same) and not und and built[ref_i].sequence is SequenceClass.T1
                    and all(built[i].orientacio_original[2] in "SI" for i in same)
                    and all(np.any(b.area_mm2 > 0) for b in blocks)
                    and all(overlap_fraction(a, b) > Z_OVERLAP_FRAC
                            for j, a in enumerate(blocks) for b in blocks[:j])):
                r = r - _encadena_blocs(built, same, blocks, rep, n_ref, incidencies, uids)
            restart.update(same[k] for k in r)
            repeated.extend((uids[same[a]], uids[same[c]]) for a, c in rep)
            for k in sorted(und):
                incidencies.append(ReadIncidence("Z_SOLAPAMENT_INDETERMINAT", uids[same[k]],
                                                 "rangs de z solapats sense contrast per comparar perfils"))

    volumes: dict[str, ImageVolume] = {}
    series: list[SeriesInfo] = []
    for i, (uid, b) in enumerate(zip(uids, built)):
        h = b.header
        spacing = tuple(float(np.linalg.norm(b.affine[:3, c])) for c in range(3))
        info = SeriesInfo(
            series_uid=uid,
            descripcio=str(h.get("SeriesDescription", "")),
            sequence=b.sequence,
            estacio_estimada=None,          # cap criteri definit (regió per bloc: PENDENT)
            n_talls=int(b.data.shape[0]),
            camp_T=_float(h, "MagneticFieldStrength"),
            fabricant=(str(h["Manufacturer"]) if h.get("Manufacturer") else None),
            # C8: el gruix surt de SliceThickness i la separació de les posicions; mai es copia
            # l'un a l'altre. Sense SliceThickness queda None: el QC de R2 ho tracta com a
            # desconegut (topografia=False), que és el comportament segur.
            gruix_tall_mm=b.gruix_mm,
            separacio_talls_mm=b.step_mm,
            rescale=b.rescale,
            z_reinicia=i in restart,
        )
        geom = Geometry(affine_ras=b.affine, spacing_mm=spacing,
                        orientacio_original=b.orientacio_original, patient_position=b.patient_position)
        data = b.data
        data.flags.writeable = False
        volumes[uid] = ImageVolume(data=data, geometry=geom, series=info, es_original=True,
                                   transformacions=list(b.transformacions))
        series.append(info)
        if b.rescale_variable:
            incidencies.append(ReadIncidence("RESCALE_VARIABLE", uid,
                                             "RescaleSlope/Intercept diferents entre talls (aplicats tall a tall)"))
        if b.gruix_mm is None:
            incidencies.append(ReadIncidence("GRUIX_ABSENT", uid,
                                             "SliceThickness absent, no positiu o variable: gruix desconegut"))
        if b.posicio_absent:
            incidencies.append(ReadIncidence("POSICIO_PACIENT_ABSENT", uid,
                                             "PatientPosition buit: l'orientació surt d'IOP/IPP sense comprovació creuada"))
        if b.sequencia_reserva is not None:
            incidencies.append(ReadIncidence(b.sequencia_reserva[0], uid, b.sequencia_reserva[1]))
        if i in restart:
            incidencies.append(ReadIncidence("Z_REINICIA", uid,
                                             "z solapada amb un altre bloc de la mateixa seqüència i anatomia diferent"))
    for a, c in repeated:
        incidencies.append(ReadIncidence("SERIE_REPETIDA", f"{a}+{c}",
                                         "mateixa regió i anatomia: cal triar-ne una"))

    ages = {str(r.header["PatientAge"]) for r in records if r.header.get("PatientAge")}
    edat = _parse_age(ages)
    if len(ages) > 1 and edat is None:
        incidencies.append(ReadIncidence("EDAT_INCOHERENT", "estudi", "PatientAge diferent entre fitxers"))

    study = Study(id_pseudonim=ref.id_pseudonim, edat_anys=edat, series=series)
    return StudyReadResult(study=study, volumes=volumes, incidencies=incidencies,
                           series_repetides=repeated, fitxers_llegits=len(records), fitxers_ignorats=ignored)


def read_study(ref: StudyRef) -> tuple[Study, dict[str, ImageVolume]]:
    """Llegeix en memòria (interfície de la secció 9.1).

    Agrupa per carpeta + SeriesInstanceUID, ordena per ImagePositionPatient projectada sobre la
    normal del tall, detecta reinici de z i sèries repetides, reorienta a RAS+ i classifica la
    seqüència. Retorna volums originals amb `data.flags.writeable = False`.
    """
    res = read_study_detailed(ref)
    return res.study, res.volumes
