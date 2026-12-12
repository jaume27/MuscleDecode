"""R2 · Segmentació (secció 9.2 del document mestre).

``ExpertImportSegmenter`` (importació de contorns experts, 11.1) i ``CompartmentSegmenter`` (pla B
clàssic per compartiments de cuixa, PO-5). Els segmentadors preentrenat i assistit depenen de Q4.
"""

from .base import SegmentationError, SegmentationResult, Segmenter
from .compartments import COMPARTIMENTS_CUIXA, DEFAULT_COMPARTMENT_PARAMS, CompartmentSegmenter
from .confidence import LLINDAR_REVISIO, plausibilitat_mascara, requereix_revisio, segmentation_confidence
from .correction import CorrectionResult, aplica_correccio, es_autointersecat
from .muscle_reference import compara_mascares, hd95_mm
from .musclemap import MuscleMapInferencia, crea_segmentador_musclemap, taules_musclemap
from .pretrained import METADADES_OBLIGATORIES, LabelMapSegmenter
from .edit import ContourEditError, apply_contour_correction, edit_contour
from .interval import afi_retall, reinsereix_resultat, retalla_interval
from .localization import DEFAULT_LOCALIZATION_PARAMS, LocalitzacioCuixa, compara_amb_manual, localitza_cuixa
from .stations_support import SuportEstacio, suport_estacio
from .expert_import import FONTS_ACCEPTADES, ExpertImportSegmenter
from .references import DEFAULT_REFERENCE_PARAMS, REFERENCIES_REQUERIDES, referencies_automatiques

__all__ = [
    "MuscleMapInferencia",
    "crea_segmentador_musclemap",
    "taules_musclemap",
    "LabelMapSegmenter",
    "METADADES_OBLIGATORIES",
    "compara_mascares",
    "hd95_mm",
    "CorrectionResult",
    "aplica_correccio",
    "es_autointersecat",
    "SuportEstacio",
    "suport_estacio",
    "DEFAULT_LOCALIZATION_PARAMS",
    "LocalitzacioCuixa",
    "compara_amb_manual",
    "localitza_cuixa",
    "afi_retall",
    "reinsereix_resultat",
    "retalla_interval",
    "COMPARTIMENTS_CUIXA",
    "CompartmentSegmenter",
    "DEFAULT_COMPARTMENT_PARAMS",
    "LLINDAR_REVISIO",
    "plausibilitat_mascara",
    "requereix_revisio",
    "segmentation_confidence",
    "DEFAULT_REFERENCE_PARAMS",
    "REFERENCIES_REQUERIDES",
    "referencies_automatiques",
    "ContourEditError",
    "apply_contour_correction",
    "edit_contour",
    "ExpertImportSegmenter",
    "FONTS_ACCEPTADES",
    "SegmentationError",
    "SegmentationResult",
    "Segmenter",
]
