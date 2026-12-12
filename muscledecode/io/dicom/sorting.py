"""Ordenació de talls i relacions entre blocs (secció 9.1, observacions de la secció 4).

- Dins d'un volum: ordre per `ImagePositionPatient` projectada sobre la normal del tall
  (el nom del fitxer no segueix l'ordre anatòmic). Talls duplicats o espaiat irregular
  (falta un tall) → el volum es rebutja: falla en tancat.
- Entre volums de la mateixa seqüència: si els rangs de z se solapen més d'un 70 % (criteri
  del visor `visor_casos.py`), o són una **sèrie repetida** (mateixa anatomia: tk2 «tibia» i
  «tibia-2») o **blocs amb la z reiniciada** (anatomia diferent a la mateixa z: col6, sma).
  Es distingeixen comparant el perfil d'àrea del cos al llarg de z.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

Z_OVERLAP_FRAC = 0.7            # visor_casos.py (document mestre, 9.1)
SPACING_REL_TOL = 0.01          # PROPOSTA: tolerància de l'espaiat entre talls
DUPLICATE_TOL_MM = 1e-3         # PROPOSTA: dues posicions a menys d'1 µm són el mateix tall
PROFILE_REL_DIFF_MAX = 0.2      # PROPOSTA: perfils d'àrea «iguals» si difereixen < 20 %


class SortingError(ValueError):
    def __init__(self, codi: str, missatge: str) -> None:
        super().__init__(f"[{codi}] {missatge}")
        self.codi = codi


def sort_by_normal(positions_lps: np.ndarray, normal_lps: np.ndarray) -> tuple[np.ndarray, float]:
    """Índexs que ordenen els talls al llarg de la normal i l'espaiat (mm) entre talls.

    Amb un sol tall l'espaiat és NaN (el decideix qui crida, amb SpacingBetweenSlices o
    SliceThickness).
    """
    pos = np.asarray(positions_lps, dtype=float)
    d = pos @ np.asarray(normal_lps, dtype=float)
    order = np.argsort(d, kind="stable")
    if len(d) < 2:
        return order, float("nan")
    steps = np.diff(d[order])
    if np.any(steps < DUPLICATE_TOL_MM):
        raise SortingError("TALLS_DUPLICATS", f"{int(np.sum(steps < DUPLICATE_TOL_MM))} posicions repetides")
    step = float(np.median(steps))
    if np.any(np.abs(steps - step) > SPACING_REL_TOL * step):
        raise SortingError(
            "ESPAIAT_IRREGULAR",
            f"espaiat entre talls de {steps.min():.3f} a {steps.max():.3f} mm (falta algun tall?)",
        )
    # desplaçament perpendicular a la normal: tots els talls han de compartir l'eix
    centred = pos[order] - pos[order][0]
    lateral = centred - np.outer(centred @ normal_lps, normal_lps)
    if np.max(np.linalg.norm(lateral, axis=1)) > max(0.5, 0.05 * step):
        raise SortingError("GEOMETRIA_INCONSISTENT", "els talls no s'apilen al llarg de la normal")
    return order, step


def otsu_threshold(values: np.ndarray, bins: int = 256) -> float:
    """Llindar d'Otsu sobre valors finits (sense dependències). NaN si no hi ha contrast."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if v.size == 0 or v.min() == v.max():
        return float("nan")
    hist, edges = np.histogram(v, bins=bins)
    centres = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(hist)
    w1 = w0[-1] - w0
    m0 = np.cumsum(hist * centres)
    mu0 = np.divide(m0, w0, out=np.zeros_like(m0, dtype=float), where=w0 > 0)
    mu1 = np.divide(m0[-1] - m0, w1, out=np.zeros_like(m0, dtype=float), where=w1 > 0)
    between = w0 * w1 * (mu0 - mu1) ** 2
    return float(centres[int(np.argmax(between))])


def body_area_profile(data: np.ndarray, pixel_area_mm2: float) -> np.ndarray:
    """Àrea (mm²) per tall dels vòxels per sobre del llindar d'Otsu del volum."""
    t = otsu_threshold(data[:, ::2, ::2])
    if not np.isfinite(t):
        return np.zeros(data.shape[0])
    return (data > t).sum(axis=(1, 2)) * float(pixel_area_mm2)


@dataclass(frozen=True)
class BlockInfo:
    """Resum d'un volum per comparar blocs: posicions (mm, al llarg de la normal comuna) i perfil."""

    z_mm: np.ndarray                 # centre de cada tall, ordenat creixent
    step_mm: float
    area_mm2: np.ndarray             # mateix ordre que z_mm


def overlap_fraction(a: BlockInfo, b: BlockInfo) -> float:
    """Fracció del bloc més curt coberta pel solapament dels rangs de z (talls amb gruix de pas)."""
    lo_a, hi_a = a.z_mm.min() - a.step_mm / 2, a.z_mm.max() + a.step_mm / 2
    lo_b, hi_b = b.z_mm.min() - b.step_mm / 2, b.z_mm.max() + b.step_mm / 2
    inter = min(hi_a, hi_b) - max(lo_a, lo_b)
    shortest = min(hi_a - lo_a, hi_b - lo_b)
    return float(max(inter, 0.0) / shortest) if shortest > 0 else 0.0


def profile_difference(a: BlockInfo, b: BlockInfo) -> float:
    """Diferència relativa mitjana dels perfils d'àrea a les z comunes. NaN si no es pot mesurar."""
    lo, hi = max(a.z_mm.min(), b.z_mm.min()), min(a.z_mm.max(), b.z_mm.max())
    sel = (a.z_mm >= lo - 1e-6) & (a.z_mm <= hi + 1e-6)
    if not np.any(sel):
        return float("nan")
    za = a.z_mm[sel]
    pa = a.area_mm2[sel]
    pb = np.interp(za, b.z_mm, b.area_mm2)
    scale = np.mean((pa + pb) / 2)
    if scale <= 0:
        return float("nan")
    return float(np.mean(np.abs(pa - pb)) / scale)


def classify_overlaps(blocks: Sequence[BlockInfo]) -> tuple[set[int], list[tuple[int, int]], set[int]]:
    """Retorna (blocs amb z reiniciada, parelles repetides, blocs indeterminats).

    Un bloc indeterminat (sense contrast per comparar perfils) també es marca com a z
    reiniciada: falla en tancat, la fusió el rebutjarà.
    """
    restart: set[int] = set()
    repeated: list[tuple[int, int]] = []
    undecided: set[int] = set()
    for i in range(len(blocks)):
        for j in range(i + 1, len(blocks)):
            if overlap_fraction(blocks[i], blocks[j]) <= Z_OVERLAP_FRAC:
                continue
            diff = profile_difference(blocks[i], blocks[j])
            if not np.isfinite(diff):
                undecided.update((i, j))
                restart.update((i, j))
            elif diff < PROFILE_REL_DIFF_MAX:
                repeated.append((i, j))
            else:
                restart.update((i, j))
    return restart, repeated, undecided
