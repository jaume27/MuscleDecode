"""Pla B: segmentació clàssica de la cuixa per compartiments (secció 9.2 [RD]; PO-5).

Quan la segmentació múscul a múscul no és fiable o no està autoritzada (Q4), es segmenten els tres
compartiments de la cuixa: **anterior, medial i posterior**. Mètode, per tall i per cuixa (tot en
memòria, sense dependències noves):

1. **Cuixes:** els dos components més grans del cos (`body_mask`). La de x RAS+ més gran és la dreta
   (lateralitat sempre des de l'afí). Amb una sola cuixa visible, només se segmenta si el costat es
   pot atribuir per la posició de les cuixes als talls del mateix volum on se'n veuen dues; si no,
   omissió ``LATERALITAT_INCERTA`` (PO-9).
2. **Fèmur:** medul·la (greix brillant) tancada, que no toca la pell, amb un anell fosc al voltant
   (cortical). Es tria el candidat més fosc al voltant i s'hi afegeix la cortical per dilatació.
   Sense fèmur, el tall no es segmenta (el centre dels sectors seria arbitrari).
3. **Envolupant muscular** = cuixa menys el greix subcutani. El gruix del subcutani es mesura en 180
   raigs des del centre del fèmur: és el tram brillant que comença a la pell. «Brillant» vol dir per
   sobre del greix subcutani local del raig menys 3σ del soroll (σ robusta a la banda subcutània), i
   mai per sota d'Otsu. Així un múscul infiltrat d'intensitat intermèdia no es confon amb greix
   subcutani (PO-10). Després es pren el
   quantil 25 en una finestra circular de ≈ 120°. Un raig que entra en un múscul greixós dona un tram
   massa llarg i el quantil el descarta, així que el múscul (patologia) **no** s'esborra (9.2: «un
   múscul greixós continua sent múscul»). S'hi afegeix l'envolupant convexa del teixit fosc (múscul
   no greixós, components ≥ 50 mm²) per recuperar els músculs separats de la pell per greix
   intermuscular quan la fàscia no es veu.
4. **Sectors** al voltant del fèmur, amb l'angle φ mesurat des de l'eix anterior cap a medial (a la
   dreta medial és −x; a l'esquerra, +x). Les fronteres segueixen els septes intermusculars, que
   surten de la línia aspra (posterior del fèmur): anterior [−105°, 90°), medial [90°, 160°),
   posterior la resta. **PROPOSTA**: no hi ha cap font que les fixi.

Context opcional: ``{"referencies": {"femur": màscara (z, y, x)}}`` substitueix la detecció del fèmur
(fèmur dibuixat per un expert, o el de referència per separar errors de detecció i de frontera, PO-10).

Sortida: una ``MuscleMask`` per compartiment i costat, amb ``id_regio`` ``cuixa.compartiment_<c>.<D|E>``
i ``compartiment=<c>``, ``font="compartiments"``, ``confianca=None`` i **sempre**
``revisio_requerida=True``. Referències: ``femur`` (detectat) i ``greix_subcutani``, ``fons`` i ``cos``
(`referencies_automatiques`, PO-2).

Omissions (PO-9): ``SegmentationResult.omissions[id_regio][tall]`` amb el motiu per costat:
``SENSE_COS``, ``COSTAT_ABSENT`` (només es veu l'altra cuixa), ``LATERALITAT_INCERTA``,
``CUIXA_SENSE_CONTRAST``, ``SENSE_FEMUR``, ``SENSE_ENVOLUPANT`` i ``ESTACIO_INCOMPATIBLE`` (talls que
la localització de la PO-13 classifica com a cama o pelvis, PO-15). ``talls_sense_segmentacio`` en
conserva el resum per tall amb els codis anteriors (``UNA_SOLA_CUIXA`` per a les dues primeres
situacions d'una cuixa sola).

Limitacions: les fronteres són sectors rectes, no septes reals. L'envolupant inclou el greix
intermuscular, que puja la fracció de greix per compartiment. Només serveix per a l'estació de cuixa.
Els identificadors ``compartiment_*`` no són a `model/labels.py`: cal acordar-ho amb R4 abans que el
fingerprint els accepti.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Optional

import numpy as np
from scipy import ndimage
from skimage.filters import threshold_otsu

from muscledecode.model.types import ImageVolume, MuscleId, MuscleMask

from ..preproc._geometry import seq_name
from ..preproc.bias import body_mask
from ._hull import convex_hull_image
from ..preproc.landmarks import Landmarks
from .base import SegmentationError, SegmentationResult
from .references import referencies_automatiques

COMPARTIMENTS_CUIXA: tuple[str, ...] = ("anterior", "medial", "posterior")

DEFAULT_COMPARTMENT_PARAMS: dict[str, Any] = {
    "frontera_anterior_medial_graus": 90.0,     # PROPOSTA
    "frontera_medial_posterior_graus": 160.0,   # PROPOSTA
    "frontera_posterior_anterior_graus": -105.0,  # PROPOSTA
    "n_raigs": 180,                  # PROPOSTA (2° per raig)
    "finestra_raigs": 61,            # PROPOSTA (≈ 122°)
    "quantil_gruix": 25.0,           # PROPOSTA: el subcutani és el tram brillant més curt
    "pas_raig_mm": 0.5,              # PROPOSTA (meitat d'un píxel de 1 mm)
    "vora_pell_mm": 3.0,             # PROPOSTA: el tram brillant ha de començar a ≤ 3 mm de la pell
    "cortical_mm": 3.0,              # PROPOSTA (cortical adulta ≈ 2–3 mm)
    "area_min_cuixa_mm2": 1000.0,    # PROPOSTA
    "area_medul_la_mm2": (20.0, 2000.0),  # PROPOSTA
    "fraccio_min_raigs_valids": 0.3,  # PROPOSTA
    "area_min_component_fosc_mm2": 50.0,  # PROPOSTA: deixa fora vasos del subcutani (safena)
    "fraccio_min_classe_contrast": 0.01,
    "comprova_estacio_per_tall": True,  # PROPOSTA: omet els talls de cama o pelvis (PO-15)
    "k_sigma_greix": 3.0,            # PROPOSTA: el greix subcutani local menys 3σ del soroll
    "suavitzat_perfil_mm": 2.5,      # PROPOSTA: mediana al llarg del raig
    "persistencia_fosc_mm": 2.0,     # PROPOSTA: la vora del múscul ha de ser fosca ≥ 2 mm seguits
    "marge_os_mm": 2.0,              # PROPOSTA: el volum parcial de la cortical compta com a os  # PROPOSTA: classe d'Otsu minoritària < 1 % → sense contrast
}

_ETIQUETA_BASE = 900  # etiquetes de màscara dels compartiments (fora del rang dels músculs)


def _circular_quantile(t: np.ndarray, w: int, q: float) -> np.ndarray:
    """Quantil ``q`` (0–100) en una finestra circular de ``w`` raigs, ignorant els NaN."""
    n = t.size
    h = w // 2
    idx = (np.arange(n)[:, None] + np.arange(-h, h + 1)[None, :]) % n
    win = t[idx]
    out = np.full(n, np.nan)
    ok = np.isfinite(win).any(axis=1)
    if ok.any():
        out[ok] = np.nanpercentile(win[ok], q, axis=1)
    return out


def _fill_circular(t: np.ndarray) -> np.ndarray:
    ok = np.isfinite(t)
    if ok.all() or not ok.any():
        return t
    n = t.size
    x = np.arange(n)
    xp = np.concatenate([x[ok] - n, x[ok], x[ok] + n])
    fp = np.tile(t[ok], 3)
    return np.interp(x, xp, fp)


class _Pla:
    """Geometria d'un tall: índexs ↔ mm RAS en el pla."""

    def __init__(self, affine: np.ndarray, shape: tuple[int, int]):
        self.a = affine[:2, :2]  # columnes: x (i, columna) i y (j, fila) → (x, y) RAS
        self.shape = shape
        self.inv = np.linalg.inv(self.a)

    def to_index(self, dx_ras: np.ndarray, dy_ras: np.ndarray, ci: float, cj: float):
        di, dj = self.inv @ np.vstack([dx_ras.ravel(), dy_ras.ravel()])
        return (cj + dj).reshape(dx_ras.shape), (ci + di).reshape(dx_ras.shape)


