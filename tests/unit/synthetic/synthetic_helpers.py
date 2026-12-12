"""Utilitats per als tests del generador de fantomes (R3). Importar: `from synthetic_helpers import ...`."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

# Volum petit (2 talls) on hi caben les dues cuixes a 1 mm: ràpid per a la majoria de proves.
SMALL = dict(shape=(2, 96, 208), spacing_mm=(8.4, 1.0, 1.0))
# Volum amb més talls per a gradients proximal–distal.
TALL = dict(shape=(6, 96, 208), spacing_mm=(8.4, 1.0, 1.0))


def voxel_to_ras(affine: np.ndarray, k, j, i) -> np.ndarray:
    """Índexs (k=tall, j=fila, i=columna) → mm RAS, forma (3, N). Accepta escalars o arrays (amb broadcasting)."""
    i, j, k = np.broadcast_arrays(np.asarray(i, float), np.asarray(j, float), np.asarray(k, float))
    ijk1 = np.stack([i.ravel(), j.ravel(), k.ravel(), np.ones(i.size)])
    return (affine @ ijk1)[:3]


def centroid_ras(mask3d: np.ndarray, affine: np.ndarray) -> np.ndarray:
    k, j, i = np.argwhere(mask3d).mean(axis=0)
    return voxel_to_ras(affine, k, j, i)[:, 0]


def bandes_radials(mapa2d: np.ndarray, mascara2d: np.ndarray) -> tuple[float, float]:
    """Fracció de greix a la vora (EDT normalitzada ≤ 0,3) i al nucli (≥ 0,7)."""
    edt = ndimage.distance_transform_edt(mascara2d)
    u = edt / edt.max()
    return float(mapa2d[(u > 0) & (u <= 0.3)].mean()), float(mapa2d[u >= 0.7].mean())


def interior(mask3d: np.ndarray, iteracions: int = 1) -> np.ndarray:
    """Màscara erosionada tall a tall (sense la vora amb volum parcial)."""
    return np.stack([ndimage.binary_erosion(t, iterations=iteracions) for t in mask3d])
