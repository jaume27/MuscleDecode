"""T1 relatiu Ĩ d'un fantoma a partir de les seves referències de veritat (R3, només per a proves).

Ĩ(x) = (I(x) − I_fons) / (mediana del greix subcutani del mateix tall − I_fons)   [secció 5.6]

⚠ No és la implementació de producció: Ĩ és feina de R2 (Pol), que farà servir les referències
de la segmentació. Aquí es fan servir les màscares de veritat del fantoma (`veritat["referencies"]`)
perquè R3 pugui provar la quantificació abans que existeixi. I_fons = mediana del fons del tall
(decisió d'aquesta eina de proves; el document no diu si és mitjana o mediana).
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
        if not fons[k].any() or not greix[k].any():
            continue
        i_fons = float(np.median(d[k][fons[k]]))
        i_greix = float(np.median(d[k][greix[k]]))
        if i_greix - i_fons <= 0:
            continue
        out[k] = (d[k] - i_fons) / (i_greix - i_fons)
    data = out.astype(np.float32)
    data.flags.writeable = False
    return dataclasses.replace(imatge, data=data, es_original=False,
                               transformacions=list(imatge.transformacions) + ["t1_relatiu_veritat_fantoma"])
