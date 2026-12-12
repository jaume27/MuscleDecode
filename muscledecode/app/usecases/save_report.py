"""Desar l'informe final (JO-4): **l'única escriptura al disc** de l'aplicació (secció 13).

Condicions, totes alhora (si en falla una, no s'escriu res):

1. Hi ha un estudi obert i la revisió és completa (``BuildReport.can_close_report()``): cap troballa
   ``proposada`` ni ``corregida``.
2. L'exportació està permesa: estudis **sintètics** sempre; casos clínics només si l'organització
   ho ha autoritzat explícitament a la configuració (``informe.exportacio_autoritzada: true``).
3. El fitxer és on ha triat el metge (diàleg de la UI), amb extensió ``.pdf``, i la carpeta existeix.

El PDF arriba com a bytes ja fets en memòria (la UI el renderitza amb Qt: ``app`` no importa Qt).
A l'auditoria només hi va el nom del fitxer i la mida: mai la ruta, que pot portar noms de carpeta.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

from muscledecode.app.config import Config, ConfigError
from muscledecode.app.events import EventBus
from muscledecode.app.session import AuditEntry, Session
from muscledecode.app.usecases.build_report import BuildReport, ReportBlockedError
from muscledecode.app.usecases.apply_decision import pending_findings

__all__ = ["SaveFinalReport", "ExportNotAllowedError", "DEFAULTS_INFORME", "AUDIT_ACTION"]

AUDIT_ACTION = "desar_informe"
DEFAULTS_INFORME = {"exportacio_autoritzada": False}
"""Paràmetres per defecte de la secció ``informe`` de la configuració."""


class ExportNotAllowedError(PermissionError):
    """Exportació no autoritzada per a aquest estudi (cas clínic sense autorització)."""


class SaveFinalReport:
    def __init__(self, session: Session, bus: EventBus, config: Optional[Config] = None) -> None:
        self.session, self.bus, self.config = session, bus, config

    def export_allowed(self) -> bool:
        if self.session.sintetic:
            return True
        if self.config is None:
            return False
        try:
            sec = {**DEFAULTS_INFORME, **self.config.section("informe")}
        except ConfigError:
            return False
        return sec.get("exportacio_autoritzada") is True

    def blocking_reason(self) -> Optional[str]:
        """Per què no es pot desar ara (text per a la UI), o None si es pot."""
        s = self.session
        if not s.is_open:
            return "No hi ha cap estudi obert."
        if s.fingerprint is None:
            return "Cal analitzar l'estudi abans de fer l'informe."
        pend = pending_findings(s)
        if pend:
            return f"Falten {len(pend)} troballes per revisar (acceptar, rebutjar o marcar no avaluable)."
        if not BuildReport(s, self.bus).can_close_report():
            return "L'informe encara no es pot tancar: torna a analitzar i a revisar les troballes."
        if not self.export_allowed():
            return ("Exportació desactivada per als casos clínics: cal l'autorització de l'organització "
                    "(informe.exportacio_autoritzada a la configuració).")
        return None

    def execute(self, pdf: bytes, path: Union[str, Path]) -> Path:
        s = self.session
        if not s.is_open:
            raise ValueError("no hi ha cap estudi obert")
        if pending_findings(s) or not BuildReport(s, self.bus).can_close_report():
            raise ReportBlockedError([f.id for f in pending_findings(s)])
        if not self.export_allowed():
            raise ExportNotAllowedError("exportació no autoritzada per a aquest estudi")
        if not isinstance(pdf, (bytes, bytearray)) or not bytes(pdf[:5]) == b"%PDF-":
            raise ValueError("el contingut no és un PDF")
        dest = Path(path)
        if dest.suffix.lower() != ".pdf":
            raise ValueError("el fitxer ha de tenir l'extensió .pdf")
        if not dest.parent.is_dir():
            raise FileNotFoundError("la carpeta de destí no existeix")
        with open(dest, "wb") as fh:                         # única escriptura al disc (secció 13)
            fh.write(bytes(pdf))
        s.audit.append(AuditEntry(AUDIT_ACTION, f"{dest.name} ({len(pdf)} bytes)", usuari=s.usuari))
        return dest
