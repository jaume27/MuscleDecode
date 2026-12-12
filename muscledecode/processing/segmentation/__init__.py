"""R2 · Segmentació (secció 9.2 del document mestre).

De moment només hi ha ``ExpertImportSegmenter`` (importació de contorns experts, 11.1). Els
segmentadors automàtics (preentrenat, assistit, compartiments) depenen de la pregunta Q4.
"""

from .base import SegmentationError, SegmentationResult, Segmenter
from .expert_import import FONTS_ACCEPTADES, ExpertImportSegmenter
from .references import DEFAULT_REFERENCE_PARAMS, REFERENCIES_REQUERIDES, referencies_automatiques

__all__ = [
    "DEFAULT_REFERENCE_PARAMS",
    "REFERENCIES_REQUERIDES",
    "referencies_automatiques",
    "ExpertImportSegmenter",
    "FONTS_ACCEPTADES",
    "SegmentationError",
    "SegmentationResult",
    "Segmenter",
]
