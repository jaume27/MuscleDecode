"""Tests de `body_mask` (Otsu + omplert de forats, secció 5.4)."""

from __future__ import annotations

import numpy as np
import pytest
from r2_doubles import make_station, ras_grid

from muscledecode.processing.preproc import body_mask


def _station(**kw):
    return make_station("A", z_top_mm=0.0, n_slices=3, shape_yx=(224, 288), origin_xy=(-144.0, -112.0), **kw)


def test_mask_covers_both_thighs_and_fills_dark_cortex():
    vol = _station(sigma=10.0, seed=4)
    mask = body_mask(vol)
    x, y, _ = ras_grid(vol)
    for cx in (-55.0, 55.0):
        # Centre de cada cuixa i cortical del fèmur (senyal ~0, envoltada de cos): totes dues dins.
        assert mask[:, np.argmin(np.abs(y[0, :, 0] - 0)), np.argmin(np.abs(x[0, 0, :] - cx))].all()
        assert mask[:, np.argmin(np.abs(y[0, :, 0] + 5)), np.argmin(np.abs(x[0, 0, :] - (cx + 5 + 9)))].all()
    assert not mask[:, :5, :5].any()  # cantonada de fons
    assert not mask[:, :, np.argmin(np.abs(x[0, 0, :]))].any()  # entre les dues cuixes hi ha aire


def test_mask_accepts_integer_dtypes_and_2d():
    vol = _station(dtype=np.uint16)
    m3 = body_mask(vol)
    m2 = body_mask(np.asarray(vol.data)[1])
    assert m3.dtype == bool and m2.shape == vol.data.shape[1:]
    # Otsu es calcula sobre tota la imatge rebuda: un tall sol equival a un volum d'un tall.
    np.testing.assert_array_equal(m2, body_mask(np.asarray(vol.data)[1:2])[0])
    assert (m2 == m3[1]).mean() > 0.99


@pytest.mark.parametrize("image", [np.zeros((2, 8, 8)), np.full((2, 8, 8), 7.0), np.full((2, 8, 8), np.nan), np.zeros((0, 8, 8))])
def test_degenerate_images_give_empty_mask(image):
    m = body_mask(image)
    assert m.shape == image.shape and not m.any()


def test_nan_voxels_are_never_body():
    img = np.asarray(_station().data).copy()
    img[1, 100:120, 50:70] = np.nan
    m = body_mask(img)
    assert not m[np.isnan(img)].any()


def test_rejects_bool_and_4d():
    with pytest.raises(TypeError):
        body_mask(np.zeros((2, 4, 4), dtype=bool))
    with pytest.raises(ValueError):
        body_mask(np.zeros((1, 2, 4, 4)))
