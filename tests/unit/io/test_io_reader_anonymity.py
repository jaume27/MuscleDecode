"""`io.anonymity` i `io.dicom.reader`: llista blanca, descodificació i fitxers dolents (sintètics)."""
from __future__ import annotations

import numpy as np
import pytest

pydicom = pytest.importorskip("pydicom")

from dicom_factory import SECRET_MARKERS, SECRETS, SeriesSpec, write_series  # noqa: E402
from muscledecode.io import safe_header  # noqa: E402
from muscledecode.io.anonymity import FORBIDDEN_EXAMPLES, HEADER_WHITELIST, TAGS_TO_READ  # noqa: E402
from muscledecode.io.dicom.reader import read_slice  # noqa: E402


def _one(tmp_path, data, **kw):
    spec = SeriesSpec(data=np.asarray(data)[None], **kw)
    return write_series(tmp_path / "s", spec)[0]


# --- llista blanca -----------------------------------------------------------------------------

def test_whitelist_and_forbidden_are_disjoint():
    assert not set(TAGS_TO_READ) & set(FORBIDDEN_EXAMPLES)
    assert not set(TAGS_TO_READ) & set(SECRETS)


def test_forbidden_tags_never_reach_memory(tmp_path):
    p = _one(tmp_path, np.full((4, 4), 100))
    ds = pydicom.dcmread(p, specific_tags=list(TAGS_TO_READ))
    assert not {e.keyword for e in ds} & set(SECRETS)  # ni tan sols com a elements de pydicom
    rec = read_slice(p)
    text = repr(rec.header)
    assert not any(m in text for m in SECRET_MARKERS)
    assert set(rec.header) <= set(HEADER_WHITELIST)


def test_safe_header_filters_full_dataset_and_plain_types(tmp_path):
    full = pydicom.dcmread(_one(tmp_path, np.full((4, 4), 100)))
    h = safe_header(full)
    assert not set(h) & set(SECRETS)
    assert isinstance(h["PixelSpacing"], list) and all(type(v) is float for v in h["PixelSpacing"])
    assert type(h["Rows"]) is int and type(h["SeriesDescription"]) is str
    assert safe_header({"PatientName": "X", "EchoTime": 12.0}) == {"EchoTime": 12.0}


# --- descodificació ------------------------------------------------------------------------------

@pytest.mark.parametrize("transfer", ["explicit", "rle", "jpegll"])
def test_lossless_encodings_decode_exactly(tmp_path, transfer):
    rng = np.random.default_rng(0)
    img = rng.integers(0, 4096, size=(37, 53))          # 12 bits, mida senar
    rec = read_slice(_one(tmp_path, img, transfer=transfer))
    assert rec.error is None and rec.pixels.dtype == np.float32
    np.testing.assert_array_equal(rec.pixels, img)


def test_jpeg_lossless_extremes_and_tiny_image(tmp_path):
    img = np.array([[0, 4095, 0], [4095, 0, 4095]])
    rec = read_slice(_one(tmp_path, img, transfer="jpegll"))
    np.testing.assert_array_equal(rec.pixels, img)
    rec1 = read_slice(_one(tmp_path / "b", np.array([[7]]), transfer="jpegll"))
    assert rec1.pixels.shape == (1, 1) and rec1.pixels[0, 0] == 7


def test_rescale_applied_in_float32(tmp_path):
    rec = read_slice(_one(tmp_path, np.array([[0, 10], [100, 4095]]), rescale=(0.5, -3.0)))
    np.testing.assert_allclose(rec.pixels, [[-3.0, 2.0], [47.0, 2044.5]])


def test_signed_16_bit(tmp_path):
    img = np.array([[-1000, 0], [1, 32767]])
    rec = read_slice(_one(tmp_path, img, signed=True, bits_stored=16))
    np.testing.assert_array_equal(rec.pixels, img)


def test_unused_high_bits_are_masked(tmp_path):
    img = np.array([[0xF000 | 5, 4095]], dtype=np.uint16)   # bits alts amb brossa (overlay antic)
    rec = read_slice(_one(tmp_path, img))
    np.testing.assert_array_equal(rec.pixels, [[5, 4095]])


# --- fitxers que no s'han de fer servir -------------------------------------------------------

def test_rgb_is_rejected_with_code(tmp_path):
    p = _one(tmp_path, np.zeros((4, 4)))
    ds = pydicom.dcmread(p)
    ds.SamplesPerPixel, ds.PhotometricInterpretation, ds.PlanarConfiguration = 3, "RGB", 0
    ds.BitsAllocated = ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelData = np.zeros((4, 4, 3), np.uint8).tobytes()
    ds.save_as(p, enforce_file_format=True)
    rec = read_slice(p)
    assert rec.pixels is None and rec.error.codi == "COLOR_NO_SUPORTAT"


def test_multiframe_is_rejected_with_code(tmp_path):
    p = _one(tmp_path, np.zeros((4, 4)))
    ds = pydicom.dcmread(p)
    ds.NumberOfFrames = 2
    ds.PixelData = np.zeros((2, 4, 4), np.uint16).tobytes()
    ds.save_as(p, enforce_file_format=True)
    assert read_slice(p).error.codi == "MULTIFRAME_NO_SUPORTAT"


def test_truncated_pixels_are_corrupt(tmp_path):
    p = _one(tmp_path, np.zeros((8, 8)))
    ds = pydicom.dcmread(p)
    ds.PixelData = ds.PixelData[:10]
    ds.save_as(p, enforce_file_format=True)
    rec = read_slice(p)
    assert rec.pixels is None and rec.error.codi == "FITXER_CORRUPTE"


def test_corrupt_jpeg_stream_is_corrupt(tmp_path):
    p = _one(tmp_path, np.arange(64).reshape(8, 8), transfer="jpegll")
    ds = pydicom.dcmread(p)
    from pydicom.encaps import encapsulate
    ds.PixelData = encapsulate([b"\xff\xd8\xff\xc3garbage\xff\xd9"])
    ds.save_as(p, enforce_file_format=True)
    assert read_slice(p).error.codi in {"FITXER_CORRUPTE", "DESCODIFICADOR_ABSENT"}


def test_non_dicom_files_are_ignored(tmp_path):
    (tmp_path / "notes.txt").write_text("no sóc DICOM")
    (tmp_path / "buit").write_bytes(b"")
    (tmp_path / "curt").write_bytes(b"\x00" * 128 + b"DIC")
    (tmp_path / "fals").write_bytes(b"\x00" * 128 + b"DICM" + b"\x01\x02")
    for name in ("notes.txt", "buit", "curt", "fals"):
        assert read_slice(tmp_path / name) is None


def test_dicomdir_like_object_is_ignored(tmp_path):
    p = _one(tmp_path, np.zeros((4, 4)))
    ds = pydicom.dcmread(p)
    ds.SOPClassUID = "1.2.840.10008.1.3.10"
    ds.save_as(p, enforce_file_format=True)
    assert read_slice(p) is None
