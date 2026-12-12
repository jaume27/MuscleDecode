"""Dades sintètiques amb veritat coneguda (R3). Només per a proves i imatges públiques."""
from .phantom import (
    FRACCIONS_DEFECTE, I_CORTICAL, I_FONS, I_GREIX, I_MUSCUL, LAYOUT_CUIXA, PATRONS, VERSIO,
    PhantomMuscle, default_thigh_muscles, local_to_ras, make_phantom, thigh_centre_mm,
)

__all__ = [
    "FRACCIONS_DEFECTE", "I_CORTICAL", "I_FONS", "I_GREIX", "I_MUSCUL", "LAYOUT_CUIXA", "PATRONS",
    "VERSIO", "PhantomMuscle", "default_thigh_muscles", "local_to_ras", "make_phantom", "thigh_centre_mm",
]
