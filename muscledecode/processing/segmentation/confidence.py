"""Confiança de segmentació: ``segmentation_confidence`` (secció 9.2, pas 5; PO-5).

Document mestre 9.2: «5 plecs + mirall dreta–esquerra amb intercanvi d'etiquetes; probabilitat mitjana
dins la màscara, Dice entre plecs, plausibilitat (connectivitat, volum relatiu a la longitud de l'os,
ràtio D/E) → confiança 0–1, ``revisio_requerida`` si < 0,7».

- ``prob_maps``: un mapa de probabilitat (0–1) per plec, de la mateixa forma que ``mask``. El mapa
  del mirall D/E ja ha de venir **remostrejat i amb l'etiqueta intercanviada** (el múscul dret
  predit a la imatge mirallada correspon a l'esquerre): és un plec més de la llista.
- ``plausibilitat``: ``{criteri: puntuació 0–1 o None}``. Els ``None`` no compten (criteri no
  avaluable, p. ex. sense contralateral). ``plausibilitat_mascara`` en calcula la connectivitat i
  la ràtio D/E. El volum relatiu a la longitud de l'os el dona qui tingui un rang de referència: aquí
  no n'hi ha cap (no s'inventa).
- **Combinació (PROPOSTA): el mínim** de la probabilitat mitjana, el Dice entre plecs i les
  puntuacions de plausibilitat. Una sola evidència dolenta ja demana revisió. No hi ha cap font que
  en fixi els pesos.
- ``dice_plecs``: Dice mitjà entre parells de plecs binaritzats a 0,5. És la variabilitat que R3 fa
  servir per a la σ de l'asimetria.
"""

from __future__ import annotations

from itertools import combinations
from typing import Mapping, Optional, Sequence

import numpy as np
from scipy import ndimage

LLINDAR_REVISIO = 0.7   # document mestre 9.2: revisio_requerida si confiança < 0,7
LLINDAR_BINARI = 0.5    # PROPOSTA: binarització dels mapes per al Dice entre plecs


def _dice(a: np.ndarray, b: np.ndarray) -> float:
    s = int(a.sum()) + int(b.sum())
    return 1.0 if s == 0 else 2.0 * float((a & b).sum()) / s


def segmentation_confidence(prob_maps: Sequence[np.ndarray], mask: np.ndarray,
                            plausibilitat: Mapping[str, Optional[float]]) -> tuple[float, float]:
    """``(confiança, dice_plecs)``, totes dues en [0, 1]. Vegeu el docstring del mòdul."""
    m = np.asarray(mask)
    if m.dtype != bool:
        raise ValueError("mask ha de ser booleana")
    if len(prob_maps) < 2:
        raise ValueError(f"calen almenys 2 mapes (plecs) per al Dice entre plecs, no {len(prob_maps)}")
    maps = []
    for k, pm in enumerate(prob_maps):
        a = np.asarray(pm, dtype=np.float64)
        if a.shape != m.shape:
            raise ValueError(f"mapa {k}: forma {a.shape} ≠ màscara {m.shape}")
        if not np.isfinite(a).all() or a.min() < 0 or a.max() > 1:
            raise ValueError(f"mapa {k}: les probabilitats han de ser finites i dins [0, 1]")
        maps.append(a)
    if not m.any():
        return 0.0, float(np.mean([_dice(a >= LLINDAR_BINARI, b >= LLINDAR_BINARI)
                                   for a, b in combinations(maps, 2)]))
    prob = float(np.mean([a[m].mean() for a in maps]))
    bins = [a >= LLINDAR_BINARI for a in maps]
    dice = float(np.mean([_dice(a, b) for a, b in combinations(bins, 2)]))
    punts = [prob, dice]
    for nom, v in plausibilitat.items():
        if v is None:
            continue
        v = float(v)
        if not np.isfinite(v) or not 0.0 <= v <= 1.0:
            raise ValueError(f"plausibilitat[{nom!r}] = {v} fora de [0, 1]")
        punts.append(v)
    return float(min(punts)), dice


def requereix_revisio(confianca: Optional[float]) -> bool:
    """``True`` si no hi ha confiança o si és < 0,7 (document mestre 9.2)."""
    return confianca is None or confianca < LLINDAR_REVISIO


def plausibilitat_mascara(mask: np.ndarray, contralateral: Optional[np.ndarray] = None) -> dict[str, Optional[float]]:
    """Puntuacions de plausibilitat 0–1 (PROPOSTA de fórmules):

    - ``connectivitat``: fracció dels vòxels al component 3D més gran (un múscul és un sol bloc).
    - ``ratio_DE``: volum menor / volum major respecte del mateix múscul contralateral. Una
      asimetria real (patologia) també la baixa; per això només demana revisió, no rebutja.
    - ``volum_relatiu_os``: ``None`` (no hi ha rang de referència; vegeu el docstring del mòdul).
    """
    m = np.asarray(mask, dtype=bool)
    out: dict[str, Optional[float]] = {"connectivitat": None, "ratio_DE": None, "volum_relatiu_os": None}
    n = int(m.sum())
    if n:
        lab, k = ndimage.label(m, structure=ndimage.generate_binary_structure(3, 3))
        out["connectivitat"] = float(np.bincount(lab.ravel())[1:].max()) / n
    if contralateral is not None:
        c = int(np.asarray(contralateral, dtype=bool).sum())
        out["ratio_DE"] = (min(n, c) / max(n, c)) if max(n, c) else None
    return out
