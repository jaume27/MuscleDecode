"""Equivalència de l'envolupant 2D en memòria amb la implementació de referència."""
import numpy as np
import pytest
from skimage.morphology import convex_hull_image as reference

from muscledecode.processing.segmentation._hull import convex_hull_image


@pytest.mark.parametrize("shape", [(1, 1), (1, 23), (12, 1), (50, 80), (128, 224)])
def test_hull_matches_reference(shape):
    rng = np.random.default_rng(42)
    assert not convex_hull_image(np.zeros(shape, dtype=bool)).any()
    for density in (0.001, 0.01, 0.5, 1.0):
        mask = rng.random(shape) < density
        mask[0, 0] = True
        np.testing.assert_array_equal(convex_hull_image(mask), reference(mask))
