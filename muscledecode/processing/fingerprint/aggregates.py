"""Agregats del fingerprint (bloc ``agregats[]``) [PROPOSTA].

TODO(pendent): [PS] cita agregats per compartiment, estació, global i «FF sum», però no en dona la
definició operativa. Fins que arribi l'esquema de pol, aquí només es calcula el que no requereix
inventar cap criteri:

- ``volum`` (cm³): **suma** dels volums dels membres.
- ``fraccio_area_greix_t1`` i ``pdff`` (%): **mitjana ponderada pel volum** dels membres.

Regles (falla en tancat):

1. Nivells: ``compartiment`` (estació + compartiment + costat) i ``estacio`` (estació + costat).
   Mai es barregen costats: el contralateral és una altra cosa (secció 5.12).
2. Una mesura agregada només és avaluable si **tots** els membres la tenen avaluable, amb la
   mateixa unitat i el mateix ``origen``, i (per a les mitjanes) amb ``volum`` avaluable en cm³.
3. Si un membre la té ``no_avaluable``, l'agregat és ``no_avaluable`` amb el **mateix codi** del
   primer membre bloquejant (mai un codi nou). Si a algun membre li falta la mesura o no hi ha
   prou informació (origen o unitats diferents), la mesura agregada **no s'escriu**.
4. ``global`` i «FF sum» no es calculen (definició pendent).

No es propaga cap incertesa: sense correlació coneguda entre músculs, combinar-les seria inventar.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Iterable, Optional

from muscledecode.model.types import Estat, Mesura, RegionObservation

__all__ = ["build_aggregates", "SUM_KEYS", "WEIGHTED_KEYS"]

SUM_KEYS: tuple[str, ...] = ("volum",)
WEIGHTED_KEYS: tuple[str, ...] = ("fraccio_area_greix_t1", "pdff")
_UNITS = {"volum": "cm3", "fraccio_area_greix_t1": "%", "pdff": "%"}


def _group_regions(regions: Iterable[RegionObservation]) -> "OrderedDict[tuple[str, str, str], list[RegionObservation]]":
    groups: OrderedDict[tuple[str, str, str], list[RegionObservation]] = OrderedDict()
    for r in sorted(regions, key=lambda r: r.id_regio):
        m = r.muscle
        if m.compartiment is not None:
            groups.setdefault(("compartiment", f"{m.estacio}_{m.compartiment}_{m.lateralitat.lower()}", ""), []).append(r)
        groups.setdefault(("estacio", f"{m.estacio}_{m.lateralitat.lower()}", ""), []).append(r)
    return groups


def _blocking(members: list[RegionObservation], clau: str) -> Optional[Mesura]:
    """Primer membre amb la mesura ``no_avaluable`` (ordre de ``id_regio``), o ``None``."""
    for r in members:
        m = r.mesures.get(clau)
        if m is not None and m.estat is Estat.NO_AVALUABLE:
            return m
    return None


def _aggregate_one(members: list[RegionObservation], clau: str) -> Optional[Mesura]:
    need = [clau] if clau in SUM_KEYS else [clau, "volum"]
    for k in need:
        bloc = _blocking(members, k)
        if bloc is not None:
            return Mesura(
                Estat.NO_AVALUABLE,
                motiu_codi=bloc.motiu_codi,
                motiu=f"Almenys un múscul del grup no té {k} avaluable: {bloc.motiu}",
                origen=bloc.origen,
                metode="propagat del membre no avaluable",
            )
    vals: list[Mesura] = []
    for r in members:
        for k in need:
            m = r.mesures.get(k)
            if m is None or m.unitat != _UNITS[k]:
                return None  # falta informació: no s'escriu res
        vals.append(r.mesures[clau])
    origens = {v.origen for v in vals} | ({r.mesures["volum"].origen for r in members} if clau not in SUM_KEYS else set())
    if len(origens) != 1:
        return None
    origen = origens.pop()
    if clau in SUM_KEYS:
        valor = float(sum(float(v.valor) for v in vals))  # type: ignore[arg-type]
        metode = "suma dels membres"
    else:
        pesos = [float(r.mesures["volum"].valor) for r in members]  # type: ignore[arg-type]
        total = sum(pesos)
        if total <= 0:
            return None
        valor = float(sum(p * float(v.valor) for p, v in zip(pesos, vals)) / total)  # type: ignore[arg-type]
        metode = "mitjana ponderada pel volum dels membres"
    refs = sorted({ref for v in vals for ref in v.criteri_ref})
    return Mesura(Estat.AVALUABLE, valor, _UNITS[clau], capa=vals[0].capa if len({v.capa for v in vals}) == 1 else None,
                  metode=metode, criteri_ref=refs, origen=origen)  # type: ignore[arg-type]


def build_aggregates(regions: Iterable[RegionObservation]) -> list[dict]:
    """Retorna els elements d'``agregats[]`` (dicts JSON), en ordre determinista.

    Un grup sense cap mesura agregable no apareix.
    """
    out: list[dict] = []
    for (nivell, gid, _), members in _group_regions(regions).items():
        mesures: dict[str, dict] = {}
        for clau in SUM_KEYS + WEIGHTED_KEYS:
            if not any(clau in r.mesures for r in members):
                continue
            agg = _aggregate_one(members, clau)
            if agg is not None:
                mesures[clau] = agg.to_dict()
        if mesures:
            out.append({"id": gid, "nivell": nivell, "membres": [r.id_regio for r in members], "mesures": mesures})
    return sorted(out, key=lambda a: (a["nivell"], a["id"]))
