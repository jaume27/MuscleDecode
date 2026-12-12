"""Envolupant convexa 2D sense Qhull, que pot obrir temporals de diagnòstic a Windows."""
from __future__ import annotations

import numpy as np
from skimage.measure import grid_points_in_poly


def convex_hull_image(mask: np.ndarray) -> np.ndarray:
    """Cadena monòtona sobre els extrems de cada fila, amb mig píxel als quatre costats."""
    rows = np.flatnonzero(mask.any(axis=1))
    if not rows.size:
        return np.zeros_like(mask, dtype=bool)
    left = mask[rows].argmax(axis=1)
    right = mask.shape[1] - 1 - mask[rows, ::-1].argmax(axis=1)
    # Els altres centres de la fila són interiors al segment esquerra–dreta.
    points = sorted({(y + dy, x + dx)
                     for y, a, b in zip(rows.tolist(), left.tolist(), right.tolist())
                     for x in (a, b)
                     for dy, dx in ((0, -0.5), (0, 0.5), (-0.5, 0), (0.5, 0))})

    def chain(vertices):
        out = []
        for y, x in vertices:
            while len(out) >= 2:
                (ay, ax), (by, bx) = out[-2:]
                if (by - ay) * (x - ax) > (bx - ax) * (y - ay):
                    break
                out.pop()
            out.append((y, x))
        return out[:-1]

    polygon = np.asarray(chain(points) + chain(reversed(points)))
    return grid_points_in_poly(mask.shape, polygon)
