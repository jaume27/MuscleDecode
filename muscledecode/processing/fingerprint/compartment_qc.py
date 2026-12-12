"""JR-11. Base C2 per a incidències manuals. Per a PO-12 usa compartment_assessment.assess_po12.

Un total que inclou un tall invalidat s'omet fins al recàlcul. No es calcula una
mitjana a partir d'un resum antic. Les comparacions hereten les exclusions dels dos costats.
"""
from __future__ import annotations

from collections.abc import Iterable

from muscledecode.model.compartment_qc import Assessment, Effect, Incident, Item, Source
from muscledecode.model.compartments import CompartmentResult
from muscledecode.model.validate_compartments import validate_compartment_result

_RULES = {"error_orientacio": "excloure", "sense_contorn": "excloure",
          "exclusio_qc": "excloure", "sense_referencies": "excloure", "avis": "avisar"}


def assess(result: CompartmentResult, incidents: Iterable[Incident] = ()) -> Assessment:
    validate_compartment_result(result.to_dict())
    issues = tuple(incidents)
    index = {r.id_regio: r for r in result.regions}
    volume = result.proveniencia.font_volum
    items = {}

    def applies(i, r, name):
        if i.tipus == "error_orientacio":
            return True
        return (i.abast in ("global", r.id_regio, r.lateralitat)
                and (i.mesura is None or i.mesura == name)
                and (i.tipus != "sense_referencies" or name == "greix_t1")
                and (i.tall is None or i.tall in r.talls_seleccionats))

    for issue in issues:
        if not isinstance(issue, Incident) or not any(
            applies(issue, r, m) for r in result.regions for m in r.mesures
        ):
            raise ValueError("incidència sense correspondència a C2")

    def add(key, name, measure, regions, effects, dependencies=()):
        sources = tuple(Source(volume, r.id_regio, r.versio_contorns, measure.talls_valids)
                        for r in regions if volume and measure.talls_valids)
        state, reason, value = measure.estat.value, measure.motiu, measure.valor
        if any(e.efecte == "excloure" for e in effects):
            state, reason, value = "no_avaluable", "EXCLUSIO_QC", None
        elif any(e.efecte == "revisar" for e in effects):
            state, reason, value = "pendent", "QC_PER_REVISAR", None
        elif state == "avaluable" and not sources:
            state, reason, value = "no_avaluable", "SENSE_EVIDENCIA", None
        selected = tuple(sorted(set.intersection(*(set(r.talls_seleccionats) for r in regions))))
        items[key] = Item(key, name, state, value, measure.unitat, reason, measure.metode, selected,
                          measure.talls_valids, sources, effects, dependencies)

    for rid, region in index.items():
        for name, measure in sorted(region.mesures.items()):
            effects = []
            for issue in issues:
                if not applies(issue, region, name):
                    continue
                action = _RULES.get(issue.tipus, "revisar")
                if (action == "excloure" and issue.tipus != "error_orientacio"
                        and issue.tall is not None and issue.tall not in measure.talls_valids):
                    action = "avisar"
                effects.append(Effect(issue, action))
            add(f"{rid}:{name}", name, measure, [region], tuple(effects))

    for pair in result.comparacions:
        d = pair.to_dict()
        regions = [index[k] for k in (d["id_regio_d"], d["id_regio_e"]) if k in index]
        deps = tuple(f"{r.id_regio}:{pair.mesura}" for r in regions)
        if len(deps) != 2 or any(k not in items for k in deps):
            raise ValueError("comparació sense les dues mesures d'origen")
        if pair.estat.value == "avaluable" and any(
                index[r.id_regio].mesures[pair.mesura].estat.value != "avaluable" for r in regions):
            raise ValueError("comparació avaluable amb una mesura absent")
        effects = tuple(dict.fromkeys(e for k in deps for e in items[k].efectes))
        add(f"bilateral.{pair.compartiment}:{pair.mesura}", pair.mesura, pair, regions, effects, deps)
    return Assessment(result, tuple(items.values()), issues)
