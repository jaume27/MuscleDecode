"""Tests de kappa ponderada, MAE i confusió: una sola categoria, graus absents i contrast amb sklearn."""

from __future__ import annotations

import math

import numpy as np
import pytest

from tools.eval import confusion_matrix, grade_agreement, mae_ordinal, weighted_kappa


def test_kappa_acord_perfecte_i_valor_a_ma():
    assert weighted_kappa([0, 1, 2, 3], [0, 1, 2, 3]) == pytest.approx(1.0)
    # obs = [[1, 1], [0, 2]]; desacord observat 1/4; marginals auto (2, 2), expert (1, 3);
    # desacord esperat = (2/4)(3/4) + (2/4)(1/4) = 1/2 → kappa = 1 − (1/4)/(1/2) = 1/2.
    assert weighted_kappa([0, 0, 1, 1], [0, 1, 1, 1]) == pytest.approx(0.5)


def test_kappa_una_sola_categoria_nan():
    with pytest.warns(RuntimeWarning):
        assert math.isnan(weighted_kappa([2, 2, 2], [2, 2, 2]))


def test_kappa_desacord_esperat_zero():
    # Totes les categories declarades, però només se n'observa una: desacord esperat 0 → nan.
    with pytest.warns(RuntimeWarning):
        assert math.isnan(weighted_kappa([1, 1], [1, 1], categories=range(6)))


def test_kappa_contra_sklearn():
    sk = pytest.importorskip("sklearn.metrics")
    rng = np.random.default_rng(1)
    a = rng.integers(0, 6, 60).tolist()
    e = np.clip(np.asarray(a) + rng.integers(-1, 2, 60), 0, 5).tolist()
    for w in ("quadratic", "linear"):
        assert weighted_kappa(a, e, weights=w, categories=range(6)) == pytest.approx(
            sk.cohen_kappa_score(a, e, weights=w, labels=list(range(6))))


def test_categories_buides_no_canvien_la_kappa():
    # Els pesos fan servir el valor del grau: afegir categories sense observacions no canvia res.
    a, e = [0, 1, 2, 2], [0, 2, 2, 1]
    assert weighted_kappa(a, e) == pytest.approx(weighted_kappa(a, e, categories=range(6)))


def test_mae_i_confusio():
    assert mae_ordinal([0, 2, 5], [1, 2, 3]) == pytest.approx(1.0)
    cats, m = confusion_matrix([0, 1, 1], [0, 1, 2], categories=range(4))
    assert cats == [0, 1, 2, 3] and m.tolist() == [[1, 0, 0, 0], [0, 1, 1, 0], [0, 0, 0, 0], [0, 0, 0, 0]]


@pytest.mark.parametrize("a,e", [([0, None], [0, 1]), ([0, 1], [0]), ([], []), ([0.5], [1]), ([True], [1])])
def test_entrades_invalides(a, e):
    with pytest.raises(ValueError):
        weighted_kappa(a, e)


def test_categoria_fora_de_rang():
    with pytest.raises(ValueError, match="fora"):
        weighted_kappa([0, 7], [0, 1], categories=range(6))


def test_grade_agreement_separa_absents():
    r = grade_agreement([0, None, 2, 3], [0, 1, None, 3], categories=range(6))
    assert (r["n"], r["n_auto_absent"], r["n_expert_absent"]) == (2, 1, 1)
    assert r["mae"] == 0.0 and r["kappa_quadratica"] == pytest.approx(1.0)
    r = grade_agreement([None], [1])
    assert r["n"] == 0 and math.isnan(r["kappa_quadratica"])
