"""Sessió de treball: tot l'estat d'un estudi obert, només en memòria (secció 9.1).

`clear()` es crida en tancar l'estudi: després no queda cap referència a imatges, màscares
ni resultats del cas dins de la sessió.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class AuditEntry:
    """Registre d'auditoria (sense dades del pacient: només pseudònims i accions)."""

    accio: str
    detall: str = ""
    usuari: Optional[str] = None          # com s'identifica el metge: PENDENT (9.1)


@dataclass
class Session:
    study: Any = None                                   # model.Study
    volumes: dict[str, Any] = field(default_factory=dict)      # series_uid → ImageVolume original
    derived: dict[str, Any] = field(default_factory=dict)      # p. ex. "fusio_T1" → ImageVolume
    masks: dict[str, Any] = field(default_factory=dict)        # id_regio → MuscleMask
    regions: dict[str, Any] = field(default_factory=dict)
    fingerprint: Optional[dict] = None
    findings: dict[str, Any] = field(default_factory=dict)
    audit: list[AuditEntry] = field(default_factory=list)
    # Ampliacions de R1 (traçabilitat de l'anàlisi)
    incidencies_lectura: list[Any] = field(default_factory=list)
    series_repetides: list[tuple[str, str]] = field(default_factory=list)
    fused: dict[str, Any] = field(default_factory=dict)        # seqüència → FusedVolume
    qc: Any = None                                      # processing.qc.QCReport
    analisi: list[dict] = field(default_factory=list)   # passos: {"pas", "estat", "detall"}

    @property
    def is_open(self) -> bool:
        return self.study is not None

    def clear(self) -> None:
        """Buida la sessió. Els contenidors es buiden in situ: qui en guardés una referència
        (una vista, un worker) tampoc no hi trobarà res."""
        for d in (self.volumes, self.derived, self.masks, self.regions, self.findings, self.fused):
            d.clear()
        for lst in (self.audit, self.incidencies_lectura, self.series_repetides, self.analisi):
            lst.clear()
        self.study = None
        self.fingerprint = None
        self.qc = None
