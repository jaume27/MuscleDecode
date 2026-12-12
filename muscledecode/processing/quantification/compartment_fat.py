"""JA-13 · Fracció d'àrea de greix T1 per compartiment de cuixa (pla B)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from numbers import Integral
from typing import Mapping

import numpy as np

from muscledecode.model.types import Geometry, ImageVolume, Mesura, MotiuNoAvaluable, MuscleMask, SequenceClass
from muscledecode.processing.preproc import relative_intensity_t1_detallat
from muscledecode.processing.preproc._geometry import frame_of
from muscledecode.processing.segmentation import COMPARTIMENTS_CUIXA, SegmentationResult

from .fat_t1 import MIN_VOXELS_DEFECTE, _comprova_geometria, fat_t1_tots


LIMITACIO = ("Estimació T1 del compartiment. Pot incloure greix intermuscular i no equival "
             "a una mesura individual del múscul.")


@dataclass(frozen=True)
class GreixCompartiment:
    """Els índexs de tall són absoluts. Els recomptes indiquen els vòxels aptes abans de la GMM."""

    id_regio: str
    fraccio_area_greix_t1: Mesura
    percentatge_per_tall: dict[int, float | None]
    voxels_per_tall: dict[int, int]
    omissions: dict[int, str]

    @property
    def talls_valids(self) -> tuple[int, ...]:
        return tuple(k for k, valor in self.percentatge_per_tall.items() if valor is not None)

    @property
    def cobertura(self) -> float:
        return len(self.talls_valids) / len(self.percentatge_per_tall)


def _booleana(data: np.ndarray, forma: tuple[int, ...]) -> None:
    if not isinstance(data, np.ndarray) or data.shape != forma or data.dtype != np.bool_:
        raise ValueError("cal una màscara booleana de la mateixa forma que el T1")


def _talls(interval: tuple[int, int] | None, nz: int) -> range:
    if interval is None:
        return range(nz)
    primer, ultim = interval
    if (any(isinstance(k, bool) or not isinstance(k, Integral) for k in interval)
            or not 0 <= primer <= ultim < nz):
        raise ValueError("interval de segmentació invàlid")
    return range(primer, ultim + 1)


def _valida_graella(t1: ImageVolume, geometria: Geometry | None) -> None:
    if t1.series.sequence != SequenceClass.T1 or t1.data.ndim != 3 or not all(t1.data.shape):
        raise ValueError("cal un volum T1 tridimensional")
    frame_of(t1.geometry)
    if geometria is not None:
        frame_of(geometria)
        if (not np.allclose(geometria.affine_ras, t1.geometry.affine_ras, rtol=0, atol=1e-4)
                or not np.allclose(geometria.spacing_mm, t1.geometry.spacing_mm, rtol=1e-5, atol=1e-6)):
            raise ValueError("les referències i el T1 tenen geometries diferents")


def _prepara_regio(
    mask: MuscleMask, talls: range, rel: ImageVolume, motius_ref: dict[int, str],
    omissions: Mapping[int, str], exclosa: np.ndarray, ocupat: np.ndarray,
) -> tuple[MuscleMask, dict[int, str], dict[int, int]]:
    """Treu omissions i exclusions abans de l'ajust conjunt i compta només senyal finit."""
    data = np.zeros_like(mask.data)
    motius, recomptes = {}, {}
    for k in talls:
        m = mask.data[k]
        recomptes[k] = 0
        if k in omissions:
            motius[k] = omissions[k]
        elif mask.estat != "ok":
            motius[k] = "MASCARA_NO_IDENTIFICABLE"
        elif not m.any():
            motius[k] = "SENSE_CONTORN"
        else:
            data[k] = m & ~exclosa[k]
            if not data[k].any():
                motius[k] = "EXCLUSIO_QC"
                continue
            if k in motius_ref:
                # Ĩ és NaN a tot el tall. Preservem el contorn per distingir
                # les referències absents d'una màscara massa petita.
                motius[k] = motius_ref[k]
                continue
            if (data[k] & ocupat[k]).any():
                raise ValueError("els compartiments se solapen a la graella T1")
            ocupat[k] |= data[k]
            recomptes[k] = int(np.count_nonzero(data[k] & np.isfinite(rel.data[k])))
            if not recomptes[k]:
                motius[k] = "VALORS_NO_FINITS"
    data.flags.writeable = False
    return replace(mask, data=data), motius, recomptes


