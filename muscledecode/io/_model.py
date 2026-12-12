"""Tipus de `muscledecode.model` (secció 8) que construeix `io`.

`io` és l'única capa de processament que crea `Study`, `SeriesInfo`, `Geometry` i
`ImageVolume` des de zero, així que no pot evitar importar-los. Mentre `r4/model-types`
no arribi a `main`, passen pel punt únic `tools/synthetic/tipus.py` (guia P1/C1): agafa
`muscledecode.model.types` si existeix (i falla fort si hi falta algun nom) o la còpia
provisional si no. Així `io`, el fantoma i la quantificació fan servir sempre els mateixos tipus.
Quan el contracte sigui a `main`: importar directament de `muscledecode.model.types`.
"""
from __future__ import annotations

from tools.synthetic.tipus import Geometry, ImageVolume, SequenceClass, SeriesInfo, Study

__all__ = ["Geometry", "ImageVolume", "SequenceClass", "SeriesInfo", "Study"]
