"""R2 · Preprocessament: fusió d'estacions i màscara de cos (secció 9.2 del document mestre)."""

from .bias import body_mask
from .stations import FusedVolume, StationFusionError, fuse_stations

__all__ = ["FusedVolume", "StationFusionError", "body_mask", "fuse_stations"]
