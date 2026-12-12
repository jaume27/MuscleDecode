"""Contracte de la segmentació (secció 9.2 del document mestre, PROPOSTA).

``SegmentationResult`` i el protocol ``Segmenter`` són els de 9.2. Tots els segmentadors
(importació experta, preentrenat, assistit, compartiments) lliuren el mateix resultat:

- ``masks``: una ``MuscleMask`` per ``id_regio``, a la **graella del volum segmentat**;
- ``referencies``: màscares booleanes (``greix_subcutani``, ``femur``, ``tibia``, ``cos``…) a la
  mateixa graella, que fan servir el QC (talls oblics, intercanvi greix–aigua) i la intensitat
  relativa (5.6). **Sempre** hi ha ``greix_subcutani`` i ``fons`` (H1); si el segmentador no les
  té, les deriva `references.referencies_automatiques`;
- ``landmarks``: ``Landmarks`` (``None`` on no n'hi ha).
- ``geometry``: la graella de ``masks`` i ``referencies`` (PO-9, C1). ``interval``: talls inclusius
  ``(primer, últim)`` que s'han segmentat, en índexs del volum de treball complet (``None`` si s'ha
  segmentat sencer i no hi ha retall).
- ``omissions``: ``{id_regio: {tall: motiu}}`` per a cada regió i tall que el segmentador **no** ha
  pogut avaluar (PO-9, C1). Una regió avaluada amb àrea 0 és un zero mesurat i no hi surt.

Tot en memòria. Cap segmentador escriu al disc.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional, Protocol, runtime_checkable

import numpy as np

from muscledecode.model.types import Geometry, ImageVolume, MuscleMask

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
    # tall → motiu, per als talls que un segmentador automàtic no ha pogut segmentar (p. ex. SENSE_FEMUR).
    # Resum per tall, compatible amb la UI. El detall per regió i costat és a ``omissions``.
    talls_sense_segmentacio: dict[int, str] = field(default_factory=dict)
    # PO-9 (C1): omissions per regió i tall, graella de masks/referències i interval inclusiu.
    omissions: dict[str, dict[int, str]] = field(default_factory=dict)
    geometry: Optional[Geometry] = None
    interval: Optional[tuple[int, int]] = None
    # PO-11: versió dels contorns. Comença a 1; cada correcció acceptada la incrementa.
    versio: int = 1
    # PO-14: traça del segmentador (p. ex. nom, versió, llicència i hash dels pesos d'un model)
    traca: tuple[str, ...] = ()

    def omissions_costat(self, lateralitat: str) -> dict[int, str]:
        """``{tall: motiu}`` dels talls on **cap** regió d'aquest costat no s'ha pogut avaluar."""
        regs = [m for rid, m in self.omissions.items()
                if rid in self.masks and self.masks[rid].muscle.lateralitat == lateralitat]
        if not regs:
            return {}
        comuns = set(regs[0]).intersection(*regs[1:])
        return {k: regs[0][k] for k in sorted(comuns)}


@runtime_checkable
class Segmenter(Protocol):
    def segment(self, vol: ImageVolume, context: Mapping[str, Any]) -> SegmentationResult: ...
