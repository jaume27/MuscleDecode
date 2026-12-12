"""Motor 2 i signes publicats (R4, secció 9.4). Capa ``domain``: no importa ``processing``."""

from .kb import Feature, KnowledgeBase
from .rules import Condition, RuleError, SignRule, load_default_rules, load_rules
from .scoring import ScoringPolicy, score_compatibility
from .signs import evaluate_signs

__all__ = [
    "Condition", "Feature", "KnowledgeBase", "RuleError", "ScoringPolicy", "SignRule", "evaluate_signs",
    "load_default_rules", "load_rules", "score_compatibility",
]
