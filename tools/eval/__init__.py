"""Mètriques d'avaluació de MuscleDecode (R4, secció 9.4 i 12). Fora de l'app; només agregats.

Cap funció escriu al disc. Les mètriques per múscul o cas es queden en memòria; només s'exporten
agregats revisats i autoritzats (secció 12.3).
"""

from .aggregate import summarize_by_patient
from .grading import confusion_matrix, grade_agreement, mae_ordinal, weighted_kappa
from .ranking import conformal_metrics, rank_of, ranking_metrics
from .report_eval import report_metrics
from .segmentation import dice, hd95, surface_distances

__all__ = [
    "conformal_metrics", "confusion_matrix", "dice", "grade_agreement", "hd95", "mae_ordinal", "rank_of",
    "ranking_metrics", "report_metrics", "summarize_by_patient", "surface_distances", "weighted_kappa",
]
