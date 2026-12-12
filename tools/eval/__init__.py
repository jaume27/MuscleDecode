"""Mètriques d'avaluació de MuscleDecode (R4, secció 9.4 i 12). Fora de l'app; només agregats.

Cap funció escriu al disc. Les mètriques per múscul o cas es queden en memòria; només s'exporten
agregats revisats i autoritzats (secció 12.3).
"""

from .grading import confusion_matrix, grade_agreement, mae_ordinal, weighted_kappa
from .segmentation import dice, hd95, surface_distances

__all__ = ["confusion_matrix", "dice", "grade_agreement", "hd95", "mae_ordinal", "surface_distances", "weighted_kappa"]
