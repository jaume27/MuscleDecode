"""Màquina d'estats de la revisió del metge (secció 9.4, [AQ, GA §10]).

Estats: ``proposada`` → ``acceptada`` / ``corregida`` / ``rebutjada`` / ``no_avaluable``.

Decisions:

- **D14** [PROPOSTA]: ``apply(corregir)`` deixa la troballa ``corregida`` i guarda la correcció.
  Quan ``app`` ha recalculat el múscul (``EditContour → quantification → grading``) i ha
  revalidat el fingerprint, crida ``reopen_after_recompute(id, usuari)``, que la torna a
  ``proposada`` amb una altra entrada d'auditoria. El metge la torna a revisar.
- **D15** [PROPOSTA]: una decisió ja presa es pot canviar (p. ex. ``acceptada`` → ``rebutjada``),
  sempre amb ``AuditEntry``. Repetir la mateixa decisió sense cap canvi és una transició invàlida
  (no s'audita res que no canvia); tornar a ``corregir`` una troballa ``corregida`` sí que es
  permet, perquè la correcció és nova.
- ``proposada`` només s'hi arriba amb ``reopen_after_recompute`` (des de ``corregida``).
- ``can_close_report()`` és ``False`` mentre quedi alguna troballa ``proposada`` **o** ``corregida``:
  una troballa ``corregida`` encara espera el recàlcul (D14), i el fingerprint encara té el valor
  antic; tancar l'informe en aquest punt hi escriuria un valor que el metge ha corregit.

La màquina substitueix cada ``Finding`` a ``Session.findings``. ``ApplyDecision`` adapta
les entrades del registre del domini al format de ``Session.audit``.
"""

from __future__ import annotations

import dataclasses
from typing import Mapping, Optional

from muscledecode.model.types import AuditEntry, EstatTroballa, Finding, ReviewDecision

from .audit import AuditLog, Clock, describe_correction, utc_now_iso

__all__ = ["ReviewStateMachine", "InvalidTransition", "TARGET_STATE"]

TARGET_STATE: Mapping[str, EstatTroballa] = {
    "acceptar": "acceptada", "corregir": "corregida", "rebutjar": "rebutjada", "no_avaluable": "no_avaluable",
}


_PENDING: frozenset[str] = frozenset({"proposada", "corregida"})


class InvalidTransition(ValueError):
    """Transició no permesa (troballa desconeguda, sense canvi, usuari buit…)."""


class ReviewStateMachine:
    """Aplica les decisions del metge i escriu l'auditoria."""

    def __init__(self, findings: dict[str, Finding], audit: list[AuditEntry], *, clock: Clock = utc_now_iso) -> None:
        if not isinstance(findings, dict):
            raise TypeError("findings ha de ser un dict[str, Finding]")
        for k, f in findings.items():
            if not isinstance(f, Finding):
                raise TypeError("findings ha de contenir Finding")
            if k != f.id:
                raise ValueError(f"la clau {k!r} no coincideix amb Finding.id={f.id!r}")
        self._findings = findings
        self._audit = AuditLog(audit, clock=clock)
        self._decisions: dict[str, ReviewDecision] = {}

    # ------------------------------------------------------------------ consultes

    @property
    def findings(self) -> dict[str, Finding]:
        """Còpia superficial del diccionari de troballes."""
        return dict(self._findings)

    @property
    def audit(self) -> tuple[AuditEntry, ...]:
        return self._audit.entries

    def decision_for(self, finding_id: str) -> Optional[ReviewDecision]:
        """Última decisió aplicada a una troballa (``None`` si no n'hi ha cap o s'ha reobert)."""
        return self._decisions.get(finding_id)

    def pending(self) -> list[Finding]:
        """Troballes que encara impedeixen tancar l'informe (``proposada`` i ``corregida``), per ``id``."""
        return [self._findings[k] for k in sorted(self._findings) if self._findings[k].estat in _PENDING]

    def can_close_report(self) -> bool:
        """``False`` si hi ha alguna troballa ``proposada`` o ``corregida`` (pendent de recàlcul)."""
        return not self.pending()

    # ------------------------------------------------------------------ transicions

    def _get(self, finding_id: str) -> Finding:
        try:
            return self._findings[finding_id]
        except KeyError:
            raise InvalidTransition(f"troballa desconeguda: {finding_id!r}") from None

    @staticmethod
    def _check_user(usuari: str) -> None:
        if not isinstance(usuari, str) or not usuari.strip():
            raise InvalidTransition("cal l'identificador del metge (usuari)")

    def apply(self, decision: ReviewDecision, usuari: str) -> Finding:
        """Aplica una decisió, escriu una ``AuditEntry`` i retorna la troballa actualitzada."""
        if not isinstance(decision, ReviewDecision):
            raise TypeError("decision ha de ser una ReviewDecision")
        self._check_user(usuari)
        current = self._get(decision.finding_id)
        target = TARGET_STATE[decision.decisio]
        if current.estat == "corregida" and target == "acceptada":
            raise InvalidTransition(f"{current.id}: cal recalcular i reobrir la troballa abans d'acceptar-la")
        if current.estat == target and decision.decisio != "corregir":
            raise InvalidTransition(f"{current.id}: ja és '{target}' (cap canvi)")
        parts = [f"decisio={decision.decisio}"]
        if decision.motiu:
            parts.append(f"motiu={decision.motiu}")
        if decision.correccio is not None:
            parts.append(f"correccio={describe_correction(decision.correccio)}")
        updated = dataclasses.replace(current, estat=target)
        self._audit.record(usuari, current.id, current.estat, target, "; ".join(parts))
        self._findings[current.id] = updated
        self._decisions[current.id] = decision
        return updated

    def reopen_after_recompute(self, finding_id: str, usuari: str, *, detall: Optional[str] = None) -> Finding:
        """D14: després del recàlcul d'una correcció, la troballa torna a ``proposada``."""
        self._check_user(usuari)
        current = self._get(finding_id)
        if current.estat != "corregida":
            raise InvalidTransition(f"{finding_id}: només es reobre una troballa corregida (és '{current.estat}')")
        updated = dataclasses.replace(current, estat="proposada")
        self._audit.record(usuari, finding_id, "corregida", "proposada",
                           detall or "recalculat després de la correcció; cal tornar-la a revisar")
        self._findings[finding_id] = updated
        self._decisions.pop(finding_id, None)
        return updated

    def replace_finding(self, finding: Finding, usuari: str) -> Finding:
        """Substitueix una troballa ``proposada`` pel text regenerat després del recàlcul.

        Només es permet sobre una troballa ``proposada`` amb el mateix ``id`` i el mateix
        ``origen``; queda a l'auditoria (estat igual, detall amb el text nou).
        """
        self._check_user(usuari)
        if not isinstance(finding, Finding):
            raise TypeError("finding ha de ser una Finding")
        current = self._get(finding.id)
        if current.estat != "proposada" or finding.estat != "proposada":
            raise InvalidTransition(f"{finding.id}: només es substitueix una troballa proposada")
        if finding.origen != current.origen:
            raise InvalidTransition(f"{finding.id}: no es pot canviar l'origen de la troballa")
        self._audit.record(usuari, finding.id, "proposada", "proposada", f"text nou: {finding.afirmacio}")
        self._findings[finding.id] = finding
        return finding
