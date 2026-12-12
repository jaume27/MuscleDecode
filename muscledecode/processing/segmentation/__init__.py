"""R2 · Segmentació (secció 9.2 del document mestre).

De moment només hi ha ``ExpertImportSegmenter`` (importació de contorns experts, 11.1). Els
segmentadors automàtics (preentrenat, assistit, compartiments) depenen de la pregunta Q4.
"""

from .base import SegmentationError, SegmentationResult, Segmenter
from .edit import ContourEditError, apply_contour_correction, edit_contour
from .expert_import import FONTS_ACCEPTADES, ExpertImportSegmenter

__all__ = [
    "ContourEditError",
    "apply_contour_correction",
    "edit_contour",
    "ExpertImportSegmenter",
    "FONTS_ACCEPTADES",
    "SegmentationError",
    "SegmentationResult",
    "Segmenter",
]
