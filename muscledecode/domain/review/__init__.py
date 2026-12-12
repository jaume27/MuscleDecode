"""Revisió del metge (R4, secció 9.4): màquina d'estats i auditoria. Sense Qt ni disc."""

from .audit import AuditLog, describe_correction, utc_now_iso
from .state_machine import InvalidTransition, ReviewStateMachine, TARGET_STATE

__all__ = ["AuditLog", "InvalidTransition", "ReviewStateMachine", "TARGET_STATE", "describe_correction", "utc_now_iso"]
