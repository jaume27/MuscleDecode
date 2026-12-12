"""Tests de Dice i HD95: valors coneguts, màscares buides, espaiat anisotròpic i contrast amb
una implementació de força bruta."""

from __future__ import annotations

import math
import warnings

import numpy as np
import pytest

from tools.eval import dice, hd95, surface_distances


def _box(shape, sl):
    m = np.zeros(shape, dtype=bool)
    m[sl] = True
    return m


def test_dice_valors_coneguts():
    a = _box((1, 10, 10), np.s_[:, 0:4, 0:5])   # 20 vòxels
    b = _box((1, 10, 10), np.s_[:, 2:6, 0:5])   # 20 vòxels, 10 en comú
    assert dice(a, a) == 1.0
    assert dice(a, b) == pytest.approx(0.5)
    assert dice(a, _box((1, 10, 10), np.s_[:, 6:8, :])) == 0.0


def test_dice_buides():
    z = np.zeros((2, 3, 3), dtype=bool)
    with pytest.warns(RuntimeWarning):
        assert math.isnan(dice(z, z))
    assert dice(z, _box((2, 3, 3), np.s_[0, 0, 0])) == 0.0


def test_hd95_buides_nan():
    z = np.zeros((2, 4, 4), dtype=bool)
    with pytest.warns(RuntimeWarning):
        assert math.isnan(hd95(z, _box((2, 4, 4), np.s_[0, 1, 1]), (1.0, 1.0, 1.0)))


def test_hd95_identiques_zero():
    a = _box((5, 20, 20), np.s_[1:4, 5:15, 5:15])
    assert hd95(a, a, (1.0, 1.0, 1.0)) == 0.0


def test_hd95_desplacament_i_espaiat_anisotropic():
    a = _box((6, 20, 20), np.s_[1:3, 5:10, 5:10])
    b = np.roll(a, 2, axis=2)  # 2 vòxels en x
    assert hd95(a, b, (1.0, 1.0, 1.0)) == pytest.approx(2.0)
    assert hd95(a, b, (0.5, 1.0, 8.0)) == pytest.approx(1.0)   # dx = 0,5 mm
    c = np.roll(a, 1, axis=0)  # 1 tall en z
    assert hd95(a, c, (0.5, 0.5, 8.0)) == pytest.approx(8.0)   # dz = 8 mm: l'ordre (dx, dy, dz) s'inverteix


def test_hd95_contra_forca_bruta():
    rng = np.random.default_rng(0)
    a = rng.random((4, 12, 12)) > 0.6
    b = rng.random((4, 12, 12)) > 0.6
    sp = (0.7, 1.1, 5.0)
    d_ab, d_ba = surface_distances(a, b, sp)

    from scipy import ndimage
    def surf(m):
        return m & ~ndimage.binary_erosion(m, border_value=0)
    scale = np.array(sp[::-1])
    pa, pb = np.argwhere(surf(a)) * scale, np.argwhere(surf(b)) * scale
    brute_ab = np.sqrt(((pa[:, None, :] - pb[None, :, :]) ** 2).sum(-1)).min(1)
    assert np.allclose(np.sort(d_ab), np.sort(brute_ab))
    expected = max(np.percentile(brute_ab, 95), np.percentile(np.sqrt(((pb[:, None] - pa[None]) ** 2).sum(-1)).min(1), 95))
    assert hd95(a, b, sp) == pytest.approx(expected)
    assert len(d_ba) == len(pb)


def test_2d_i_errors():
    a = _box((10, 10), np.s_[2:5, 2:5])
    assert hd95(a, a, (1.0, 1.0)) == 0.0
    with pytest.raises(ValueError, match="forma"):
        dice(a, np.zeros((5, 5), bool))
    with pytest.raises(ValueError, match="spacing"):
        hd95(a, a, (1.0, 1.0, 1.0))
    with pytest.raises(ValueError, match="spacing"):
        hd95(a, a, (1.0, 0.0))
    with pytest.raises(ValueError, match="binàries"):
        dice(np.full((3, 3), 2), np.ones((3, 3)))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        dice(a.astype(np.uint8), a)  # 0/1 enters, sense avís
