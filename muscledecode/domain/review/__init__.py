"""Revisió del metge (R4, secció 9.4; JR-4 i JR-12): màquina d'estats, auditoria i versió calculada
de cada decisió. Sense Qt ni disc."""

from .audit import AuditLog, describe_correction, utc_now_iso
from .state_machine import DECIDED, InvalidTransition, ReconcileResult, ReviewStateMachine, TARGET_STATE
from .versioning import DecisionRecord, VersionFn, canonical_json, content_version

__all__ = [
    "AuditLog", "DECIDED", "DecisionRecord", "InvalidTransition", "ReconcileResult", "ReviewStateMachine",
    "TARGET_STATE", "VersionFn", "canonical_json", "content_version", "describe_correction", "utc_now_iso",
]
