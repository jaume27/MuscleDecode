"""Presentació d'un tall en convenció radiològica, sense Qt (es prova sola).

Convenció radiològica: la **dreta del pacient a l'esquerra de la pantalla** i l'anterior a dalt.
L'orientació surt **sempre de l'afí** (secció 9.1), mai de l'índex de la matriu.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

import numpy as np

# Colors dels contorns (RGBA), en cicle
PALETTE: tuple[tuple[int, int, int, int], ...] = (
    (230, 25, 75, 255), (60, 180, 75, 255), (255, 225, 25, 255), (0, 130, 200, 255),
    (245, 130, 48, 255), (145, 30, 180, 255), (70, 240, 240, 255), (240, 50, 230, 255),
)


@dataclass(frozen=True)
class ScreenSlice:
    image: np.ndarray                    # (files de pantalla, columnes de pantalla) float32
    flip_x: bool                         # s'han invertit les columnes de l'array
    flip_y: bool                         # s'han invertit les files de l'array
    labels: dict[str, str]               # {"esquerra": "D", "dreta": "E", "dalt": "A", "baix": "P"}
    pixel_mm: tuple[float, float]        # (amplada, alçada) d'un píxel de pantalla en mm


def _flips(affine: np.ndarray) -> tuple[bool, bool]:
    a = np.asarray(affine, dtype=float)
    # columna 0 de l'afí: cap on avança l'eix x de l'array. Si apunta a +R (dreta del pacient),
    # cal invertir perquè la dreta quedi a l'esquerra. Fila 0 de pantalla = anterior (+A).
    return bool(a[0, 0] > 0), bool(a[1, 1] > 0)


_LETTER = {(0, 1): "D", (0, -1): "E", (1, 1): "A", (1, -1): "P", (2, 1): "S", (2, -1): "I"}


def _letter(direction: np.ndarray) -> str:
    w = int(np.argmax(np.abs(direction)))
    return _LETTER[(w, 1 if direction[w] >= 0 else -1)]


def orientation_labels(affine: np.ndarray) -> dict[str, str]:
    """Lletres dels quatre costats de la pantalla (D/E, A/P, S/I), calculades des de l'afí.

    Amb un volum axial en RAS+ dona {esquerra: D, dreta: E, dalt: A, baix: P}.
    """
    a = np.asarray(affine, dtype=float)
    fx, fy = _flips(a)
    right = a[:3, 0] * (-1.0 if fx else 1.0)      # direcció física de «cap a la dreta de la pantalla»
    down = a[:3, 1] * (-1.0 if fy else 1.0)       # direcció física de «cap avall»
    return {"esquerra": _letter(-right), "dreta": _letter(right), "dalt": _letter(-down), "baix": _letter(down)}


def screen_slice(data: np.ndarray, affine: np.ndarray, k: int) -> ScreenSlice:
    """Tall `k` de `data (z, y, x)` llest per pintar (fila 0 = dalt de la pantalla)."""
    vol = np.asarray(data)
    if vol.ndim != 3:
        raise ValueError("cal un volum (z, y, x)")
    if not 0 <= k < vol.shape[0]:
        raise IndexError(f"tall {k} fora de 0..{vol.shape[0] - 1}")
    fx, fy = _flips(affine)
    img = vol[k].astype(np.float32, copy=True)
    if fx:
        img = img[:, ::-1]
    if fy:
        img = img[::-1, :]
    a = np.asarray(affine, dtype=float)
    px = (float(np.linalg.norm(a[:3, 0])), float(np.linalg.norm(a[:3, 1])))
    return ScreenSlice(np.ascontiguousarray(img), fx, fy, orientation_labels(a), px)


def auto_levels(data: np.ndarray, lo: float = 1.0, hi: float = 99.5) -> tuple[float, float]:
    """Finestra inicial per percentils dels valors finits; (0, 1) si no n'hi ha."""
    v = np.asarray(data)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return 0.0, 1.0
    a, b = np.percentile(v, [lo, hi])
    return (float(a), float(b)) if b > a else (float(a), float(a) + 1.0)


def _boundary(mask: np.ndarray) -> np.ndarray:
    m = np.asarray(mask, dtype=bool)
    inner = m.copy()
    inner[1:, :] &= m[:-1, :]
    inner[:-1, :] &= m[1:, :]
    inner[:, 1:] &= m[:, :-1]
    inner[:, :-1] &= m[:, 1:]
    inner[0, :] = inner[-1, :] = False
    inner[:, 0] = inner[:, -1] = False
    return m & ~inner


def contour_overlay(masks: Sequence[np.ndarray], shape: tuple[int, int],
                    colors: Optional[Iterable[tuple[int, int, int, int]]] = None) -> np.ndarray:
    """RGBA `uint8` amb només la vora de cada màscara 2D (ja orientada com la pantalla)."""
    out = np.zeros((*shape, 4), dtype=np.uint8)
    cols = list(colors) if colors is not None else []
    for n, m in enumerate(masks):
        if np.asarray(m).shape != shape:
            raise ValueError(f"màscara {np.asarray(m).shape} ≠ tall {shape}")
        color = cols[n] if n < len(cols) else PALETTE[n % len(PALETTE)]
        out[_boundary(m)] = color
    return out


def mask_slice(mask3d: np.ndarray, k: int, flip_x: bool, flip_y: bool) -> np.ndarray:
    m = np.asarray(mask3d)[k]
    if flip_x:
        m = m[:, ::-1]
    if flip_y:
        m = m[::-1, :]
    return m


def same_grid(a_affine, a_shape, b_affine, b_shape, atol: float = 1e-4) -> bool:
    """Dues graelles són la mateixa (forma i afí): només llavors es pinta una màscara a sobre."""
    return tuple(a_shape) == tuple(b_shape) and np.allclose(np.asarray(a_affine), np.asarray(b_affine), atol=atol)
