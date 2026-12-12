"""Punt ÚNIC d'on s'agafen els tipus de `model` mentre el contracte no és a `main` (guia P1/C1).

- Si existeix `muscledecode.model.types` (branca `r4/model-types` del Jordi), s'agafen d'allà.
  **Si hi falta algun dels noms de sota, es llança `ImportError`** amb la llista: no es torna en
  silenci a la còpia provisional. Així mai conviuen dos jocs de tipus (un `Estat` real i un de
  provisional, on `is` donaria `False`).
- Si `muscledecode.model` no existeix, s'agafa la còpia provisional `_model_stub.py`.

Quan el contracte definitiu sigui a `main`: tothom importa directament de `muscledecode.model.types`
i s'esborren aquest fitxer i `_model_stub.py`.
"""
from __future__ import annotations

NOMS = ("Geometry", "SeriesInfo", "ImageVolume", "Study", "MuscleId", "MuscleMask", "SequenceClass",
        "Estat", "MotiuNoAvaluable", "Mesura")

try:
    from muscledecode.model import types as _font  # type: ignore
except ModuleNotFoundError as e:
    if e.name not in ("muscledecode", "muscledecode.model", "muscledecode.model.types"):
        raise                                   # un error d'import DINS de model.types no s'amaga
    from . import _model_stub as _font
    PROVISIONAL = True
else:
    _falten = [n for n in NOMS if not hasattr(_font, n)]
    if _falten:
        raise ImportError(
            f"muscledecode.model.types no defineix {_falten}. Cal afegir-los al contracte o adaptar "
            "els consumidors (vegeu docs/provisionals_i_compatibilitat.md, P1 i C1)")
    PROVISIONAL = False

(Geometry, SeriesInfo, ImageVolume, Study, MuscleId, MuscleMask, SequenceClass,
 Estat, MotiuNoAvaluable, Mesura) = (getattr(_font, n) for n in NOMS)

ORIGEN = _font.__name__

__all__ = [*NOMS, "PROVISIONAL", "ORIGEN"]
