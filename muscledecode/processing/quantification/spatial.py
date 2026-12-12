"""Distribució espacial del greix dins del múscul (R3 · JA-7). Secció 5.9 del document mestre.

Índex radial amb la transformada de distància euclidiana (EDT), seguint [GA §5]:

1. Per a cada tall axial, distància física d (mm) de cada vòxel de la màscara al contorn: EDT 2D
   amb el spacing en pla (dy, dx). No es barreja la distància proximal–distal amb la radial.
2. Banda de seguretat `banda_mm` = b (per defecte 0, la mesura sense exclusió): s'exclouen els
   vòxels amb d ≤ b.
3. Normalització per tall: u = (d − b) / (d_max − b) si d_max > b (si no, el tall no aporta res).
4. Regions: perifèria u < 0,3 · intermèdia 0,3 ≤ u < 0,7 · centre u ≥ 0,7. Són els **paràmetres
   inicials d'experiment** de la secció 5.9, no llindars clínics (`limits` els permet canviar).
5. El mateix classificador per a les tres regions: el mapa de greix que ha fet servir `fat_t1`
   (P(greix) > 0,5 per als mètodes binaris; P(greix) per als suaus). No es torna a ajustar res.

Sortida (bloc `distribucio`, en %; l'índex en punts percentuals):
`greix_periferia`, `greix_intermedia`, `greix_centre` i
`radial_periferic_central` = H_perifèria − H_centre (+ perifèric · − central · ≈ 0 sense
predomini clar, que no vol dir necessàriament difús).

Límits i precaucions (no s'inventa res)
---------------------------------------
- És un **descriptor continu**: no posa cap etiqueta («sandwich», «target», «perifèric»…). Els
  articles els descriuen visualment, sense llindars; l'etiqueta només es pot activar amb un llindar
  calibrat amb el radiòleg (secció 5.9). Aquestes mesures són les que necessiten aquells signes.
- Biaix perifèric: el greix adjacent i els errors de contorn inflen l'índex. Per això es pot
  comparar amb `banda_mm` > 0. No s'erosiona la màscara a cegues ([GA]).
- Una regió amb menys de `min_voxels` vòxels (per defecte 10, el mínim de la secció 9.3, aplicat
  aquí per PROPOSTA) → `no_avaluable` (`MASCARA_INSUFICIENT`).
- Si la fracció T1 no és avaluable, la distribució tampoc, amb el mateix codi.
- El gruix de tall > 6 mm fa la topografia `no_avaluable` ([PS 1.3]): és una capacitat del QC
  (R2) i l'aplica el fingerprint (D5). Aquí no es comprova.
- No implementat: focal/difús, bandes (Frangi), gradient proximal–distal, patró concèntric.
Res s'escriu al disc.
"""
from __future__ import annotations

from typing import Optional

import numpy as np
from scipy import ndimage

from muscledecode.model.types import Estat, Mesura, MotiuNoAvaluable, MuscleMask

from .fat_t1 import MIN_VOXELS_DEFECTE, ResultatGreixT1

__all__ = ["CLAUS_DISTRIBUCIO", "LIMITS_DEFECTE", "distancia_normalitzada", "distribucio_radial"]

CLAUS_DISTRIBUCIO = ("greix_periferia", "greix_intermedia", "greix_centre", "radial_periferic_central")
LIMITS_DEFECTE = (0.3, 0.7)
_REGIONS = ("periferia", "intermedia", "centre")
_METODES_SUAUS = ("gmm2_suau", "lineal")
_METODE = ("EDT 2D per tall amb spacing físic; u = (d − b)/(d_max − b); greix per regió amb el mateix "
           "mapa de greix de fat_t1 (secció 5.9)")


def _valida(banda_mm, min_voxels, limits) -> tuple[float, int, tuple[float, float]]:
    if isinstance(banda_mm, bool) or not isinstance(banda_mm, (int, float)) or not np.isfinite(banda_mm) or banda_mm < 0:
        raise ValueError("banda_mm ha de ser un número finit ≥ 0")
    if isinstance(min_voxels, bool) or int(min_voxels) != min_voxels or min_voxels < 1:
        raise ValueError("min_voxels ha de ser un enter ≥ 1")
    a, b = (float(x) for x in limits)
    if not 0.0 < a < b < 1.0:
        raise ValueError("limits ha de ser (a, b) amb 0 < a < b < 1")
    return float(banda_mm), int(min_voxels), (a, b)


def distancia_normalitzada(mask2d: np.ndarray, spacing_yx: tuple[float, float], banda_mm: float = 0.0) -> np.ndarray:
    """u per a cada píxel d'una màscara 2D (NaN fora de la màscara o dins la banda d ≤ b)."""
    m = np.asarray(mask2d, dtype=bool)
    u = np.full(m.shape, np.nan)
    if not m.any():
        return u
    d = ndimage.distance_transform_edt(np.pad(m, 1), sampling=spacing_yx)[1:-1, 1:-1]
    dmax = float(d[m].max())
    if dmax <= banda_mm:
        return u
    dins = m & (d > banda_mm)
    u[dins] = (d[dins] - banda_mm) / (dmax - banda_mm)
    return u


