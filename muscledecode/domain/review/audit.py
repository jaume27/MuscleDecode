"""Registre d'auditoria de la revisió (secció 9.4, [AQ]): qui, quan i què canvia.

El registre és una llista d'``AuditEntry`` en memòria, **només d'afegir**: no s'esborra ni es
reescriu cap entrada. No s'escriu al disc; si cal conservar-lo, el desa ``app`` amb l'informe final.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Optional

from muscledecode.model.types import AuditEntry, EstatTroballa

__all__ = ["AuditLog", "Clock", "utc_now_iso", "describe_correction"]

Clock = Callable[[], str]

_MAX_SCALAR_ITEMS = 8


def utc_now_iso() -> str:
    """Moment actual en ISO 8601 (UTC, segons)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _summary(value: Any) -> str:
    if isinstance(value, Mapping):
        return "{" + ", ".join(f"{k}: {_summary(v)}" for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))) + "}"
    if isinstance(value, (list, tuple)):
        if len(value) <= _MAX_SCALAR_ITEMS and all(isinstance(v, (int, float, str, bool)) or v is None for v in value):
            return "[" + ", ".join(repr(v) for v in value) + "]"
        return f"<{len(value)} elements>"  # p. ex. un polígon: no es copia a l'auditoria
    if hasattr(value, "shape"):
        return f"<array {tuple(getattr(value, 'shape'))}>"
    return repr(value)


def describe_correction(correccio: Optional[Mapping[str, Any]]) -> Optional[str]:
    """Resum curt i determinista d'una correcció per a l'auditoria.

    Els valors escalars (un grau nou) es copien; les llistes llargues i els arrays (un contorn)
    només es resumeixen amb la mida: l'auditoria no guarda dades d'imatge.
    """
    if correccio is None:
        return None
    return _summary(correccio)


class AuditLog:
    """Envolcall d'una ``list[model.types.AuditEntry]`` compartida.

    No és ``Session.audit``: aquesta llista és de ``app.session.AuditEntry`` (``accio``, ``detall``,
    ``usuari``) i ``AuditLog`` la rebutja (``TypeError``). ``ApplyDecision`` dona a la màquina una
    llista temporal i en copia les entrades a ``Session.audit`` (U3 de JR-4).
    """

    def __init__(self, entries: Optional[list[AuditEntry]] = None, *, clock: Clock = utc_now_iso) -> None:
        if entries is None:
            entries = []
        if not isinstance(entries, list) or not all(isinstance(e, AuditEntry) for e in entries):
            raise TypeError("el registre d'auditoria ha de ser una list[AuditEntry]")
        self._entries = entries
        self._clock = clock

    def record(self, usuari: str, finding_id: str, abans: EstatTroballa, despres: EstatTroballa,
               detall: Optional[str] = None) -> AuditEntry:
        """Afegeix una entrada (valida l'usuari i els estats a ``AuditEntry``)."""
        entry = AuditEntry(moment=self._clock(), usuari=usuari, finding_id=finding_id,
                           abans=abans, despres=despres, detall=detall)
        self._entries.append(entry)
        return entry

    @property
    def entries(self) -> tuple[AuditEntry, ...]:
        return tuple(self._entries)

    def for_finding(self, finding_id: str) -> list[AuditEntry]:
        return [e for e in self._entries if e.finding_id == finding_id]

    def to_dicts(self) -> list[dict[str, Any]]:
        return [{"moment": e.moment, "usuari": e.usuari, "finding_id": e.finding_id, "abans": e.abans,
                 "despres": e.despres, "detall": e.detall} for e in self._entries]

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterable[AuditEntry]:  # type: ignore[override]
        return iter(tuple(self._entries))
