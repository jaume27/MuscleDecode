"""Mètriques de segmentació: Dice i HD95 (secció 12.2).

Convencions [PROPOSTA D19]:

- Màscares booleanes amb els eixos de ``ImageVolume.data``: ``(z, y, x)`` en 3D o ``(y, x)`` en 2D.
- ``spacing`` en l'ordre del projecte, ``(dx, dy, dz)`` mm (o ``(dx, dy)``): s'inverteix per
  aplicar-lo als eixos de l'array. Un espaiat anisotròpic (p. ex. talls de 8 mm) és habitual.
- Dice amb **les dues màscares buides** = ``nan`` amb avís, no 1,0: no hi ha res a comparar.
- HD95 amb **alguna** màscara buida = ``nan`` amb avís.
- HD95 és el màxim dels dos percentils 95 de les distàncies dirigides entre superfícies (com
  ``monai.metrics.compute_hausdorff_distance(percentile=95)``). La superfície és la màscara menys
  la seva erosió amb connectivitat 1 (els vòxels de la vora de l'array compten com a superfície).

Tot en memòria: les mètriques per múscul o cas no s'exporten (secció 12.3); vegeu ``aggregate.py``.
"""

from __future__ import annotations

import warnings
from typing import Sequence

import numpy as np
from scipy import ndimage

__all__ = ["dice", "hd95", "surface_distances"]


def _masks(a, b) -> tuple[np.ndarray, np.ndarray]:
    a = np.asarray(a)
    b = np.asarray(b)
    if a.shape != b.shape:
        raise ValueError(f"les màscares han de tenir la mateixa forma: {a.shape} vs {b.shape}")
    if a.ndim not in (2, 3):
        raise ValueError("les màscares han de ser 2D (y, x) o 3D (z, y, x)")
    for m in (a, b):
        if m.dtype != bool and not np.isin(m, (0, 1)).all():
            raise ValueError("les màscares han de ser binàries (bool o 0/1)")
    return a.astype(bool), b.astype(bool)


def _sampling(spacing: Sequence[float], ndim: int) -> tuple[float, ...]:
    sp = tuple(float(s) for s in spacing)
    if len(sp) != ndim or not all(np.isfinite(s) and s > 0 for s in sp):
        raise ValueError(f"spacing ha de tenir {ndim} valors > 0 en l'ordre (dx, dy[, dz])")
    return sp[::-1]  # (dx, dy, dz) → eixos (z, y, x)


def dice(a, b) -> float:
    """Coeficient de Dice ``2|A∩B| / (|A|+|B|)``; ``nan`` (amb avís) si les dues són buides."""
    a, b = _masks(a, b)
    den = int(a.sum()) + int(b.sum())
    if den == 0:
        warnings.warn("Dice amb les dues màscares buides: nan", RuntimeWarning, stacklevel=2)
        return float("nan")
    return 2.0 * int(np.logical_and(a, b).sum()) / den


def _surface(m: np.ndarray) -> np.ndarray:
    return m & ~ndimage.binary_erosion(m, border_value=0)


def surface_distances(a, b, spacing: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    """Distàncies (mm) de cada vòxel de superfície d'A a la superfície de B, i a la inversa."""
    a, b = _masks(a, b)
    if not a.any() or not b.any():
        raise ValueError("cal que les dues màscares tinguin algun vòxel")
    samp = _sampling(spacing, a.ndim)
    sa, sb = _surface(a), _surface(b)
    dist_to_b = ndimage.distance_transform_edt(~sb, sampling=samp)
    dist_to_a = ndimage.distance_transform_edt(~sa, sampling=samp)
    return dist_to_b[sa], dist_to_a[sb]


def hd95(a, b, spacing: Sequence[float]) -> float:
    """Distància de Hausdorff al percentil 95 (mm); ``nan`` (amb avís) si alguna màscara és buida."""
    a, b = _masks(a, b)
    _sampling(spacing, a.ndim)
    if not a.any() or not b.any():
        warnings.warn("HD95 amb alguna màscara buida: nan", RuntimeWarning, stacklevel=2)
        return float("nan")
    d_ab, d_ba = surface_distances(a, b, spacing)
    return float(max(np.percentile(d_ab, 95), np.percentile(d_ba, 95)))
