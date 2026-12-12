"""Quantificació del greix en T1 (capa semiquantitativa) — secció 5.7 del document mestre (R3).

Entrada: T1 **relatiu** Ĩ (secció 5.6: 0 ≈ fons, 1 ≈ mediana del greix subcutani del mateix tall),
calculat per R2 (Pol) sobre la imatge amb N4 i sense NLM. Aquest mòdul NO calcula Ĩ.

Sortida per múscul: `fraccio_area_greix_t1` (%), `n_focus`, `focus_max_mm2`, com a `Mesura`,
més el mapa de probabilitat de greix en memòria (retallat a la caixa del múscul).
⚠ És una fracció d'ÀREA amb senyal de greix en T1, no PDFF: mai s'ha d'anomenar «fracció de greix».

Mètodes (`metode`)
------------------
- "gmm2" (principal [PS 3.3]): GMM de 2 classes ajustada per EM; greix = P(component brillant) > 0,5.
- "gmm2_suau" (comparador [GA §4]): H_GMM = mitjana de P(component brillant).
- "llindar" (comparador [GA §4]): H_T1 = fracció amb Ĩ ≥ T. T obligatori, sense valor per defecte.
- "otsu" (comparador [GA §4]): llindar d'Otsu sobre l'histograma de Ĩ dins la màscara.
- "midgrey" (comparador [GA §4], adaptació nostra de Lawal 2021): llindar local
  (màx + mín)/2 − C. Radi, C i forma de finestra obligatoris (el document diu que no s'inventin).
- "lineal" (comparador [RD §8.1]): f = clip((Ĩ − μ_múscul)/(1 − μ_múscul), 0, 1); μ_múscul de la GMM
  o donat explícitament.

Abast de la GMM (`abast`, decisió de l'equip: implementar les opcions i comparar-les)
------------------------------------------------------------------------------------
- "muscul": un ajust per múscul (lectura literal de [PS] «dins l'envolupant»).
- "conjunt": un sol ajust amb els vòxels de totes les màscares (`ajusta_gmm_t1` + `fat_t1_tots`).
- `ancorar_greix=True` (variant [RD §8.1]): la mitjana del component de greix es fixa a Ĩ = 1
  (el greix subcutani per definició de Ĩ). Així un múscul sa no es força a tenir una classe de greix.
- `variancia_comuna=True`: GMM amb una sola variància per als dos components («tied»). Afegida
  després de veure als fantomes que, amb variàncies lliures, el component de greix es fa ample i
  s'emporta els vòxels de volum parcial (vegeu el README de la quantificació).
Sense ancoratge, si el BIC prefereix 1 component a 2, el múscul surt `no_avaluable`
(DISTRIBUCIO_UNIMODAL, codi provisional): el document diu que no s'ha de forçar una classe de greix.

Decisions declarades (detalls d'implementació, no surten de cap document)
------------------------------------------------------------------------
- Classificació monòtona de la GMM: Ĩ ≤ μ_múscul → múscul i Ĩ ≥ μ_greix → greix, encara que les
  variàncies desiguals facin girar la posterior a les cues.
- Els vòxels amb Ĩ no finita (talls sense referència) s'exclouen i es compten a `parametres`.
- Fracció del múscul sencer = Σ_k A_k·f_k / Σ_k A_k [RD]; amb àrea de píxel constant dins el volum,
  és igual a comptar vòxels.
- Focus (definició PROVISIONAL, pendent del Pol): components connexos 2D per tall del mapa de greix
  binari (connectivitat 8 per defecte); només compten els d'àrea ≥ `focus_min_mm2` (obligatori);
  `n_focus` = total de tots els talls; `focus_max_mm2` = àrea del més gran (0 si no n'hi ha).
  Per als mètodes suaus, el mapa binari és P > 0,5.
- MidGrey: el màxim i el mínim es calculen sobre el tall sencer (com ImageJ, no només dins la
  màscara), amb vores 'nearest'; polaritat: greix = brillant (Ĩ > llindar local).

Res d'aquest mòdul escriu al disc.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Mapping, Optional

import numpy as np
from scipy import ndimage

from muscledecode.model.types import Estat, ImageVolume, Mesura, MotiuNoAvaluable, MuscleMask, SequenceClass
from muscledecode.processing.preproc._geometry import frame_of
from .gmm1d import Gmm1D, ajusta_gmm1d

Metode = Literal["gmm2", "gmm2_suau", "llindar", "otsu", "midgrey", "lineal"]
METODES: tuple[str, ...] = ("gmm2", "gmm2_suau", "llindar", "otsu", "midgrey", "lineal")
METODES_GMM: tuple[str, ...] = ("gmm2", "gmm2_suau")
Abast = Literal["muscul", "conjunt"]
ABASTS: tuple[str, ...] = ("muscul", "conjunt")

MIN_VOXELS_DEFECTE = 10        # secció 9.3: músculs < 10 vòxels → no_avaluable (com Otto 2020 a 5.8)
MITJANA_GREIX_ANCORADA = 1.0   # per definició de Ĩ (secció 5.6)
NBINS_OTSU_DEFECTE = 256       # valor per defecte de skimage.filters.threshold_otsu
CLAUS = ("fraccio_area_greix_t1", "n_focus", "focus_max_mm2")
CRITERI_REF = ["lawal_2021"]   # [PS]: equivalent automàtic del llindar de Lawal 2021

_DESCRIPCIO = {
    "gmm2": "GMM de 2 classes (EM) sobre T1 relatiu al greix subcutani del mateix tall; greix = P(component brillant) > 0,5",
    "gmm2_suau": "GMM suau: mitjana de P(component brillant) sobre T1 relatiu",
    "llindar": "Llindar fix sobre T1 relatiu: fracció amb Ĩ ≥ T",
    "otsu": "Llindar d'Otsu sobre l'histograma de T1 relatiu dins la màscara",
    "midgrey": "Llindar local MidGrey (màx + mín)/2 − C sobre T1 relatiu (adaptació a múscul individual)",
    "lineal": "Separació lineal clip((Ĩ − μ_múscul)/(1 − μ_múscul), 0, 1) sobre T1 relatiu",
}


# ---------------------------------------------------------------------------
# Tipus de sortida
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AjustT1:
    """Ajust de la GMM sobre Ĩ (per un múscul o per al conjunt)."""
    gmm: Gmm1D                      # 2 components
    bic: dict[int, float]           # BIC per K = 1, 2, 3 (K = 3 només informatiu)
    abast: str
    ancorat: bool
    regions: tuple[str, ...]
    i_greix: int                    # índex del component de greix dins gmm
    variancia_comuna: bool = False
    # K=1 és la referència del BIC lliure. K=3 només és descriptiu.
    convergit_k1: bool = True
    convergit_k3: bool = True

    @property
    def k_fallits(self) -> tuple[int, ...]:
        return tuple(k for k, ok in enumerate(
            (self.convergit_k1, self.gmm.convergit, self.convergit_k3), start=1) if not ok)

    @property
    def k_bloquejants(self) -> tuple[int, ...]:
        necessaris = (2,) if self.ancorat else (1, 2)
        return tuple(k for k in self.k_fallits if k in necessaris)

    @property
    def i_muscul(self) -> int:
        return 1 - self.i_greix

    @property
    def mu_greix(self) -> float:
        return self.gmm.mitjanes[self.i_greix]

    @property
    def mu_muscul(self) -> float:
        return self.gmm.mitjanes[self.i_muscul]

    @property
    def unimodal(self) -> bool:
        """El BIC prefereix 1 component (només té sentit sense ancoratge)."""
        return not self.k_bloquejants and not self.ancorat and self.bic[1] <= self.bic[2]

    @property
    def components_bic(self) -> Optional[int]:
        if self.k_bloquejants:
            return None
        return min((k for k in self.bic if k not in self.k_fallits), key=self.bic.get, default=None)

    def prob_greix(self, x: np.ndarray) -> np.ndarray:
        """P(greix | Ĩ) amb la regla monòtona (vegeu el docstring del mòdul)."""
        if self.k_bloquejants:
            raise ValueError(f"GMM sense convergència per a K={self.k_bloquejants}")
        x = np.asarray(x, dtype=np.float64)
        p = self.gmm.posteriors(x.ravel())[:, self.i_greix].reshape(x.shape)
        if self.mu_muscul < self.mu_greix:
            p = np.where(x <= self.mu_muscul, 0.0, p)
            p = np.where(x >= self.mu_greix, 1.0, p)
        return p

    def resum(self) -> dict:
        return {"abast": self.abast, "ancorat": self.ancorat, "variancia_comuna": self.variancia_comuna,
                "n_regions": len(self.regions),
                "mu_muscul": self.mu_muscul, "mu_greix": self.mu_greix,
                "sd_muscul": self.gmm.desviacions[self.i_muscul], "sd_greix": self.gmm.desviacions[self.i_greix],
                "pes_greix": self.gmm.pesos[self.i_greix], "bic": {k: v for k, v in self.bic.items() if k not in self.k_fallits},
                "k_sense_convergencia": list(self.k_fallits), "n_bins": self.gmm.n_bins,
                "components_bic": self.components_bic, "convergit": self.gmm.convergit,
                "iteracions": self.gmm.iteracions, "n_voxels": self.gmm.n}


@dataclass
class ResultatGreixT1:
    id_regio: str
    mesures: dict[str, Mesura]
    prob_greix: Optional[np.ndarray] = None            # (z, y, x) retallat; NaN fora de la màscara; només lectura
    retall: Optional[tuple[slice, slice, slice]] = None
    fraccio_per_tall: Optional[np.ndarray] = None      # (nz,) en %, NaN als talls sense múscul
    ajust: Optional[AjustT1] = None

    @property
    def avaluable(self) -> bool:
        return self.mesures["fraccio_area_greix_t1"].estat is Estat.AVALUABLE


# ---------------------------------------------------------------------------
# Utilitats
# ---------------------------------------------------------------------------
def _readonly(a: np.ndarray) -> np.ndarray:
    a.flags.writeable = False
    return a


def _comprova_geometria(rel: ImageVolume, mask: MuscleMask) -> None:
    if rel.data.ndim != 3:
        raise ValueError("Ĩ ha de ser un volum 3D (z, y, x)")
    if mask.data.shape != rel.data.shape:
        raise ValueError(f"{mask.muscle.id_regio}: la màscara {mask.data.shape} no té la forma de Ĩ "
                         f"{rel.data.shape} (porta-la a la graella amb mask_to_geometry de R2)")
    if not np.allclose(mask.geometry.affine_ras, rel.geometry.affine_ras, rtol=0, atol=1e-4):
        raise ValueError(f"{mask.muscle.id_regio}: la màscara i Ĩ tenen afins diferents")
    if not np.allclose(mask.geometry.spacing_mm, rel.geometry.spacing_mm, rtol=1e-5, atol=1e-6):
        raise ValueError(f"{mask.muscle.id_regio}: la màscara i Ĩ tenen spacing_mm diferents")
    # Dues geometries coincidents també poden compartir un espaiat incompatible amb l'afí.
    frame_of(rel.geometry)
    if mask.geometry is not rel.geometry:
        frame_of(mask.geometry)


def _area_pixel_mm2(rel: ImageVolume) -> float:
    dx, dy = float(rel.geometry.spacing_mm[0]), float(rel.geometry.spacing_mm[1])
    if not (dx > 0 and dy > 0 and math.isfinite(dx * dy)):
        raise ValueError("spacing_mm invàlid")
    return dx * dy


def _bbox3(m: np.ndarray) -> tuple[slice, slice, slice]:
    idx = np.nonzero(m)
    return tuple(slice(int(i.min()), int(i.max()) + 1) for i in idx)  # type: ignore[return-value]


def _no_avaluable(codi, motiu: str, parametres: dict) -> dict[str, Mesura]:
    return {c: Mesura(estat=Estat.NO_AVALUABLE, capa="semiquantitativa", sequencia=SequenceClass.T1,
                      parametres=dict(parametres), motiu_codi=codi, motiu=motiu, origen="motor1")
            for c in CLAUS}


def _valida_parametres(metode, abast, ancorar_greix, focus_min_mm2, connectivitat_focus, min_voxels,
                       llindar, radi_mm, constant_c, finestra, nbins, mu_muscul) -> None:
    if metode not in METODES:
        raise ValueError(f"mètode desconegut {metode!r}; vàlids: {METODES}")
    if abast not in ABASTS:
        raise ValueError(f"abast desconegut {abast!r}; vàlids: {ABASTS}")
    if not isinstance(ancorar_greix, bool):
        raise ValueError("ancorar_greix ha de ser bool")
    if focus_min_mm2 != "pendent" and (
            isinstance(focus_min_mm2, str) or focus_min_mm2 is None
            or not math.isfinite(focus_min_mm2) or focus_min_mm2 < 0):
        raise ValueError("focus_min_mm2 ha de ser ≥ 0 o 'pendent'")
    if connectivitat_focus not in (4, 8):
        raise ValueError("connectivitat_focus ha de ser 4 o 8")
    if isinstance(focus_min_mm2, bool):
        raise ValueError("focus_min_mm2 ha de ser un número, no bool")
    if isinstance(min_voxels, bool) or int(min_voxels) != min_voxels or min_voxels < 1:
        raise ValueError("min_voxels ha de ser un enter ≥ 1")
    if metode == "llindar" and (llindar is None or not math.isfinite(llindar)):
        raise ValueError("el mètode 'llindar' necessita `llindar` (T sobre Ĩ); no té valor per defecte")
    if metode == "midgrey":
        if radi_mm is None or not math.isfinite(radi_mm) or radi_mm <= 0:
            raise ValueError("MidGrey necessita `radi_mm` > 0 (no té valor per defecte: cal verificar-lo)")
        if constant_c is None or not math.isfinite(constant_c):
            raise ValueError("MidGrey necessita `constant_c` (no té valor per defecte: cal verificar-la)")
        if finestra not in ("quadrada", "circular"):
            raise ValueError("MidGrey necessita `finestra` = 'quadrada' o 'circular'")
    if metode == "otsu" and (isinstance(nbins, bool) or int(nbins) != nbins or nbins < 2):
        raise ValueError("nbins ha de ser un enter ≥ 2")
    if mu_muscul is not None and (not math.isfinite(mu_muscul) or mu_muscul >= 1.0):
        raise ValueError("mu_muscul ha de ser finit i < 1 (Ĩ del greix = 1)")


def ajusta_gmm_t1(valors: np.ndarray, *, abast: str = "muscul", ancorar_greix: bool = False,
                  variancia_comuna: bool = False, regions: tuple[str, ...] = ()) -> AjustT1:
    """Ajusta la GMM de 2 classes (i K = 1 i 3 per al BIC) sobre valors de Ĩ finits."""
    x = np.asarray(valors, dtype=np.float64).ravel()
    x = x[np.isfinite(x)]
    if x.size < 6:
        raise ValueError("calen com a mínim 6 vòxels finits per ajustar K = 1, 2, 3")
    vc = bool(variancia_comuna)
    if ancorar_greix:
        g2 = ajusta_gmm1d(x, 2, mitjanes_fixes=[None, MITJANA_GREIX_ANCORADA], variancia_comuna=vc)
        i_greix = g2.mitjanes_fixes.index(True)
        g1 = ajusta_gmm1d(x, 1)
        g3 = ajusta_gmm1d(x, 3, mitjanes_fixes=[None, None, MITJANA_GREIX_ANCORADA], variancia_comuna=vc)
    else:
        g2 = ajusta_gmm1d(x, 2, variancia_comuna=vc)
        i_greix = 1
        g1 = ajusta_gmm1d(x, 1)
        g3 = ajusta_gmm1d(x, 3, variancia_comuna=vc)
    return AjustT1(gmm=g2, bic={1: g1.bic, 2: g2.bic, 3: g3.bic}, abast=abast,
                   ancorat=ancorar_greix, regions=tuple(regions), i_greix=i_greix, variancia_comuna=vc,
                   convergit_k1=g1.convergit, convergit_k3=g3.convergit)


def _midgrey(rel: np.ndarray, talls: np.ndarray, spacing_xy: tuple[float, float], radi_mm: float,
             constant_c: float, finestra: str) -> np.ndarray:
    """Mapa booleà (z, y, x) de greix per MidGrey, només als talls indicats."""
    rx = max(round(radi_mm / spacing_xy[0]), 0)
    ry = max(round(radi_mm / spacing_xy[1]), 0)
    yy, xx = np.mgrid[-ry:ry + 1, -rx:rx + 1]
    if finestra == "circular":
        peu = (xx / max(rx, 1e-9)) ** 2 + (yy / max(ry, 1e-9)) ** 2 <= 1.0 if (rx and ry) else np.ones_like(xx, bool)
    else:
        peu = np.ones_like(xx, dtype=bool)
    out = np.zeros(rel.shape, dtype=bool)
    for k in talls:
        s = rel[k].astype(np.float64)
        mx = ndimage.maximum_filter(np.where(np.isfinite(s), s, -np.inf), footprint=peu, mode="nearest")
        mn = ndimage.minimum_filter(np.where(np.isfinite(s), s, np.inf), footprint=peu, mode="nearest")
        with np.errstate(invalid="ignore"):
            llindar = 0.5 * (mx + mn) - constant_c
            out[k] = np.isfinite(s) & np.isfinite(llindar) & (s > llindar)
    return out


def _focus(fat2d_per_tall: np.ndarray, area_px: float, focus_min_mm2: float, connectivitat: int) -> tuple[int, float]:
    estructura = np.ones((3, 3), bool) if connectivitat == 8 else ndimage.generate_binary_structure(2, 1)
    n_total, area_max = 0, 0.0
    for tall in fat2d_per_tall:
        if not tall.any():
            continue
        etiq, n = ndimage.label(tall, structure=estructura)
        if n == 0:
            continue
        arees = np.bincount(etiq.ravel())[1:] * area_px
        valids = arees[arees >= focus_min_mm2 - 1e-12]
        n_total += int(valids.size)
        if valids.size:
            area_max = max(area_max, float(valids.max()))
    return n_total, area_max


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------
def fat_t1(rel: ImageVolume, mask: MuscleMask, metode: Metode = "gmm2", *,
           focus_min_mm2: float | Literal["pendent"],
           abast: Abast = "muscul", ancorar_greix: bool = False, variancia_comuna: bool = False,
           ajust: Optional[AjustT1] = None,
           llindar: Optional[float] = None,
           radi_mm: Optional[float] = None, constant_c: Optional[float] = None,
           finestra: Optional[str] = None,
           nbins: int = NBINS_OTSU_DEFECTE, mu_muscul: Optional[float] = None,
           connectivitat_focus: int = 8, min_voxels: int = MIN_VOXELS_DEFECTE,
           _mapa_midgrey: Optional[np.ndarray] = None) -> ResultatGreixT1:
    """Quantifica el greix en T1 d'un múscul. Vegeu el docstring del mòdul.

    `abast="conjunt"` necessita `ajust` (de `ajusta_gmm_t1` sobre totes les màscares);
    normalment es fa servir a través de fat_t1_tots.
    Amb focus_min_mm2="pendent" s'omet el recompte i es manté la fracció T1.
    """
    _valida_parametres(metode, abast, ancorar_greix, focus_min_mm2, connectivitat_focus, min_voxels,
                       llindar, radi_mm, constant_c, finestra, nbins, mu_muscul)
    _comprova_geometria(rel, mask)
    rid = mask.muscle.id_regio
    usa_gmm = metode in METODES_GMM or (metode == "lineal" and mu_muscul is None)
    if not isinstance(variancia_comuna, bool):
        raise ValueError("variancia_comuna ha de ser bool")
    if ajust is not None and abast != "conjunt":
        raise ValueError("`ajust` només s'accepta amb abast='conjunt' (amb 'muscul' es calcula per a cada múscul)")
    if ajust is not None and (ajust.ancorat != ancorar_greix or ajust.variancia_comuna != variancia_comuna):
        raise ValueError("`ajust` no coincideix amb `ancorar_greix` / `variancia_comuna`")

    area_px = _area_pixel_mm2(rel)
    base = {"metode_id": metode, "min_voxels": int(min_voxels), "entrada": "T1 relatiu (Ĩ, secció 5.6)"}
    # El camp compartiment també existeix en músculs individuals. La identitat
    # de sector es manté encara que el contorn s'hagi corregit manualment.
    if mask.muscle.muscul.startswith("compartiment_"):
        base["ambit_regio"] = "compartiment"
    if usa_gmm:
        base.update(abast=abast, ancorat=ancorar_greix, variancia_comuna=variancia_comuna)

    if mask.estat != "ok":
        return ResultatGreixT1(rid, _no_avaluable(MotiuNoAvaluable.MASCARA_NO_IDENTIFICABLE,
                                                  "la segmentació marca el múscul com a no identificable", base))
    m = np.asarray(mask.data, dtype=bool)
    n_mask = int(m.sum())
    if n_mask < min_voxels:
        return ResultatGreixT1(rid, _no_avaluable(MotiuNoAvaluable.MASCARA_INSUFICIENT,
                                                  f"màscara amb {n_mask} vòxels (< {min_voxels})",
                                                  {**base, "n_voxels_mascara": n_mask}))
    sl = _bbox3(m)
    mc = m[sl]
    rc = np.asarray(rel.data[sl], dtype=np.float64)
    finit = np.isfinite(rc) & mc
    n_fin = int(finit.sum())
    base.update(n_voxels_mascara=n_mask, n_voxels_mesurats=n_fin, n_voxels_exclosos_no_finits=n_mask - n_fin)
    if n_fin < min_voxels:
        return ResultatGreixT1(rid, _no_avaluable(MotiuNoAvaluable.VALORS_NO_FINITS,
                                                  f"només {n_fin} vòxels amb Ĩ finita (< {min_voxels}); "
                                                  "probablement talls sense referència de greix subcutani", base))
    vals = rc[finit]

    # --- probabilitat de greix per vòxel dins el retall ---
    params = dict(base)
    aj = None
    prob = np.full(rc.shape, np.nan)
    if usa_gmm:
        if abast == "muscul":
            try:
                aj = ajusta_gmm_t1(vals, abast="muscul", ancorar_greix=ancorar_greix,
                                   variancia_comuna=variancia_comuna, regions=(rid,))
            except ValueError as e:   # massa pocs vòxels per a K = 3
                return ResultatGreixT1(rid, _no_avaluable(MotiuNoAvaluable.MASCARA_INSUFICIENT, str(e), base))
        else:
            if ajust is None:
                raise ValueError("abast='conjunt' necessita `ajust` (fes servir fat_t1_tots o ajusta_gmm_t1)")
            aj = ajust
        params["gmm"] = aj.resum()
        if aj.k_bloquejants:
            # QC del càlcul. El catàleg compartit encara no inclou un codi específic de GMM.
            params["incidencia_calcul"] = "GMM_NO_CONVERGENT"
            components = ", ".join(f"K={k}" for k in aj.k_bloquejants)
            return ResultatGreixT1(rid, _no_avaluable(
                MotiuNoAvaluable.QC_ARTEFACTE,
                f"La GMM no ha convergit ({components}). No es pot quantificar el greix T1.",
                params), ajust=aj)
        if aj.ancorat and aj.mu_muscul >= aj.mu_greix:
            params["incidencia_calcul"] = "GMM_SENSE_SEPARACIO"
            return ResultatGreixT1(rid, _no_avaluable(
                MotiuNoAvaluable.DISTRIBUCIO_UNIMODAL,
                "La mitjana muscular no és inferior a la de greix ancorada. No es poden separar les classes.",
                params), ajust=aj)
        if aj.unimodal:
            return ResultatGreixT1(rid, _no_avaluable(
                MotiuNoAvaluable.DISTRIBUCIO_UNIMODAL,
                "la GMM no troba dues classes (BIC de 1 component ≤ BIC de 2): no es força una classe de greix",
                params), ajust=aj)

    if metode in METODES_GMM:
        prob[finit] = aj.prob_greix(vals)
        params["classificacio_monotona"] = True
    elif metode == "lineal":
        mu = mu_muscul if mu_muscul is not None else aj.mu_muscul
        if not mu < 1.0:
            return ResultatGreixT1(rid, _no_avaluable(MotiuNoAvaluable.DISTRIBUCIO_UNIMODAL,
                                                      f"μ_múscul = {mu:.3f} ≥ 1: no es pot separar", params), ajust=aj)
        prob[finit] = np.clip((vals - mu) / (1.0 - mu), 0.0, 1.0)
        params.update(mu_muscul=float(mu), origen_mu_muscul="donat" if mu_muscul is not None else "gmm")
    elif metode == "llindar":
        prob[finit] = (vals >= llindar).astype(np.float64)
        params["llindar"] = float(llindar)
    elif metode == "otsu":
        from skimage.filters import threshold_otsu
        if np.ptp(vals) == 0:
            return ResultatGreixT1(rid, _no_avaluable(MotiuNoAvaluable.DISTRIBUCIO_UNIMODAL,
                                                      "Ĩ constant dins la màscara: Otsu no està definit", params))
        t = float(threshold_otsu(vals, nbins=int(nbins)))
        prob[finit] = (vals > t).astype(np.float64)
        params.update(llindar_otsu=t, nbins=int(nbins))
    elif metode == "midgrey":
        if _mapa_midgrey is not None:
            mg = np.asarray(_mapa_midgrey, dtype=bool)[sl]
        else:
            talls = np.arange(sl[0].start, sl[0].stop)
            mg = _midgrey(np.asarray(rel.data), talls, (float(rel.geometry.spacing_mm[0]),
                                                        float(rel.geometry.spacing_mm[1])),
                          radi_mm, constant_c, finestra)[sl]
        prob[finit] = mg[finit].astype(np.float64)
        params.update(radi_mm=float(radi_mm), constant_c=float(constant_c), finestra=finestra,
                      polaritat="greix = brillant (Ĩ > llindar local)", ambit_max_min="tall sencer",
                      vores="nearest")

    suau = metode in ("gmm2_suau", "lineal")
    binari = np.where(finit, prob > 0.5, False)
    indicador = np.where(finit, prob if suau else binari.astype(np.float64), 0.0)

    # --- fracció global i per tall (ponderada per àrea = comptar vòxels) ---
    n_per_tall = finit.reshape(finit.shape[0], -1).sum(axis=1)
    s_per_tall = indicador.reshape(indicador.shape[0], -1).sum(axis=1)
    per_tall = np.full(rel.data.shape[0], np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        per_tall[sl[0]] = np.where(n_per_tall > 0, 100.0 * s_per_tall / n_per_tall, np.nan)
    fraccio = 100.0 * float(s_per_tall.sum()) / float(n_per_tall.sum())

    params["ponderacio"] = "Σ A_k·f_k / Σ A_k (àrea de píxel constant → equival a comptar vòxels)"

    comuns = dict(estat=Estat.AVALUABLE, capa="semiquantitativa", sequencia=SequenceClass.T1, origen="motor1")
    mesures = {
        "fraccio_area_greix_t1": Mesura(valor=fraccio, unitat="%", metode=_DESCRIPCIO[metode],
                                        parametres=params, criteri_ref=list(CRITERI_REF), **comuns),
    }
    if focus_min_mm2 == "pendent":
        # Q2: l'àrea mínima afecta els focus, mai la fracció global ni la fracció per tall.
        for clau in ("n_focus", "focus_max_mm2"):
            mesures[clau] = Mesura(estat=Estat.NO_AVALUABLE, origen="motor1", sequencia=SequenceClass.T1,
                                   capa="semiquantitativa", motiu_codi=MotiuNoAvaluable.LLINDAR_NO_CALIBRAT,
                                   motiu="pendent de definir l'àrea mínima dels focus (Q2)")
    else:
        n_focus, focus_max = _focus(binari, area_px, focus_min_mm2, connectivitat_focus)
        params_focus = {"definicio": "PROVISIONAL (pendent del Pol): components connexos 2D per tall del mapa "
                                     "binari de greix; n_focus = total de tots els talls; focus_max_mm2 = àrea del més gran",
                        "focus_min_mm2": float(focus_min_mm2), "connectivitat": int(connectivitat_focus),
                        "mapa_binari": "P(greix) > 0,5" if suau else "classificació del mètode",
                        "metode_id": metode}
        mesures["n_focus"] = Mesura(valor=float(n_focus), unitat="focus",
                                    metode="Components connexos del mapa de greix (provisional)",
                                    parametres=dict(params_focus), **comuns)
        mesures["focus_max_mm2"] = Mesura(valor=float(focus_max), unitat="mm2",
                                          metode="Àrea del focus de greix més gran (provisional)",
                                          parametres=dict(params_focus), **comuns)
    prob = np.where(mc, prob, np.nan).astype(np.float32)
    return ResultatGreixT1(rid, mesures, prob_greix=_readonly(prob), retall=sl,
                           fraccio_per_tall=_readonly(per_tall), ajust=aj)


def fat_t1_tots(rel: ImageVolume, masks: Mapping[str, MuscleMask], metode: Metode = "gmm2", *,
                focus_min_mm2: float | Literal["pendent"], abast: Abast = "conjunt", ancorar_greix: bool = True,
                variancia_comuna: bool = True, min_voxels: int = MIN_VOXELS_DEFECTE,
                **kw) -> dict[str, ResultatGreixT1]:
    """`fat_t1` per a totes les màscares. Amb abast='conjunt', un sol ajust GMM amb els vòxels
    (Ĩ finita) de totes les màscares avaluables. Per defecte (D1), la mitjana del greix
    queda ancorada a 1 i els components comparteixen variància."""
    if not isinstance(variancia_comuna, bool):
        raise ValueError("variancia_comuna ha de ser bool")
    _valida_parametres(metode, abast, ancorar_greix, focus_min_mm2, kw.get("connectivitat_focus", 8),
                       min_voxels, kw.get("llindar"), kw.get("radi_mm"), kw.get("constant_c"),
                       kw.get("finestra"), kw.get("nbins", NBINS_OTSU_DEFECTE), kw.get("mu_muscul"))
    for rid, mk in masks.items():
        if mk.muscle.id_regio != rid:
            raise ValueError(f"clau {rid!r} no coincideix amb id_regio {mk.muscle.id_regio!r}")
        _comprova_geometria(rel, mk)
    ajust = None
    usa_gmm = metode in METODES_GMM or (metode == "lineal" and kw.get("mu_muscul") is None)
    if usa_gmm and abast == "conjunt":
        trossos, regions = [], []
        for rid, mk in masks.items():
            if mk.estat != "ok":
                continue
            v = np.asarray(rel.data)[np.asarray(mk.data, dtype=bool)]
            v = v[np.isfinite(v)]
            if v.size >= min_voxels:
                trossos.append(v)
                regions.append(rid)
        # K=3 requereix sis mostres fins i tot si el mínim de la màscara és inferior.
        if sum(v.size for v in trossos) < 6:
            min_voxels = max(min_voxels, 6)
        else:
            ajust = ajusta_gmm_t1(np.concatenate(trossos), abast="conjunt", ancorar_greix=ancorar_greix,
                                  variancia_comuna=variancia_comuna, regions=tuple(regions))
    if metode == "midgrey" and masks:
        talls = sorted({int(k) for mk in masks.values()
                        for k in np.flatnonzero(np.asarray(mk.data, bool).reshape(rel.data.shape[0], -1).any(axis=1))})
        kw["_mapa_midgrey"] = _midgrey(np.asarray(rel.data), np.array(talls, dtype=int),
                                       (float(rel.geometry.spacing_mm[0]), float(rel.geometry.spacing_mm[1])),
                                       kw["radi_mm"], kw["constant_c"], kw["finestra"])
    out = {}
    for rid, mk in masks.items():
        out[rid] = fat_t1(rel, mk, metode, focus_min_mm2=focus_min_mm2, abast=abast,
                          ancorar_greix=ancorar_greix, variancia_comuna=variancia_comuna,
                          ajust=ajust, min_voxels=min_voxels, **kw)
    return out
