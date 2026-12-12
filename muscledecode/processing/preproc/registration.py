"""Pas de màscares i etiquetes entre geometries [PS 2.7], secció 9.2 del document mestre.

Regla d'or (secció 5.3): **les màscares viatgen cap al mapa, mai al revés**, i sempre amb el **veí més
proper**. Cap valor es barreja ni s'interpola: el resultat només conté valors que ja existien a l'origen.

El registre rígid (`register_rigid`, ANTsPy amb informació mútua) està pendent d'autorització de la
llibreria a l'entorn offline: aquí només es fan correspondències per coordenades físiques (afí).
"""

from __future__ import annotations

import dataclasses
from typing import Any

import numpy as np

from ._geometry import frame_of

_HALF = 0.5 + 1e-6  # un punt a mig vòxel de la vora encara compta com a dins


def resample_nearest(
    data: np.ndarray,
    source: Any,
    target: Any,
    shape: tuple[int, int, int],
    fill: Any = 0,
) -> np.ndarray:
    """Remostreja ``data`` ``(z, y, x)`` de la geometria ``source`` a ``target`` (veí més proper).

    Correspondència per coordenades físiques: vòxel de destí → mm RAS → vòxel d'origen arrodonit.
    Les posicions que cauen fora de l'origen (més de mig vòxel enllà de la vora) prenen ``fill``.
    Es processa tall a tall: la memòria auxiliar és O(ny·nx), no O(volum).
    """
    src = np.asarray(data)
    if src.ndim != 3:
        raise ValueError(f"s'espera un array 3D (z, y, x), no {src.shape}")
    frame_of(source)  # valida les dues geometries (falla en tancat)
    frame_of(target)
    nz, ny, nx = (int(n) for n in shape)
    m = np.linalg.inv(np.asarray(source.affine_ras, float)) @ np.asarray(target.affine_ras, float)
    out_dtype = np.result_type(src.dtype, np.asarray(fill).dtype) if fill is not None else src.dtype
    out = np.full((nz, ny, nx), fill, dtype=out_dtype)

    if np.allclose(m, np.eye(4), atol=1e-6):  # mateixa graella: còpia directa de la part comuna
        cz, cy, cx = (min(a, b) for a, b in zip((nz, ny, nx), src.shape))
        out[:cz, :cy, :cx] = src[:cz, :cy, :cx]
        return out

    jj, ii = np.mgrid[0:ny, 0:nx]
    base = m[:3, 0, None, None] * ii + m[:3, 1, None, None] * jj + m[:3, 3, None, None]  # (3, ny, nx)
    sz, sy, sx = src.shape
    for k in range(nz):
        c = base + m[:3, 2, None, None] * k  # índexs fraccionaris d'origen (x, y, z)
        inside = (
            (c[0] > -_HALF) & (c[0] < sx - 1 + _HALF)
            & (c[1] > -_HALF) & (c[1] < sy - 1 + _HALF)
            & (c[2] > -_HALF) & (c[2] < sz - 1 + _HALF)
        )
        if not inside.any():
            continue
        xi = np.clip(np.rint(c[0][inside]).astype(np.intp), 0, sx - 1)
        yi = np.clip(np.rint(c[1][inside]).astype(np.intp), 0, sy - 1)
        zi = np.clip(np.rint(c[2][inside]).astype(np.intp), 0, sz - 1)
        out[k][inside] = src[zi, yi, xi]
    return out


def mask_to_geometry(mask: Any, target: Any, shape: tuple[int, int, int]) -> Any:
    """Porta una `MuscleMask` a la geometria ``target`` (veí més proper) i en retorna una de nova.

    Desviació de la PROPOSTA de la secció 9.2 (``mask_to_geometry(mask, target)``): cal ``shape``,
    perquè `Geometry` no porta la mida de la graella. Conserva tots els altres camps de la màscara.
    """
    data = resample_nearest(np.asarray(mask.data, dtype=bool), mask.geometry, target, shape, fill=False)
    data.flags.writeable = False
    return dataclasses.replace(mask, data=data, geometry=target)