def _femur(img: np.ndarray, cuixa: np.ndarray, thr: float, area_px: float, p: Mapping[str, Any],
           px_mm: float) -> Optional[np.ndarray]:
    """Fèmur (medul·la + cortical) d'una cuixa, o ``None``."""
    interior = ndimage.binary_erosion(cuixa, iterations=2)
    brillant = cuixa & (img > thr)
    lab, n = ndimage.label(brillant)
    if n == 0:
        return None
    amin, amax = (a / area_px for a in p["area_medul_la_mm2"])
    n_cort = max(1, int(round(float(p["cortical_mm"]) / px_mm)))
    millor, millor_fosc = None, None
    mides = np.bincount(lab.ravel())
    for c in range(1, n + 1):
        if not amin <= mides[c] <= amax:
            continue
        reg = lab == c
        if (reg & ~interior).any():  # toca la pell: és greix subcutani, no medul·la
            continue
        anell = ndimage.binary_dilation(reg, iterations=n_cort) & ~reg & cuixa
        if not anell.any() or (ndimage.binary_dilation(reg, iterations=n_cort) & ~cuixa).any():
            continue
        fosc = float(np.median(img[anell]))
        if fosc < thr and (millor_fosc is None or fosc < millor_fosc):
            millor, millor_fosc = reg, fosc
    if millor is None:
        return None
    return ndimage.binary_dilation(millor, iterations=n_cort) & cuixa


