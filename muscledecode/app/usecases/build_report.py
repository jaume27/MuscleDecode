"""Construir l'informe revisat en memòria (flux 10.6, secció 9.4; JR-4).

``BuildReport`` comprova que la revisió és completa (``can_close_report()``), construeix l'informe
amb ``domain.report.build_report`` i el renderitza en memòria (text i/o HTML). **No escriu res al
disc**: desar l'informe final és ``SaveFinalReport`` (JO-4), que no és d'aquest cas d'ús.

Supòsits i decisions (vegeu ``docs/DECISIONS_R4.md``, JR-4):

- Llegeix ``Session.fingerprint`` i ``Session.findings`` i no els modifica.
- Falla en tancat, sense publicar ``ReportReady``:
  - sense estudi obert o sense fingerprint: ``ReportNotReadyError``;
  - si queda alguna troballa ``proposada`` o ``corregida`` (D14, D16): ``ReportBlockedError``
    (subclasse de ``ReportNotReadyError``) amb la llista ``pending``;
  - si les troballes no són exactament les del fingerprint actual (R4 de la revisió posterior) o
    l'informe no compleix el contracte: l'error del domini es propaga tal qual.
- Funciona igual amb el Motor 2 desactivat: no crida ``ComparePatterns`` ni el necessita. Les
  hipòtesis del Motor 2 només hi surten si ``app`` les ha posat a ``Session.findings`` i el metge
  les ha revisades.
- ``Session`` no té cap camp per a l'informe: el resultat es retorna (``BuiltReport``) i el guarda
  qui el mostra o el desa.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping, Optional, Sequence

from muscledecode.app.events import EventBus, ReportReady
from muscledecode.app.session import AuditEntry, Session, valida_usuari
from muscledecode.app.usecases.apply_decision import pending_findings
from muscledecode.domain.report import Report, ReportNotReadyError, build_report, findings_from_fingerprint, render_report
from muscledecode.domain.report.render import FORMATS

__all__ = ["BuildReport", "BuiltReport", "ReportBlockedError", "AUDIT_ACTION", "DEFAULT_FORMATS"]

AUDIT_ACTION = "informe"
"""Valor de ``AuditEntry.accio`` a ``Session.audit`` quan es construeix l'informe."""

DEFAULT_FORMATS: tuple[str, ...] = ("text", "html")
"""Formats provisionals de ``render_report`` (D17; el format final és JR-7, pendent dels mentors)."""


class ReportBlockedError(ReportNotReadyError):
    """L'informe no es pot tancar: queden troballes ``proposada`` o ``corregida``.

    Attributes:
        pending: ``id`` de les troballes pendents, ordenats.
    """

    def __init__(self, pending: Sequence[str]) -> None:
        self.pending: tuple[str, ...] = tuple(pending)
        super().__init__(f"no es pot tancar l'informe: {len(self.pending)} troballes pendents "
                         f"(proposada o corregida sense recalcular): {list(self.pending)}")


@dataclass(frozen=True)
class BuiltReport:
    """Informe construït i renderitzat en memòria.

    Attributes:
        report: informe estructurat (``domain.report.Report``), amb cada frase ancorada a un camp.
        rendered: ``format → bytes`` UTF-8, de només lectura, en l'ordre demanat.
    """

    report: Report
    rendered: Mapping[str, bytes]


def _check_formats(formats: Sequence[str]) -> tuple[str, ...]:
    out = tuple(formats)
    if not out:
        raise ValueError("cal com a mínim un format")
    bad = [f for f in out if f not in FORMATS]
    if bad:
        raise ValueError(f"formats no admesos {bad}; provisionals: {FORMATS}")
    if len(set(out)) != len(out):
        raise ValueError(f"formats repetits: {list(out)}")
    return out


class BuildReport:
    """Construeix i renderitza l'informe en memòria quan la revisió és completa.

    Args:
        session: sessió amb ``fingerprint`` i ``findings`` revisades.
        bus: bus d'esdeveniments; es publica ``ReportReady()`` només si l'informe s'ha construït.
        template: plantilla de text del paquet (``domain/report/templates``).
    """

    def __init__(self, session: Session, bus: EventBus, *, template: str = "informe.j2") -> None:
        self.session, self.bus = session, bus
        self.template = template

    def _reviewed_report(self) -> Report:
        s = self.session
        if not s.is_open:
            raise ReportNotReadyError("no hi ha cap estudi obert")
        if s.fingerprint is None:
            raise ReportNotReadyError("no hi ha fingerprint: cal executar l'anàlisi abans de l'informe")
        if s.fingerprint.get("estudi", {}).get("id_pseudonim") != s.study.id_pseudonim:
            raise ReportNotReadyError("el fingerprint no correspon a l'estudi obert")
        pend = pending_findings(s)
        if pend:
            raise ReportBlockedError([f.id for f in pend])
        report = build_report(s.fingerprint, list(s.findings.values()), self.template)
        # Una GMM conjunta pot canviar també el text de troballes que conserven l'identificador.
        for actual in findings_from_fingerprint(s.fingerprint):
            revisada = s.findings.get(actual.id)
            if revisada is None or revisada.afirmacio != actual.afirmacio:
                raise ReportNotReadyError(f"{actual.id}: el resultat ha canviat, cal tornar-lo a revisar")
        return report

    def can_close_report(self) -> bool:
        """Comprova la mateixa revisió que execute sense renderitzar ni generar cap esdeveniment."""
        try:
            self._reviewed_report()
        except ValueError:
            return False
        return True

    def execute(self, formats: Sequence[str] = DEFAULT_FORMATS, usuari: Optional[str] = None) -> BuiltReport:
        """Construeix l'informe i el renderitza en els ``formats`` demanats.

        Args:
            formats: subconjunt de ``("text", "html")``, sense repetir.
            usuari: identificador del metge per a l'auditoria (per defecte, el de la sessió).

        Returns:
            ``BuiltReport`` amb l'informe i els bytes de cada format. No s'escriu res al disc.

        Raises:
            ValueError: format desconegut, repetit o llista buida (abans de fer res).
            ReportBlockedError: queden troballes ``proposada`` o ``corregida``.
            ReportNotReadyError: sense estudi o sense fingerprint, o troballes que no corresponen
                al fingerprint actual.
            ReportContractError, FingerprintValidationError: errors del domini (no hi ha informe).
        """
        fmts = _check_formats(formats)
        s = self.session
        report = self._reviewed_report()
        if usuari is None:
            usuari = s.usuari
        if usuari is not None:
            usuari = valida_usuari(usuari)
        rendered = MappingProxyType({f: render_report(report, f) for f in fmts})
        n = sum(len(v) for v in report.seccions.values())
        s.audit.append(AuditEntry(AUDIT_ACTION, f"formats={','.join(fmts)}; plantilla={self.template}; "
                                                f"troballes={len(s.findings)}; frases={n}", usuari))
        self.bus.publish(ReportReady())
        return BuiltReport(report=report, rendered=rendered)
