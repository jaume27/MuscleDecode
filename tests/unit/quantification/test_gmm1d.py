"""GMM 1D per EM (R3): recuperació de paràmetres, mitjanes fixes, variància comuna, BIC, errors."""
from __future__ import annotations

import math

import numpy as np
import pytest

from muscledecode.processing.quantification.gmm1d import Gmm1D, ajusta_gmm1d


def dues_gaussianes(n=20000, mu=(0.3, 1.0), sd=(0.05, 0.08), w=0.4, seed=0):
    rng = np.random.default_rng(seed)
    n1 = int(n * w)
    return np.concatenate([rng.normal(mu[0], sd[0], n - n1), rng.normal(mu[1], sd[1], n1)])


def test_recupera_parametres_de_dues_gaussianes_separades():
    g = ajusta_gmm1d(dues_gaussianes(), 2)
    assert g.convergit
    np.testing.assert_allclose(g.mitjanes, (0.3, 1.0), atol=0.005)
    np.testing.assert_allclose(g.desviacions, (0.05, 0.08), rtol=0.05)
    np.testing.assert_allclose(g.pesos, (0.6, 0.4), atol=0.01)


def test_components_ordenats_per_mitjana():
    g = ajusta_gmm1d(dues_gaussianes(mu=(1.0, 0.2)), 2)
    assert g.mitjanes[0] < g.mitjanes[1]


def test_coincideix_amb_scikit_learn():
    sk = pytest.importorskip("sklearn.mixture")
    x = dues_gaussianes(n=5000, sd=(0.06, 0.1), seed=3)
    g = ajusta_gmm1d(x, 2)
    ref = sk.GaussianMixture(2, covariance_type="full", tol=1e-10, max_iter=1000, random_state=0).fit(x[:, None])
    o = np.argsort(ref.means_.ravel())
    np.testing.assert_allclose(g.mitjanes, ref.means_.ravel()[o], atol=2e-3)
    np.testing.assert_allclose(g.pesos, ref.weights_[o], atol=2e-3)
    np.testing.assert_allclose(g.log_versemblanca, ref.score(x[:, None]) * x.size, rtol=1e-4)


def test_coincideix_amb_scikit_learn_variancia_comuna():
    sk = pytest.importorskip("sklearn.mixture")
    x = dues_gaussianes(n=5000, sd=(0.07, 0.07), seed=4)
    g = ajusta_gmm1d(x, 2, variancia_comuna=True)
    ref = sk.GaussianMixture(2, covariance_type="tied", tol=1e-10, max_iter=1000, random_state=0).fit(x[:, None])
    o = np.argsort(ref.means_.ravel())
    np.testing.assert_allclose(g.mitjanes, ref.means_.ravel()[o], atol=2e-3)
    np.testing.assert_allclose(g.desviacions[0] ** 2, float(ref.covariances_.ravel()[0]), rtol=1e-2)


def test_mitjana_fixa_no_es_mou():
    x = dues_gaussianes(mu=(0.3, 0.9))
    g = ajusta_gmm1d(x, 2, mitjanes_fixes=[None, 1.0])
    assert 1.0 in g.mitjanes
    assert g.mitjanes_fixes == (False, True)
    assert g.mitjanes[0] == pytest.approx(0.3, abs=0.02)


def test_mitjana_fixa_amb_un_sol_component_real_dona_pes_quasi_zero():
    """Un «múscul sa» (només múscul): el component de greix fix a 1 no s'emporta vòxels."""
    x = np.random.default_rng(0).normal(0.3, 0.03, 4000)
    g = ajusta_gmm1d(x, 2, mitjanes_fixes=[None, 1.0])
    assert g.pesos[1] < 1e-3


def test_variancia_comuna_dona_desviacions_iguals():
    g = ajusta_gmm1d(dues_gaussianes(sd=(0.03, 0.12)), 2, variancia_comuna=True)
    assert g.desviacions[0] == g.desviacions[1]
    assert g.variancia_comuna is True


def test_bic_prefereix_1_component_si_unimodal_i_2_si_bimodal():
    uni = np.random.default_rng(1).normal(0.5, 0.1, 3000)
    bi = dues_gaussianes(n=3000)
    assert ajusta_gmm1d(uni, 1).bic < ajusta_gmm1d(uni, 2).bic
    assert ajusta_gmm1d(bi, 2).bic < ajusta_gmm1d(bi, 1).bic


@pytest.mark.parametrize("k,fixes,comuna,esperat", [
    (1, None, False, 2), (2, None, False, 5), (3, None, False, 8),
    (2, [None, 1.0], False, 4), (2, None, True, 4), (2, [None, 1.0], True, 3),
])
def test_nombre_de_parametres(k, fixes, comuna, esperat):
    g = ajusta_gmm1d(dues_gaussianes(n=600), k, mitjanes_fixes=fixes, variancia_comuna=comuna)
    assert g.n_parametres == esperat
    assert g.bic == pytest.approx(-2 * g.log_versemblanca + esperat * math.log(600))


