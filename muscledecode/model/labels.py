"""Identificadors de músculs (secció 8.3 del document mestre).

TODO(pendent): llista **provisional**. [PS] parla de 34 etiquetes, però la taula de la secció 8.3
en dona 33 (el peu és ``intrinseca_peu``, una o dues etiquetes: vegeu 3.10). Quan arribi
``esquema_sortida_musculdecode.schema.json`` de pol, només cal substituir ``MUSCLES_BY_STATION``:
la resta del codi en depèn a través de les funcions d'aquest mòdul.

Només 5 identificadors surten literalment a [PS] i estan confirmats (``CONFIRMED_PS``); la resta
segueixen el mateix estil [PROPOSTA].
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Mapping, Optional

from .types import ID_REGIO_PATTERN, Estacio, Lateralitat, MuscleId

__all__ = [
    "MUSCLES_BY_STATION", "CONFIRMED_PS", "LABELS_PROVISIONAL", "N_LABELS_PS",
    "is_known_muscle", "station_of", "all_muscles", "all_region_ids", "parse_id_regio",
]

LABELS_PROVISIONAL = True  # TODO(pendent): False quan es carreguin les etiquetes de l'esquema de pol
N_LABELS_PS = 34  # nombre d'etiquetes que declara [PS]; la taula provisional en té 33

MUSCLES_BY_STATION: Mapping[str, tuple[str, ...]] = MappingProxyType({
    "pelvis": (
        "gluti_major", "gluti_mitja", "gluti_menor", "tensor_fascia_lata", "iliopsoes",
        "piriforme", "quadrat_femoral",
    ),
    "cuixa": (
        "recte_femoral", "vast_lateral", "vast_intermedi", "vast_medial", "sartori", "gracil",
        "adductor_llarg", "adductor_curt", "adductor_major", "biceps_femoral_cap_llarg",
        "biceps_femoral_cap_curt", "semitendinos", "semimembranos",
    ),
    "cama": (
        "tibial_anterior", "extensor_llarg_dits", "extensor_llarg_dit_gros", "peroneus_llarg",
        "peroneus_curt", "tibial_posterior", "flexor_llarg_dits", "flexor_llarg_dit_gros", "soli",
        "besso_medial", "besso_lateral", "popliti",
    ),
    "peu": ("intrinseca_peu",),  # TODO(pendent): una o dues etiquetes (secció 3.10)
})

CONFIRMED_PS: frozenset[tuple[str, str]] = frozenset({
    ("cuixa", "adductor_major"), ("cuixa", "sartori"), ("cuixa", "gracil"),
    ("cuixa", "adductor_llarg"), ("cuixa", "semitendinos"),
})


def is_known_muscle(estacio: str, muscul: str) -> bool:
    """``True`` si ``muscul`` és un identificador conegut de ``estacio``."""
    return muscul in MUSCLES_BY_STATION.get(estacio, ())


def station_of(muscul: str) -> Optional[str]:
    """Estació d'un identificador, o ``None`` si no és conegut (cap identificador es repeteix)."""
    for est, noms in MUSCLES_BY_STATION.items():
        if muscul in noms:
            return est
    return None


def all_muscles() -> list[tuple[str, str]]:
    """Parells ``(estacio, muscul)`` en ordre pelvis → peu i en l'ordre de la taula."""
    return [(est, m) for est, noms in MUSCLES_BY_STATION.items() for m in noms]


def all_region_ids() -> list[str]:
    """Tots els ``id_regio`` possibles (dos costats per múscul), en ordre determinista."""
    return [f"{est}.{m}.{lat}" for est, m in all_muscles() for lat in ("D", "E")]


def parse_id_regio(id_regio: str, *, compartiment: Optional[str] = None, strict: bool = True) -> MuscleId:
    """Converteix ``"cuixa.sartori.D"`` en ``MuscleId``.

    Args:
        id_regio: identificador en format [PS].
        compartiment: opcional, es copia al ``MuscleId``.
        strict: si és ``True`` (per defecte), el múscul ha de ser a ``MUSCLES_BY_STATION``.

    Raises:
        ValueError: format incorrecte o múscul desconegut (amb ``strict``).
    """
    if not isinstance(id_regio, str) or not ID_REGIO_PATTERN.match(id_regio):
        raise ValueError(f"id_regio={id_regio!r} no té el format estacio.muscul.D|E")
    estacio, muscul, lateralitat = id_regio.split(".")
    if strict and not is_known_muscle(estacio, muscul):
        raise ValueError(f"múscul desconegut: {muscul!r} a l'estació {estacio!r} (llista provisional)")
    est: Estacio = estacio  # type: ignore[assignment]
    lat: Lateralitat = lateralitat  # type: ignore[assignment]
    return MuscleId(estacio=est, muscul=muscul, lateralitat=lat, compartiment=compartiment)
