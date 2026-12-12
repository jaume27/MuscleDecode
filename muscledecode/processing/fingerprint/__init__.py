"""Construcció del Muscle Fingerprint (R4, secció 9.4). Capa ``processing``: no importa ``domain``."""

from .builder import (
    CAPACITATS,
    FingerprintBuildError,
    attach_signs,
    build_fingerprint,
    build_fingerprint_expert,
)

__all__ = ["CAPACITATS", "FingerprintBuildError", "attach_signs", "build_fingerprint", "build_fingerprint_expert"]
