"""`ui.widgets.display` (sense Qt): convenció radiològica des de l'afí i contorns."""
from __future__ import annotations

import numpy as np
import pytest

from muscledecode.ui.widgets.display import (
    auto_levels,
    contour_overlay,
    mask_slice,
    orientation_labels,
    same_grid,
    screen_slice,
)

RAS = np.diag([0.7, 0.8, 8.4, 1.0])                  # RAS+ canònica (com surt d'io)
RADIOLOGICAL = np.diag([-0.7, -0.8, -8.4, 1.0])      # com el fantoma de R3


def _marked(affine):
    """Volum amb una marca a la dreta i anterior del pacient, segons l'afí."""
    d = np.zeros((2, 10, 12), np.float32)
    i = 11 if affine[0, 0] > 0 else 0            # índex x més a la dreta (+R)
    j = 9 if affine[1, 1] > 0 else 0             # índex y més anterior (+A)
    d[:, j, i] = 1.0
    return d


@pytest.mark.parametrize("affine", [RAS, RADIOLOGICAL])
def test_patient_right_is_screen_left_and_anterior_is_up(affine):
    ss = screen_slice(_marked(affine), affine, 1)
    r, c = np.argwhere(ss.image == 1.0)[0]
    assert (r, c) == (0, 0)                          # cantonada superior esquerra de la pantalla
    assert ss.labels == {"esquerra": "D", "dreta": "E", "dalt": "A", "baix": "P"}
    assert ss.pixel_mm == pytest.approx((0.7, 0.8))


def test_labels_follow_an_unusual_affine():
    coronal = np.array([[1.0, 0, 0, 0], [0, 0, 1.0, 0], [0, 1.0, 0, 0], [0, 0, 0, 1.0]])  # y de l'array = S
    lab = orientation_labels(coronal)
    assert lab["esquerra"] == "D" and lab["dreta"] == "E" and {lab["dalt"], lab["baix"]} == {"S", "I"}


def test_screen_slice_validates_input():
    with pytest.raises(ValueError):
        screen_slice(np.zeros((4, 4)), RAS, 0)
    with pytest.raises(IndexError):
        screen_slice(np.zeros((2, 4, 4)), RAS, 2)


def test_contour_is_only_the_border_and_masks_follow_the_flip():
    m = np.zeros((1, 8, 8), bool)
    m[0, 2:6, 1:5] = True
    ms = mask_slice(m, 0, True, False)
    ov = contour_overlay([ms], (8, 8))
    border = ov[..., 3] > 0
    assert border.sum() == 12 and not border[3:5, 4:6].any()      # 4×4 → 12 píxels de vora
    assert border[:, 7 - 1].any() and not border[:, 0].any()        # invertit en x
    with pytest.raises(ValueError):
        contour_overlay([np.zeros((3, 3), bool)], (8, 8))


def test_auto_levels_and_same_grid():
    assert auto_levels(np.full((2, 2), np.nan)) == (0.0, 1.0)
    assert auto_levels(np.ones((3, 3))) == (1.0, 2.0)
    lo, hi = auto_levels(np.arange(1000.0))
    assert 5 < lo < 15 and 990 < hi < 999
    assert same_grid(RAS, (2, 3, 4), RAS + 1e-6, (2, 3, 4)) and not same_grid(RAS, (2, 3, 4), RAS, (2, 3, 5))
