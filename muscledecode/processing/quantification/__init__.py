"""Quantificació dins de cada màscara (R3 · Jaume). Secció 5.7–5.14 i 9.3 del document mestre."""
from .fat_t1 import (
    ABASTS, CLAUS, METODES, AjustT1, ResultatGreixT1, ajusta_gmm_t1, fat_t1, fat_t1_tots,
)
from .gmm1d import Gmm1D, ajusta_gmm1d

__all__ = ["ABASTS", "CLAUS", "METODES", "AjustT1", "ResultatGreixT1", "ajusta_gmm_t1", "fat_t1",
           "fat_t1_tots", "Gmm1D", "ajusta_gmm1d"]
