"""Màquina d'estats de la revisió del metge (secció 9.4, [AQ, GA §10]; JR-4 i JR-12).

Estats: ``proposada`` → ``acceptada`` / ``corregida`` / ``rebutjada`` / ``no_avaluable``.

Decisions:

- **D14** [PROPOSTA]: ``apply(corregir)`` deixa la troballa ``corregida`` i guarda la correcció.
  Quan ``app`` ha recalculat (``EditContour → quantification → grading``) i ha revalidat el
  fingerprint, crida ``reconcile`` (JR-12) o, si només ha canviat aquesta troballa,
  ``reopen_after_recompute(id, usuari)``: la troballa torna a ``proposada`` amb una altra entrada
  d'auditoria i el metge la torna a revisar.
- **JR-12** [PROPOSTA]: des de ``corregida`` només es pot tornar a ``corregir`` (una correcció
  nova) o passar a ``proposada`` pel recàlcul. No es pot acceptar, rebutjar ni marcar no avaluable
  una correcció que encara no s'ha recalculat: el fingerprint encara té el valor antic.
- **D15** [PROPOSTA]: una decisió ja presa es pot canviar (p. ex. ``acceptada`` → ``rebutjada``),
  sempre amb ``AuditEntry``. Repetir la mateixa decisió sense cap canvi és una transició invàlida
  (no s'audita res que no canvia); tornar a ``corregir`` una troballa ``corregida`` sí que es
  permet, perquè la correcció és nova.
- **JR-12** [PROPOSTA]: cada decisió queda lligada al revisor, a l'evidència i a la **versió
  calculada** de la troballa (``DecisionRecord.versio`` = ``version_of(finding)``). Una decisió
  és **desfasada** si la versió actual és diferent de la que es va decidir; una de desfasada
  impedeix tancar l'informe igual que una ``proposada``.
- ``can_close_report()`` és ``False`` mentre quedi alguna troballa ``proposada``, ``corregida`` o
  amb la decisió desfasada.

La màquina treballa sobre el ``dict`` de troballes que rep (p. ex. ``Session.findings``) i en
substitueix cada ``Finding`` per una còpia. L'auditoria és una ``list[model.types.AuditEntry]``
pròpia: **no** és ``Session.audit``, que és d'un altre tipus (``app.session.AuditEntry``);
``ApplyDecision`` (app) en copia les entrades a ``Session.audit`` (vegeu U3 de JR-4).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Iterable, Mapping, Optional

from muscledecode.model.types import AuditEntry, EstatTroballa, Finding, ReviewDecision

from .audit import AuditLog, Clock, describe_correction, utc_now_iso
from .versioning import DecisionRecord, VersionFn, content_version

__all__ = ["ReviewStateMachine", "InvalidTransition", "TARGET_STATE", "ReconcileResult", "DECIDED", "AUTO"]

TARGET_STATE: Mapping[str, EstatTroballa] = {
    "acceptar": "acceptada", "corregir": "corregida", "rebutjar": "rebutjada", "no_avaluable": "no_avaluable",
}

_PENDING: frozenset[str] = frozenset({"proposada", "corregida"})
DECIDED: frozenset[str] = frozenset({"acceptada", "rebutjada", "no_avaluable"})
"""Estats finals: una troballa en aquests estats pot tancar l'informe si la decisió no és desfasada."""

AUTO = "automàtic"
"""Prefix del ``detall`` de les transicions que no són una decisió del metge (recàlcul)."""


class InvalidTransition(ValueError):
    """Transició no permesa (troballa desconeguda, sense canvi, usuari buit…)."""


@dataclass(frozen=True)
class ReconcileResult:
    """Què ha fet ``reconcile`` amb cada troballa (``id`` ordenats).

    Attributes:
        kept: decisions conservades (mateixa versió calculada) i proposades sense canvis.
        reopened: tornen a ``proposada`` (decisió desfasada o correcció ja recalculada).
        updated: troballes que ja eren ``proposada`` i tenen contingut nou.
        retired: el recàlcul ja no les proposa; s'han tret del diccionari.
        added: troballes noves, ``proposada``.
    """

    kept: tuple[str, ...]
    reopened: tuple[str, ...]
    updated: tuple[str, ...]
    retired: tuple[str, ...]
    added: tuple[str, ...]

    @property
    def changed(self) -> bool:
        """``True`` si el recàlcul ha canviat alguna troballa de la revisió."""
        return bool(self.reopened or self.updated or self.retired or self.added)


