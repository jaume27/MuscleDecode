"""Motor 2: compatibilitat radiològica amb patrons publicats (secció 6.4, 9.4; JR-4).

**Desactivat per defecte.** El Motor 2 és una extensió exploratòria que només es pot mostrar si
els mentors l'aproven (JR-5, bloquejat). Aquest cas d'ús només embolcalla
``domain.knowledge.score_compatibility``; no afegeix cap regla, pes, llindar ni base de
coneixement. No importa Qt i no escriu res al disc.

Supòsits i decisions (vegeu ``docs/DECISIONS_R4.md``, JR-4):

- ``enabled=False`` (per defecte): ``execute()`` retorna ``None`` sense mirar la sessió, sense
  cridar el domini, sense auditoria i sense esdeveniments. La revisió (``ApplyDecision``) i
  l'informe (``BuildReport``) no en depenen mai.
- ``enabled=True`` exigeix una ``KnowledgeBase`` explícita (no n'hi ha cap de real al repositori).
  Sense ``ScoringPolicy`` (``cobertura_minima`` i ``limit_pes_grup`` no tenen valor a cap font),
  el domini fa abstenir totes les hipòtesis; el cas d'ús no en posa cap per defecte.
- Retorna una ``Suggestion`` amb els ``DiseaseScore`` (rànquing 0–100, mai una probabilitat) i
  **no modifica** ``Session.findings``: convertir-la en troballes (``findings_from_fingerprint(fp,
  [suggestion])``) és una decisió d'``app`` (JO-1) un cop aprovat el Motor 2. Les hipòtesis
  abstingudes no generen cap troballa.
- ``Session`` no té cap camp per a la suggeriment: es retorna i el guarda qui la mostra.
"""
from __future__ import annotations

from typing import Optional

from muscledecode.app.events import EventBus
from muscledecode.app.session import AuditEntry, Session
from muscledecode.domain.knowledge import KnowledgeBase, ScoringPolicy, score_compatibility
from muscledecode.domain.knowledge.scoring import Pesos
from muscledecode.model.types import Suggestion

__all__ = ["ComparePatterns", "PatternsError", "AUDIT_ACTION", "SUGGESTION_TEXT"]

AUDIT_ACTION = "motor2"
"""Valor de ``AuditEntry.accio`` a ``Session.audit`` quan el Motor 2 (activat) puntua l'estudi."""

SUGGESTION_TEXT = ("Rànquing exploratori de compatibilitat radiològica amb patrons publicats (Motor 2): "
                   "no és una probabilitat diagnòstica.")
"""Text fix de la ``Suggestion`` (no porta cap xifra ni cap afirmació clínica)."""


class PatternsError(RuntimeError):
    """El Motor 2 activat no es pot executar (cap estudi obert o cap fingerprint)."""


class ComparePatterns:
    """Embolcall del Motor 2, desactivat per defecte.

    Args:
        session: sessió amb ``fingerprint`` (només es llegeix).
        bus: bus d'esdeveniments (no es publica res: no hi ha cap esdeveniment del Motor 2).
        kb: base de coneixement; obligatòria si ``enabled``.
        enabled: ``False`` per defecte (JR-5 pendent de l'aprovació del mentor).
        pesos: mode de pes de ``score_compatibility`` (``"iguals"`` per defecte, el baseline).
        policy: ``ScoringPolicy``; ``None`` fa que totes les hipòtesis s'abstinguin.

    Raises:
        ValueError: ``enabled`` sense ``kb``.
        TypeError: ``kb`` o ``policy`` d'un tipus incorrecte.
    """

    def __init__(self, session: Session, bus: EventBus, kb: Optional[KnowledgeBase] = None, *,
                 enabled: bool = False, pesos: Pesos = "iguals", policy: Optional[ScoringPolicy] = None) -> None:
        if not isinstance(enabled, bool):
            raise TypeError("enabled ha de ser un booleà")
        if enabled and kb is None:
            raise ValueError("Motor 2 activat sense base de coneixement: no se n'inventa cap")
        if kb is not None and not isinstance(kb, KnowledgeBase):
            raise TypeError("kb ha de ser una KnowledgeBase")
        if policy is not None and not isinstance(policy, ScoringPolicy):
            raise TypeError("policy ha de ser una ScoringPolicy")
        self.session, self.bus = session, bus
        self.kb, self.enabled, self.pesos, self.policy = kb, enabled, pesos, policy

    def for_review(self, *, approved_version: Optional[str] = None) -> Optional[Suggestion]:
        """JR-16. Únic punt de presentació. L'aprovació és externa i no té valor per defecte.

        execute() conserva els resultats experimentals, incloses les abstencions, per a
        l'avaluació. No es passen automàticament a les troballes ni a l'informe.
        """
        if (not self.enabled or self.kb is None or self.policy is None or not approved_version
                or approved_version != self.kb.versio or self.session.sintetic):
            return None
        if not self.kb.features or any(
            f.evidence_status != "verificat" or not f.font.strip() or not f.cohort.strip()
            or f.font.casefold().startswith("perfil fictici") for f in self.kb.features
        ):
            return None
        suggestion = self.execute()
        if suggestion is None:
            return None
        scored = [s for s in suggestion.scores if not s.abstencio and s.S is not None and s.cobertura > 0]
        if not scored:
            return None
        return Suggestion(suggestion.text, suggestion.referencies, scored)

    def execute(self) -> Optional[Suggestion]:
        """Puntua el fingerprint de la sessió amb cada hipòtesi de la base.

        Returns:
            ``None`` si el Motor 2 està desactivat. Si no, una ``Suggestion`` amb els
            ``DiseaseScore`` ordenats (puntuats i després abstencions) i les fonts de la base.

        Raises:
            PatternsError: (només activat) cap estudi obert o cap fingerprint.
        """
        if not self.enabled:
            return None
        s = self.session
        if not s.is_open:
            raise PatternsError("no hi ha cap estudi obert")
        if s.fingerprint is None:
            raise PatternsError("no hi ha fingerprint: cal executar l'anàlisi abans del Motor 2")
        assert self.kb is not None  # garantit pel constructor
        scores = score_compatibility(s.fingerprint, self.kb, self.pesos, policy=self.policy)
        fonts = sorted({f.font for f in self.kb.features})
        n_abst = sum(1 for sc in scores if sc.abstencio)
        s.audit.append(AuditEntry(AUDIT_ACTION, f"kb={self.kb.versio}; pesos={self.pesos}; "
                                                f"politica={'si' if self.policy else 'no'}; "
                                                f"puntuades={len(scores) - n_abst}; abstencions={n_abst}", usuari=s.usuari))
        return Suggestion(SUGGESTION_TEXT, fonts, scores)
