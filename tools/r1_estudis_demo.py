"""Escriu estudis DICOM **sintètics** (fantoma de cuixa) per practicar amb la interfície (R1).

    py tools/r1_estudis_demo.py CARPETA [--n 3]

Crea `CARPETA/pacient_sintetic_01/`, `_02/`… Cada pacient té dues estacions T1 que se solapen
(subcarpetes `estacio_1`, `estacio_2`), com un estudi real per blocs. Les dades són inventades:
el nom és «SINTETIC^PACIENT», no hi ha cap dada de cap persona, i cada sèrie porta la marca
`[MD-SINTETIC seed=… nz=…]` perquè l'app hi reconegui els contorns del fantoma.
No escriu mai dins del repositori (el hook de pre-commit tampoc deixaria pujar-hi DICOM).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

ARREL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ARREL))

NZ = 14
SZ = 8.4                                               # mm entre talls (el del fantoma)
ESTACIONS = ((0, 8, 1.0), (6, 8, 1.15))                # (primer tall, talls, guany), com `synthetic_ref`


def escriu_pacient(carpeta: Path, seed: int) -> list[Path]:
    import pydicom
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, MRImageStorage, generate_uid

    from muscledecode.io.sources.synthetic import marca_dicom, phantom_for_dicom

    img, _, _ = phantom_for_dicom(seed, NZ)
    full = np.asarray(img.data, dtype=float)
    study_uid = generate_uid()
    fets = []
    for n, (k0, nt, guany) in enumerate(ESTACIONS, start=1):
        serie = carpeta / f"estacio_{n}"
        serie.mkdir(parents=True, exist_ok=True)
        series_uid = generate_uid()
        for k in range(nt):
            pix = np.clip(np.round(full[k0 + k] * guany), 0, 4095).astype(np.uint16)
            rows, cols = pix.shape
            meta = FileMetaDataset()
            meta.MediaStorageSOPClassUID = MRImageStorage
            meta.MediaStorageSOPInstanceUID = generate_uid()
            meta.TransferSyntaxUID = ExplicitVRLittleEndian
            ds = Dataset()
            ds.file_meta = meta
            ds.PatientName, ds.PatientID, ds.PatientAge = "SINTETIC^PACIENT", f"SINT{seed:03d}", "008Y"
            ds.SOPClassUID, ds.SOPInstanceUID = MRImageStorage, meta.MediaStorageSOPInstanceUID
            ds.StudyInstanceUID, ds.SeriesInstanceUID = study_uid, series_uid
            ds.Modality, ds.Manufacturer, ds.MagneticFieldStrength = "MR", "MuscleDecode-sintetic", 1.5
            ds.SeriesDescription = f"t1_tse_tra estacio {n} {marca_dicom(seed, NZ)}"
            ds.SeriesNumber = n
            ds.ImageType = ["ORIGINAL", "PRIMARY", "M", "ND"]
            ds.ScanningSequence, ds.RepetitionTime, ds.EchoTime = "SE", 550.0, 12.0
            ds.PatientPosition = "FFS"
            ds.SliceThickness = SZ
            ds.PixelSpacing = [1.0, 1.0]
            ds.ImageOrientationPatient = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]
            # mateixa posició física que el fantoma: centre del tall k a (0, 0, −8,4·k) en LPS
            z = -SZ * (k0 + k)
            ds.ImagePositionPatient = [-(cols - 1) / 2.0, -(rows - 1) / 2.0, round(z, 4)]
            ds.InstanceNumber = k + 1
            ds.RescaleSlope, ds.RescaleIntercept = 1.0, 0.0
            ds.Rows, ds.Columns = rows, cols
            ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
            ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 12, 11, 0
            ds.PixelData = pix.tobytes()
            p = serie / f"IM{k + 1:04d}"
            pydicom.dcmwrite(p, ds, enforce_file_format=True)
            fets.append(p)
    return fets


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--n", type=int, default=3, help="nombre de pacients sintètics")
    args = ap.parse_args(argv)
    desti = args.carpeta.resolve()
    if desti == ARREL or ARREL in desti.parents:
        ap.error("tria una carpeta fora del repositori")
    for i in range(1, args.n + 1):
        fets = escriu_pacient(desti / f"pacient_sintetic_{i:02d}", seed=i)
        print(f"pacient_sintetic_{i:02d}: {len(fets)} fitxers DICOM")
    return 0


if __name__ == "__main__":
    sys.exit(main())
