"""Aplicar una decisió del metge a una troballa (flux 10.5, secció 9.4; JR-4).

El cas d'ús fa passar la decisió (acceptar, corregir, rebutjar o marcar no avaluable) per la
màquina d'estats del domini (``domain.review.ReviewStateMachine``), que substitueix la troballa a
``Session.findings`` i escriu l'auditoria. No importa Qt i no escriu res al disc.

Supòsits i decisions (vegeu ``docs/DECISIONS_R4.md``, JR-4):

- **Sense estat propi**, com ``OpenStudy`` i ``RunAnalysis``: tot l'estat és a la ``Session``. Les
  troballes viuen a ``Session.findings`` (``dict[id, Finding]``) i la màquina hi treballa
  directament; ``BuildReport`` les llegeix d'allà. En tancar l'estudi no queda cap referència al
  cas fora de la sessió.
- **Auditoria (desajust de tipus).** ``Session.audit`` és una llista de ``app.session.AuditEntry``
  (``accio``, ``detall``, ``usuari``), però la màquina necessita una llista de
  ``model.types.AuditEntry`` (``moment``, ``usuari``, ``finding_id``, ``abans``, ``despres``,
  ``detall``) i rebutja qualsevol altre tipus. Per això cada crida dona a la màquina una llista
  temporal i en copia l'entrada a ``Session.audit`` com a ``AuditEntry("revisio", ...)``, amb el
  moment, l'estat anterior i el nou dins de ``detall``. No es modifica cap dels dos tipus.
- **Usuari:** com s'identifica el metge és pendent (RV5, JO-7). Es fa servir el de la crida o, si
  no n'hi ha, el del constructor o de la sessió. Sense cap usuari, la decisió es rebutja: no se n'inventa cap.
- D14: després d'una correcció, la troballa queda ``corregida`` i bloqueja l'informe fins que
  ``app`` recalcula el múscul i crida ``reopen`` (torna a ``proposada``). La correcció queda a
  l'auditoria (resumida pel domini, sense arrays) i la té qui ha creat la ``ReviewDecision``.
"""
from __future__ import annotations

from typing import Callable, Optional

from muscledecode.app.events import EventBus, FindingUpdated
from muscledecode.app.session import AuditEntry, Session, valida_usuari
from muscledecode.domain.review import ReviewStateMachine, utc_now_iso
from muscledecode.domain.report.versioning import version_fn
from muscledecode.model.types import AuditEntry as DomainAuditEntry
from muscledecode.model.types import Finding, ReviewDecision

__all__ = ["ApplyDecision", "ReviewError", "AUDIT_ACTION", "pending_findings"]

AUDIT_ACTION = "revisio"
"""Valor de ``AuditEntry.accio`` a ``Session.audit`` per a cada canvi d'estat d'una troballa."""


class ReviewError(RuntimeError):
    """La revisió no es pot fer (cap estudi obert o cap usuari identificat)."""


def pending_findings(session: Session) -> list[Finding]:
    """Troballes de la sessió que impedeixen tancar l'informe (``proposada`` i ``corregida``), per ``id``.

    Args:
        session: sessió amb ``findings``.

    Returns:
        Llista buida si es pot tancar l'informe. No modifica la sessió.
    """
    return ReviewStateMachine(dict(session.findings), []).pending()


def _session_entry(e: DomainAuditEntry) -> AuditEntry:
    """Còpia d'una entrada del domini al format de ``Session.audit`` (sense dades d'imatge)."""
    detall = f"{e.finding_id}: {e.abans} -> {e.despres}; moment={e.moment}"
    if e.detall:
        detall += f"; {e.detall}"
    return AuditEntry(AUDIT_ACTION, detall, e.usuari)


class ApplyDecision:
    """Aplica les decisions del metge a ``Session.findings`` amb auditoria.

    Args:
        session: sessió amb l'estudi obert i les troballes a ``findings``.
        bus: bus d'esdeveniments; es publica ``FindingUpdated(finding_id)`` per cada canvi.
        usuari: identificador del metge per defecte (per defecte es consulta la sessió).
        clock: rellotge ISO 8601 de l'auditoria (injectable als tests).
    """

    def __init__(self, session: Session, bus: EventBus, *, usuari: Optional[str] = None,
                 clock: Callable[[], str] = utc_now_iso) -> None:
        self.session, self.bus = session, bus
        self.usuari = usuari
        self._clock = clock

    def _user(self, usuari: Optional[str]) -> str:
        u = usuari if usuari is not None else self.usuari
        if u is None:
            u = self.session.usuari
        if not isinstance(u, str):
            raise ReviewError("cal l'identificador del metge (usuari)")
        try:
            return valida_usuari(u)
        except ValueError as exc:
            raise ReviewError(str(exc)) from exc

    def _run(self, step: Callable[[ReviewStateMachine], Finding]) -> Finding:
        """Executa un pas de la màquina sobre ``Session.findings`` i en copia l'auditoria."""
        if not self.session.is_open:
            raise ReviewError("no hi ha cap estudi obert")
        scratch: list[DomainAuditEntry] = []
        machine = ReviewStateMachine(self.session.findings, scratch, clock=self._clock,
                                     version_of=version_fn(self.session.fingerprint or {}),
                                     records=self.session.decisions)
        updated = step(machine)
        self.session.audit.extend(_session_entry(e) for e in scratch)
        self.bus.publish(FindingUpdated(updated.id))
        return updated

    def execute(self, decision: ReviewDecision, usuari: Optional[str] = None) -> Finding:
        """Aplica ``decision`` i retorna la troballa actualitzada.

        Args:
            decision: decisió del metge (``model.types.ReviewDecision``, validada en crear-la).
            usuari: identificador del metge; si és ``None``, el del constructor o la sessió.

        Returns:
            La ``Finding`` nova (també és a ``Session.findings``).

        Raises:
            ReviewError: no hi ha cap estudi obert o cap usuari. La sessió no canvia.
            TypeError: ``decision`` no és una ``ReviewDecision``.
            InvalidTransition: troballa desconeguda o decisió sense canvi (D15). La sessió no canvia.
        """
        if not isinstance(decision, ReviewDecision):
            raise TypeError("decision ha de ser una ReviewDecision")
        u = self._user(usuari)
        return self._run(lambda m: m.apply(decision, u))

    def reopen(self, finding_id: str, usuari: Optional[str] = None, *, detall: Optional[str] = None) -> Finding:
        """D14: torna a ``proposada`` una troballa ``corregida`` després del recàlcul.

        L'ha de cridar ``app`` quan el múscul s'ha recalculat i el fingerprint s'ha revalidat (el
        recàlcul, ``EditContour``, encara no existeix). Mateixos errors que ``execute``; una
        troballa que no és ``corregida`` dona ``InvalidTransition``.
        """
        u = self._user(usuari)
        return self._run(lambda m: m.reopen_after_recompute(finding_id, u, detall=detall))
