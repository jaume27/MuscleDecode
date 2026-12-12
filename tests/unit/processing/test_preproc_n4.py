"""PO-4: correcció N4 en memòria amb el fantoma de R3 (biaix multiplicatiu conegut)."""

from __future__ import annotations

import dataclasses
from functools import lru_cache

import numpy as np
import pytest

from muscledecode.model.types import SequenceClass
from muscledecode.processing.preproc import body_mask
from muscledecode.processing.preproc.n4 import N4Error, bias_range, n4_bias_field, n4_correct
from tools.synthetic import make_phantom
from tools.synthetic.relativa import relativa_des_de_veritat


@lru_cache(maxsize=8)
def _cas(tipus: str | None, amplitud: float = 0.3, shape=(12, 128, 224), spacing=(8.4, 1.0, 1.0)):
    spec = None if tipus is None else {"tipus": tipus, "amplitud": amplitud}
    img, masks, ver = make_phantom(seed=2, shape=shape, spacing_mm=spacing, biaix=spec)
    return img, masks, ver, body_mask(img)


def _cv(a: np.ndarray, m: np.ndarray) -> float:
    v = np.asarray(a, float)[m]
    return float(v.std() / v.mean())


@pytest.mark.parametrize("tipus,min_corr", [("lineal", 0.98), ("radial", 0.9)])
def test_el_cv_del_greix_subcutani_baixa_i_el_camp_s_assembla_al_real(tipus, min_corr):
    img, _, ver, m = _cas(tipus)
    nou, camp, _ = n4_bias_field(img, m)
    sub = np.asarray(ver["referencies"]["greix_subcutani"])
    assert _cv(nou.data, sub) < _cv(img.data, sub)
    assert np.corrcoef(np.log(camp[m]), np.log(np.asarray(ver["biaix"])[m]))[0, 1] >= min_corr


def test_amb_biaix_lineal_el_cv_baixa_fins_al_soroll():
    img, _, ver, m = _cas("lineal")
    nou, _, _ = n4_bias_field(img, m)
    sub = np.asarray(ver["referencies"]["greix_subcutani"])
    cv_soroll = _cv(_cas(None)[0].data, sub)
    assert _cv(img.data, sub) > 4 * cv_soroll
    assert _cv(nou.data, sub) < 1.2 * cv_soroll


def test_sense_biaix_quasi_no_toca_la_imatge():
    img, _, _, m = _cas(None)
    nou, camp, _ = n4_bias_field(img, m)
    assert bias_range(camp, m) < 0.05
    assert np.percentile(np.abs(np.asarray(nou.data) - np.asarray(img.data))[m] / np.asarray(img.data)[m], 99) < 0.03


def test_les_fraccions_de_greix_s_apropen_a_la_veritat():
    """Criteri de 5.4 [RD §7], amb un mètode sensible a la intensitat (llindar fix a Ĩ)."""
    from muscledecode.processing.quantification.fat_t1 import fat_t1_tots
    img, masks, ver, m = _cas("lineal", 0.6)
    nou, _, _ = n4_bias_field(img, m)

    def errors(v):
        r = fat_t1_tots(relativa_des_de_veritat(v, ver), masks, "llindar", focus_min_mm2=10.0, llindar=0.65)
        return np.array([abs(r[k].mesures["fraccio_area_greix_t1"].valor / 100 - ver["fraccio_mascara"][k])
                         for k in r])

    sense, amb = errors(img), errors(nou)
    assert amb.mean() < sense.mean() and amb.max() < sense.max()


def test_camp_normalitzat_i_amplitud_coherent_amb_la_veritat():
    img, _, ver, m = _cas("lineal")
    _, camp, _ = n4_bias_field(img, m)
    assert abs(np.exp(np.log(camp[m]).mean()) - 1.0) < 1e-3
    assert abs(bias_range(camp, m) - bias_range(np.asarray(ver["biaix"]), m)) < 0.05


def test_conserva_els_nan_i_el_camp_es_finit():
    img, _, _, m = _cas("lineal")
    d = np.asarray(img.data, np.float32).copy()
    d[:, :8, :] = np.nan
    nou, camp, _ = n4_bias_field(dataclasses.replace(img, data=d), m & np.isfinite(d))
    assert np.isnan(nou.data[:, :8, :]).all() and np.isfinite(nou.data[:, 8:, :]).all()
    assert np.isfinite(camp).all()


def test_reduccio_anisotropa():
    img, _, _, m = _cas("lineal")
    assert n4_bias_field(img, m)[2]["reduccio"] == (1, 4, 4)  # 8,4 mm entre talls: no es redueix z
    img2, _, _, m2 = _cas("lineal", 0.3, (16, 128, 224), (1.0, 1.0, 1.0))
    assert n4_bias_field(img2, m2)[2]["reduccio"] == (4, 4, 4)


def test_resultat_nou_tracat_i_entrada_intacta():
    img, _, _, m = _cas("radial")
    abans = np.asarray(img.data).copy()
    nou, camp, inf = n4_bias_field(img, m)
    assert not nou.data.flags.writeable and not camp.flags.writeable and nou.data.dtype == np.float32
    assert nou.es_original is False and nou.transformacions[-1].startswith("n4(")
    assert "nivells=4" in nou.transformacions[-1] and "spline_mm=200.0" in nou.transformacions[-1]
    assert len(inf["nivells"]) == 4 and np.array_equal(np.asarray(img.data), abans)
    assert np.array_equal(n4_correct(img, m).data, nou.data)


def test_mascara_absent_a_la_graella_reduida():
    img, _, _, _ = _cas(None)
    m = np.zeros(img.data.shape, dtype=bool)
    m[:, 1::2, 1::2] = True
    with pytest.raises(N4Error) as e:
        n4_bias_field(dataclasses.replace(img, data=np.ones_like(img.data)), m, {"factor_reduccio": 4})
    assert e.value.codi == "MASCARA_INSUFICIENT"


def test_errors():
    img, _, _, m = _cas(None)
    with pytest.raises(N4Error) as e:
        n4_bias_field(img, np.zeros_like(m))
    assert e.value.codi == "MASCARA_INSUFICIENT"
    with pytest.raises(N4Error) as e:
        n4_bias_field(img, m[:2])
    assert e.value.codi == "MASCARA_INVALIDA"
    ff = dataclasses.replace(img, series=dataclasses.replace(img.series, sequence=SequenceClass.DIXON_FF))
    with pytest.raises(N4Error) as e:
        n4_bias_field(ff, m)
    assert e.value.codi == "SEQUENCIA_SENSE_N4"
    assert bias_range(np.ones((2, 2, 2)), np.zeros((2, 2, 2), bool)) is None
