"""Comprovació de contrast de reserva per a T1 (secció 9.1, taula de [PS 2.1]: «validació per contrast»).

Per què existeix: a les dades de desenvolupament, l'anonimització posa TR, TE, TI i
`SliceThickness` a 0. Les regles d'`sequence.py` no poden decidir i totes les sèries
sortirien `DESCONEGUDA`. Llavors, i només llavors, `study.py` fa servir la descripció de la
sèrie («T1») **i** aquesta comprovació: en T1 el greix subcutani és brillant.

Mètrica (només numpy, en memòria) [PROPOSTA]:

1. Cos per tall: vòxels per sobre de `FACTOR_OTSU_COS` × el llindar d'Otsu del volum, amb els
   forats omplerts. Amb el llindar d'Otsu sencer, en un STIR el greix suprimit quedaria fora del
   cos i la «banda» cauria dins del múscul (un STIR simulat donava 0,52 i passava per T1; amb
   0,3 × Otsu dona 0,27).
2. Banda subcutània: entre `banda_mm[0]` i `banda_mm[1]` de profunditat des de la pell
   (erosions successives de 4 veïns, en píxels de la mida del píxel en pla).
3. `index_greix_subcutani` = mediana de la banda / percentil 95 del cos.

En T1 el greix subcutani és dels teixits més brillants (índex alt). En STIR el greix és
suprimit (índex baix). El llindar és experimental i només s'ha contrastat amb STIR simulat.

Una ràtio banda/interior no serveix: en malalts amb el múscul molt substituït per greix,
l'interior també és brillant en T1 i la ràtio s'acosta a 1.
"""
from __future__ import annotations

import re
from typing import Optional

import numpy as np

from muscledecode.io.dicom.sorting import otsu_threshold

__all__ = ["INDEX_MIN_T1", "FACTOR_OTSU_COS", "BANDA_MM", "descripcio_diu_t1", "index_greix_subcutani"]

INDEX_MIN_T1 = 0.45            # PROPOSTA (vegeu el docstring)
FACTOR_OTSU_COS = 0.3          # PROPOSTA: llindar del cos = 0,3 × Otsu
BANDA_MM = (1.5, 8.0)          # PROPOSTA: profunditat de la banda subcutània
_MIN_VOXELS_TALL = 200
_T1 = re.compile(r"(?<![0-9])T1(?![0-9])")


def descripcio_diu_t1(descripcio: object) -> bool:
    """La descripció conté «T1» (no «T10», «T12»…). Accepta «TRAT1 TSE», «t1_tse_ax», «AXIAL T1 TIRM»."""
    text = str(descripcio or "").upper()
    return bool(_T1.search(text)) and not re.search(r"STIR|T2(?![0-9])|T1[\W_]*MAP|LOCALIZER|SCOUT", text)


def _erode(m: np.ndarray) -> np.ndarray:
    e = m.copy()
    e[1:, :] &= m[:-1, :]
    e[:-1, :] &= m[1:, :]
    e[:, 1:] &= m[:, :-1]
    e[:, :-1] &= m[:, 1:]
    e[0, :] = e[-1, :] = False
    e[:, 0] = e[:, -1] = False
    return e


def _fill_holes(m: np.ndarray) -> np.ndarray:
    fora = ~m
    arriba = np.zeros_like(m)
    arriba[0, :], arriba[-1, :], arriba[:, 0], arriba[:, -1] = fora[0, :], fora[-1, :], fora[:, 0], fora[:, -1]
    while True:
        n = arriba.copy()
        n[1:, :] |= arriba[:-1, :]
        n[:-1, :] |= arriba[1:, :]
        n[:, 1:] |= arriba[:, :-1]
        n[:, :-1] |= arriba[:, 1:]
        n &= fora
        if np.array_equal(n, arriba):
            return ~arriba
        arriba = n


def index_greix_subcutani(data: np.ndarray, pixel_mm: float, banda_mm: tuple[float, float] = BANDA_MM
                          ) -> Optional[float]:
    """Mediana de la banda subcutània / percentil 95 del cos. None si no es pot mesurar."""
    d = np.asarray(data, dtype=np.float64)
    if d.ndim != 3 or not np.isfinite(d).all() or not (np.isfinite(pixel_mm) and pixel_mm > 0):
        return None
    t = otsu_threshold(d[:, ::2, ::2])
    if not np.isfinite(t):
        return None
    t *= FACTOR_OTSU_COS
    # Fora del radi de la imatge la banda és buida, fins i tot amb píxels diminuts.
    radi = min(d.shape[1:]) // 2 + 1
    if banda_mm[0] / pixel_mm >= radi:
        return None
    b0 = max(1, int(round(banda_mm[0] / pixel_mm)))
    b1 = max(b0 + 1, int(round(min(radi, banda_mm[1] / pixel_mm))))
    banda, cos = [], []
    for k in range(d.shape[0]):
        m = _fill_holes(d[k] > t)
        if m.sum() < _MIN_VOXELS_TALL:
            continue
        cur, er0 = m, None
        for it in range(1, b1 + 1):
            cur = _erode(cur)
            if it == b0:
                er0 = cur
        b = er0 & ~cur
        if b.sum() < 20:
            continue
        banda.append(d[k][b])
        cos.append(d[k][m])
    if not banda:
        return None
    p95 = float(np.percentile(np.concatenate(cos), 95))
    return float(np.median(np.concatenate(banda)) / p95) if p95 > 0 else None