def greix_t1_compartiments(
    t1: ImageVolume,
    segmentacio: SegmentationResult,
    *,
    exclusions_qc: Mapping[str, np.ndarray],
    interval: tuple[int, int] | None = None,
    exclusions_per_regio: Mapping[str, Mapping[int, str]] | None = None,
    min_voxels: int = MIN_VOXELS_DEFECTE,
    ancorar_greix: bool = True,
    variancia_comuna: bool = True,
) -> dict[str, GreixCompartiment]:
    """Quantifica els compartiments de C1 a la graella completa, després del QC d'orientació.

    Les exclusions globals del QC afecten tant les referències com l'ajust. Les
    exclusions locals són motius per regió i tall. Sense interval explícit a C1,
    es considera el volum sencer. Un interval explícit limita també l'ajust conjunt.
    Les màscares i el T1 originals no es modifiquen.
    """
    _valida_graella(t1, getattr(segmentacio, "geometry", None))
    forma = t1.data.shape
    disponibles = _talls(getattr(segmentacio, "interval", None), forma[0])
    talls = disponibles if interval is None else _talls(interval, forma[0])
    if talls.start < disponibles.start or talls.stop > disponibles.stop:
        raise ValueError("interval fora de la segmentació")
    omissions = getattr(segmentacio, "omissions", {})
    locals_qc = exclusions_per_regio if exclusions_per_regio is not None else {}
    if not isinstance(exclusions_qc, Mapping) or not isinstance(locals_qc, Mapping):
        raise TypeError("les exclusions del QC han de ser diccionaris")
    if (set(omissions) | set(locals_qc)) - set(segmentacio.masks):
        raise ValueError("omissió o exclusió per a una regió desconeguda")
    for rid, mask in segmentacio.masks.items():
        mid = mask.muscle
        if (rid != mid.id_regio or mid.estacio != "cuixa" or mid.compartiment not in COMPARTIMENTS_CUIXA
                or mid.muscul != f"compartiment_{mid.compartiment}" or mask.sequencia_base != SequenceClass.T1):
            raise ValueError("cal un identificador de compartiment de cuixa T1 coherent")
        _booleana(mask.data, forma)
        _comprova_geometria(t1, mask)

    exclosa = np.zeros(forma, dtype=bool)
    for m in exclusions_qc.values():
        _booleana(m, forma)
        exclosa |= m
    refs = {}
    for nom in ("fons", "greix_subcutani"):
        ref = segmentacio.referencies.get(nom)
        if ref is None:
            ref = np.broadcast_to(False, forma)
        _booleana(ref, forma)
        refs[nom] = ref & ~exclosa
    rel, informe = relative_intensity_t1_detallat(t1, refs)
    motius_ref = {fila["tall"]: fila["motiu"] for fila in informe if fila["motiu"]}

    preparades, motius, recomptes = {}, {}, {}
    ocupat = np.zeros(forma, dtype=bool)
    for rid, mask in segmentacio.masks.items():
        bloquejats = {**omissions.get(rid, {}), **locals_qc.get(rid, {})}
        for k, motiu in bloquejats.items():
            _talls((k, k), forma[0])
            if not isinstance(motiu, str) or not motiu.strip():
                raise ValueError("cal un motiu per a cada exclusió o omissió")
        preparades[rid], motius[rid], recomptes[rid] = _prepara_regio(
            mask, talls, rel, motius_ref, bloquejats, exclosa, ocupat)

    ajustats = fat_t1_tots(rel, preparades, metode="gmm2", abast="conjunt", focus_min_mm2="pendent",
                           min_voxels=min_voxels, ancorar_greix=ancorar_greix, variancia_comuna=variancia_comuna)
    resultats = {}
    for rid, resultat in ajustats.items():
        mesura = resultat.mesures["fraccio_area_greix_t1"]
        per_tall = dict.fromkeys(talls)
        if resultat.avaluable:
            for k in talls:
                valor = resultat.fraccio_per_tall[k]
                if np.isfinite(valor):
                    per_tall[k] = float(valor)
        else:
            codi = mesura.parametres.get("incidencia_calcul", mesura.motiu_codi.value)
            for k in talls:
                motius[rid].setdefault(k, codi)
            causes = sorted(set(motius[rid].values()))
            if codi not in causes:
                # Tots els talls ja tenen un motiu més precís que el del motor genèric.
                causa = mesura.motiu_codi
                if any(k in locals_qc.get(rid, {}) or motius[rid][k] == "EXCLUSIO_QC" for k in talls):
                    causa = MotiuNoAvaluable.QC_ARTEFACTE
                mesura = replace(mesura, motiu_codi=causa, motiu=", ".join(causes))
        params = {**mesura.parametres, "afi_ras": t1.geometry.affine_ras.tolist(),
                  "limitacio": LIMITACIO, "n_talls_seleccionats": len(talls),
                  "talls_valids": [k for k, v in per_tall.items() if v is not None],
                  "primer_tall": talls.start, "ultim_tall": talls.stop - 1,
                  "n_voxels_aptes": sum(recomptes[rid].values())}
        resultats[rid] = GreixCompartiment(rid, replace(mesura, parametres=params), per_tall,
                                          recomptes[rid], motius[rid])
    return resultats
