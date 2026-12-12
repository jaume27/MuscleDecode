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
    masks: dict[str, Any] = field(default_factory=dict)        # id_regio → MuscleMask (a la graella del T1 fusionat després d'analitzar)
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
    # Entrades de la segmentació (JO-1): contorns i referències tal com arriben de la font
    anotacions: dict[str, Any] = field(default_factory=dict)            # id_regio → MuscleMask original
    referencies_expertes: dict[str, Any] = field(default_factory=dict)  # nom → màscara bool (fantoma o expert)
    geometria_referencies: Any = None                                   # model.Geometry de les referències
    referencies: dict[str, Any] = field(default_factory=dict)           # SegmentationResult.referencies
    resultat: Optional[dict] = None     # estat final de l'anàlisi (JO-8): {"estat", "pas", "motiu"}

    @property
    def is_open(self) -> bool:
        return self.study is not None

    def clear(self) -> None:
        """Buida la sessió. Els contenidors es buiden in situ: qui en guardés una referència
        (una vista, un worker) tampoc no hi trobarà res."""
        for d in (self.volumes, self.derived, self.masks, self.regions, self.findings, self.fused,
                  self.anotacions, self.referencies_expertes, self.referencies):
            d.clear()
        for lst in (self.audit, self.incidencies_lectura, self.series_repetides, self.analisi):
            lst.clear()
        self.study = None
        self.fingerprint = None
        self.qc = None
        self.geometria_referencies = None
        self.resultat = None
