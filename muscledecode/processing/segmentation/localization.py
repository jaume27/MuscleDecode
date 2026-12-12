"""Localització de la cuixa: proposta d'interval de talls a partir de referències anatòmiques (PO-13).

Estudia ``regio_per_bloc`` (QC, avui declarada sense avaluar, D6). En comptes d'una etiqueta per bloc,
classifica **cada tall** del volum de treball i proposa l'interval inclusiu de cuixa. És només una
**proposta**: la selecció manual de JO-10 continua disponible, i tot resultat porta
``revisio_requerida=True`` i ``confianca=None`` (sense calibratge no hi ha cap confiança numèrica).

Classificació d'un tall (referències anatòmiques; tots els llindars són PROPOSTA):

- Extremitats: components de ``body_mask`` amb àrea ≥ ``area_min_extremitat_mm2``.
- Ossos d'una extremitat: medul·la brillant tancada (no toca la pell), arrodonida (eix menor / major ≥ 0,5), amb un anell
  més fosc que el múscul (la cortical és un buit de senyal). Una illa de greix intermuscular
  envoltada de múscul no és os.
- ``cuixa``: **dues** extremitats, cadascuna amb **un sol** os i a prop del centre (excentricitat
  ≤ ``excentricitat_max_femur`` del radi equivalent).
- ``cama``: dues extremitats amb ≥ 2 ossos (tíbia i peroné) o amb l'os excèntric (tíbia anterior).
- ``pelvis``: un sol component que travessa la línia mitjana de la imatge, amb àrea ≥
  ``factor_area_tronc`` × l'àrea mediana d'una extremitat, i sense un os arrodonit a cada banda
  (que serien les dues cuixes unides o els caps femorals: ``indeterminat``).
- ``una_extremitat``: un sol component sense els trets de la pelvis.
- ``indeterminat``: la resta (genoll, ossos no visibles, contrast insuficient…).

Proposta: el tram més llarg de talls ``cuixa`` (un tall ``indeterminat`` aïllat entre dos de cuixa no
el talla). Abstencions (``abstencio``): ``SENSE_CUIXA``, ``UNA_SOLA_EXTREMITAT`` (la majoria de talls
amb cos tenen una sola extremitat), ``EVIDENCIA_INSUFICIENT`` (tram < ``talls_min``) i ``AMBIGU``
(dos trams de llargada semblant).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

import numpy as np
from scipy import ndimage
from skimage.filters import threshold_otsu

from muscledecode.model.types import ImageVolume

from ..preproc.bias import body_mask

DEFAULT_LOCALIZATION_PARAMS: dict[str, Any] = {
    "area_min_extremitat_mm2": 800.0,       # PROPOSTA
    "area_medul_la_mm2": (10.0, 2000.0),    # PROPOSTA
    "cortical_mm": 2.0,                     # PROPOSTA
    "excentricitat_max_femur": 0.35,        # PROPOSTA: distància os–centre / radi equivalent
    "factor_area_tronc": 1.8,               # PROPOSTA
    "talls_min": 3,                         # PROPOSTA
    "foscor_cortical": 0.6,                 # PROPOSTA: anell < 0,6 × la mediana del teixit fosc
    "rao_eixos_min": 0.5,                   # PROPOSTA: eix menor / eix major de la medul·la
}

ETIQUETES = ("cuixa", "cama", "pelvis", "una_extremitat", "indeterminat", "sense_cos")


@dataclass(frozen=True)
class LocalitzacioCuixa:
    interval: Optional[tuple[int, int]]          # inclusiu, índexs del volum; None si s'absté
    abstencio: Optional[str]
    per_tall: tuple[str, ...]
    indicadors: dict[str, Any] = field(default_factory=dict)
    confianca: Optional[float] = None            # sense calibratge: sempre None
    revisio_requerida: bool = True


def _ossos(img: np.ndarray, extr: np.ndarray, area_px: float, p: Mapping[str, Any], px_mm: float):
    vals = img[extr]
    if vals.size < 10 or vals.min() == vals.max():
        return None
    thr = float(threshold_otsu(vals))
    interior = ndimage.binary_erosion(extr, iterations=2)
    lab, n = ndimage.label(extr & (img > thr))
    amin, amax = (a / area_px for a in p["area_medul_la_mm2"])
    n_cort = max(1, int(round(float(p["cortical_mm"]) / px_mm)))
    mides = np.bincount(lab.ravel())
    fosc_med = float(np.median(vals[vals <= thr])) if (vals <= thr).any() else thr
    ossos = []
    for c in range(1, n + 1):
        if not amin <= mides[c] <= amax:
            continue
        reg = lab == c
        if (reg & ~interior).any():
            continue
        dil = ndimage.binary_dilation(reg, iterations=n_cort)
        anell = dil & ~reg & extr
        if (dil & ~extr).any() or not anell.any():
            continue
        # La cortical és un buit de senyal, més fosca que el múscul. Una illa de greix intermuscular
        # envoltada de múscul té un anell de nivell muscular: no és os.
        if float(np.median(img[anell])) >= float(p["foscor_cortical"]) * fosc_med:
            continue
        coords = np.argwhere(reg).astype(float)
        if len(coords) >= 5:
            ev = np.linalg.eigvalsh(np.cov(coords.T))
            if ev[-1] > 0 and np.sqrt(max(ev[0], 0.0) / ev[-1]) < float(p["rao_eixos_min"]):
                continue  # massa allargada per ser una medul·la (p. ex. l'ili)
        ossos.append(np.argwhere(reg).mean(axis=0))
    return ossos


def classifica_tall(img: np.ndarray, cos: np.ndarray, affine: np.ndarray,
                    p: Mapping[str, Any], area_ref_mm2: Optional[float] = None) -> str:
    a2 = np.asarray(affine, dtype=float)[:2, :2]
    area_px = abs(float(np.linalg.det(a2)))
    px_mm = float(np.sqrt(area_px))
    lab, n = ndimage.label(cos)
    if n == 0:
        return "sense_cos"
    mides = np.bincount(lab.ravel())[1:] * area_px
    grans = [c + 1 for c in np.argsort(mides)[::-1] if mides[c] >= float(p["area_min_extremitat_mm2"])]
    if not grans:
        return "indeterminat"
    if len(grans) == 1:
        comp = lab == grans[0]
        cols = np.flatnonzero(comp.any(axis=0))
        travessa = cols.min() < img.shape[1] / 2 < cols.max()
        gran = area_ref_mm2 is not None and comp.sum() * area_px >= float(p["factor_area_tronc"]) * area_ref_mm2
        if not (travessa and (gran or area_ref_mm2 is None)):
            return "una_extremitat"
        # Un os arrodonit a cada banda de la línia mitjana: cuixes unides (o el maluc), no la pelvis
        ossos = _ossos(img, comp, area_px, p, px_mm) or []
        mig = img.shape[1] / 2
        if any(o[1] < mig for o in ossos) and any(o[1] > mig for o in ossos):
            return "indeterminat"
        return "pelvis"
    tipus = []
    for c in grans[:2]:
        extr = lab == c
        ossos = _ossos(img, extr, area_px, p, px_mm)
        if not ossos:
            return "indeterminat"
        centre = np.argwhere(extr).mean(axis=0)
        r_eq = np.sqrt(extr.sum() / np.pi)
        exc = min(float(np.linalg.norm(o - centre)) for o in ossos) / r_eq
        if len(ossos) == 1 and exc <= float(p["excentricitat_max_femur"]):
            tipus.append("cuixa")
        else:
            tipus.append("cama")
    return tipus[0] if tipus[0] == tipus[1] else "indeterminat"


def _trams(etiq: list[str], valor: str) -> list[tuple[int, int]]:
    e = list(etiq)
    for k in range(1, len(e) - 1):  # un indeterminat aïllat entre dos talls del mateix tipus no talla
        if e[k] == "indeterminat" and e[k - 1] == valor and e[k + 1] == valor:
            e[k] = valor
    out, k = [], 0
    while k < len(e):
        if e[k] == valor:
            k1 = k
            while k1 + 1 < len(e) and e[k1 + 1] == valor:
                k1 += 1
            out.append((k, k1))
            k = k1 + 1
        else:
            k += 1
    return out


def localitza_cuixa(vol: ImageVolume, params: Optional[Mapping[str, Any]] = None) -> LocalitzacioCuixa:
    """Vegeu el docstring del mòdul."""
    p = {**DEFAULT_LOCALIZATION_PARAMS, **(params or {})}
    d = np.asarray(vol.data, dtype=np.float64)
    if d.ndim != 3:
        raise ValueError(f"s'espera (z, y, x), no {d.shape}")
    aff = np.asarray(vol.geometry.affine_ras, dtype=float)
    cos = body_mask(np.where(np.isfinite(d), d, np.nan))
    area_px = abs(float(np.linalg.det(aff[:2, :2])))
    # Àrea de referència d'una extremitat: mediana dels talls amb dos components grans
    arees = []
    for k in range(d.shape[0]):
        lab, n = ndimage.label(cos[k])
        if n >= 2:
            m = np.sort(np.bincount(lab.ravel())[1:])[::-1][:2] * area_px
            if m[1] >= float(p["area_min_extremitat_mm2"]):
                arees += list(m)
    area_ref = float(np.median(arees)) if arees else None
    etiq = [classifica_tall(np.nan_to_num(d[k]), cos[k], aff, p, area_ref) for k in range(d.shape[0])]

    amb_cos = [e for e in etiq if e != "sense_cos"]
    trams = sorted(_trams(etiq, "cuixa"), key=lambda t: t[1] - t[0], reverse=True)
    recompte = {e: etiq.count(e) for e in ETIQUETES if e in etiq}
    indic = {"recompte": recompte, "trams_cuixa": trams, "area_ref_extremitat_mm2": area_ref}

    def _res(interval, abst):
        return LocalitzacioCuixa(interval, abst, tuple(etiq), indic)

    if amb_cos and etiq.count("una_extremitat") > len(amb_cos) / 2:
        return _res(None, "UNA_SOLA_EXTREMITAT")
    if not trams:
        return _res(None, "SENSE_CUIXA")
    llarg = trams[0][1] - trams[0][0] + 1
    if llarg < int(p["talls_min"]):
        return _res(None, "EVIDENCIA_INSUFICIENT")
    if len(trams) > 1 and (trams[1][1] - trams[1][0] + 1) >= llarg - 1:
        return _res(None, "AMBIGU")
    return _res(trams[0], None)


def compara_amb_manual(loc: LocalitzacioCuixa, primer: int, ultim: int) -> dict[str, Any]:
    """Falsos positius i omissions de la proposta respecte d'uns límits manuals inclusius."""
    manual = set(range(primer, ultim + 1))
    prop = set(range(loc.interval[0], loc.interval[1] + 1)) if loc.interval else set()
    return {"fals_positius": sorted(prop - manual), "omissions": sorted(manual - prop),
            "abstencio": loc.abstencio}
