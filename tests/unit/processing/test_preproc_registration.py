"""Tests de `resample_nearest` i `mask_to_geometry` (veí més proper; la màscara viatja cap al mapa)."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from r2_helpers import Block, long_phantom, make_stations

from muscledecode.processing.preproc import mask_to_geometry, resample_nearest


def test_same_grid_is_an_exact_copy():
    img, masks, _ = long_phantom()
    m = masks["cuixa.recte_femoral.D"]
    out = mask_to_geometry(m, img.geometry, img.data.shape)
    np.testing.assert_array_equal(out.data, m.data)
    assert out.data.flags.writeable is False
    assert out.muscle == m.muscle and out.font == m.font  # la resta de camps es conserven


def test_sub_block_and_coarser_grid():
    """Cap a una estació (bloc de talls, píxel de 2 mm): els valors surten del vòxel més proper."""
    img, masks, truth = long_phantom()
    (st,), _ = make_stations([Block(5, 6, downsample=2)])
    m = masks["cuixa.vast_lateral.D"]
    out = mask_to_geometry(m, st.geometry, st.data.shape)
    assert out.data.shape == st.data.shape and out.data.dtype == bool
    # El píxel de 2 mm (i, j) té centre a (2i + 0,5, 2j + 0,5) en píxels d'1 mm: arrodoniment a (2i, 2j) o (2i+1, 2j+1).
    src = np.asarray(m.data)[5:11]
    cand = [src[:, a::2, b::2][:, : out.data.shape[1], : out.data.shape[2]] for a in (0, 1) for b in (0, 1)]
    assert any(np.array_equal(out.data, c) for c in cand)
    area_hr = src[0].sum()
    assert out.data[0].sum() * 4 == pytest.approx(area_hr, rel=0.15)


def test_float_map_resampling_creates_no_new_values_and_fills_outside():
    img, _, truth = long_phantom()
    (st,), _ = make_stations([Block(0, 4, downsample=2, crop=(slice(20, 100), slice(30, 190)))])
    src = np.asarray(truth["senyal_ideal"])
    out = resample_nearest(src, img.geometry, st.geometry, st.data.shape, fill=np.nan)
    assert np.isin(out[np.isfinite(out)], src).all()
    # I al revés: de l'estació petita a la graella gran, fora del seu FOV queda el valor de farciment.
    back = resample_nearest(np.asarray(st.data), st.geometry, img.geometry, img.data.shape, fill=np.nan)
    assert np.isnan(back[:, :15, :]).all() and np.isnan(back[5:]).all()


def test_invalid_geometry_is_refused():
    img, masks, _ = long_phantom()
    bad = np.asarray(img.geometry.affine_ras).copy()
    bad[:3, 0] = 0
    with pytest.raises(ValueError):
        resample_nearest(np.zeros((2, 2, 2)), img.geometry, dataclasses.replace(img.geometry, affine_ras=bad), (2, 2, 2))
    with pytest.raises(ValueError):
        resample_nearest(np.zeros((2, 2)), img.geometry, img.geometry, (2, 2, 2))
