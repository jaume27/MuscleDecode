"""T1 relatiu Ĩ d'un fantoma a partir de les seves referències de veritat (R3, només per a proves).

Ĩ(x) = (I(x) − I_fons) / (mediana del greix subcutani del mateix tall − I_fons)   [secció 5.6]

Referència independent per contrastar la intensitat relativa de R2. Les dues medianes
es calculen amb els vòxels finits de les màscares de veritat de cada tall.
"""
from __future__ import annotations

import dataclasses

import numpy as np


def relativa_des_de_veritat(imatge, veritat: dict):
    """Retorna un ImageVolume nou amb Ĩ (float32, només lectura). Talls sense referència → NaN."""
    d = np.asarray(imatge.data, dtype=np.float64)
    fons = np.asarray(veritat["referencies"]["fons"], dtype=bool)
    greix = np.asarray(veritat["referencies"]["greix_subcutani"], dtype=bool)
    out = np.full(d.shape, np.nan)
    for k in range(d.shape[0]):
        finits = np.isfinite(d[k])
        vf = d[k][fons[k] & finits]
        vg = d[k][greix[k] & finits]
        if not vf.size or not vg.size:
            continue
        i_fons = float(np.median(vf))
        i_greix = float(np.median(vg))
        if i_greix - i_fons <= 0:
            continue
        out[k][finits] = (d[k][finits] - i_fons) / (i_greix - i_fons)
    data = out.astype(np.float32)
    data.flags.writeable = False
    return dataclasses.replace(imatge, data=data, es_original=False,
                               transformacions=list(imatge.transformacions) + ["t1_relatiu_veritat_fantoma"])
