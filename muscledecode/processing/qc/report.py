"""`run_qc`: munta el `QCReport` (puntuacions, incidències i capacitats) [PS 2.5], secció 9.2.

`capacitats` és el que el fingerprint llegeix primer: decideix què es pot afirmar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Mapping, Optional, Sequence

import numpy as np
from scipy import ndimage

from ..preproc._geometry import GeometryError, frame_of, seq_name
from ..preproc.bias import body_mask
from ..preproc.n4 import SEQUENCIES_SENSE_N4, bias_range
from ..preproc.registration import resample_nearest
from ..preproc.stations import FusedVolume
from . import checks

DEFAULT_QC_PARAMS: dict[str, Any] = {
    "gruix_max_topografia_mm": 6.0,  # [PS 1.3, 2.5]
    "ff_rang": (0.0, 100.0),  # [PS 2.5]
    "ff_fraccio_fora_rang_max": 0.0,  # [PS 2.5] aplicat literalment: cap vòxel fora de [0, 100]
    "ff_mediana_greix_subcutani": (80.0, 100.0),  # [PS 2.5]
    "ff_llindar_intercanvi": 70.0,  # [PS 2.5]
    "ff_min_voxels_cluster_intercanvi": 20,  # PROPOSTA (no definit a [PS])
    "ghost_ratio_saturacio": 2.0,  # PROPOSTA (mapatge ràtio → 0–1 no definit a [PS])
    "marge_cos_px": 3,  # PROPOSTA (marge al voltant del cos per mesurar el fons)
    "angle_max_talls_oblics_graus": 15.0,  # [PS 2.5]
    "os_min_area_voxels": 10,  # PROPOSTA (component d'os mínim per tall)
    "os_min_talls": 3,  # PROPOSTA (talls mínims per estimar l'eix de l'os)
    "ff_erosio_greix_subcutani_vox": 1,  # PROPOSTA, per analogia amb l'erosió d'1 vòxel de la PDFF (5.8)
}

# Paràmetres nous de PO-7. No són a `DEFAULT_QC_PARAMS` perquè `config/default.yaml` (fitxer del Joan)
# n'ha de tenir exactament les claus: s'hi afegiran en una PR al Joan. `run_qc` els accepta a `params`.
DEFAULT_QC_PARAMS_EXTRA: dict[str, Any] = {
    "biaix_n4_max": 0.30,  # [PS 5.4] «un biaix > 30 % en una estació és un indicador de qualitat»
    "buits_percentil_fons": 99.0,  # PROPOSTA: «senyal nul» = no supera el p99 del fons del volum
    "buits_area_min_mm2": 100.0,  # PROPOSTA: per sobre dels buits de flux vascular i dels tendons
}

# Volum i atròfia: «T1 o Dixon (fase oposada / aigua)» (taula de biomarcadors del document mestre, secció 3).
# Un mapa FF no és una imatge ponderada (C13): no habilita el volum.
_VOLUME_SEQUENCES = frozenset({"T1", "DIXON_OP", "DIXON_W"})
_TOPOGRAPHY_SEQUENCES = frozenset({"T1", "DIXON_FF"})
_EDEMA_SEQUENCES = frozenset({"STIR", "T2_MAP"})
_INPLANE = np.zeros((3, 3, 3), dtype=bool)
_INPLANE[1] = ndimage.generate_binary_structure(2, 1)

# Comprovacions de [PS 2.5] que aquesta versió no fa (sempre es declaren a `no_avaluat`).
_NOT_IMPLEMENTED = (
    {"comprovacio": "regio_per_bloc",
     "motiu": "limitació declarada (D6): cap font en defineix el mètode; cal landmarks de la segmentació gruixuda (PO-5, Q4)"},
)


@dataclass
class QCReport:
    """Els quatre primers camps són els de la PROPOSTA (secció 9.2); la resta, ampliacions de R2."""

    puntuacio_estacio: dict[str, float]  # series_uid → 0–1 (ghosting); absent = no avaluat
    incidencies: list[dict]  # {"tipus", "abast", "efecte", "detall"}
    capacitats: dict[str, bool]  # grau_t1, pdff, edema, grau_atrofia, volum, topografia, dti
    error_orientacio: bool
    metriques: dict[str, dict] = field(default_factory=dict)  # series_uid → {snr, sigma_soroll, ratio_fons…}
    no_avaluat: list[dict] = field(default_factory=list)  # {"comprovacio", "abast"?, "motiu"}
    parametres: dict[str, Any] = field(default_factory=dict)  # paràmetres efectius (traçabilitat)
    # nom → màscara bool a la graella de `fused` de vòxels a excloure de les mesures (p. ex. buits_material)
    mascares_exclusio: dict[str, np.ndarray] = field(default_factory=dict)


def run_qc(
    series: Sequence[Any],
    vols: Mapping[str, Any],
    fused: Optional[FusedVolume],
    masks: Optional[Mapping[str, Any]] = None,
    *,
    referencies: Optional[Mapping[str, np.ndarray]] = None,
    fused_ff: Optional[FusedVolume] = None,
    phase_axis: Optional[Mapping[str, Literal["y", "x"]]] = None,
    camps_biaix: Optional[Mapping[str, np.ndarray]] = None,
    params: Optional[Mapping[str, Any]] = None,
) -> QCReport:
    """Control de qualitat de l'estudi.

    Args:
        series: `SeriesInfo` de totes les sèries de l'estudi.
        vols: `ImageVolume` originals, per ``series_uid`` (un per estació).
        fused: volum fusionat de la seqüència base (normalment T1), o ``None``.
        masks: `MuscleMask` per ``id_regio``, en la geometria de ``fused`` (truncament).
        referencies: màscares de referència de la segmentació (`SegmentationResult.referencies`), en
            la geometria de ``fused`` (o de ``fused_ff`` si ``fused`` és ``None``). Fa servir
            ``"femur"``/``"tibia"`` (talls oblics) i ``"greix_subcutani"`` (mediana FF i intercanvi
            greix–aigua; es porta al mapa FF amb el veí més proper, mai al revés).
        fused_ff: mapa FF fusionat (``weighted=False``), si n'hi ha.
        phase_axis: direcció de codificació de fase per ``series_uid`` (``"y"`` o ``"x"``), si `io`
            la coneix; si no, el ghosting es mesura en la direcció pitjor.
        camps_biaix: camp de biaix N4 per ``series_uid`` (`preproc.n4_bias_field`), a la graella de
            cada estació. Sense camps, ``biaix_n4`` queda a ``no_avaluat``.
        params: substitueix valors de `DEFAULT_QC_PARAMS` i `DEFAULT_QC_PARAMS_EXTRA`.
    """
    p = {**DEFAULT_QC_PARAMS, **DEFAULT_QC_PARAMS_EXTRA, **(params or {})}
    phase_axis = phase_axis or {}
    by_uid = {str(getattr(s, "series_uid", "")): s for s in series}
    seqs_present = {seq_name(getattr(s, "sequence", None)) for s in series}
    incid: list[dict] = []
    no_eval: list[dict] = [dict(x) for x in _NOT_IMPLEMENTED]
    scores: dict[str, float] = {}
    metrics: dict[str, dict] = {}

    # --- Geometria i orientació -----------------------------------------------------------------
    error_orient = False
    for uid, vol in vols.items():
        try:
            frame_of(vol.geometry)
        except GeometryError as exc:
            error_orient = True
            incid.append(_inc("orientacio", uid, "s'atura el cas: geometria no fiable", motiu=str(exc)))
    rangs: dict[str, tuple[int, int]] = {}  # series_uid → talls (k0, k1) al volum fusionat
    for fv in (fused, fused_ff):
        if fv is not None:
            for uid_f, r in getattr(fv, "talls_per_estacio", {}).items():
                rangs.setdefault(str(uid_f), (int(r[0]), int(r[1])))
    for s in series:
        uid = str(getattr(s, "series_uid", ""))
        if getattr(s, "z_reinicia", False):
            incid.append(_inc("z_reinicia", uid, "cal encadenar els blocs per continuïtat anatòmica (io)"))
        gruix = getattr(s, "gruix_tall_mm", None)
        if gruix is not None and np.isfinite(gruix) and gruix > p["gruix_max_topografia_mm"]:
            incid.append(
                _inc(
                    "gruix_tall",
                    uid,
                    "gradient proximal–distal i topografia → no_avaluable",
                    gruix_tall_mm=float(gruix),
                    maxim_mm=p["gruix_max_topografia_mm"],
                )
            )

    # --- Per estació: ghosting i SNR ------------------------------------------------------------
    for uid, vol in vols.items():
        data = np.asarray(vol.data)
        stats = checks.background_stats(data, body_mask(data), margin_px=int(p["marge_cos_px"]))
        if stats is None:
            no_eval.append({"comprovacio": "ghosting", "abast": uid, "motiu": "cos buit o sense fons mesurable"})
            continue
        axis = phase_axis.get(uid)
        score, ratio = checks.ghosting_score(stats, axis, float(p["ghost_ratio_saturacio"]))
        scores[uid] = score
        metrics[uid] = {
            "ratio_fons_fase_frequencia": ratio,
            "direccio_fase": axis or "desconeguda (pitjor direcció)",
            "sigma_soroll": stats.sigma_rayleigh,
            "snr": stats.snr,
        }
        # [PS 2.5]: l'efecte del ghosting és la puntuació; cap font fixa un llindar d'incidència.

    # --- Fusió: moviment i buits --------------------------------------------------------------------
    for fv, nom in ((fused, "fused"), (fused_ff, "fused_ff")):
        if fv is None:
            continue
        for m in fv.moviment_detall:
            if m.get("moviment"):
                incid.append(_inc("moviment_entre_estacions", m["estacio"], "registre rígid pendent; revisar contorns al solapament", **m))
            elif m.get("estat") == "no_avaluable":
                no_eval.append({"comprovacio": "moviment_entre_estacions", "abast": m["estacio"], "motiu": m["motiu"]})
        runs = checks.nodata_slice_runs(np.asarray(fv.volume.data))
        for n, gap in enumerate(fv.buits_mm):
            extra = {"rang_talls": runs[n]} if len(runs) == len(fv.buits_mm) else {}
            incid.append(_inc("buit_cobertura", nom, "cap gradient travessa el buit; cobertura no contínua",
                              buit_mm=gap, **extra))

    # --- Truncament per múscul --------------------------------------------------------------------
    if masks is None or fused is None:
        no_eval.append({"comprovacio": "truncament", "motiu": "sense màscares o sense volum fusionat"})
    else:
        image = np.asarray(fused.volume.data)
        maps = checks.nodata_maps(image)
        for id_regio, mask in masks.items():
            if getattr(mask, "estat", "ok") == "no_identificable":
                continue
            _check_same_grid(mask, fused.volume, f"la màscara {id_regio}")
            t = checks.mask_truncation(np.asarray(mask.data), image, maps)
            if t.buida:
                incid.append(_inc("mascara_buida", id_regio, "res a mesurar per a aquesta regió"))
            elif t.en_pla or t.en_z:
                incid.append(
                    _inc(
                        "truncament",
                        id_regio,
                        "cobertura parcial del múscul (volum complet no avaluable)",
                        en_pla=t.en_pla,
                        en_z=t.en_z,
                        talls=t.talls,
                    )
                )

    # --- Talls oblics (eix de l'os vs normal del tall) ---------------------------------------------
    refs = dict(referencies or {})
    ref_vol = fused if fused is not None else fused_ff
    bones = [b for b in ("femur", "tibia") if b in refs]
    if not bones or ref_vol is None:
        no_eval.append({"comprovacio": "talls_oblics", "motiu": "cal referencies['femur'] o ['tibia'] de la segmentació"})
    for b in bones:
        ref_shape = np.shape(ref_vol.volume.data)
        if np.shape(refs[b]) != ref_shape:
            raise ValueError(f"referencies['{b}'] ha de tenir la geometria del volum fusionat {ref_shape}")
        for res in checks.bone_axis_angles(
            refs[b], ref_vol.volume.geometry.affine_ras, int(p["os_min_area_voxels"]), int(p["os_min_talls"])
        ):
            abast = f"{b}.{res['lateralitat']}"
            if res["angle_graus"] is None:
                no_eval.append({"comprovacio": "talls_oblics", "abast": abast, "motiu": f"només {res['n_talls']} talls amb os"})
                continue
            metrics.setdefault("eix_os", {})[abast] = res
            if res["angle_graus"] > p["angle_max_talls_oblics_graus"]:
                incid.append(
                    _inc(
                        "talls_oblics",
                        abast,
                        "cal reformatar perpendicular a l'os abans de mesurar àrees (reformatació pendent)",
                        **res,
                    )
                )

    # --- Biaix N4 per estació [PS 5.4] -------------------------------------------------------------
    _check_bias(vols, camps_biaix, p, incid, no_eval, metrics)

    # --- Buits de material (fixacions ortopèdiques) [PS 2.5] -------------------------------------
    exclusions: dict[str, np.ndarray] = {}
    _check_material_voids(fused, refs, p, incid, no_eval, metrics, exclusions)

    # --- Mapes FF ---------------------------------------------------------------------------------
    ff_ok = "DIXON_FF" in seqs_present
    lo, hi = p["ff_rang"]
    for uid, vol in vols.items():
        if seq_name(getattr(vol.series, "sequence", None)) != "DIXON_FF":
            continue
        r = checks.ff_range(np.asarray(vol.data), lo, hi)
        if r is None:
            ff_ok = False
            incid.append(_inc("rang_fisic_ff", uid, "mapa FF sense valors: s'atura el càlcul de PDFF"))
        elif r.fraccio_fora_rang > p["ff_fraccio_fora_rang_max"]:
            ff_ok = False
            incid.append(
                _inc("rang_fisic_ff", uid, "error d'escala: s'atura el càlcul de PDFF", minim=r.minim, maxim=r.maxim, fraccio_fora_rang=r.fraccio_fora_rang)
            )
    sat = refs.get("greix_subcutani")
    if fused_ff is not None and sat is not None:
        ff = np.asarray(fused_ff.volume.data, dtype=np.float32)
        if fused is not None:  # la màscara viatja cap al mapa (veí més proper), mai el mapa cap a la màscara
            if np.shape(sat) != np.shape(fused.volume.data):
                raise ValueError("referencies['greix_subcutani'] ha de tenir la geometria de fused")
            sat = resample_nearest(np.asarray(sat, bool), fused.volume.geometry, fused_ff.volume.geometry, ff.shape, fill=False)
        elif np.shape(sat) != ff.shape:
            raise ValueError("referencies['greix_subcutani'] ha de tenir la geometria de fused_ff")
        # Erosió en pla a la graella del mapa: la vora del greix subcutani té volum parcial amb el fons
        # i amb la fàscia (més com més gros és el vòxel del mapa) i donaria falsos intercanvis.
        n_ero = int(p["ff_erosio_greix_subcutani_vox"])
        if n_ero > 0:
            sat = ndimage.binary_erosion(np.asarray(sat, bool), structure=_INPLANE, iterations=n_ero)
        med = checks.ff_subcutaneous_median(ff, sat)
        mlo, mhi = p["ff_mediana_greix_subcutani"]
        if med is None or not (mlo <= med <= mhi):
            ff_ok = False
            incid.append(_inc("rang_fisic_ff", "fused_ff", "error d'escala: s'atura el càlcul de PDFF", mediana_greix_subcutani=med))
        for cl in checks.fat_water_swap_clusters(
            ff, sat, float(p["ff_llindar_intercanvi"]), int(p["ff_min_voxels_cluster_intercanvi"])
        ):
            incid.append(
                _inc(
                    "intercanvi_greix_aigua",
                    "fused_ff",
                    "PDFF dels músculs de la zona → no_avaluable (INTERCANVI_GREIX_AIGUA)",
                    **cl,
                )
            )
    elif "DIXON_FF" in seqs_present:
        no_eval.append(
            {"comprovacio": "ff_greix_subcutani", "motiu": "cal fused_ff i referencies['greix_subcutani'] de la segmentació"}
        )

    # Abast en talls de les incidències d'estació (PO-12; el fa servir `qc.compartments`)
    for inc in incid:
        if inc["abast"] in rangs and "rang_talls" not in inc["detall"]:
            inc["detall"]["rang_talls"] = rangs[inc["abast"]]
        if inc["tipus"] == "buits_material":
            inc["detall"]["rang_talls"] = (inc["detall"]["tall"], inc["detall"]["tall"])

    # --- Capacitats -------------------------------------------------------------------------------
    capacitats = {
        "grau_t1": "T1" in seqs_present,
        "pdff": ff_ok,
        "edema": bool(seqs_present & _EDEMA_SEQUENCES),
        "grau_atrofia": False,  # sense volum esperat pediàtric → SENSE_NORMA_REFERENCIA (secció 5.10)
        "volum": bool(seqs_present & _VOLUME_SEQUENCES),
        "topografia": any(_topography_ok(fv, by_uid, p) for fv in (fused, fused_ff) if fv is not None),
        "dti": "DTI" in seqs_present,
    }
    if error_orient:
        capacitats = {k: False for k in capacitats}

    return QCReport(
        puntuacio_estacio=scores,
        incidencies=incid,
        capacitats=capacitats,
        error_orientacio=error_orient,
        metriques=metrics,
        no_avaluat=no_eval,
        parametres=p,
        mascares_exclusio=exclusions,
    )


def _check_bias(vols: Mapping[str, Any], camps: Optional[Mapping[str, np.ndarray]], p: Mapping[str, Any],
                incid: list, no_eval: list, metrics: dict) -> None:
    """Amplitud del camp N4 per estació: ``p99/p1 − 1`` dins el cos (mètrica PROPOSTA; llindar [PS])."""
    estacions = [uid for uid, v in vols.items()
                 if seq_name(getattr(v.series, "sequence", None)) not in SEQUENCIES_SENSE_N4]
    if camps is None:
        if estacions:
            no_eval.append({"comprovacio": "biaix_n4", "motiu": "cal el camp de n4_bias_field per estació"})
        return
    for uid in estacions:
        camp = camps.get(uid)
        if camp is None:
            no_eval.append({"comprovacio": "biaix_n4", "abast": uid, "motiu": "sense camp de biaix per a l'estació"})
            continue
        data = np.asarray(vols[uid].data)
        if np.shape(camp) != data.shape:
            raise ValueError(f"camps_biaix['{uid}'] ha de tenir la forma de l'estació {data.shape}")
        amp = bias_range(np.asarray(camp), body_mask(data))
        metrics.setdefault(uid, {})["biaix_n4_amplitud"] = amp
        if amp is None:
            no_eval.append({"comprovacio": "biaix_n4", "abast": uid, "motiu": "cos buit"})
        elif amp > float(p["biaix_n4_max"]):
            incid.append(_inc("biaix_n4", uid, "indicador de qualitat: biaix de recepció > 30 % a l'estació",
                              amplitud=amp, maxim=float(p["biaix_n4_max"])))


def _check_material_voids(fused: Optional[FusedVolume], refs: Mapping[str, Any], p: Mapping[str, Any],
                          incid: list, no_eval: list, metrics: dict, exclusions: dict) -> None:
    """Clúster de senyal nul dins del cos → exclusió del vòxel i nota a la regió [PS 2.5].

    «Senyal nul» = no supera el percentil ``buits_percentil_fons`` del fons (PROPOSTA). L'os cortical
    també és fosc en T1: cal ``femur``/``tibia`` per excloure'l, i sense aquestes referències la
    comprovació no es fa (millor no avaluada que plena de falsos positius). Clústers 2D per tall amb
    àrea ≥ ``buits_area_min_mm2`` (PROPOSTA, per sobre dels buits de flux vascular i dels tendons).
    """
    if fused is None or seq_name(getattr(fused.volume.series, "sequence", None)) in SEQUENCIES_SENSE_N4:
        no_eval.append({"comprovacio": "buits_material", "motiu": "cal un volum fusionat ponderat (T1)"})
        return
    bones = [b for b in ("femur", "tibia") if refs.get(b) is not None]
    if not bones:
        no_eval.append({"comprovacio": "buits_material",
                        "motiu": "cal referencies['femur'] o ['tibia'] per no confondre l'os cortical amb un buit"})
        return
    d = np.asarray(fused.volume.data, dtype=np.float64)
    finite = np.isfinite(d)
    os_ = np.zeros(d.shape, dtype=bool)
    for b in bones:
        if np.shape(refs[b]) != d.shape:
            raise ValueError(f"referencies['{b}'] ha de tenir la geometria del volum fusionat {d.shape}")
        os_ |= np.asarray(refs[b], dtype=bool)
    os_ = ndimage.binary_dilation(os_, structure=_INPLANE)  # vora de volum parcial de la cortical
    cos = body_mask(d)
    fons = refs.get("fons")
    if fons is None or np.shape(fons) != d.shape:
        fons = ~ndimage.binary_dilation(cos, structure=_INPLANE, iterations=int(p["marge_cos_px"]))
    vf = d[np.asarray(fons, dtype=bool) & finite]
    if vf.size < 20:
        no_eval.append({"comprovacio": "buits_material", "motiu": "sense fons mesurable"})
        return
    llindar = float(np.percentile(vf, float(p["buits_percentil_fons"])))
    with np.errstate(invalid="ignore"):
        cand = cos & finite & ~os_ & (d <= llindar)
    sx, sy, _ = (float(v) for v in fused.volume.geometry.spacing_mm)
    area_vox = sx * sy
    min_vox = float(p["buits_area_min_mm2"]) / area_vox
    excl = np.zeros(d.shape, dtype=bool)
    aff = np.asarray(fused.volume.geometry.affine_ras, dtype=np.float64)
    for k in range(d.shape[0]):
        lab, n = ndimage.label(cand[k], structure=np.ones((3, 3), bool))
        if n == 0:
            continue
        mides = np.bincount(lab.ravel())[1:]
        for c in np.flatnonzero(mides >= min_vox) + 1:
            reg = lab == c
            excl[k] |= reg
            j, i = np.argwhere(reg).mean(axis=0)
            centre = (aff @ np.array([i, j, k, 1.0]))[:3]
            incid.append(_inc("buits_material", "fused", "exclusió dels vòxels i nota a la regió",
                              tall=int(k), area_mm2=float(reg.sum() * area_vox),
                              centre_ras_mm=tuple(round(float(v), 1) for v in centre)))
    metrics["buits_material"] = {"llindar_senyal_nul": llindar, "n_voxels_exclosos": int(excl.sum())}
    if excl.any():
        excl.flags.writeable = False
        exclusions["buits_material"] = excl


def _topography_ok(fv: FusedVolume, by_uid: Mapping[str, Any], p: Mapping[str, Any]) -> bool:
    """Topografia i gradient: T1 o PDFF amb gruix ≤ 6 mm i cobertura contínua [PS 1.3]."""
    if seq_name(getattr(fv.volume.series, "sequence", None)) not in _TOPOGRAPHY_SEQUENCES or fv.buits_mm:
        return False
    for _, uid in fv.estacions:
        gruix = getattr(by_uid.get(uid), "gruix_tall_mm", None)
        if gruix is None or not np.isfinite(gruix) or gruix > p["gruix_max_topografia_mm"]:
            return False
    return True


def _check_same_grid(mask: Any, volume: Any, what: str) -> None:
    """Les màscares han d'estar a la graella del volum fusionat: mateixa forma i, si porten geometria,
    mateixa afí."""
    hint = f"{what} no és a la graella del volum fusionat: passa-la abans per mask_to_geometry"
    if np.shape(mask.data) != np.shape(volume.data):
        raise ValueError(f"{hint} (forma {np.shape(mask.data)} ≠ {np.shape(volume.data)})")
    geometry = getattr(mask, "geometry", None)
    if geometry is None:
        return
    a = np.asarray(getattr(geometry, "affine_ras", None), dtype=np.float64)
    b = np.asarray(volume.geometry.affine_ras, dtype=np.float64)
    if a.shape != (4, 4) or not np.allclose(a, b, atol=1e-4):
        raise ValueError(f"{hint} (afí diferent)")


def _inc(tipus: str, abast: str, efecte: str, **detall: Any) -> dict:
    return {"tipus": tipus, "abast": abast, "efecte": efecte, "detall": detall}
