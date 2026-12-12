"""R2 · Preprocessament: fusió d'estacions, màscara de cos i pas de màscares entre geometries
(secció 9.2 del document mestre)."""

from .bias import body_mask
from .intensity import RelativeIntensityError, relative_intensity_t1, relative_intensity_t1_detallat
from .n4 import N4Error, bias_range, n4_bias_field, n4_correct
from .landmarks import Landmarks
from .registration import mask_to_geometry, resample_nearest
from .stations import FusedVolume, StationFusionError, fuse_stations

__all__ = [
    "FusedVolume",
    "N4Error",
    "Landmarks",
    "RelativeIntensityError",
    "StationFusionError",
    "bias_range",
    "body_mask",
    "fuse_stations",
    "mask_to_geometry",
    "relative_intensity_t1",
    "relative_intensity_t1_detallat",
    "n4_bias_field",
    "n4_correct",
    "resample_nearest",
]
