"""Punt únic d'importació dels tipus de `model` per a la quantificació (R3).

Mentre `r4/model-types` (Jordi) no sigui a `main`, els tipus surten de `tools/synthetic/tipus.py`,
que agafa el contracte definitiu si existeix (i falla fort si hi falta algun nom) o la còpia
provisional si no. ⚠ Importar de `tools/` des de `muscledecode/` és provisional (guia P2): quan el
contracte sigui a `main`, aquest fitxer ha d'importar directament de `muscledecode.model.types`.
"""
from __future__ import annotations

from tools.synthetic.tipus import (PROVISIONAL, Estat, ImageVolume, Mesura, MotiuNoAvaluable, MuscleMask,
                                   SequenceClass)

__all__ = ["Estat", "ImageVolume", "Mesura", "MotiuNoAvaluable", "MuscleMask", "SequenceClass", "PROVISIONAL"]
