"""Lectura d'un fitxer DICOM en memòria (secció 9.1).

- Només lectura (`open(..., "rb")`); res s'escriu, ni caches ni temporals.
- Només les etiquetes de `anonymity.TAGS_TO_READ` (`specific_tags`): la resta no es descodifica.
- Píxels descodificats amb pydicom (+ pylibjpeg / pylibjpeg-libjpeg per a JPEG Lossless),
  amb RescaleSlope/Intercept aplicats, en `float32`.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import numpy as np

from muscledecode.io.anonymity import TAGS_TO_READ, safe_header

_DICM_OFFSET = 128
_DICM_MAGIC = b"DICM"
_NON_IMAGE_SOP_CLASSES = {
    "1.2.840.10008.1.3.10",  # Media Storage Directory (DICOMDIR)
}
_MONOCHROME = {"MONOCHROME1", "MONOCHROME2"}


class SliceReadError(Exception):
    """Un fitxer DICOM d'imatge que no es pot fer servir. `codi` identifica el motiu."""

    def __init__(self, codi: str, missatge: str) -> None:
        super().__init__(f"[{codi}] {missatge}")
        self.codi = codi


@dataclass(frozen=True)
class SliceRecord:
    """Un tall llegit. `series_key` és intern d'`io` (no surt mai del paquet)."""

    path: Path
    series_key: str
    header: dict[str, Any]
    pixels: Optional[np.ndarray]          # (files, columnes) float32 amb rescale; None si ha fallat
    error: Optional[SliceReadError] = None


def is_dicom_file(path: Path) -> bool:
    """Té el preàmbul DICOM («DICM» a l'octet 128). Només llegeix 132 octets."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(_DICM_OFFSET + len(_DICM_MAGIC))
    except OSError:
        return False
    return len(head) == _DICM_OFFSET + 4 and head[_DICM_OFFSET:] == _DICM_MAGIC


def _decode(ds: Any, header: dict[str, Any]) -> np.ndarray:
    spp = int(header.get("SamplesPerPixel", 1))
    photo = str(header.get("PhotometricInterpretation", "MONOCHROME2")).upper()
    if spp != 1 or photo not in _MONOCHROME:
        raise SliceReadError(
            "COLOR_NO_SUPORTAT",
            f"RM de magnitud d'un sol canal esperada; SamplesPerPixel={spp}, {photo}",
        )
    if int(header.get("NumberOfFrames", 1) or 1) > 1:
        raise SliceReadError("MULTIFRAME_NO_SUPORTAT", "objectes multifotograma (Enhanced MR) no suportats")
    if "PixelData" not in ds:
        raise SliceReadError("SENSE_PIXELS", "fitxer d'imatge sense PixelData")
    try:
        arr = ds.pixel_array  # pydicom ja aplica BitsStored i el signe
    except (NotImplementedError, RuntimeError) as exc:
        msg = str(exc)
        codi = "DESCODIFICADOR_ABSENT" if ("plugin" in msg.lower() or "decoder" in msg.lower()
                                            or "not available" in msg.lower()) else "FITXER_CORRUPTE"
        raise SliceReadError(codi, f"no s'han pogut descodificar els píxels ({type(exc).__name__})") from None
    except Exception as exc:  # dades truncades, mida incoherent…
        raise SliceReadError("FITXER_CORRUPTE", f"píxels il·legibles ({type(exc).__name__})") from None
    arr = np.asarray(arr)
    rows, cols = int(header.get("Rows", -1)), int(header.get("Columns", -1))
    if arr.ndim != 2 or arr.shape != (rows, cols):
        raise SliceReadError("FITXER_CORRUPTE", f"forma {arr.shape} incompatible amb Rows×Columns {rows}×{cols}")
    slope = float(header.get("RescaleSlope", 1.0))
    intercept = float(header.get("RescaleIntercept", 0.0))
    if not (np.isfinite(slope) and np.isfinite(intercept)) or slope == 0.0:
        raise SliceReadError("RESCALE_INVALID", "RescaleSlope/Intercept no vàlids")
    out = arr.astype(np.float32, copy=True)
    if slope != 1.0:
        out *= np.float32(slope)
    if intercept != 0.0:
        out += np.float32(intercept)
    return out


def read_slice(path: Path) -> Optional[SliceRecord]:
    """Llegeix un fitxer. `None` si no és una imatge DICOM (sense preàmbul, DICOMDIR…).

    Un fitxer d'imatge que falla (píxels corruptes, color…) torna un `SliceRecord` amb
    `error`, perquè la sèrie sencera es pugui descartar en lloc de quedar amb un forat.
    """
    if not is_dicom_file(path):
        return None
    import pydicom  # import tardà: `io` es pot importar sense pydicom (tests sense DICOM)
    from pydicom.errors import InvalidDicomError

    try:
        ds = pydicom.dcmread(str(path), specific_tags=list(TAGS_TO_READ))
    except (InvalidDicomError, EOFError, OSError, ValueError, KeyError, TypeError):
        return None
    header = safe_header(ds)
    if str(header.get("SOPClassUID", "")) in _NON_IMAGE_SOP_CLASSES:
        return None
    if "Rows" not in header or "Columns" not in header:
        return None  # informes estructurats, presentacions, etc.
    key = str(getattr(ds, "SeriesInstanceUID", "") or "")
    try:
        pixels = _decode(ds, header)
        return SliceRecord(path=path, series_key=key, header=header, pixels=pixels)
    except SliceReadError as err:
        return SliceRecord(path=path, series_key=key, header=header, pixels=None, error=err)
