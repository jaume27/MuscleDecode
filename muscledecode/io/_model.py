"""Tipus de `muscledecode.model` (secció 8) que construeix `io`.

`io` és l'única capa de processament que crea `Study`, `SeriesInfo`, `Geometry` i
`ImageVolume` des de zero, així que no pot evitar importar-los. Mentre `r4/model-types`
no arribi a `main`, es fa servir la còpia provisional de R3 (`tools/synthetic/_model_stub.py`):
una sola còpia del contracte al repositori. Quan existeixi `muscledecode.model.types`,
s'importa aquesta i no cal canviar res més.
"""
from __future__ import annotations

try:  # pragma: no cover - depèn de si R4 ja ha publicat `model`
    from muscledecode.model.types import Geometry, ImageVolume, SequenceClass, SeriesInfo, Study
except ImportError:  # pragma: no cover
    from dataclasses import dataclass
    from typing import Optional

    from tools.synthetic._model_stub import Geometry, ImageVolume, SequenceClass, SeriesInfo

    @dataclass
    class Study:  # secció 8.2; el stub de R3 no la porta
        id_pseudonim: str
        edat_anys: Optional[float]
        series: list

__all__ = ["Geometry", "ImageVolume", "SequenceClass", "SeriesInfo", "Study"]