def test_posteriors_sumen_1_i_forma():
    g = ajusta_gmm1d(dues_gaussianes(n=2000), 2)
    p = g.posteriors(np.linspace(-1, 2, 50))
    assert p.shape == (50, 2)
    np.testing.assert_allclose(p.sum(axis=1), 1.0)
    assert np.all((p >= 0) & (p <= 1))


def test_determinista():
    x = dues_gaussianes(n=3000, seed=9)
    assert ajusta_gmm1d(x, 3) == ajusta_gmm1d(x, 3)


def test_dades_constants_no_peten():
    g = ajusta_gmm1d(np.full(100, 0.4), 2)
    assert all(math.isfinite(v) for v in g.mitjanes + g.desviacions)
    assert all(d > 0 for d in g.desviacions)


def test_no_modifica_l_entrada():
    x = dues_gaussianes(n=1000)
    c = x.copy()
    ajusta_gmm1d(x, 2)
    np.testing.assert_array_equal(x, c)


def test_resum_conte_les_claus():
    r = ajusta_gmm1d(dues_gaussianes(n=500), 2).resum()
    assert {"mitjanes", "desviacions", "pesos", "bic", "convergit", "variancia_comuna"} <= set(r)


@pytest.mark.parametrize("kw", [
    dict(x=np.array([]), k=2),
    dict(x=np.array([0.1, np.nan, 0.3, 0.4, 0.5]), k=1),
    dict(x=np.arange(3.0), k=2),
    dict(x=np.arange(10.0), k=0),
    dict(x=np.arange(10.0), k=1.5),
    dict(x=np.arange(10.0), k=2, mitjanes_fixes=[None]),
    dict(x=np.arange(10.0), k=2, mitjanes_fixes=[None, math.inf]),
    dict(x=np.arange(10.0), k=2, max_iter=0),
    dict(x=np.arange(10.0), k=2, tol=0.0),
])
def test_entrades_invalides(kw):
    with pytest.raises(ValueError):
        ajusta_gmm1d(**kw)


def test_tipus_retornat():
    assert isinstance(ajusta_gmm1d(dues_gaussianes(n=200), 2), Gmm1D)


# ------------------------------------------------------------------ mode histograma (rendiment)
def test_histograma_coincideix_amb_l_em_exacte():
    x = dues_gaussianes(n=120_000, sd=(0.05, 0.08), seed=5)
    exacte = ajusta_gmm1d(x, 2, n_exacte=10 ** 9)
    hist = ajusta_gmm1d(x, 2)
    assert exacte.n_bins is None and hist.n_bins == 4096
    np.testing.assert_allclose(hist.mitjanes, exacte.mitjanes, atol=1e-3)
    np.testing.assert_allclose(hist.desviacions, exacte.desviacions, rtol=1e-2)
    np.testing.assert_allclose(hist.pesos, exacte.pesos, atol=1e-3)
    assert hist.n == exacte.n == x.size
    assert hist.log_versemblanca == pytest.approx(exacte.log_versemblanca, rel=1e-4)


def test_histograma_amb_mitjana_fixa_i_variancia_comuna():
    x = dues_gaussianes(n=100_000, mu=(0.3, 1.0), seed=6)
    g = ajusta_gmm1d(x, 2, mitjanes_fixes=[None, 1.0], variancia_comuna=True)
    assert g.n_bins == 4096 and g.mitjanes[1] == 1.0 and g.desviacions[0] == g.desviacions[1]
    assert g.mitjanes[0] == pytest.approx(0.3, abs=0.01)


def test_histograma_bic_continua_triant_be():
    uni = np.random.default_rng(7).normal(0.5, 0.1, 200_000)
    assert ajusta_gmm1d(uni, 1).bic < ajusta_gmm1d(uni, 2).bic
    bi = dues_gaussianes(n=200_000, seed=8)
    assert ajusta_gmm1d(bi, 2).bic < ajusta_gmm1d(bi, 1).bic


def test_pocs_valors_fan_em_exacte():
    assert ajusta_gmm1d(dues_gaussianes(n=1000), 2).n_bins is None


@pytest.mark.parametrize("kw", [dict(n_bins=8), dict(n_bins=100.5), dict(n_exacte=0), dict(k=True)])
def test_parametres_de_rendiment_invalids(kw):
    kw = {"k": 2, **kw}
    with pytest.raises(ValueError):
        ajusta_gmm1d(dues_gaussianes(n=500), **kw)
