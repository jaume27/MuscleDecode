"""JR-15. Avaluació tècnica per mesura, amb el mateix interval i unitat.

La unitat d'anàlisi és la regió d'un cas. Cada parella és (predicció, referència)
del mateix cas, amb None quan falta una entrada. Mai no retorna identificadors.
"""
from collections import Counter
from math import fsum
from typing import Iterable, Optional

from muscledecode.model.compartment_qc import Assessment


def agreement(cases: Iterable[tuple[Optional[Assessment], Optional[Assessment]]],
              measure: str, unit: str) -> dict:
    excluded = Counter()
    errors = []
    total = 0

    def index(data):
        if data is None:
            return {}
        return {x.key: x for x in data.items if not x.dependencies and x.mesura == measure}

    for pred, ref in cases:
        a, b = index(pred), index(ref)
        # Sis regions esperades, incloses les absents als dos costats de la prova.
        for compartment in ("anterior", "medial", "posterior"):
            for side in ("D", "E"):
                total += 1
                key = f"cuixa.compartiment_{compartment}.{side}:{measure}"
                p, r = a.get(key), b.get(key)
                if r is None or r.estat != "avaluable":
                    excluded["sense_referencia"] += 1
                elif p is None or p.estat != "avaluable":
                    excluded["sense_prediccio"] += 1
                elif unit != p.unitat or unit != r.unitat:
                    raise ValueError("unitats incompatibles")
                elif p.talls_seleccionats != r.talls_seleccionats or p.talls_valids != r.talls_valids:
                    excluded["cobertura_diferent"] += 1
                else:
                    errors.append(abs(p.valor - r.valor))

    return {"mesura": measure, "unitat_error": "pp" if unit == "%" else unit,
            "total": total, "avaluables": len(errors), "no_avaluables": total - len(errors),
            "exclusions": dict(excluded), "mae": fsum(errors) / len(errors) if errors else None}
