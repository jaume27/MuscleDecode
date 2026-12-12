"""Motor 2 i signes publicats (R4, secció 9.4). Capa ``domain``: no importa ``processing``."""

from .rules import Condition, RuleError, SignRule, load_default_rules, load_rules
from .signs import evaluate_signs

__all__ = ["Condition", "RuleError", "SignRule", "evaluate_signs", "load_default_rules", "load_rules"]
