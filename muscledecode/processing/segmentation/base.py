"""Contracte de la segmentació (secció 9.2 del document mestre, PROPOSTA).

``SegmentationResult`` i el protocol ``Segmenter`` són els de 9.2. Tots els segmentadors
(importació experta, preentrenat, assistit, compartiments) lliuren el mateix resultat:

- ``masks``: una ``MuscleMask`` per ``id_regio``, a la **graella del volum segmentat**;
- ``referencies``: màscares booleanes (``greix_subcutani``, ``femur``, ``tibia``, ``cos``…) a la
  mateixa graella, que fan servir el QC (talls oblics, intercanvi greix–aigua) i la intensitat
  relativa (5.6). **Sempre** hi ha ``greix_subcutani`` i ``fons`` (H1); si el segmentador no les
  té, les deriva `references.referencies_automatiques`;
- ``landmarks``: ``Landmarks`` (``None`` on no n'hi ha).

Tot en memòria. Cap segmentador escriu al disc.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, runtime_checkable

import numpy as np

from muscledecode.model.types import ImageVolume, MuscleMask

from ..preproc.landmarks import Landmarks


class SegmentationError(ValueError):
    """La segmentació no es pot lliurar. ``codi`` és estable per a la UI i els tests."""

    def __init__(self, codi: str, detall: str = "") -> None:
        super().__init__(f"{codi}: {detall}" if detall else codi)
        self.codi = codi
        self.detall = detall


@dataclass
class SegmentationResult:
    masks: dict[str, MuscleMask]                       # clau: id_regio
    referencies: dict[str, np.ndarray] = field(default_factory=dict)
    landmarks: Landmarks = field(default_factory=Landmarks)
    # Ampliació de R2 (PO-2): d'on surt cada referència, "context" (lliurada) o "automatica".
    origen_referencies: dict[str, str] = field(default_factory=dict)
    # tall → motiu, per als talls que un segmentador automàtic no ha pogut segmentar (p. ex. SENSE_FEMUR)
    talls_sense_segmentacio: dict[int, str] = field(default_factory=dict)


@runtime_checkable
class Segmenter(Protocol):
    def segment(self, vol: ImageVolume, context: Mapping[str, Any]) -> SegmentationResult: ...