def _envolupant(img: np.ndarray, cuixa: np.ndarray, femur: np.ndarray, thr: float, pla: _Pla,
                lat_sign: float, p: Mapping[str, Any]) -> Optional[tuple[np.ndarray, np.ndarray]]:
    """(envolupant muscular, angle φ en graus per píxel) d'una cuixa, o ``None``."""
    cj, ci = (float(v) for v in np.argwhere(femur).mean(axis=0))
    n_r = int(p["n_raigs"])
    pas = float(p["pas_raig_mm"])
    th = np.linspace(-math.pi, math.pi, n_r, endpoint=False)
    # φ = 0 anterior (+y RAS), creix cap a medial (−lat_sign · x RAS)
    dir_x = -lat_sign * np.sin(th)
    dir_y = np.cos(th)
    rmax = math.hypot(*(s * float(np.linalg.norm(pla.a[:, k])) for k, s in enumerate(pla.shape[::-1])))
    rr = np.arange(0.0, rmax, pas)
    jj, ii = pla.to_index(dir_x[:, None] * rr[None, :], dir_y[:, None] * rr[None, :], ci, cj)
    ji = np.rint(jj).astype(np.intp)
    iI = np.rint(ii).astype(np.intp)
    dins_img = (ji >= 0) & (ji < pla.shape[0]) & (iI >= 0) & (iI < pla.shape[1])
    jc, ic = np.clip(ji, 0, pla.shape[0] - 1), np.clip(iI, 0, pla.shape[1] - 1)
    dins = dins_img & cuixa[jc, ic]
    perfil = img[jc, ic]
    px_os = float(np.sqrt(abs(np.linalg.det(pla.a))))
    n_os = max(1, int(round(float(p["marge_os_mm"]) / px_os)))
    os_ = ndimage.binary_dilation(femur, iterations=n_os)[jc, ic]  # el volum parcial de la cortical compta com a os
    n_pers = max(1, int(round(float(p["persistencia_fosc_mm"]) / pas)))
    vora = float(p["vora_pell_mm"])
    w = max(1, int(round(float(p["suavitzat_perfil_mm"]) / pas))) | 1
    k_sigma = float(p["k_sigma_greix"])

    # 1a passada: distància pell→cada mostra, perfil suavitzat i nivell local del greix subcutani
    R = np.full(n_r, np.nan)
    segs: list[Optional[np.ndarray]] = [None] * n_r
    nivell = np.full(n_r, np.nan)
    for k in range(n_r):
        fora = np.flatnonzero(~dins[k] & (rr > 0))
        last = (fora[0] - 1) if fora.size else rr.size - 1
        if last <= 0:
            continue
        R[k] = rr[last]
        seg = np.arange(last, -1, -1)  # cap endins des de la pell
        prof = ndimage.median_filter(perfil[k, seg], size=w, mode="nearest")
        dist = R[k] - rr[seg]
        segs[k] = np.vstack([seg, dist, prof])
        b = prof[(dist >= 1.0) & (dist <= vora)]  # sense el volum parcial de la pell (1 mm)
        if b.size:
            nivell[k] = float(np.median(b))
    if not np.isfinite(nivell).any():
        return None
    # σ del soroll a la banda de greix subcutani: MAD del residu respecte de la mediana 3×3 (no
    # depèn del biaix lent). El residu x − mediana₉ té σ ≈ 1,08·σ per a soroll gaussià.
    px = float(np.sqrt(abs(np.linalg.det(pla.a))))
    dt = ndimage.distance_transform_edt(cuixa) * px
    banda_px = (dt >= 1.0) & (dt <= vora) & np.isfinite(img)
    if banda_px.sum() < 10:
        return None
    resid = (img - ndimage.median_filter(img, size=3))[banda_px]
    sigma = 1.4826 * float(np.median(np.abs(resid - np.median(resid)))) / 1.08
    # Llindar per raig: per sota del greix subcutani local en k·σ, i mai per sota d'Otsu. Amb els
    # músculs infiltrats (intensitat intermèdia) Otsu els comptaria com a greix; aquest llindar no,
    # sempre que la diferència amb el greix pur superi el soroll (PO-10).
    thr_r = np.where(np.isfinite(nivell), np.maximum(thr, nivell - k_sigma * sigma), thr)

    t = np.full(n_r, np.nan)
    for k in range(n_r):
        if segs[k] is None:
            continue
        seg_i, dist, prof = segs[k][0].astype(np.intp), segs[k][1], segs[k][2]
        b = prof > thr_r[k]
        inici = np.flatnonzero(b & (dist <= vora))
        if inici.size == 0:
            continue
        # El tram acaba al primer punt on el perfil queda fosc durant ``persistencia_fosc_mm``
        # seguits (una baixada aïllada és soroll, no la vora d'un múscul).
        fosc = ~b[inici[0]:]
        if fosc.size < n_pers:
            continue
        seguits = np.convolve(fosc.astype(int), np.ones(n_pers, int), mode="valid") == n_pers
        cand = np.flatnonzero(seguits)
        if cand.size == 0:
            continue
        e = inici[0] + cand[0]
        if os_[k, seg_i[e]] or os_[k, seg_i[max(e - 1, 0)]]:
            continue  # brillant fins a l'os: múscul greixós o greix intermuscular continu
        t[k] = dist[e]
    valids = np.isfinite(t)
    if valids.mean() < float(p["fraccio_min_raigs_valids"]):
        return None
    # Els raigs on el tram brillant continua dins d'un múscul greixós o pel greix intermuscular donen
    # gruixos massa grans; el subcutani és el tram més curt. Quantil baix en una finestra circular ampla.
    t_f = _fill_circular(_circular_quantile(t, int(p["finestra_raigs"]), float(p["quantil_gruix"])))
    R_f = _fill_circular(R)
    if not np.isfinite(t_f).all() or not np.isfinite(R_f).all():
        return None

    jg, ig = np.nonzero(cuixa)
    v = pla.a @ np.vstack([ig - ci, jg - cj])  # (x, y) RAS en mm respecte del fèmur
    ant, med = v[1], -lat_sign * v[0]
    r = np.hypot(ant, med)
    phi = np.arctan2(med, ant)  # mateixa convenció que th
    pos = (phi + math.pi) / (2 * math.pi) * n_r
    k0 = np.floor(pos).astype(np.intp) % n_r
    k1 = (k0 + 1) % n_r
    f = pos - np.floor(pos)
    lim = (1 - f) * (R_f[k0] - t_f[k0]) + f * (R_f[k1] - t_f[k1])
    env = np.zeros_like(cuixa)
    env[jg, ig] = r < lim
    # Unió amb l'envolupant convexa del teixit fosc (múscul no greixós): recupera els músculs que
    # toquen el greix intermuscular quan no es veu la fàscia.
    thr_pix = np.zeros(cuixa.shape)
    thr_pix[jg, ig] = (1 - f) * thr_r[k0] + f * thr_r[k1]
    fosc = (dt > vora) & (img <= thr_pix) & ~femur  # sense el volum parcial de la pell
    lab, n = ndimage.label(fosc)
    if n:
        mides = np.bincount(lab.ravel())
        area_px = abs(float(np.linalg.det(pla.a)))
        grans = np.flatnonzero(mides * area_px >= float(p["area_min_component_fosc_mm2"]))
        grans = grans[grans > 0]
        if grans.size:
            env |= convex_hull_image(np.isin(lab, grans)) & cuixa
    env &= ~femur
    phi_img = np.full(cuixa.shape, np.nan)
    phi_img[jg, ig] = np.degrees(phi)
    return env, phi_img


