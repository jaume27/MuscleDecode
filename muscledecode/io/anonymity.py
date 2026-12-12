"""Llista blanca d'etiquetes DICOM (secció 9.1 «Anonimització», incidències de 13.4).

Principi: només es llegeix el que és a la llista. `reader.read_slice` passa aquestes paraules
clau a `pydicom.dcmread(specific_tags=...)`, de manera que la resta d'elements (nom, ID,
*Other Patient IDs*, dates, metges, centre, pes, alçada…) **no arriben mai a memòria com a
elements**: no es poden mostrar, registrar ni filtrar per error.

Afegir una etiqueta a la llista és una decisió de seguretat: cal justificar-ne l'ús.
"""
from __future__ import annotations

from typing import Any, Mapping

# Etiquetes de la capçalera que l'app pot conèixer, amb el motiu.
HEADER_WHITELIST: tuple[str, ...] = (
    # Tipus d'objecte (descartar DICOMDIR, informes, etc.)
    "SOPClassUID", "Modality",
    # Classificació de seqüència [PS 2.1]
    "ImageType", "SeriesDescription", "ScanningSequence", "SequenceVariant",
    "RepetitionTime", "EchoTime", "InversionTime", "EchoNumbers", "DiffusionBValue",
    # Metadades obligatòries per sèrie [PS]
    "Manufacturer", "MagneticFieldStrength", "SliceThickness", "SpacingBetweenSlices",
    "PixelSpacing", "ImagePositionPatient", "ImageOrientationPatient", "PatientPosition",
    "RescaleSlope", "RescaleIntercept",
    # Edat (Study.edat_anys, pediatria 3.9)
    "PatientAge",
    # Mòdul de píxel (necessari per descodificar)
    "Rows", "Columns", "SamplesPerPixel", "PhotometricInterpretation", "BitsAllocated",
    "BitsStored", "HighBit", "PixelRepresentation", "NumberOfFrames", "PlanarConfiguration",
)

# Es llegeix només per agrupar talls (secció 9.1). Mai surt d'`io`: les sèries
# reben un pseudònim (`SeriesInfo.series_uid`).
GROUPING_TAGS: tuple[str, ...] = ("SeriesInstanceUID",)

PIXEL_TAGS: tuple[str, ...] = ("PixelData",)

TAGS_TO_READ: tuple[str, ...] = HEADER_WHITELIST + GROUPING_TAGS + PIXEL_TAGS

# Camps que el codi no ha de llegir, mostrar ni registrar (13.4). Només per als tests:
# cap d'aquests pot ser a la llista blanca.
FORBIDDEN_EXAMPLES: tuple[str, ...] = (
    "PatientName", "PatientID", "OtherPatientIDs", "OtherPatientIDsSequence", "PatientBirthDate",
    "StudyDate", "SeriesDate", "AcquisitionDate", "ContentDate", "StudyTime", "AccessionNumber",
    "StudyID", "RequestedProcedureID", "PerformedProcedureStepID", "ReferringPhysicianName",
    "PerformingPhysicianName", "NameOfPhysiciansReadingStudy", "OperatorsName",
    "InstitutionName", "InstitutionAddress", "PatientWeight", "PatientSize", "StudyInstanceUID",
)


def _plain(value: Any) -> Any:
    """Converteix valors de pydicom (MultiValue, DSfloat, IS…) a tipus de Python."""
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        return None  # cap valor binari a la capçalera segura
    if isinstance(value, str):
        return value.strip()
    if hasattr(value, "__iter__"):
        return [_plain(v) for v in value]
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
    return str(value).strip()


def safe_header(ds: Any) -> dict[str, Any]:
    """Capçalera filtrada: només les etiquetes de `HEADER_WHITELIST`, amb valors de Python.

    Accepta un `pydicom.Dataset` o qualsevol objecte amb atributs per paraula clau
    (també un `Mapping`). Les etiquetes absents o buides no hi són.
    """
    out: dict[str, Any] = {}
    for kw in HEADER_WHITELIST:
        if isinstance(ds, Mapping):
            raw = ds.get(kw)
        else:
            raw = getattr(ds, kw, None) if (not hasattr(ds, "__contains__") or kw in ds) else None
        val = _plain(raw)
        if val is None or val == "" or val == []:
            continue
        out[kw] = val
    return out
