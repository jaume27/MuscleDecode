"""Comparar màscares per múscul amb una referència (PO-14; també per a EQ-10 i la ruta A).

``compara_mascares(predites, referencia)`` → per ``id_regio`` present a totes dues bandes:

- ``dice``;
- ``hd95_mm``: distància de Hausdorff al percentil 95 entre les vores, en mm, amb l'espaiat real
  (també el de z, sense suposar vòxels isòtrops);
- ``desplacament_centre_mm``: distància entre centroides en RAS;
- ``lateralitat_intercanviada``: ``True`` si la predicció s'assembla més al múscul contralateral de la
  referència que al del mateix costat (Dice amb el contralateral més gran). És l'error que la regla
  «lateralitat sempre des de l'afí» vol evitar.

També retorna les regions que només són a una de les dues bandes. Funcions pures, en memòria, a la
mateixa graella (cal portar-hi abans les màscares amb ``mask_to_geometry``).
"""

from __future__ import annotations

from typing import Any, Mapping

import numpy as np
from scipy import ndimage


def _dice(a: np.ndarray, b: np.ndarray) -> float:
    s = int(a.sum()) + int(b.sum())
    return float("nan") if s == 0 else 2.0 * float((a & b).sum()) / s


def _vora(m: np.ndarray) -> np.ndarray:
    return m & ~ndimage.binary_erosion(m)


def hd95_mm(a: np.ndarray, b: np.ndarray, espaiat_zyx: tuple[float, float, float]) -> float:
    """HD95 simètrica entre les vores de ``a`` i ``b`` (``nan`` si alguna és buida)."""
    if not a.any() or not b.any():
        return float("nan")
    va, vb = _vora(a), _vora(b)
    da = ndimage.distance_transform_edt(~vb, sampling=espaiat_zyx)[va]
    db = ndimage.distance_transform_edt(~va, sampling=espaiat_zyx)[vb]
    return float(np.percentile(np.concatenate([da, db]), 95))


def _centre(m: np.ndarray, affine: np.ndarray) -> np.ndarray:
    z, y, x = np.argwhere(m).mean(axis=0)
    return (np.asarray(affine, float) @ np.array([x, y, z, 1.0]))[:3]


def _contralateral(rid: str) -> str:
    return rid[:-1] + ("E" if rid.endswith("D") else "D")


def compara_mascares(predites: Mapping[str, Any], referencia: Mapping[str, Any]) -> dict[str, Any]:
    """Vegeu el docstring del mòdul."""
    comuns = sorted(set(predites) & set(referencia))
    regions: dict[str, Any] = {}
    for rid in comuns:
        p, r = predites[rid], referencia[rid]
        a, b = np.asarray(p.data, bool), np.asarray(r.data, bool)
        if a.shape != b.shape:
            raise ValueError(f"{rid}: formes diferents {a.shape} ≠ {b.shape} (cal mask_to_geometry)")
        sx, sy, sz = (float(v) for v in r.geometry.spacing_mm)
        d = _dice(a, b)
        contra = referencia.get(_contralateral(rid))
        d_contra = _dice(a, np.asarray(contra.data, bool)) if contra is not None else float("nan")
        regions[rid] = {
            "dice": d,
            "hd95_mm": hd95_mm(a, b, (sz, sy, sx)),
            "desplacament_centre_mm": (float(np.linalg.norm(_centre(a, r.geometry.affine_ras)
                                                            - _centre(b, r.geometry.affine_ras)))
                                       if a.any() and b.any() else float("nan")),
            "lateralitat_intercanviada": bool(np.isfinite(d_contra) and (not np.isfinite(d) or d_contra > d)),
        }
    return {
        "regions": regions,
        "nomes_predites": sorted(set(predites) - set(referencia)),
        "nomes_referencia": sorted(set(referencia) - set(predites)),
        "intercanvis_lateralitat": sorted(r for r, v in regions.items() if v["lateralitat_intercanviada"]),
    }
