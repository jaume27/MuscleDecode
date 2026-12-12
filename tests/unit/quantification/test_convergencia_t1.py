"""JA-10: cap mesura a partir d'un ajust necessari que no ha convergit."""
from importlib import import_module

import numpy as np
import pytest

from muscledecode.processing.quantification import fat_t1_tots
from r3_quant_helpers import mascara, volum

t1 = import_module("muscledecode.processing.quantification.fat_t1")


def barreja():
    x = np.r_[np.full(60, 0.3), np.ones(60)].reshape(1, 10, 12)
    dreta = np.indices(x.shape)[2] < 6
    masks = [mascara(dreta), mascara(~dreta, costat="E")]
    return volum(x), {m.muscle.id_regio: m for m in masks}


def limita(monkeypatch, component):
    original = t1.ajusta_gmm1d

    def ajust(x, k, **kw):
        if k == component:
            kw["max_iter"] = 1
        return original(x, k, **kw)

    monkeypatch.setattr(t1, "ajusta_gmm1d", ajust)


@pytest.mark.parametrize("abast", ["muscul", "conjunt"])
@pytest.mark.parametrize("metode", ["gmm2", "gmm2_suau", "lineal"])
def test_limit_iteracions(monkeypatch, abast, metode):
    limita(monkeypatch, 2)
    resultats = fat_t1_tots(*barreja(), metode, abast=abast, focus_min_mm2=0, ancorar_greix=True)
    assert len(resultats) == 2
    for r in resultats.values():
        assert not r.avaluable and r.prob_greix is None and r.fraccio_per_tall is None
        assert r.ajust.components_bic is None
        for m in r.mesures.values():
            assert m.valor is None and "K=2" in m.motiu
            assert m.parametres["incidencia_calcul"] == "GMM_NO_CONVERGENT"
            assert m.parametres["gmm"]["iteracions"] == 1
        with pytest.raises(ValueError, match="convergència"):
            r.ajust.prob_greix(np.ones(2))


@pytest.mark.parametrize("k,ancorat,valid", [(3, False, True), (1, True, True), (1, False, False)])
def test_bic_nomes_amb_ajustos_valids(monkeypatch, k, ancorat, valid):
    limita(monkeypatch, k)
    for r in fat_t1_tots(*barreja(), focus_min_mm2=0, ancorar_greix=ancorat).values():
        assert r.avaluable is valid
        assert k not in r.ajust.resum()["bic"]
        assert r.ajust.components_bic != k
        if valid:
            assert r.mesures["fraccio_area_greix_t1"].valor == pytest.approx(50)


def test_solapament_no_convergent_amb_bic_favorable():
    x = np.r_[np.random.default_rng(42).normal(.4, .1, 4500),
              np.random.default_rng(43).normal(.6, .1, 500)].reshape(1, 50, 100)
    r = t1.fat_t1(volum(x), mascara(np.ones_like(x, bool)), focus_min_mm2=0)
    assert r.ajust.bic[2] < r.ajust.bic[1]
    assert not r.ajust.gmm.convergit and not r.avaluable


def test_lineal_amb_referencia_explicita(monkeypatch):
    limita(monkeypatch, 2)
    for r in fat_t1_tots(*barreja(), "lineal", mu_muscul=0.3, focus_min_mm2=0).values():
        assert r.avaluable and r.ajust is None