_COSTATS = ("D", "E")


def _x_ras(aff: np.ndarray, mask2d: np.ndarray) -> np.ndarray:
    j, i = np.argwhere(mask2d).mean(axis=0)
    return aff[:2, :2] @ np.array([i, j])  # (x, y) RAS sense l'origen (només per comparar)


def _assigna_costats(cos: np.ndarray, aff: np.ndarray, area_px: float, p: Mapping[str, Any]):
    """Per tall: ``{costat: màscara 2D de la cuixa}`` o un motiu d'omissió per a tot el tall.

    - Dues cuixes (els dos components més grans ≥ ``area_min_cuixa_mm2``): la de x RAS més gran és
      la dreta.
    - Una sola cuixa: s'atribueix al costat la posició de referència del qual (mediana dels talls
      del mateix volum amb dues cuixes) és clarament la més propera: a menys d'un terç de la
      separació entre cuixes i amb una àrea ≤ 1,5 vegades la mediana d'una cuixa (si és més gran,
      poden ser les dues cuixes juntes). Si no, ``LATERALITAT_INCERTA``: no s'endevina el costat.
    - Cap cuixa: ``SENSE_COS``.
    """
    amin = float(p["area_min_cuixa_mm2"]) / area_px
    per_tall: list[list[np.ndarray]] = []
    ref: dict[str, list[np.ndarray]] = {"D": [], "E": []}
    arees: list[int] = []
    for k in range(cos.shape[0]):
        lab, n = ndimage.label(cos[k])
        mides = np.bincount(lab.ravel())[1:] if n else np.zeros(0, int)
        grans = [lab == (c + 1) for c in np.argsort(mides)[::-1][:2] if mides[c] >= amin]
        per_tall.append(grans)
        if len(grans) == 2:
            xa, xb = _x_ras(aff, grans[0]), _x_ras(aff, grans[1])
            d_, e_ = (xa, xb) if xa[0] > xb[0] else (xb, xa)
            ref["D"].append(d_)
            ref["E"].append(e_)
            arees += [int(grans[0].sum()), int(grans[1].sum())]
    ref_m = {lat: np.median(v, axis=0) for lat, v in ref.items() if v}
    area_m = float(np.median(arees)) if arees else None

    sortida: list[Any] = []
    for grans in per_tall:
        if not grans:
            sortida.append("SENSE_COS")
        elif len(grans) == 2:
            xa, xb = _x_ras(aff, grans[0])[0], _x_ras(aff, grans[1])[0]
            sortida.append(dict(zip(("D", "E") if xa > xb else ("E", "D"), grans)))
        elif not ref_m or area_m is None or grans[0].sum() > 1.5 * area_m:
            sortida.append("LATERALITAT_INCERTA")
        else:
            c = _x_ras(aff, grans[0])
            dist = {lat: float(np.linalg.norm(c - r)) for lat, r in ref_m.items()}
            sep = float(np.linalg.norm(ref_m["D"] - ref_m["E"]))
            lat = min(dist, key=dist.get)
            sortida.append({lat: grans[0]} if dist[lat] < sep / 3 else "LATERALITAT_INCERTA")
    return sortida


