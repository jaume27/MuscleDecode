"""Sessió de treball: tot l'estat d'un estudi obert, només en memòria (secció 9.1).

`clear()` es crida en tancar l'estudi: després no queda cap referència a imatges, màscares
ni resultats del cas dins de la sessió.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from muscledecode.app.usecases.segment_thighs import ThighPreview


_USUARI = re.compile(r"^[A-Za-z0-9._-]{1,32}$")


def valida_usuari(text: str) -> str:
    """JO-7: identificador curt del metge (inicials o pseudònim, sense espais). PROVISIONAL (RV5).

    Sense espais per no convidar a escriure-hi el nom complet: l'auditoria no ha de guardar dades
    personals innecessàries.
    """
    t = (text or "").strip()
    if not _USUARI.match(t):
        raise ValueError("l'usuari ha de tenir 1–32 caràcters: lletres, xifres, «.», «_» o «-», sense espais")
    return t


@dataclass
class AuditEntry:
    """Registre d'auditoria (sense dades del pacient: només pseudònims i accions)."""

    accio: str
    detall: str = ""
    usuari: Optional[str] = None          # JO-7: Session.usuari (PROVISIONAL fins a la decisió RV5)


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
    # JO-7 (PROVISIONAL, RV5): identificador del metge a la sessió (inicials o un pseudònim, mai el nom
    # complet). Es conserva en tancar l'estudi: és de qui treballa, no del cas.
    usuari: Optional[str] = None

    sintetic: bool = False
    decisions: dict[str, Any] = field(default_factory=dict)  # DecisionRecord per versió de troballa
    compartiments: Optional[ThighPreview] = None  # separat dels contorns experts
    # Ronda 2 (JO-11/12/14): versions anteriors per desfer, decisions per regió i revisió de dades (C4)
    compartiments_historial: list = field(default_factory=list)
    compartiments_decisions: dict = field(default_factory=dict)
    compartiments_rev: int = 0
    # Interfície simple: probabilitat de greix per vòxel de cada múscul (ResultatGreixT1), per al heatmap
    mapes_greix: dict = field(default_factory=dict)
    # PO-14: d'on surten els contorns per múscul si l'estudi no en porta d'experts.
    # "expert" (per defecte) o "musclemap" (el metge ho ha demanat amb «Segmentar músculs»).
    font_contorns: str = "expert"

    def reset_compartiments(self) -> None:
        """Invalida contorns, mesures i decisions de compartiments: cap resposta antiga no hi torna."""
        self.compartiments = None
        self.compartiments_historial.clear()
        self.compartiments_decisions.clear()
        self.compartiments_rev += 1

    @property
    def is_open(self) -> bool:
        return self.study is not None

    def reset_analysis(self) -> None:
        """Descarta tots els resultats d'una anàlisi anterior abans de començar (JO-8)."""
        self.reset_compartiments()
        self.analisi.clear()
        self.fused.clear()
        self.derived.clear()
        self.regions.clear()
        self.mapes_greix.clear()
        self.findings.clear()
        self.decisions.clear()
        self.referencies.clear()
        self.qc = None
        self.fingerprint = None
        self.resultat = None
        self.masks.clear()
        self.masks.update(self.anotacions)      # els contorns d'entrada, tal com s'han llegit

    def clear(self) -> None:
        """Buida la sessió. Els contenidors es buiden in situ: qui en guardés una referència
        (una vista, un worker) tampoc no hi trobarà res."""
        for d in (self.volumes, self.derived, self.masks, self.regions, self.mapes_greix, self.findings, self.fused,
                  self.anotacions, self.referencies_expertes, self.referencies):
            d.clear()
        for lst in (self.audit, self.incidencies_lectura, self.series_repetides, self.analisi):
            lst.clear()
        self.reset_compartiments()
        self.study = None
        self.sintetic = False
        self.font_contorns = "expert"
        self.decisions.clear()
        self.fingerprint = None
        self.qc = None
        self.geometria_referencies = None
        self.resultat = None
