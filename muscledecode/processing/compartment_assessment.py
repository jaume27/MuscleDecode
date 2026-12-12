"""Uneix PO-12 i C2 sense introduir dependències del QC al model ni al domini."""
from dataclasses import replace

from muscledecode.model.compartment_qc import Assessment, Effect, Incident
from muscledecode.model.compartments import CompartmentResult
from .fingerprint.compartment_qc import assess
from .qc.compartments import QCCompartiments, efectes_compartiments


def _affected(detail, selected):
    if "talls" in detail:
        return tuple(sorted(set(selected).intersection(detail["talls"])))
    if detail.get("rang_talls") is not None:
        lo, hi = detail["rang_talls"]
        return tuple(k for k in selected if lo <= k <= hi)
    return selected


def assess_po12(result: CompartmentResult, qc: QCCompartiments) -> Assessment:
    """Avalua cada incidència amb la matriu R2. No es recalcula cap agregat.

    Un parcial només conserva la xifra si ja s'han exclòs els talls afectats.
    Les comparacions hereten les limitacions dels seus dos orígens.
    """
    base = assess(result)
    issues = list(qc.incidencies)
    if qc.error_orientacio:
        issues.append(dict(tipus="orientacio", abast="global", abast_tipus="estudi",
                           detall={}, efecte="Orientació no vàlida"))
    items = {}
    incidents = {}
    for item in base.items:
        keys = item.dependencies or (item.key,)
        regions = [key.split(":")[0] for key in keys]
        effects = dict.fromkeys(e for k in item.dependencies for e in items[k].efectes)
        selected = item.talls_seleccionats
        field = "asimetria" if item.dependencies else (
            "area_resum" if "area" in item.mesura else item.mesura)
        for raw in issues:
            if not selected:
                continue
            kind = raw["tipus"]
            if kind == "referencia_greix_absent" and item.mesura != "greix_t1":
                continue
            slices = _affected(raw["detall"], selected)
            if not slices:
                continue
            # PO-12 rep els identificadors originals. No es propaguen UIDs d'estació a l'informe.
            scope = raw.get("abast_tipus", "desconegut")
            if scope in ("regio", "costat"):
                scope = raw["abast"]
            reason = raw.get("efecte") or kind
            single = QCCompartiments([raw], False)
            for region in regions:
                rule = efectes_compartiments(single, region, min(selected), max(selected))[field]
                if rule["efecte"] == "cap":
                    continue
                issue = Incident(kind, scope, reason, tall=slices[0] if len(slices) == 1 else None)
                incidents[issue] = None
                effects[Effect(issue, rule["efecte"], slices, rule["sense_regla"])] = None
        blocked = any(e.efecte == "bloqueja" for e in effects)
        stale = any(e.efecte == "parcial" and set(e.talls).intersection(item.talls_valids)
                    for e in effects)
        if blocked or stale or any(items[k].estat != "avaluable" for k in item.dependencies):
            if item.estat == "avaluable":
                item = replace(item, estat="no_avaluable", valor=None,
                               motiu="CAL_RECALCULAR" if stale and not blocked else "EXCLUSIO_QC")
        items[item.key] = replace(item, efectes=tuple(effects))
    limitations = tuple(f"{x['comprovacio']} · {x.get('motiu') or 'no avaluat'}" for x in qc.no_avaluat)
    return Assessment(result, tuple(items.values()), tuple(incidents), limitations)
