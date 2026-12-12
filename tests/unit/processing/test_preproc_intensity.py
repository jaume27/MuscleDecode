"""PO-3: intensitat relativa Ĩ (`relative_intensity_t1`, contracte H1) amb el fantoma de R3."""

from __future__ import annotations

import dataclasses
from functools import lru_cache

import numpy as np
import pytest

from muscledecode.model.types import SequenceClass
from muscledecode.processing.preproc import (
    RelativeIntensityError, relative_intensity_t1, relative_intensity_t1_detallat,
)
from muscledecode.processing.segmentation import ExpertImportSegmenter
from tools.synthetic import make_phantom
from tools.synthetic.relativa import relativa_des_de_veritat

TOLERANCIA_AUTO = 0.01  # |ΔĨ| màxim dins dels músculs amb referències automàtiques (declarada a docs/r2_*)


@lru_cache(maxsize=4)
def _cas(biaix: str | None = None):
    spec = None if biaix is None else {"tipus": biaix, "amplitud": 0.3}
    return make_phantom(seed=5, shape=(8, 128, 224), biaix=spec)


def _muscles(masks) -> np.ndarray:
    out = np.zeros(next(iter(masks.values())).data.shape, bool)
    for m in masks.values():
        out |= np.asarray(m.data)
    return out


def _codi(e) -> str:
    return e.value.codi


def test_amb_les_referencies_de_veritat_coincideix_amb_l_eina_de_r3():
    img, _, ver = _cas()
    a = relative_intensity_t1(img, ver["referencies"]).data
    b = relativa_des_de_veritat(img, ver).data
    assert np.array_equal(np.isnan(a), np.isnan(b))
    assert np.nanmax(np.abs(a - b)) <= 1e-6


@pytest.mark.parametrize("biaix", [None, "lineal", "radial"])
def test_amb_referencies_automatiques_dins_la_tolerancia_declarada(biaix):
    img, masks, ver = _cas(biaix)
    seg = ExpertImportSegmenter().segment(img, {"anotacions": masks})
    a = relative_intensity_t1(img, seg.referencies).data
    b = relativa_des_de_veritat(img, ver).data
    assert np.abs(a - b)[_muscles(masks)].max() <= TOLERANCIA_AUTO


def test_escala_fons_zero_greix_u():
    img, masks, ver = _cas()
    r = relative_intensity_t1(img, ver["referencies"]).data
    refs = ver["referencies"]
    for k in range(r.shape[0]):
        assert abs(np.median(r[k][refs["fons"][k]])) < 1e-6
        assert abs(np.median(r[k][refs["greix_subcutani"][k]]) - 1.0) < 1e-6
    assert 0.2 < np.median(r[_muscles(masks)]) < 0.45  # múscul (I_MUSCUL = 0,30, amb greix intern)


def test_conserva_els_nan_i_un_tall_sense_dades_dona_el_motiu():
    img, _, ver = _cas()
    d = np.asarray(img.data, np.float32).copy()
    d[:, :, :10] = np.nan
    d[2] = np.nan
    nou, inf = relative_intensity_t1_detallat(dataclasses.replace(img, data=d), ver["referencies"])
    assert np.isnan(nou.data[:, :, :10]).all() and np.isnan(nou.data[2]).all()
    assert inf[2]["motiu"] == "SENSE_FONS" and inf[1]["motiu"] is None
    assert np.isfinite(nou.data[1][:, 10:]).all()
    assert "talls_sense_referencia=[2]" in nou.transformacions[-1]


def test_tall_sense_greix_o_amb_contrast_invalid_queda_nan():
    img, _, ver = _cas()
    refs = dict(ver["referencies"])
    g = np.asarray(refs["greix_subcutani"]).copy()
    g[4] = False
    refs["greix_subcutani"] = g
    nou, inf = relative_intensity_t1_detallat(img, refs)
    assert inf[4]["motiu"] == "SENSE_GREIX_SUBCUTANI" and np.isnan(nou.data[4]).all()
    refs2 = {"fons": ver["referencies"]["greix_subcutani"], "greix_subcutani": ver["referencies"]["fons"]}
    nou2, inf2 = relative_intensity_t1_detallat(img, refs2)
    assert all(f["motiu"] == "CONTRAST_INVALID" for f in inf2) and np.isnan(nou2.data).all()


