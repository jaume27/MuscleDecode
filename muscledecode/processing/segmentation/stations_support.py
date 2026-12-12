"""Suport de segmentació per estació (PO-15). Cada estació admet les seves regions o diu que no té suport.

Abans d'ampliar a cama i pelvis cal validar la cuixa (pla de la segona ronda) i acordar amb Jordi les
etiquetes, les referències i els casos de prova de cada estació. Mentrestant:

| Estació | Contorns experts | Pla B automàtic | Regions automàtiques |
|---|---|---|---|
| ``cuixa`` | sí | sí (``CompartmentSegmenter``) | 3 compartiments × 2 costats |
| ``cama`` | sí (músculs de `labels.py`) | **no** | cap. Motiu: compartiments de cama (anterior, lateral, posterior superficial i profund) sense etiquetes acordades ni casos de prova |
| ``pelvis`` | sí (músculs de `labels.py`) | **no** | cap. Motiu: sense un criteri de compartiments ni casos de prova |
| ``peu`` | sí (``intrinseca_peu``, provisional) | **no** | cap |

``suport_estacio(estacio)`` ho retorna com a dades perquè la UI (JO-10) ho pugui ensenyar.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from muscledecode.model.labels import MUSCLES_BY_STATION

from .compartments import COMPARTIMENTS_CUIXA


@dataclass(frozen=True)
class SuportEstacio:
    estacio: str
    contorns_experts: bool
    automatic: Optional[str]                 # nom del segmentador automàtic, o None
    regions_automatiques: tuple[str, ...]
    motiu: Optional[str] = None              # per què no hi ha segmentació automàtica


_MOTIUS = {
    "cama": "SENSE_SUPORT_AUTOMATIC: compartiments de cama sense etiquetes ni casos de prova acordats (PO-15)",
    "pelvis": "SENSE_SUPORT_AUTOMATIC: sense criteri de compartiments ni casos de prova (PO-15)",
    "peu": "SENSE_SUPORT_AUTOMATIC: etiquetes del peu provisionals (PO-15)",
}


def suport_estacio(estacio: Optional[str]) -> SuportEstacio:
    """Suport d'una estació. Una estació desconeguda o ``None`` no té cap suport automàtic."""
    if estacio == "cuixa":
        regs = tuple(f"cuixa.compartiment_{c}.{s}" for c in COMPARTIMENTS_CUIXA for s in ("D", "E"))
        return SuportEstacio("cuixa", True, "CompartmentSegmenter", regs)
    if estacio in MUSCLES_BY_STATION:
        return SuportEstacio(estacio, True, None, (), _MOTIUS.get(estacio, "SENSE_SUPORT_AUTOMATIC"))
    return SuportEstacio(str(estacio), False, None, (),
                         "ESTACIO_DESCONEGUDA: cal seleccionar l'interval de cuixa manualment")