class ReviewStateMachine:
    """Aplica les decisions del metge, escriu l'auditoria i detecta les decisions desfasades.

    Args:
        findings: ``dict[id, Finding]`` que la màquina modifica (substitueix cada ``Finding``).
        audit: ``list[model.types.AuditEntry]`` on s'afegeix cada canvi (només d'afegir).
        clock: rellotge ISO 8601 (injectable als tests).
        version_of: versió calculada **actual** d'una troballa (p. ex.
            ``domain.report.version_fn(fingerprint)``). Per defecte, ``content_version(finding)``,
            que només mira el contingut de la ``Finding`` (frase, camps, evidència).
        records: ``dict[id, DecisionRecord]`` persistent entre crides (p. ex. un camp de la
            sessió). Si es dona, la màquina hi escriu cada decisió i **exigeix** que tota troballa
            decidida en tingui un de vigent per tancar l'informe (falla en tancat). Si és ``None``,
            es fa servir un diccionari intern i les troballes decidides sense registre (d'una
            altra instància) no bloquegen: només ho fan les que tenen un registre desfasat.

    Supòsits: ``findings`` té clau = ``Finding.id``. No escriu res al disc.
    """

    def __init__(self, findings: dict[str, Finding], audit: list[AuditEntry], *, clock: Clock = utc_now_iso,
                 version_of: Optional[VersionFn] = None, records: Optional[dict[str, DecisionRecord]] = None) -> None:
        if not isinstance(findings, dict):
            raise TypeError("findings ha de ser un dict[str, Finding]")
        for k, f in findings.items():
            if not isinstance(f, Finding):
                raise TypeError("findings ha de contenir Finding")
            if k != f.id:
                raise ValueError(f"la clau {k!r} no coincideix amb Finding.id={f.id!r}")
        if records is not None:
            if not isinstance(records, dict) or not all(isinstance(r, DecisionRecord) for r in records.values()):
                raise TypeError("records ha de ser un dict[str, DecisionRecord]")
            for k, r in records.items():
                if k != r.finding_id:
                    raise ValueError(f"la clau {k!r} no coincideix amb DecisionRecord.finding_id={r.finding_id!r}")
        if version_of is not None and not callable(version_of):
            raise TypeError("version_of ha de ser una funció Finding -> str")
        self._findings = findings
        self._audit = AuditLog(audit, clock=clock)
        self._version_of: VersionFn = version_of or content_version
        self._tracking = records is not None
        self._records: dict[str, DecisionRecord] = records if records is not None else {}

    # ------------------------------------------------------------------ consultes

    @property
    def findings(self) -> dict[str, Finding]:
        """Còpia superficial del diccionari de troballes."""
        return dict(self._findings)

    @property
    def audit(self) -> tuple[AuditEntry, ...]:
        return self._audit.entries

    @property
    def records(self) -> dict[str, DecisionRecord]:
        """Còpia dels registres de decisió vigents (``id`` → ``DecisionRecord``)."""
        return dict(self._records)

    def version(self, finding_id: str) -> str:
        """Versió calculada actual d'una troballa (``version_of``)."""
        return self._version_of(self._get(finding_id))

    def record_for(self, finding_id: str) -> Optional[DecisionRecord]:
        """Registre de la darrera decisió (``None`` si no n'hi ha o s'ha reobert)."""
        return self._records.get(finding_id)

    def decision_for(self, finding_id: str) -> Optional[ReviewDecision]:
        """Última decisió aplicada a una troballa (``None`` si no n'hi ha cap o s'ha reobert)."""
        r = self._records.get(finding_id)
        return r.decision if r is not None else None

    def pending(self) -> list[Finding]:
        """Troballes ``proposada`` i ``corregida`` (pendents de decisió o de recàlcul), per ``id``."""
        return [self._findings[k] for k in sorted(self._findings) if self._findings[k].estat in _PENDING]

    def stale(self) -> list[Finding]:
        """Troballes decidides la decisió de les quals ja no val per al contingut actual, per ``id``.

        Una decisió és desfasada si el seu registre té una versió diferent de ``version_of`` actual
        o un altre estat que la troballa. Amb ``records`` explícit (mode persistent), una troballa
        decidida **sense** registre també ho és.
        """
        out = []
        for k in sorted(self._findings):
            f = self._findings[k]
            if f.estat not in DECIDED:
                continue
            r = self._records.get(k)
            if r is None:
                if self._tracking:
                    out.append(f)
            elif r.estat != f.estat or r.versio != self._version_of(f):
                out.append(f)
        return out

    def blocking(self) -> list[str]:
        """``id`` ordenats de totes les troballes que impedeixen tancar l'informe."""
        return sorted({f.id for f in self.pending()} | {f.id for f in self.stale()})

    def can_close_report(self) -> bool:
        """``False`` si hi ha alguna troballa ``proposada``, ``corregida`` o amb decisió desfasada."""
        return not self.blocking()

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

    @staticmethod
    def _check_reason(motiu: str) -> None:
        if not isinstance(motiu, str) or not motiu.strip():
            raise InvalidTransition("cal el motiu de la transició (p. ex. quin recàlcul l'ha provocada)")

    def apply(self, decision: ReviewDecision, usuari: str) -> Finding:
        """Aplica una decisió, escriu una ``AuditEntry``, guarda el ``DecisionRecord`` i retorna la troballa.

        Raises:
            InvalidTransition: troballa desconeguda, usuari buit, decisió repetida sense canvi o
                decisió diferent de ``corregir`` sobre una troballa ``corregida`` (cal recalcular).
        """
        if not isinstance(decision, ReviewDecision):
            raise TypeError("decision ha de ser una ReviewDecision")
        self._check_user(usuari)
        current = self._get(decision.finding_id)
        target = TARGET_STATE[decision.decisio]
        if current.estat == "corregida" and target != "corregida":
            raise InvalidTransition(f"{current.id}: cal recalcular i reobrir la troballa corregida abans de decidir-la")
        if current.estat == target and decision.decisio != "corregir":
            raise InvalidTransition(f"{current.id}: ja és '{target}' (cap canvi)")
        versio = self._version_of(current)  # abans de canviar res: pot fallar (valor no finit)
        parts = [f"decisio={decision.decisio}"]
        if decision.motiu:
            parts.append(f"motiu={decision.motiu}")
        if decision.correccio is not None:
            parts.append(f"correccio={describe_correction(decision.correccio)}")
        parts.append(f"versio={versio[:12]}")
        updated = dataclasses.replace(current, estat=target)
        entry = self._audit.record(usuari, current.id, current.estat, target, "; ".join(parts))
        self._findings[current.id] = updated
        self._records[current.id] = DecisionRecord(current.id, decision, target, usuari, entry.moment, versio,
                                                   tuple(current.evidencia))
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
        self._records.pop(finding_id, None)
        return updated

    def reopen(self, finding_id: str, usuari: str, *, motiu: str) -> Finding:
        """Torna a ``proposada`` una troballa decidida (el metge reobre la revisió), amb auditoria.

        Per a una ``corregida``, fer servir ``reopen_after_recompute`` o ``reconcile``.

        Raises:
            InvalidTransition: troballa desconeguda, usuari o motiu buits, o la troballa no és
                ``acceptada``, ``rebutjada`` ni ``no_avaluable``.
        """
        self._check_user(usuari)
        self._check_reason(motiu)
        current = self._get(finding_id)
        if current.estat not in DECIDED:
            raise InvalidTransition(f"{finding_id}: només es reobre una troballa decidida (és '{current.estat}')")
        updated = dataclasses.replace(current, estat="proposada")
        self._audit.record(usuari, finding_id, current.estat, "proposada", f"reoberta: {motiu}")
        self._findings[finding_id] = updated
        self._records.pop(finding_id, None)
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

    def reconcile(self, computed: Iterable[Finding], usuari: str, *, motiu: str,
                  version_of: Optional[VersionFn] = None) -> ReconcileResult:
        """Concilia la revisió amb el conjunt de troballes d'un recàlcul (JR-12).

        Regles (per ``id``; ``v`` = ``version_of`` nou):

        - **Conservada**: troballa ``acceptada``/``rebutjada``/``no_avaluable`` amb un registre de
          decisió amb el mateix estat i ``registre.versio == v(nova)``. Sense registre: en mode
          persistent, es reobre; en mode intern, es conserva si ``v(actual) == v(nova)``. Una
          ``proposada`` amb ``v(actual) == v(nova)`` també es conserva. No s'audita res.
        - **Reoberta** (→ ``proposada``, auditada): decisió desfasada (versió diferent o sense
          registre en mode persistent) i tota troballa ``corregida`` (el recàlcul ja s'ha fet, D14).
          La troballa passa a ser la nova.
        - **Actualitzada**: era ``proposada`` i el contingut ha canviat (auditada, estat igual).
        - **Retirada**: el recàlcul ja no la proposa; s'esborra del diccionari amb una entrada
          d'auditoria (estat igual, ``detall`` «retirada»).
        - **Nova**: ``proposada``, auditada.

        És atòmica: si alguna entrada és invàlida (tipus, ``id`` repetit, estat diferent de
        ``proposada``, versió que no es pot calcular), no es canvia res.

        Args:
            computed: troballes del recàlcul (p. ex. ``findings_from_fingerprint(fp_nou)``).
            usuari: qui ha provocat el recàlcul (s'anota a l'auditoria).
            motiu: per què (p. ex. «ajust conjunt de la GMM després de corregir cuixa.sartori.D»).
            version_of: funció de versió lligada al resultat nou; a partir d'ara és la de la màquina.

        Returns:
            ``ReconcileResult``.
        """
        self._check_user(usuari)
        self._check_reason(motiu)
        if version_of is not None and not callable(version_of):
            raise TypeError("version_of ha de ser una funció Finding -> str")
        vfn: VersionFn = version_of or self._version_of
        new: dict[str, Finding] = {}
        for f in computed:
            if not isinstance(f, Finding):
                raise TypeError("computed ha de contenir Finding")
            if f.id in new:
                raise ValueError(f"troballa repetida al recàlcul: {f.id!r}")
            if f.estat != "proposada":
                raise InvalidTransition(f"{f.id}: una troballa recalculada ha de ser proposada")
            new[f.id] = f
        # 1 · Decidir (sense tocar res).
        kept: list[str] = []
        reopened: list[str] = []
        updated: list[str] = []
        retired: list[str] = []
        added: list[str] = []
        notes: dict[str, str] = {}
        new_versions = {k: vfn(f) for k, f in new.items()}
        for k in sorted(set(self._findings) | set(new)):
            cur, nf = self._findings.get(k), new.get(k)
            if nf is None:
                retired.append(k)
            elif cur is None:
                added.append(k)
            elif cur.estat == "corregida":
                reopened.append(k)
                notes[k] = "correcció recalculada"
            elif cur.estat == "proposada":
                (kept if vfn(cur) == new_versions[k] else updated).append(k)
            else:
                r = self._records.get(k)
                ref: Optional[str]
                if r is None:
                    ref, why = (None if self._tracking else vfn(cur)), "decisió sense versió registrada"
                elif r.estat != cur.estat:
                    ref, why = None, "registre de decisió inconsistent"
                else:
                    ref, why = r.versio, ""
                if ref is not None and ref == new_versions[k]:
                    kept.append(k)
                else:
                    reopened.append(k)
                    notes[k] = why or f"versió calculada diferent: {ref[:12] if ref else '-'} → {new_versions[k][:12]}"
        # 2 · Aplicar, amb una entrada d'auditoria per cada transició automàtica.
        for k in reopened:
            cur = self._findings[k]
            self._audit.record(usuari, k, cur.estat, "proposada", f"{AUTO}: reoberta pel recàlcul ({notes[k]}); {motiu}")
            self._findings[k] = new[k]
            self._records.pop(k, None)
        for k in updated:
            self._audit.record(usuari, k, "proposada", "proposada",
                               f"{AUTO}: contingut nou pel recàlcul; {motiu}; text nou: {new[k].afirmacio}")
            self._findings[k] = new[k]
        for k in retired:
            cur = self._findings[k]
            self._audit.record(usuari, k, cur.estat, cur.estat, f"{AUTO}: retirada, el recàlcul ja no la proposa; {motiu}")
            del self._findings[k]
            self._records.pop(k, None)
        for k in added:
            self._audit.record(usuari, k, "proposada", "proposada",
                               f"{AUTO}: nova pel recàlcul; {motiu}; text: {new[k].afirmacio}")
            self._findings[k] = new[k]
        self._version_of = vfn
        return ReconcileResult(tuple(kept), tuple(reopened), tuple(updated), tuple(retired), tuple(added))
