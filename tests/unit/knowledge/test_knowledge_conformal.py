"""Tests de ``conformal.py``: quantil, k > n → +∞, mínims teòrics 9/19/99 i mòdul inactiu per defecte."""

from __future__ import annotations

import math

import numpy as np
import pytest

from muscledecode.domain.knowledge.conformal import (
    THEORETICAL_MINIMUMS,
    CalibrationSet,
    ConformalPredictor,
    conformal_threshold,
    min_calibration_size,
    nonconformity_from_scores,
    prediction_set,
)
from muscledecode.model.types import DiseaseScore


def test_minims_teorics_9_19_99():
    assert THEORETICAL_MINIMUMS == {0.10: 9, 0.05: 19, 0.01: 99}
    for alpha, n in THEORETICAL_MINIMUMS.items():
        conformal_threshold(np.linspace(0, 1, n), alpha)  # finit
        assert math.isfinite(conformal_threshold(np.linspace(0, 1, n), alpha))
        assert conformal_threshold(np.linspace(0, 1, n - 1), alpha) == math.inf


def test_quantil_correcte():
    scores = [0.5, 0.1, 0.9, 0.3, 0.7, 0.2, 0.8, 0.4, 0.6]  # n = 9
    # α = 0,1 → k = ⌈10 · 0,9⌉ = 9 → el màxim
    assert conformal_threshold(scores, 0.1) == pytest.approx(0.9)
    # α = 0,2 → k = ⌈10 · 0,8⌉ = 8
    assert conformal_threshold(scores, 0.2) == pytest.approx(0.8)
    # α = 0,5 → k = 5
    assert conformal_threshold(scores, 0.5) == pytest.approx(0.5)


def test_k_mes_gran_que_n_dona_infinit():
    assert conformal_threshold([0.1, 0.2], 0.1) == math.inf


def test_aritmetica_exacta_evita_l_error_de_coma_flotant():
    # En coma flotant, 150 · (1 − 0,18) = 123,00000000000001 → ceil 124 (un ordre massa alt).
    assert math.ceil(150 * (1 - 0.18)) == 124
    scores = list(range(149))  # n = 149; k exacte = ⌈150 · 0,82⌉ = 123 → 123è valor = 122
    assert conformal_threshold(scores, 0.18) == 122.0
    assert min_calibration_size(0.1) == 9


@pytest.mark.parametrize("scores,alpha", [([], 0.1), ([0.1, math.nan], 0.1), ([[0.1]], 0.1), ([0.1], 0.0), ([0.1], 1.0)])
def test_entrades_invalides(scores, alpha):
    with pytest.raises(ValueError):
        conformal_threshold(scores, alpha)


def test_prediction_set_ordenat_i_abstencions_dins():
    cand = {"DMD": 0.1, "COL6": 0.4, "RYR1": 0.05, "TK2": None, "LMNA": 0.9}
    assert prediction_set(cand, 0.5) == ["RYR1", "DMD", "COL6", "TK2"]
    assert prediction_set(cand, math.inf) == ["RYR1", "DMD", "COL6", "LMNA", "TK2"]


def test_nonconformity_des_de_disease_score():
    s = [DiseaseScore("A", 75.0, 1.0, [], [], [], abstencio=False),
         DiseaseScore("B", None, 0.0, [], [], [], abstencio=True, motiu_abstencio="x")]
    assert nonconformity_from_scores(s) == {"A": pytest.approx(0.25), "B": None}


def test_inactiu_per_defecte():
    p = ConformalPredictor()
    assert not p.active and p.predict([]) is None and "calibratge" in p.motiu_inactiu


def test_inactiu_si_no_es_independent():
    p = ConformalPredictor(CalibrationSet(tuple(np.linspace(0, 1, 50)), independent=False))
    assert not p.active and "independent" in p.motiu_inactiu


def test_inactiu_amb_massa_pocs_pacients():
    p = ConformalPredictor(CalibrationSet((0.1,) * 8, independent=True), alpha=0.1)
    assert not p.active and "9" in p.motiu_inactiu


def test_actiu_amb_calibratge_independent():
    p = ConformalPredictor(CalibrationSet(tuple(np.linspace(0, 0.8, 9)), independent=True), alpha=0.1)
    assert p.active and p.q == pytest.approx(0.8)
    scores = [DiseaseScore("A", 90.0, 1.0, [], [], [], abstencio=False),
              DiseaseScore("B", 10.0, 1.0, [], [], [], abstencio=False)]
    assert p.predict(scores) == ["A"]  # s(B) = 0,9 > q
