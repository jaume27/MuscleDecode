"""C3. Una revisió separada per a C2, sense incorporar sectors a l'empremta muscular."""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256

from muscledecode.model.compartment_qc import Assessment
from muscledecode.model.types import Finding, ReviewDecision
from .state_machine import InvalidTransition, ReviewStateMachine
from .versioning import canonical_json, content_version


def revision(data: Assessment) -> str:
    payload = [data.result.to_dict(), [asdict(x) for x in data.items],
               [asdict(i) for i in data.incidents], data.no_avaluat]
    return sha256(canonical_json(payload).encode()).hexdigest()


def _entries(data, study):
    items = {x.key: x for x in data.items}
    if len(items) != len(data.items):
        raise ValueError("clau de revisió repetida")
    context = {"estudi": study, "esquema": data.result.versio_esquema,
               "proveniencia": data.result.proveniencia.to_dict()}
    support = {}
    findings = {}
    for key, x in items.items():
        # L'evidència C2 són els índexs del volum i la versió dels contorns.
        # No inventem un punt RAS, una etiqueta o una troballa muscular.
        support[key] = {"mesura": asdict(x), "origen": [asdict(items[k]) for k in x.dependencies]}
        for source in x.evidencia:
            support[key][source.id_regio] = data.result.region(source.id_regio).to_dict()
        findings[key] = Finding(key, None, key, ["compartiments/" + key], [], "motor1")

    def version(f):
        return content_version(f, support[f.id], context)
    return findings, version


class CompartmentReview:
    def __init__(self, pseudonym: str, data: Assessment):
        if not isinstance(pseudonym, str) or not pseudonym.strip():
            raise ValueError("cal un pseudònim")
        self.pseudonym = pseudonym
        self.data = data
        self.revision = revision(data)
        findings, version = _entries(data, pseudonym)
        self.machine = ReviewStateMachine(findings, [], records={}, version_of=version)
        self.corrections = []

    def apply(self, decision: ReviewDecision, reviewer: str):
        item = next((x for x in self.data.items if x.key == decision.finding_id), None)
        if item is None:
            raise InvalidTransition("mesura desconeguda")
        if decision.decisio == "acceptar" and item.estat != "avaluable":
            raise InvalidTransition("no es pot acceptar una xifra absent o pendent")
        if decision.decisio == "acceptar" and any(
            self.machine.findings[k].estat != "acceptada" for k in item.dependencies
        ):
            raise InvalidTransition("cal acceptar les dues mesures abans de comparar")
        updated = self.machine.apply(decision, reviewer)
        if updated.estat == "corregida":
            self.corrections.append((item.key, reviewer, self.revision))
        return updated

    def reconcile(self, data: Assessment, reviewer: str, reason: str, *, previous: str):
        if previous != self.revision:
            raise InvalidTransition("recàlcul d'una revisió anterior")
        current = revision(data)
        entries, version = _entries(data, self.pseudonym)
        changes = self.machine.reconcile(entries.values(), reviewer, motiu=reason, version_of=version)
        self.data, self.revision = data, current
        return changes

    def blocking(self):
        findings = self.machine.findings
        keys = set(self.machine.blocking())
        for x in self.data.items:
            if findings[x.key].estat == "acceptada" and (
                x.estat != "avaluable" or any(findings[k].estat != "acceptada" for k in x.dependencies)
            ):
                keys.add(x.key)
        return sorted(keys)
