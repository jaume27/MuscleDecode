"""Fàbrica de DICOM **sintètics** per als tests d'`io` (cap dada clínica).

Escriu sèries MR (Explicit VR Little Endian, RLE Lossless o JPEG Lossless SV1) a una carpeta
temporal de pytest a partir d'arrays, normalment els fantomes de R3 (`tools/synthetic`).
Cada fitxer porta camps identificatius falsos amb el prefix `SECRET` perquè els tests
comprovin que no arriben mai a l'app.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.encaps import encapsulate
from pydicom.uid import (
    ExplicitVRLittleEndian,
    JPEGLosslessSV1,
    MRImageStorage,
    RLELossless,
    generate_uid,
)

# Valors identificatius falsos: cap pot aparèixer enlloc del resultat de `read_study`.
SECRETS = {
    "PatientName": "SECRET^PACIENT",
    "PatientID": "SECRET_ID_123",
    "OtherPatientIDs": "SECRET_OTHER_456",
    "PatientBirthDate": "20150101",
    "StudyDate": "20261201",
    "SeriesDate": "20261201",
    "AccessionNumber": "SECRET_ACC",
    "StudyID": "SECRET_STUDY",
    "RequestedProcedureID": "SECRET_PROC",
    "ReferringPhysicianName": "SECRET^DOCTOR",
    "PerformingPhysicianName": "SECRET^RADIOLEG",
    "OperatorsName": "SECRET^OPERADOR",
    "InstitutionName": "SECRET_HOSPITAL",
    "InstitutionAddress": "SECRET_ADRECA",
    "PatientWeight": "23.5",
    "PatientSize": "1.21",
}
SECRET_MARKERS = ("SECRET", "20150101", "20261201")


@dataclass
class SeriesSpec:
    """Paràmetres d'una sèrie sintètica. `data` és (talls, files, columnes) en l'ordre en què
    els talls avancen `step_mm` al llarg de la normal fila × columna (pot ser negatiu)."""

    data: np.ndarray
    pixel_spacing: tuple[float, float] = (1.0, 1.0)      # (entre files, entre columnes)
    step_mm: float = 8.4
    iop: tuple[float, ...] = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
    centre_lps: tuple[float, float, float] = (0.0, 0.0, 0.0)   # centre de la imatge del tall 0
    description: str = "t1_tse_tra"
    tr: Optional[float] = 550.0
    te: Optional[float] = 12.0
    ti: Optional[float] = None
    scanning: Optional[str] = "SE"
    image_type: Sequence[str] = ("ORIGINAL", "PRIMARY", "M", "ND")
    patient_position: Optional[str] = "FFS"
    transfer: str = "explicit"                           # explicit | rle | jpegll
    rescale: tuple[float, float] = (1.0, 0.0)
    bits_stored: int = 12
    signed: bool = False
    age: Optional[str] = "007Y"
    manufacturer: str = "SYNTH"
    field_t: float = 1.5
    slice_thickness: Optional[float] = None              # None → |step|
    series_uid: Optional[str] = None
    extra: Optional[dict] = None


def jpeg_lossless_encode(img: np.ndarray, precision: int) -> bytes:
    """Codificador JPEG Lossless (ITU T.81 annex H, SOF3, predictor 1, Pt=0), vectoritzat.

    Taula de Huffman trivial (17 categories de 5 bits): poc eficient però vàlida, suficient
    per comprovar que el descodificador real (pylibjpeg-libjpeg) llegeix les nostres dades.
    """
    x = np.asarray(img, dtype=np.int64)
    rows, cols = x.shape
    pred = np.empty_like(x)
    pred[0, 0] = 1 << (precision - 1)
    pred[0, 1:] = x[0, :-1]
    pred[1:, 0] = x[:-1, 0]
    pred[1:, 1:] = x[1:, :-1]
    d = (x - pred) % 65536
    d = np.where(d > 32768, d - 65536, d).ravel()
    ssss = np.zeros_like(d)
    nz = d != 0
    ssss[nz] = np.frexp(np.abs(d[nz]).astype(float))[1]
    extra_n = np.where(ssss < 16, ssss, 0)
    extra = np.where(d > 0, d, d + (1 << extra_n) - 1) & ((1 << extra_n) - 1)
    val = (ssss << extra_n) | extra
    nbits = 5 + extra_n
    width = 21
    shifts = nbits[:, None] - 1 - np.arange(width)[None, :]
    valid = shifts >= 0
    bits = ((val[:, None] >> np.where(valid, shifts, 0)) & 1)[valid].astype(np.uint8)
    pad = (-bits.size) % 8
    bits = np.concatenate([bits, np.ones(pad, np.uint8)])
    data = np.packbits(bits)
    ff = np.flatnonzero(data == 0xFF)
    data = np.insert(data, ff + 1, 0)                      # farciment d'octets 0xFF 0x00

    def seg(marker: int, payload: bytes) -> bytes:
        return bytes([0xFF, marker]) + (len(payload) + 2).to_bytes(2, "big") + payload

    sof = bytes([precision]) + rows.to_bytes(2, "big") + cols.to_bytes(2, "big") + bytes([1, 1, 0x11, 0])
    counts = [0] * 16
    counts[4] = 17                                          # 17 codis de longitud 5
    dht = bytes([0x00]) + bytes(counts) + bytes(range(17))
    sos = bytes([1, 1, 0x00, 1, 0, 0])                      # Ns=1, Cs=1, Td=0, Ss=1 (predictor), Se=0, Ah/Al=0
    return (b"\xff\xd8" + seg(0xC3, sof) + seg(0xC4, dht) + seg(0xDA, sos)
            + data.tobytes() + b"\xff\xd9")


def _dataset(spec: SeriesSpec, k: int, pixels: np.ndarray, series_uid: str, study_uid: str) -> Dataset:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = MRImageStorage
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = Dataset()
    ds.file_meta = meta
    for kw, v in SECRETS.items():
        setattr(ds, kw, v)
    ds.SOPClassUID = MRImageStorage
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.StudyInstanceUID = study_uid
    ds.SeriesInstanceUID = series_uid
    ds.Modality = "MR"
    ds.Manufacturer = spec.manufacturer
    ds.MagneticFieldStrength = spec.field_t
    ds.SeriesDescription = spec.description
    ds.ImageType = list(spec.image_type)
    if spec.scanning:
        ds.ScanningSequence = spec.scanning
    if spec.tr is not None:
        ds.RepetitionTime = spec.tr
    if spec.te is not None:
        ds.EchoTime = spec.te
    if spec.ti is not None:
        ds.InversionTime = spec.ti
    if spec.patient_position is not None:
        ds.PatientPosition = spec.patient_position
    if spec.age is not None:
        ds.PatientAge = spec.age
    ds.SliceThickness = spec.slice_thickness if spec.slice_thickness is not None else abs(spec.step_mm)
    ds.PixelSpacing = [float(spec.pixel_spacing[0]), float(spec.pixel_spacing[1])]
    row, col = np.array(spec.iop[:3], float), np.array(spec.iop[3:], float)
    normal = np.cross(row, col)
    rows, cols = pixels.shape
    origin0 = (np.array(spec.centre_lps, float) - (cols - 1) / 2 * spec.pixel_spacing[1] * row
               - (rows - 1) / 2 * spec.pixel_spacing[0] * col)
    ipp = origin0 + k * spec.step_mm * normal
    ds.ImageOrientationPatient = [float(v) for v in spec.iop]
    ds.ImagePositionPatient = [round(float(v), 4) for v in ipp]
    ds.InstanceNumber = k + 1
    ds.RescaleSlope, ds.RescaleIntercept = spec.rescale
    ds.Rows, ds.Columns = rows, cols
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.BitsAllocated = 16
    ds.BitsStored = spec.bits_stored
    ds.HighBit = spec.bits_stored - 1
    ds.PixelRepresentation = 1 if spec.signed else 0
    arr = pixels.astype(np.int16 if spec.signed else np.uint16)
    if spec.transfer == "jpegll":
        ds.PixelData = encapsulate([jpeg_lossless_encode(arr.astype(np.int64) & 0xFFFF, spec.bits_stored)])
        ds["PixelData"].VR = "OB"
        meta.TransferSyntaxUID = JPEGLosslessSV1
    else:
        ds.PixelData = arr.tobytes()
        if spec.transfer == "rle":
            ds.compress(RLELossless)
    for kw, v in (spec.extra or {}).items():
        setattr(ds, kw, v)
    return ds


def write_series(folder: Path, spec: SeriesSpec, *, seed: int = 0, study_uid: Optional[str] = None) -> list[Path]:
    """Escriu un fitxer per tall amb noms desordenats i sense extensió (com les exportacions reals)."""
    folder.mkdir(parents=True, exist_ok=True)
    data = np.asarray(spec.data)
    uid = spec.series_uid or generate_uid()
    st_uid = study_uid or generate_uid()
    names = np.random.default_rng(seed).permutation(len(data))
    paths = []
    for k, pixels in enumerate(data):
        ds = _dataset(spec, k, pixels, uid, st_uid)
        p = folder / f"IM{names[k] * 7919 % 100000:05d}{seed:02d}"
        pydicom.dcmwrite(p, ds, enforce_file_format=True)
        paths.append(p)
    return paths


def phantom_uint16(img) -> np.ndarray:
    """Fantoma de R3 (unitats ~0–1000) → enters de 12 bits."""
    return np.clip(np.round(np.asarray(img.data, dtype=float)), 0, 4095).astype(np.uint16)


def ras_of_voxel(volume, k: float, j: float, i: float) -> np.ndarray:
    """Posició RAS (mm) del vòxel `data[k, j, i]` d'un `ImageVolume`."""
    return (np.asarray(volume.geometry.affine_ras) @ np.array([i, j, k, 1.0]))[:3]


def lps_to_ras(p) -> np.ndarray:
    p = np.asarray(p, float)
    return np.array([-p[0], -p[1], p[2]])
