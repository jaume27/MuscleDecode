"""Morfometria (R3 · JA-2): volum i àrea transversal màxima, amb veritat calculada a mà."""
from __future__ import annotations

import json
import math

import numpy as np
import pytest

from muscledecode.model.types import Estat, MotiuNoAvaluable
from muscledecode.processing.quantification.morphometry import (
    CLAUS_MORFOMETRIA, area_per_tall_mm2, morphometry, tall_csa_max,
)
from r3_quant_helpers import geometria, mascara


def _caixa(shape=(3, 30, 30), talls=((0, 10, 10), (1, 20, 12), (2, 10, 10))):
    m = np.zeros(shape, dtype=bool)
    for k, ny, nx in talls:
        m[k, 2:2 + ny, 3:3 + nx] = True
    return m


def test_volum_i_csa_amb_veritat_a_ma():
    g = geometria(spacing_xy=(1.0, 1.0), dz=5.0)
    r = morphometry(mascara(_caixa(), g))
    n = 100 + 240 + 100
    assert r["volum"].estat is Estat.AVALUABLE and r["volum"].unitat == "cm3"
    assert math.isclose(r["volum"].valor, n * 5.0 / 1000.0)
    assert r["csa_max"].unitat == "cm2" and math.isclose(r["csa_max"].valor, 240 / 100.0)
    assert r["csa_max"].parametres["tall_index"] == 1
    assert r["volum"].origen == "motor1" and r["volum"].parametres["n_voxels_mascara"] == n


def test_spacing_anisotrop():
    g = geometria(spacing_xy=(0.5, 0.8), dz=8.4)
    r = morphometry(mascara(_caixa(), g))
    assert math.isclose(r["volum"].valor, 440 * 0.5 * 0.8 * 8.4 / 1000.0)
    assert math.isclose(r["csa_max"].valor, 240 * 0.5 * 0.8 / 100.0)
    assert math.isclose(r["volum"].parametres["volum_voxel_mm3"], 0.5 * 0.8 * 8.4)


def test_area_per_tall_i_tall_csa_max():
    g = geometria(spacing_xy=(2.0, 1.0), dz=5.0)
    mk = mascara(_caixa(), g)
    assert np.allclose(area_per_tall_mm2(mk), [200.0, 480.0, 200.0])
    assert tall_csa_max(mk) == 1
    assert tall_csa_max(mascara(np.zeros((2, 5, 5), bool))) is None


def test_mascara_no_identificable():
    r = morphometry(mascara(_caixa(), estat="no_identificable"))
    for k in CLAUS_MORFOMETRIA:
        assert r[k].estat is Estat.NO_AVALUABLE
        assert r[k].motiu_codi is MotiuNoAvaluable.MASCARA_NO_IDENTIFICABLE and r[k].valor is None


@pytest.mark.parametrize("n", [0, 1, 9])
def test_mascara_massa_petita_no_es_zero(n):
    m = np.zeros((1, 10, 10), bool)
    m.reshape(-1)[:n] = True
    r = morphometry(mascara(m))
    for k in CLAUS_MORFOMETRIA:
        assert r[k].estat is Estat.NO_AVALUABLE and r[k].motiu_codi is MotiuNoAvaluable.MASCARA_INSUFICIENT
        assert r[k].valor is None


def test_min_voxels_configurable_i_validat():
    m = np.zeros((1, 10, 10), bool)
    m[0, :2, :5] = True
    assert morphometry(mascara(m), min_voxels=10)["volum"].estat is Estat.AVALUABLE
    assert morphometry(mascara(m), min_voxels=11)["volum"].estat is Estat.NO_AVALUABLE
    for dolent in (0, -1, 2.5, True):
        with pytest.raises(ValueError):
            morphometry(mascara(m), min_voxels=dolent)


def test_serialitzable_i_no_modifica_la_mascara():
    mk = mascara(_caixa())
    abans = mk.data.copy()
    r = morphometry(mk)
    json.dumps({k: v.to_dict() for k, v in r.items()})
    assert np.array_equal(mk.data, abans)
