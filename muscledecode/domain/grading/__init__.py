"""Escales clíniques derivades de les mesures (R3 · Jaume). Secció 3.8 i 9.3 del document mestre.

Capa `domain`: només importa `muscledecode.model` (no importa `processing`). `app` hi passa les
mesures que ha calculat la quantificació (contracte H2 de `docs/tasques_equip.md`).
"""
from .mercuri import ESCALA_MERCURI, escales_t1, mercuri
from .thresholds import POLITIQUES, REFERENCIES, Thresholds

__all__ = ["ESCALA_MERCURI", "POLITIQUES", "REFERENCIES", "Thresholds", "escales_t1", "mercuri"]
