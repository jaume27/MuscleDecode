"""Màscara de cos per a N4 i per al QC (secció 5.4: «Otsu + omplert de forats»).

La correcció N4 (`n4_correct`) no forma part d'aquesta branca: vegeu `docs/r2_fusio_estacions_qc.md`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import ndimage
from skimage.filters import threshold_otsu

# Connectivitat només dins del pla axial: els forats s'omplen tall a tall en una sola crida vectoritzada.
_INPLANE_STRUCTURE = np.zeros((3, 3, 3), dtype=bool)
_INPLANE_STRUCTURE[1] = ndimage.generate_binary_structure(2, 1)


def body_mask(vol: Any) -> np.ndarray:
    """Màscara booleana del cos ``(z, y, x)``: llindar d'Otsu global + omplert de forats per tall.

    - Accepta un `ImageVolume` (fa servir ``vol.data``) o directament un ``np.ndarray`` 2D o 3D.
    - Qualsevol tipus numèric (``uint8``, ``uint16``, ``int16``, ``float32``…): Otsu es calcula sobre
      els valors originals, sense convertir a 8 bits.
    - Els vòxels no finits (NaN: fora de FOV o buits de cobertura) no són mai cos.
    - Imatge buida, constant o sense cap vòxel finit → màscara tota a ``False``.
    - No es queda amb el component connex més gran: les dues cames són components separats.
    """
    data = np.asarray(getattr(vol, "data", vol))
    if data.dtype == bool or not np.issubdtype(data.dtype, np.number):
        raise TypeError(f"body_mask espera una imatge numèrica, no {data.dtype}")
    squeeze = data.ndim == 2
    if squeeze:
        data = data[np.newaxis]
    if data.ndim != 3:
        raise ValueError(f"body_mask espera una imatge 2D o 3D, no {data.ndim}D")
    if data.size == 0:
        return np.zeros(data.shape[1:] if squeeze else data.shape, dtype=bool)

    finite = np.isfinite(data) if np.issubdtype(data.dtype, np.floating) else np.ones(data.shape, bool)
    values = data[finite]
    if values.size == 0 or values.min() == values.max():
        mask = np.zeros(data.shape, dtype=bool)
    else:
        threshold = threshold_otsu(values.astype(np.float64, copy=False))
        with np.errstate(invalid="ignore"):
            mask = finite & (data > threshold)
        mask = ndimage.binary_fill_holes(mask, structure=_INPLANE_STRUCTURE)
        mask &= finite
    return mask[0] if squeeze else mask
