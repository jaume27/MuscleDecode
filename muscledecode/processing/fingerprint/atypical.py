"""Troballes atípiques (bloc ``troballes_atipiques[]``).

Implementat [FONT §5.12, PS 3.7] — **asimetria rellevant** entre el mateix múscul dret i esquerre:

    Greix:  rellevant si |Δ| > 2 · √(σD² + σE²)      (Δ en punts percentuals)
    Grau:   rellevant si |Δgrau| ≥ 1

- σ és la variabilitat entre plecs de la segmentació. [PROPOSTA] Es pren de ``Mesura.incertesa``
  de cada costat. Sense incertesa en algun costat, el criteri **no s'aplica** (no s'inventa cap σ).
- Només es comparen costats amb la mateixa mesura avaluable, la mateixa unitat (%) i el mateix
  ``origen``; els graus, dins del mateix bloc (``escales`` amb ``escales``, ``escales_expert`` amb
  ``escales_expert``), mai un grau derivat amb un d'expert.
- El Motor 1 no coneix el diagnòstic: es marca l'asimetria rellevant, no «atípica per a LMNA».
  Qui la contrasta amb malalties descrites com a simètriques és el Motor 2 o el metge.

TODO(pendent): discordança senyal–volum, hipertròfia i peu alterat sense referència necessiten
volums esperats o normes que no tenim (secció 5.10): no es generen.
"""

from __future__ import annotations

import math
from numbers import Integral
from typing import Any, Iterable

from muscledecode.model.types import Estat, RegionObservation
from muscledecode.model.validate import region_field_path

__all__ = ["asymmetry_findings", "FAT_KEYS"]

FAT_KEYS: tuple[str, ...] = ("fraccio_area_greix_t1", "pdff")


def _pairs(regions: Iterable[RegionObservation]) -> list[tuple[RegionObservation, RegionObservation]]:
    by_id = {r.id_regio: r for r in regions}
    out = []
    for rid in sorted(by_id):
        if rid.endswith(".D"):
            other = by_id.get(rid[:-1] + "E")
            if other is not None:
                out.append((by_id[rid], other))
    return out


def _is_grade_int(x: Any) -> bool:
    """Enter de Python o de numpy (``ValorEscala`` admet tots dos), però no booleà."""
    return isinstance(x, Integral) and not isinstance(x, bool)  # np.bool_ no és Integral


def asymmetry_findings(regions: Iterable[RegionObservation]) -> list[dict]:
    """Retorna una troballa per mesura o grau amb asimetria rellevant, ancorada als dos costats."""
    out: list[dict] = []
    for d, e in _pairs(regions):
        base = d.id_regio[:-2]
        for clau in FAT_KEYS:
            md, me = d.mesures.get(clau), e.mesures.get(clau)
            if md is None or me is None or md.estat is not Estat.AVALUABLE or me.estat is not Estat.AVALUABLE:
                continue
            if md.unitat != "%" or me.unitat != "%" or md.origen != me.origen:
                continue
            if md.incertesa is None or me.incertesa is None:
                continue
            delta = float(md.valor) - float(me.valor)  # type: ignore[arg-type]
            llindar = 2.0 * math.sqrt(float(md.incertesa) ** 2 + float(me.incertesa) ** 2)
            if abs(delta) > llindar:
                out.append({
                    "tipus": "asimetria_rellevant",
                    "descripcio": (f"{clau}: diferència D−E de {delta:.1f} punts percentuals, "
                                   f"més gran que 2·√(σD²+σE²) = {llindar:.1f}"),
                    "camps_suport": [region_field_path(d.id_regio, "mesures", clau),
                                     region_field_path(e.id_regio, "mesures", clau)],
                    "_ordre": (base, 0, clau),
                })
        for bloc in ("escales", "escales_expert"):
            gd, ge = getattr(d, bloc), getattr(e, bloc)
            for clau in sorted(set(gd) & set(ge)):
                vd, ve = gd[clau], ge[clau]
                if vd.estat is not Estat.AVALUABLE or ve.estat is not Estat.AVALUABLE:
                    continue
                if not (_is_grade_int(vd.valor) and _is_grade_int(ve.valor)):
                    continue  # graus no numèrics: no hi ha distància definida
                delta_g = int(vd.valor) - int(ve.valor)
                if abs(delta_g) >= 1:
                    out.append({
                        "tipus": "asimetria_rellevant",
                        "descripcio": f"{bloc}.{clau}: diferència de grau D−E de {delta_g:+d}",
                        "camps_suport": [region_field_path(d.id_regio, bloc, clau),
                                         region_field_path(e.id_regio, bloc, clau)],
                        "_ordre": (base, 1, f"{bloc}.{clau}"),
                    })
    out.sort(key=lambda t: t["_ordre"])
    for t in out:
        del t["_ordre"]
    return out