def test_tracabilitat_n4_i_nlm():
    img, _, ver = _cas()
    sense = relative_intensity_t1(img, ver["referencies"])
    assert "n4=no" in sense.transformacions[-1] and "nlm=no" in sense.transformacions[-1]
    amb = relative_intensity_t1(dataclasses.replace(img, transformacions=["n4(shrink=4)"]), ver["referencies"])
    assert amb.transformacions[0] == "n4(shrink=4)" and "n4=si" in amb.transformacions[-1]
    with pytest.raises(RelativeIntensityError) as e:
        relative_intensity_t1(dataclasses.replace(img, transformacions=["nlm_rician()"]), ver["referencies"])
    assert _codi(e) == "ENTRADA_AMB_NLM"


def test_errors_d_entrada():
    img, _, ver = _cas()
    with pytest.raises(RelativeIntensityError) as e:
        relative_intensity_t1(img, {"fons": ver["referencies"]["fons"]})
    assert _codi(e) == "REFERENCIA_ABSENT"
    with pytest.raises(RelativeIntensityError) as e:
        relative_intensity_t1(img, {"fons": ver["referencies"]["fons"][:2],
                                    "greix_subcutani": ver["referencies"]["greix_subcutani"]})
    assert _codi(e) == "REFERENCIA_INVALIDA"
    stir = dataclasses.replace(img, series=dataclasses.replace(img.series, sequence=SequenceClass.STIR))
    with pytest.raises(RelativeIntensityError) as e:
        relative_intensity_t1(stir, ver["referencies"])
    assert _codi(e) == "SEQUENCIA_NO_T1"


def test_resultat_nou_de_nomes_lectura_i_entrada_intacta():
    img, _, ver = _cas()
    abans = np.asarray(img.data).copy()
    nou = relative_intensity_t1(img, ver["referencies"])
    assert nou is not img and nou.data.dtype == np.float32 and not nou.data.flags.writeable
    assert nou.es_original is False and nou.geometry == img.geometry
    assert np.array_equal(np.asarray(img.data), abans) and img.transformacions == []


@pytest.mark.parametrize("d1", [False, True], ids=["original", "D1"])
def test_compatible_amb_el_greix_t1_de_r3(d1):
    from muscledecode.processing.quantification.fat_t1 import fat_t1_tots
    img, masks, ver = _cas()
    seg = ExpertImportSegmenter().segment(img, {"anotacions": masks})
    rel = relative_intensity_t1(img, seg.referencies)
    # La prova original es va definir amb ajust lliure per múscul. D1 és l'ajust conjunt actual.
    opcions = {} if d1 else dict(abast="muscul", ancorar_greix=False, variancia_comuna=False)
    res = fat_t1_tots(rel, seg.masks, focus_min_mm2=10.0, **opcions)
    ver_res = fat_t1_tots(relativa_des_de_veritat(img, ver), masks, focus_min_mm2=10.0, **opcions)
    assert set(res) == set(masks)
    for rid, r in res.items():
        assert r.avaluable and ver_res[rid].avaluable
        fa = r.mesures["fraccio_area_greix_t1"].valor
        fb = ver_res[rid].mesures["fraccio_area_greix_t1"].valor
        if not d1:
            assert abs(fa - fb) <= 0.005, (rid, fa, fb)
            continue
        # D1 classifica vòxels sencers. Limitem el desacord espacial, sense compensar
        # canvis de signe oposat a la mateixa regió (vegeu docs/r2_intensitat_relativa.md).
        assert r.ajust.ancorat and r.ajust.variancia_comuna and r.ajust.abast == "conjunt"
        assert r.retall == ver_res[rid].retall
        a, b = r.prob_greix, ver_res[rid].prob_greix
        assert np.array_equal(np.isfinite(a), np.isfinite(b))
        n = np.isfinite(a).sum()
        canvis = np.count_nonzero((a > 0.5) != (b > 0.5))
        assert canvis <= 0.001 * n, (rid, canvis, n)
        assert abs(fa - fb) <= 100 * canvis / n + 1e-10, (rid, fa, fb)
