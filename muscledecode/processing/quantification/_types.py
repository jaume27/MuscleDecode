"""Punt únic d'importació dels tipus de `model` per a la quantificació (R3).

Mentre `r4/model-types` (Jordi) no sigui a `main`, s'agafa la còpia provisional
`tools/synthetic/_model_stub.py` (decisió de l'equip, 12/12/2026). Quan existeixi
`muscledecode.model.types`, s'importa automàticament i no cal canviar res més.
⚠ Importar de `tools/` des de `muscledecode/` és provisional: aquest fitxer s'ha de
simplificar (només la primera branca) quan arribi el contracte definitiu.
"""
from __future__ import annotations

try:  # contracte definitiu
    from muscledecode.model.types import (  # type: ignore
        Estat, ImageVolume, Mesura, MotiuNoAvaluable, MuscleMask, SequenceClass,
    )
    PROVISIONAL = False
except ImportError:  # còpia provisional
    from tools.synthetic._model_stub import (
        Estat, ImageVolume, Mesura, MotiuNoAvaluable, MuscleMask, SequenceClass,
    )
    PROVISIONAL = True

__all__ = ["Estat", "ImageVolume", "Mesura", "MotiuNoAvaluable", "MuscleMask", "SequenceClass", "PROVISIONAL"]
