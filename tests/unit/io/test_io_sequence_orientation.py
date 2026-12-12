"""`io.dicom.sequence` (regles de [PS 2.1]) i `io.dicom.orientation` (afí DICOM → RAS+, canònica)."""
from __future__ import annotations

import numpy as np
import pytest

from muscledecode.io import classify_sequence
from muscledecode.io._model import SequenceClass as SC
from muscledecode.io.dicom.orientation import (
    OrientationError,
    axcodes,
    dicom_affine_ras,
    slice_frame,
    to_closest_canonical,
)

T1 = {"RepetitionTime": 550.0, "EchoTime": 12.0, "ScanningSequence": "SE"}


# --- seqüència -----------------------------------------------------------------------------------

@pytest.mark.parametrize("header, expected", [
    (T1, SC.T1),
    ({"RepetitionTime": 550.0, "EchoTime": 12.0}, SC.T1),                         # sense ScanningSequence
    ({**T1, "RepetitionTime": 800.0}, SC.DESCONEGUDA),                            # límit exclòs [PS]
    ({**T1, "EchoTime": 30.0}, SC.DESCONEGUDA),
    ({**T1, "ScanningSequence": "GR"}, SC.DESCONEGUDA),                           # eco de gradient: no T1-TSE
    ({**T1, "ScanningSequence": ["SE", "IR"], "InversionTime": 150.0}, SC.STIR),
    ({"RepetitionTime": 4000.0, "EchoTime": 30.0, "InversionTime": 150.0,
      "SeriesDescription": "stir_tra_cuixes"}, SC.STIR),
    ({**T1, "InversionTime": 150.0}, SC.DESCONEGUDA),                             # inversió sense IR enlloc
    ({"ImageType": ["ORIGINAL", "PRIMARY", "M", "W"]}, SC.DIXON_W),
    ({"ImageType": ["DERIVED", "PRIMARY", "F"]}, SC.DIXON_F),
    ({"ImageType": ["ORIGINAL", "PRIMARY", "IP"]}, SC.DIXON_IP),
    ({"ImageType": ["ORIGINAL", "PRIMARY", "OP"]}, SC.DIXON_OP),
    ({"ImageType": ["DERIVED", "PRIMARY", "FF"]}, SC.DIXON_FF),
    ({"ImageType": "ORIGINAL\\PRIMARY\\M\\ND", **T1}, SC.T1),                     # «M» i «ND» no són Dixon
    ({"DiffusionBValue": 800.0, **T1}, SC.DTI),
    ({"DiffusionBValue": 0.0, **T1}, SC.T1),
    ({"ScanningSequence": "SE", "EchoTimes": [10.0, 20.0, 30.0], "RepetitionTime": 2000.0}, SC.T2_MAP),
    ({}, SC.DESCONEGUDA),
    ({"RepetitionTime": "abc", "EchoTime": None}, SC.DESCONEGUDA),
])
def test_classify_sequence_rules(header, expected):
    assert classify_sequence(header) is expected


# --- orientació ----------------------------------------------------------------------------------

def test_axial_affine_from_dicom():
    a = dicom_affine_ras((1, 0, 0, 0, 1, 0), (-100.0, -50.0, 20.0), (0.8, 0.6), 8.4)
    np.testing.assert_allclose(a[:3, :3], np.diag([-0.6, -0.8, 8.4]))      # x ← columnes, y ← files
    np.testing.assert_allclose(a[:3, 3], [100.0, 50.0, 20.0])
    assert axcodes(a) == "LPS"


@pytest.mark.parametrize("iop", [(1, 0, 0, 1, 0, 0), (2, 0, 0, 0, 1, 0), (1, 0, 0, 0, 1), (np.nan, 0, 0, 0, 1, 0)])
def test_invalid_orientation_is_refused(iop):
    with pytest.raises(OrientationError):
        slice_frame(iop)


@pytest.mark.parametrize("ps, step", [((0.0, 1.0), 8.4), ((1.0, 1.0), 0.0), ((1.0, np.inf), 8.4)])
def test_invalid_spacing_is_refused(ps, step):
    with pytest.raises(OrientationError):
        dicom_affine_ras((1, 0, 0, 0, 1, 0), (0, 0, 0), ps, step)


def _random_axes_affine(seed):
    rng = np.random.default_rng(seed)
    perm = rng.permutation(3)
    signs = rng.choice([-1.0, 1.0], size=3)
    m = np.zeros((3, 3))
    for v, w in enumerate(perm):
        m[w, v] = signs[v] * rng.uniform(0.5, 9.0)
    a = np.eye(4)
    a[:3, :3] = m
    a[:3, 3] = rng.normal(scale=50, size=3)
    return a


@pytest.mark.parametrize("seed", range(12))
def test_canonical_preserves_every_voxel_position(seed):
    a = _random_axes_affine(seed)
    data = np.random.default_rng(seed).random((3, 4, 5))
    out, a2 = to_closest_canonical(data, a)
    assert np.all(np.diag(a2[:3, :3]) > 0) and axcodes(a2) == "RAS"
    # cada valor és al mateix punt físic
    for (k, j, i) in [(0, 0, 0), (2, 3, 4), (1, 2, 3), (2, 0, 4)]:
        p = a @ np.array([i, j, k, 1.0])
        idx = np.linalg.solve(a2, p)[:3]
        ii, jj, kk = np.round(idx).astype(int)
        np.testing.assert_allclose(idx, [ii, jj, kk], atol=1e-9)
        assert out[kk, jj, ii] == data[k, j, i]


@pytest.mark.parametrize("seed", range(6))
def test_canonical_matches_nibabel(seed):
    nib = pytest.importorskip("nibabel")
    a = _random_axes_affine(seed)
    if seed % 2:  # una mica oblic
        r = np.eye(4)
        c, s = np.cos(0.2), np.sin(0.2)
        r[:3, :3] = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        a = r @ a
    data = np.random.default_rng(seed).random((3, 4, 5))
    ref = nib.as_closest_canonical(nib.Nifti1Image(data.transpose(2, 1, 0).copy(), a))
    out, a2 = to_closest_canonical(data, a)
    np.testing.assert_allclose(a2, ref.affine, atol=1e-6)
    np.testing.assert_array_equal(out.transpose(2, 1, 0), np.asanyarray(ref.dataobj))


def test_canonical_rejects_non_3d():
    with pytest.raises(OrientationError):
        to_closest_canonical(np.zeros((4, 4)), np.eye(4))