def _no_avaluable(codi, motiu: str, parametres: dict, claus=CLAUS_DISTRIBUCIO) -> dict[str, Mesura]:
    return {k: Mesura(estat=Estat.NO_AVALUABLE, motiu_codi=codi, motiu=motiu, parametres=dict(parametres),
                      origen="motor1") for k in claus}


def distribucio_radial(mask: MuscleMask, greix: ResultatGreixT1, *, banda_mm: float = 0.0,
                       min_voxels: int = MIN_VOXELS_DEFECTE,
                       limits: tuple[float, float] = LIMITS_DEFECTE) -> dict[str, Mesura]:
    """Bloc `distribucio` d'una regió a partir del seu resultat de `fat_t1`."""
    banda_mm, min_voxels, (la, lb) = _valida(banda_mm, min_voxels, limits)
    if greix.id_regio != mask.muscle.id_regio:
        raise ValueError(f"el resultat de greix és de {greix.id_regio}, no de {mask.muscle.id_regio}")
    fr = greix.mesures["fraccio_area_greix_t1"]
    params = {"banda_mm": banda_mm, "limits_u": [la, lb], "min_voxels_regio": min_voxels,
              "regions_u": f"perifèria [0, {la}) · intermèdia [{la}, {lb}) · centre [{lb}, 1]",
              "normalitzacio": "per tall", "mesura_font": "fraccio_area_greix_t1"}
    if fr.estat is Estat.NO_AVALUABLE:
        return _no_avaluable(fr.motiu_codi, f"fraccio_area_greix_t1 no avaluable: {fr.motiu}", params)
    if greix.prob_greix is None or greix.retall is None:
        raise ValueError(f"{greix.id_regio}: falta el mapa de probabilitat de greix (prob_greix i retall)")
    metode = fr.parametres.get("metode_id")
    suau = metode in _METODES_SUAUS
    params.update(metode_id=metode, classificador="P(greix)" if suau else "P(greix) > 0,5")
    dx, dy, _ = (float(v) for v in mask.geometry.spacing_mm)
    m = np.asarray(mask.data, dtype=bool)[greix.retall]
    p = np.asarray(greix.prob_greix, dtype=np.float64)
    if p.shape != m.shape:
        raise ValueError(f"{greix.id_regio}: prob_greix {p.shape} no coincideix amb la màscara retallada {m.shape}")
    ind = np.where(np.isfinite(p), p if suau else (p > 0.5).astype(np.float64), np.nan)
    n = dict.fromkeys(_REGIONS, 0)
    s = dict.fromkeys(_REGIONS, 0.0)
    for k in range(m.shape[0]):
        u = distancia_normalitzada(m[k], (dy, dx), banda_mm)
        valid = np.isfinite(u) & np.isfinite(ind[k])
        for nom, sel in (("periferia", u < la), ("intermedia", (u >= la) & (u < lb)), ("centre", u >= lb)):
            sel = sel & valid
            n[nom] += int(sel.sum())
            s[nom] += float(ind[k][sel].sum())
    params["n_voxels_per_regio"] = dict(n)
    out: dict[str, Mesura] = {}
    h: dict[str, Optional[float]] = {}
    for nom in _REGIONS:
        clau = f"greix_{nom}"
        if n[nom] < min_voxels:
            h[nom] = None
            out[clau] = Mesura(estat=Estat.NO_AVALUABLE, motiu_codi=MotiuNoAvaluable.MASCARA_INSUFICIENT,
                               motiu=f"regió {nom}: {n[nom]} vòxels (< {min_voxels})", parametres=dict(params),
                               origen="motor1")
        else:
            h[nom] = 100.0 * s[nom] / n[nom]
            out[clau] = Mesura(estat=Estat.AVALUABLE, valor=h[nom], unitat="%", capa="semiquantitativa",
                               sequencia=fr.sequencia, metode=_METODE, parametres=dict(params), origen="motor1")
    if h["periferia"] is None or h["centre"] is None:
        falta = [r for r in ("periferia", "centre") if h[r] is None]
        out["radial_periferic_central"] = Mesura(
            estat=Estat.NO_AVALUABLE, motiu_codi=MotiuNoAvaluable.MASCARA_INSUFICIENT,
            motiu=f"sense prou vòxels a: {', '.join(falta)}", parametres=dict(params), origen="motor1")
    else:
        out["radial_periferic_central"] = Mesura(
            estat=Estat.AVALUABLE, valor=h["periferia"] - h["centre"], unitat="pp", capa="semiquantitativa",
            sequencia=fr.sequencia, metode="I_radial = H_perifèria − H_centre (secció 5.9); descriptor continu, "
                                          "sense etiqueta clínica", parametres=dict(params), origen="motor1")
    return out