class CompartmentSegmenter:
    """``Segmenter`` clàssic per compartiments de cuixa (vegeu el docstring del mòdul)."""

    def __init__(self, params: Optional[Mapping[str, Any]] = None):
        self.params = {**DEFAULT_COMPARTMENT_PARAMS, **(params or {})}

    def segment(self, vol: ImageVolume, context: Mapping[str, Any]) -> SegmentationResult:
        p = self.params
        seq = seq_name(vol.series.sequence)
        if seq != "T1":
            raise SegmentationError("SEQUENCIA_NO_T1", f"el pla B necessita una cuixa T1, no {seq}")
        d = np.asarray(vol.data, dtype=np.float64)
        if d.ndim != 3:
            raise SegmentationError("VOLUM_INVALID", f"s'espera (z, y, x), no {d.shape}")
        est = getattr(vol.series, "estacio_estimada", None)
        if est not in (None, "cuixa"):
            raise SegmentationError("ESTACIO_NO_SUPORTADA", f"el pla B només és per a la cuixa, no per a {est}")
        aff = np.asarray(vol.geometry.affine_ras, dtype=np.float64)
        pla = _Pla(aff, d.shape[1:])
        sx, sy, _ = (float(s) for s in vol.geometry.spacing_mm)
        area_px, px_mm = sx * sy, min(sx, sy)
        cos = body_mask(d)
        finite = np.isfinite(d)
        femur_ref = (context.get("referencies") or {}).get("femur")
        if femur_ref is not None:
            femur_ref = np.asarray(femur_ref, dtype=bool)
            if femur_ref.shape != d.shape:
                raise SegmentationError("REFERENCIA_INVALIDA", f"femur {femur_ref.shape} ≠ volum {d.shape}")

        out = {(c, lat): np.zeros(d.shape, dtype=bool) for c in COMPARTIMENTS_CUIXA for lat in _COSTATS}
        femur_all = np.zeros(d.shape, dtype=bool)
        omissio: dict[str, dict[int, str]] = {"D": {}, "E": {}}  # costat → {tall: motiu}
        resum: dict[int, str] = {}  # talls_sense_segmentacio (codis compatibles amb la UI)
        f_am = float(p["frontera_anterior_medial_graus"])
        f_mp = float(p["frontera_medial_posterior_graus"])
        f_pa = float(p["frontera_posterior_anterior_graus"])

        # Talls de cama o de pelvis dins l'interval (PO-15): no es segmenten encara que l'estació digui
        # cuixa. El tall queda omès amb el motiu i el metge el pot dibuixar.
        from .localization import DEFAULT_LOCALIZATION_PARAMS, classifica_tall
        incompatibles: set[int] = set()
        if p["comprova_estacio_per_tall"]:
            for k in range(d.shape[0]):
                if classifica_tall(np.nan_to_num(d[k]), cos[k], aff, DEFAULT_LOCALIZATION_PARAMS) in ("cama", "pelvis"):
                    incompatibles.add(k)

        for k, costats in enumerate(_assigna_costats(cos, aff, area_px, p)):
            if k in incompatibles:
                omissio["D"][k] = omissio["E"][k] = "ESTACIO_INCOMPATIBLE"
                resum[k] = "ESTACIO_INCOMPATIBLE"
                continue
            if isinstance(costats, str):  # cap cuixa assignable en aquest tall
                omissio["D"][k] = omissio["E"][k] = costats
                resum[k] = "SENSE_COS" if costats == "SENSE_COS" else "UNA_SOLA_CUIXA"
                continue
            if len(costats) == 1:
                absent = "E" if "D" in costats else "D"
                omissio[absent][k] = "COSTAT_ABSENT"
                resum[k] = "UNA_SOLA_CUIXA"
            for lat, comp_mask in costats.items():
                cuixa = comp_mask & finite[k]
                vals = d[k][cuixa]
                if vals.size < 10 or vals.min() == vals.max():
                    omissio[lat][k] = "CUIXA_SENSE_CONTRAST"
                    resum.setdefault(k, "CUIXA_SENSE_CONTRAST")
                    continue
                thr = float(threshold_otsu(vals))
                if min((vals > thr).mean(), (vals <= thr).mean()) < float(p["fraccio_min_classe_contrast"]):
                    omissio[lat][k] = "CUIXA_SENSE_CONTRAST"  # només la vora: no hi ha greix i múscul
                    resum.setdefault(k, "CUIXA_SENSE_CONTRAST")
                    continue
                if femur_ref is not None:  # fèmur lliurat (expert o referència sintètica)
                    fem = femur_ref[k] & cuixa
                    fem = fem if fem.any() else None
                else:
                    fem = _femur(d[k], cuixa, thr, area_px, p, px_mm)
                if fem is None:
                    omissio[lat][k] = "SENSE_FEMUR"
                    resum.setdefault(k, "SENSE_FEMUR")
                    continue
                res = _envolupant(d[k], cuixa, fem, thr, pla, 1.0 if lat == "D" else -1.0, p)
                if res is None:
                    omissio[lat][k] = "SENSE_ENVOLUPANT"
                    resum.setdefault(k, "SENSE_ENVOLUPANT")
                    continue
                env, phi = res
                femur_all[k] |= fem
                with np.errstate(invalid="ignore"):
                    ant = env & (phi >= f_pa) & (phi < f_am)
                    med = env & (phi >= f_am) & (phi < f_mp)
                out[("anterior", lat)][k] = ant
                out[("medial", lat)][k] = med
                out[("posterior", lat)][k] = env & ~ant & ~med

        masks: dict[str, MuscleMask] = {}
        for n_c, ((comp, lat), data) in enumerate(sorted(out.items())):
            mid = MuscleId("cuixa", f"compartiment_{comp}", lat, comp)  # type: ignore[arg-type]
            data.flags.writeable = False
            masks[mid.id_regio] = MuscleMask(
                muscle=mid, data=data, geometry=vol.geometry, font="compartiments",
                etiqueta_mascara=_ETIQUETA_BASE + n_c, estat="ok" if data.any() else "no_identificable",
                confianca=None, dice_plecs=None, revisio_requerida=True, sequencia_base=vol.series.sequence,
            )
        if not any(m.data.any() for m in masks.values()):
            motius = sorted(set(omissio["D"].values()) | set(omissio["E"].values()))
            raise SegmentationError("SENSE_COMPARTIMENTS", f"cap tall segmentable: {motius}")

        refs = referencies_automatiques(vol, masks, context.get("params_referencies"))
        femur_all.flags.writeable = False
        refs["femur"] = femur_all
        origen = {k: "automatica" for k in refs}
        if femur_ref is not None:
            origen["femur"] = "context"
        omissions = {rid: dict(sorted(omissio[m.muscle.lateralitat].items())) for rid, m in masks.items()}
        return SegmentationResult(masks=masks, referencies=refs, landmarks=Landmarks(),
                                  origen_referencies=origen, talls_sense_segmentacio=dict(sorted(resum.items())),
                                  omissions=omissions, geometry=vol.geometry)
