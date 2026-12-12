"""Geometria DICOM → afí RAS+ i reorientació canònica (secció 9.1 «Orientació»).

Convenció de `model` (compartida amb R2 i R3): `data` és `(z, y, x)`; l'afí porta el vòxel
`(i, j, k) = (x, y, z)` a mm RAS+; columna 0 ↔ eix 2 de l'array.

- DICOM dona posicions en LPS del pacient: `p = IPP + c·Δc·F_fila + r·Δr·F_col`, on
  `PixelSpacing = [Δr, Δc]` (distància entre files, entre columnes). RAS = diag(-1,-1,1)·LPS.
- `to_closest_canonical` permuta i gira els eixos de l'array (sense interpolar) perquè cada
  columna de l'afí apunti cap a +R, +A, +S: l'equivalent de `nibabel.as_closest_canonical`.
- La lateralitat surt **sempre** de l'afí, mai de l'índex de la matriu.
"""
from __future__ import annotations

from typing import Sequence

import numpy as np

LPS_TO_RAS = np.diag([-1.0, -1.0, 1.0])
_POS = "RAS"
_NEG = "LPI"


class OrientationError(ValueError):
    """Geometria DICOM inutilitzable (IOP no ortonormal, PixelSpacing invàlid…)."""


def slice_frame(iop: Sequence[float], tol: float = 1e-3) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectors unitaris (fila, columna, normal) en LPS a partir d'ImageOrientationPatient."""
    v = np.asarray(iop, dtype=float)
    if v.shape != (6,) or not np.all(np.isfinite(v)):
        raise OrientationError("ImageOrientationPatient ha de tenir 6 valors finits")
    row, col = v[:3], v[3:]
    nr, nc = np.linalg.norm(row), np.linalg.norm(col)
    if abs(nr - 1.0) > tol or abs(nc - 1.0) > tol or abs(float(row @ col)) > tol:
        raise OrientationError("ImageOrientationPatient no és ortonormal")
    row, col = row / nr, col / nc
    return row, col, np.cross(row, col)


def dicom_affine_ras(
    iop: Sequence[float],
    ipp_first: Sequence[float],
    pixel_spacing: Sequence[float],
    slice_step_mm: float,
) -> np.ndarray:
    """Afí 4×4 RAS+ per a `data[k, r, c]` amb el tall `k=0` a `ipp_first`.

    `slice_step_mm` és la distància (amb signe positiu) entre talls consecutius al llarg de la
    normal `fila × columna`: els talls ja han d'estar ordenats en aquest sentit.
    """
    row, col, normal = slice_frame(iop)
    ps = np.asarray(pixel_spacing, dtype=float)
    if ps.shape != (2,) or not np.all(np.isfinite(ps)) or np.any(ps <= 0):
        raise OrientationError("PixelSpacing ha de tenir 2 valors positius")
    if not (np.isfinite(slice_step_mm) and slice_step_mm > 0):
        raise OrientationError("l'espaiat entre talls ha de ser positiu")
    origin = np.asarray(ipp_first, dtype=float)
    if origin.shape != (3,) or not np.all(np.isfinite(origin)):
        raise OrientationError("ImagePositionPatient ha de tenir 3 valors finits")
    lps = np.eye(4)
    lps[:3, 0] = row * ps[1]          # x (columnes)
    lps[:3, 1] = col * ps[0]          # y (files)
    lps[:3, 2] = normal * slice_step_mm
    lps[:3, 3] = origin
    ras = lps.copy()
    ras[:3, :] = LPS_TO_RAS @ lps[:3, :]
    return ras


def axcodes(affine: np.ndarray) -> str:
    """Codi d'orientació de les columnes de l'afí (i, j, k), p. ex. «LPS» o «RAS»."""
    m = np.asarray(affine, dtype=float)[:3, :3]
    out = []
    for v in range(3):
        w = int(np.argmax(np.abs(m[:, v])))
        out.append(_POS[w] if m[w, v] >= 0 else _NEG[w])
    return "".join(out)


def _axis_assignment(m: np.ndarray) -> np.ndarray:
    """Eix del món (0=R, 1=A, 2=S) assignat a cada eix de vòxel, sense repetir-ne cap."""
    a = np.abs(m / np.linalg.norm(m, axis=0, keepdims=True))
    assign = -np.ones(3, dtype=int)
    used: set[int] = set()
    # greedy pel component més gran: igual que nibabel.io_orientation en casos no degenerats
    for flat in np.argsort(-a, axis=None):
        w, v = divmod(int(flat), 3)
        if assign[v] < 0 and w not in used:
            assign[v] = w
            used.add(w)
    return assign


def to_closest_canonical(data: np.ndarray, affine: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Permuta i inverteix eixos de `data (z, y, x)` perquè l'afí quedi tan a prop de RAS+ com es pugui.

    No interpola: cada vòxel conserva el seu valor i la seva posició física. Els volums
    oblics continuen oblics (la rotació residual queda a l'afí).
    """
    A = np.asarray(affine, dtype=float)
    vol = np.asarray(data)
    if vol.ndim != 3:
        raise OrientationError("cal un volum 3D (z, y, x)")
    assign = _axis_assignment(A[:3, :3])
    ijk = vol.transpose(2, 1, 0)                 # ara indexat (i, j, k)
    n = ijk.shape
    perm = [int(np.where(assign == w)[0][0]) for w in range(3)]   # eix de vòxel antic per a cada eix nou
    flips = [A[w, perm[w]] < 0 for w in range(3)]
    out = ijk.transpose(perm)
    T = np.zeros((4, 4))
    T[3, 3] = 1.0
    for new, old in enumerate(perm):
        if flips[new]:
            out = np.flip(out, axis=new)
            T[old, new] = -1.0
            T[old, 3] = n[old] - 1
        else:
            T[old, new] = 1.0
    new_affine = A @ T
    return np.ascontiguousarray(out.transpose(2, 1, 0)), new_affine
