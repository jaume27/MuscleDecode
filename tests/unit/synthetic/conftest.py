"""Fixtures compartides pels tests del generador de fantomes (R3)."""
from __future__ import annotations

import pytest

from synthetic_helpers import SMALL
from tools.synthetic import make_phantom


@pytest.fixture(scope="session")
def net():
    """Fantoma per defecte sense soroll ni biaix (veritat geomètrica i d'intensitat neta)."""
    return make_phantom(seed=3, sigma_soroll=0.0, biaix=None, **SMALL)


@pytest.fixture(scope="session")
def amb_soroll():
    """Fantoma per defecte amb soroll Rician i sense biaix."""
    return make_phantom(seed=11, sigma_soroll=0.03, biaix=None, **SMALL)
