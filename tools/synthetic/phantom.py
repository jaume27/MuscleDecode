"""Accés al mateix generador de fantomes que utilitza la demo."""

from muscledecode.io.sources.phantom import (
    ANGLE_ESTRIES_GRAUS, CENTRE_CUIXA_X_MM, CORTICAL_GRUIX_MM, CUIXA_SEMIEIXOS_MM,
    FEMUR_CENTRE_LOCAL, FEMUR_RADI_MM, FRACCIONS_DEFECTE, GRA_HOMOGENI_MM, GRUIX_SUBCUTANI_MM,
    I_CORTICAL, I_FONS, I_GREIX, I_MUSCUL, LAYOUT_CUIXA, PATRONS, PERIODE_ESTRIES_MM,
    TIPUS_BIAIX, VERSIO, Patro, PhantomMuscle, default_thigh_muscles, local_to_ras,
    make_phantom, thigh_centre_mm,
)

__all__ = [
    "ANGLE_ESTRIES_GRAUS", "CENTRE_CUIXA_X_MM", "CORTICAL_GRUIX_MM", "CUIXA_SEMIEIXOS_MM",
    "FEMUR_CENTRE_LOCAL", "FEMUR_RADI_MM", "FRACCIONS_DEFECTE", "GRA_HOMOGENI_MM", "GRUIX_SUBCUTANI_MM",
    "I_CORTICAL", "I_FONS", "I_GREIX", "I_MUSCUL", "LAYOUT_CUIXA", "PATRONS", "PERIODE_ESTRIES_MM",
    "TIPUS_BIAIX", "VERSIO", "Patro", "PhantomMuscle", "default_thigh_muscles", "local_to_ras",
    "make_phantom", "thigh_centre_mm",
]
