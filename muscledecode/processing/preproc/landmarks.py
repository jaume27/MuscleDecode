"""Landmarks anatòmics per a coordenades normalitzades (secció 9.2 del document mestre).

Només el contenidor de la PROPOSTA de 9.2. **Encara no es calcula cap landmark**: depèn de la
segmentació gruixuda (ossos) [PS 3.2], que no existeix. Un camp ``None`` vol dir «no disponible»,
mai zero, i qui els faci servir ha de tractar-ho com a no avaluable.

``normalized_z`` (9.2) no s'implementa: el document no en fixa la fórmula.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Landmarks:
    """Posicions z (mm RAS+) i longituds òssies. ``None`` = no disponible."""

    cap_femoral_z: Optional[float] = None
    interlinia_genoll_z: Optional[float] = None
    plati_tibial_z: Optional[float] = None
    mortalla_turmell_z: Optional[float] = None
    longitud_femur_mm: Optional[float] = None
    longitud_tibia_mm: Optional[float] = None

    @property
    def disponibles(self) -> tuple[str, ...]:
        """Noms dels camps que tenen valor."""
        return tuple(k for k, v in self.__dict__.items() if v is not None)
