"""Volums sintètics amb talls de pelvis, cuixa i cama per provar la localització de la cuixa (PO-13).

Dibuix esquemàtic, **no anatòmic**, amb la convenció d'intensitats del fantoma (greix 1000, múscul
300, cortical 50, fons ≈ 0) i soroll gaussià. Cada tall té una etiqueta de veritat («límits manuals»):

- ``pelvis``: un sol component ample que travessa la línia mitjana, amb dos ossos ilíacs allargats.
- ``cuixa``: dues extremitats, cadascuna amb un fèmur central (medul·la + cortical).
- ``cama``: dues extremitats més petites, cadascuna amb la tíbia excèntrica (anteromedial) i el
  peroné (posterolateral).
- ``una_cuixa``: només la cuixa dreta (amputació o FOV d'una sola cama).
"""

from __future__ import annotations

import dataclasses

import numpy as np
from skimage.draw import ellipse

from tools.synthetic import make_phantom

SHAPE_TALL = (128, 224)
GREIX, MUSCUL, CORTICAL = 1000.0, 300.0, 50.0


def _el(img, cy, cx, ry, rx, val, rot=0.0):
    rr, cc = ellipse(cy, cx, ry, rx, shape=img.shape, rotation=rot)
    img[rr, cc] = val


def _os(img, cy, cx, r, cort=2.5):
    _el(img, cy, cx, r, r, CORTICAL)
    _el(img, cy, cx, r - cort, r - cort, GREIX)


def _extremitat(img, cy, cx, ry, rx, sub=6.0):
    _el(img, cy, cx, ry, rx, GREIX)
    _el(img, cy, cx, ry - sub, rx - sub, MUSCUL)


def tall(tipus: str, rng: np.random.Generator, sigma: float = 20.0) -> np.ndarray:
    img = np.zeros(SHAPE_TALL)
    cy = SHAPE_TALL[0] / 2
    if tipus == "pelvis":
        _extremitat(img, cy, 112, 50, 100)
        for s in (-1, 1):
            _el(img, cy - 5, 112 + s * 55, 6, 22, CORTICAL, rot=s * 0.6)
            _el(img, cy - 5, 112 + s * 55, 3.5, 19, GREIX, rot=s * 0.6)
    elif tipus in ("cuixa", "una_cuixa"):
        for s in ((-1, 1) if tipus == "cuixa" else (1,)):
            cx = 112 + s * 55
            _extremitat(img, cy, cx, 42, 45)
            _os(img, cy + 2, cx, 9)
    elif tipus == "cama":
        for s in (-1, 1):
            cx = 112 + s * 45
            _extremitat(img, cy, cx, 30, 30, sub=4.0)
            _os(img, cy - 8, cx - s * 6, 9)          # tíbia: anterior i medial
            _os(img, cy + 10, cx + s * 14, 4, cort=1.5)  # peroné: posterior i lateral
    else:
        raise ValueError(tipus)
    return img + rng.normal(0.0, sigma, img.shape)


def volum(etiquetes: list[str], seed: int = 0, sigma: float = 20.0):
    """``(ImageVolume, etiquetes)`` amb la geometria del fantoma (1 mm al pla, 8,4 mm entre talls)."""
    base, _, _ = make_phantom(seed=0, shape=(len(etiquetes), *SHAPE_TALL))
    rng = np.random.default_rng(seed)
    data = np.stack([tall(t, rng, sigma) for t in etiquetes]).astype(np.float32)
    serie = dataclasses.replace(base.series, estacio_estimada=None)
    return dataclasses.replace(base, data=data, series=serie), list(etiquetes)
