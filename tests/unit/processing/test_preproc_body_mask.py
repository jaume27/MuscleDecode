"""Tests de `body_mask` (Otsu + omplert de forats, secció 5.4) sobre el fantoma de R3."""

from __future__ import annotations

import numpy as np
import pytest
from r2_helpers import Block, make_stations

from muscledecode.processing.preproc import body_mask


def _dice(a: np.ndarray, b: np.ndarray) -> float:
    return 2 * np.logical_and(a, b).sum() / (a.sum() + b.sum())


def test_mask_matches_phantom_body_with_noise_and_bias():
    st, (_, _, truth) = make_stations([Block(0, 3, bias_z=0.2)], sigma=0.03)
    mask = body_mask(st[0])
    cos = np.asarray(truth["referencies"]["cos"])[:3]
    assert _dice(mask, cos) > 0.98
    femur = np.asarray(truth["referencies"]["femur"])[:3]
    assert mask[femur].all(), "la cortical del fèmur (senyal ~0) s'ha d'omplir"
    fons = np.asarray(truth["referencies"]["fons"])[:3]
    assert mask[fons].mean() < 0.001


def test_both_thighs_are_kept_as_separate_components():
    from scipy import ndimage

    st, _ = make_stations([Block(0, 1)])
    _, n = ndimage.label(body_mask(st[0])[0])
    assert n == 2


def test_mask_accepts_integer_dtypes_and_2d():
    st, _ = make_stations([Block(0, 3)])
    data = np.asarray(st[0].data).astype(np.uint16)
    m3 = body_mask(data)
    m2 = body_mask(data[1])
    assert m3.dtype == bool and m2.shape == data.shape[1:]
    # Otsu es calcula sobre tota la imatge rebuda: un tall sol equival a un volum d'un tall.
    np.testing.assert_array_equal(m2, body_mask(data[1:2])[0])
    assert (m2 == m3[1]).mean() > 0.99


@pytest.mark.parametrize(
    "image", [np.zeros((2, 8, 8)), np.full((2, 8, 8), 7.0), np.full((2, 8, 8), np.nan), np.zeros((0, 8, 8))]
)
def test_degenerate_images_give_empty_mask(image):
    m = body_mask(image)
    assert m.shape == image.shape and not m.any()


def test_nan_voxels_are_never_body():
    st, _ = make_stations([Block(0, 2)])
    img = np.asarray(st[0].data).copy()
    img[1, 50:70, 30:60] = np.nan
    m = body_mask(img)
    assert not m[np.isnan(img)].any()


def test_rejects_bool_and_4d():
    with pytest.raises(TypeError):
        body_mask(np.zeros((2, 4, 4), dtype=bool))
    with pytest.raises(ValueError):
        body_mask(np.zeros((1, 2, 4, 4)))
