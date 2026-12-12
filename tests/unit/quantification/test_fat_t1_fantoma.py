"""fat_t1 sobre fantomes amb veritat coneguda (R3).

Toleràncies: ~1,5–2 vegades l'error observat el 12/12/2026 (vegeu el README de la quantificació).
⚠ El fantoma només té dues intensitats pures (múscul 0,3 i greix 1,0): aquests errors NO són
extrapolables a imatges reals. Serveixen per detectar regressions i comparar mètodes entre ells.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from scipy import ndimage

from muscledecode.processing.quantification import fat_t1_tots
from r3_quant_helpers import RECOMANADA, errors_pp, fantoma_rel
from tools.synthetic import I_MUSCUL, LAYOUT_CUIXA, default_thigh_muscles, make_phantom
from tools.synthetic.relativa import relativa_des_de_veritat

MUSCUL_ANCORAT_COMUNA = dict(metode="gmm2", abast="muscul", ancorar_greix=True, variancia_comuna=True)


def _err(cfg, **kw):
    rel, masks, ver = fantoma_rel(**kw)
    r = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **cfg)
    e = np.array(list(errors_pp(r, ver).values()))
    return r, ver, e


# ------------------------------------------------------------------ exactitud de la configuració recomanada
@pytest.mark.parametrize("cfg", [RECOMANADA, MUSCUL_ANCORAT_COMUNA], ids=["conjunt", "muscul"])
@pytest.mark.parametrize("sigma", [0.02, 0.05, 0.10])
@pytest.mark.parametrize("seed", [0, 1])
def test_error_petit_amb_gmm_ancorada_i_variancia_comuna(cfg, sigma, seed):
    r, _, e = _err(cfg, seed=seed, sigma=sigma)
    assert all(x.avaluable for x in r.values())
    assert np.abs(e).mean() < 2.0
    assert np.abs(e).max() < 6.0


@pytest.mark.parametrize("tipus", ["lineal", "radial"])
def test_biaix_residual_sense_n4_encara_acotat(tipus):
    """Ĩ només treu el biaix constant dins de cada tall; el biaix en pla queda (cal N4 de R2)."""
    _, _, e = _err(RECOMANADA, seed=4, sigma=0.05, biaix=(0.3, tipus))
    assert np.abs(e).mean() < 2.5 and np.abs(e).max() < 8.0


def test_intermuscular_de_muscul():
    _, _, e = _err(RECOMANADA, seed=2, sigma=0.05, intermuscular=I_MUSCUL)
    assert np.abs(e).mean() < 2.0 and np.abs(e).max() < 5.0


@pytest.mark.parametrize("patro", ["homogeni", "periferic", "central", "estriat", "focal"])
def test_tots_els_patrons_a_la_mateixa_fraccio(patro):
    fr = {n: (0.4, patro) for n in LAYOUT_CUIXA}
    img, masks, ver = make_phantom(seed=6, shape=(4, 128, 224), sigma_soroll=0.05,
                                   muscles=default_thigh_muscles(fraccions=fr))
    r = fat_t1_tots(relativa_des_de_veritat(img, ver), masks, focus_min_mm2=0.0, **RECOMANADA)
    e = np.array(list(errors_pp(r, ver).values()))
    assert np.abs(e).mean() < 4.0 and np.abs(e).max() < 10.0


def test_muscul_sa_no_s_inventa_greix():
    """Secció 9.3: múscul sa → no ha d'inventar greix."""
    for sigma in (0.02, 0.05, 0.10):
        r, ver, _ = _err(RECOMANADA, seed=3, sigma=sigma)
        for rid, f in ver["fraccio_area_greix"].items():
            if f == 0.0:
                assert r[rid].mesures["fraccio_area_greix_t1"].valor < 2.0, (sigma, rid)


def test_ordre_entre_musculs_es_conserva():
    from scipy.stats import spearmanr
    r, ver, _ = _err(RECOMANADA, seed=3, sigma=0.05)
    v = [r[k].mesures["fraccio_area_greix_t1"].valor for k in ver["fraccio_area_greix"]]
    t = [ver["fraccio_area_greix"][k] for k in ver["fraccio_area_greix"]]
    assert spearmanr(v, t)[0] > 0.95


def test_fraccio_per_tall_segueix_el_gradient():
    musc = default_thigh_muscles(fraccions={n: (0.4, "homogeni") for n in LAYOUT_CUIXA})
    for m in musc:
        m.pendent_z = 0.6
    img, masks, ver = make_phantom(seed=8, shape=(6, 128, 224), sigma_soroll=0.03, muscles=musc)
    r = fat_t1_tots(relativa_des_de_veritat(img, ver), masks, focus_min_mm2=0.0, **RECOMANADA)
    for rid, res in r.items():
        np.testing.assert_allclose(res.fraccio_per_tall, 100 * ver["fraccio_per_tall"][rid], atol=8.0)
        assert np.all(np.diff(res.fraccio_per_tall) > -3.0)   # creixent (amb soroll)


# ------------------------------------------------------------------ errors de contorn (secció 9.3)
def _canvia_contorn(masks, op, it):
    st = np.zeros((3, 3, 3), bool)
    st[1] = ndimage.generate_binary_structure(2, 1)          # només en pla
    f = ndimage.binary_erosion if op == "erosio" else ndimage.binary_dilation
    return {rid: dataclasses.replace(mk, data=f(np.asarray(mk.data), structure=st, iterations=it))
            for rid, mk in masks.items()}


def test_erosio_d_un_pixel_error_moderat():
    rel, masks, ver = fantoma_rel(seed=0, sigma=0.05)
    r = fat_t1_tots(rel, _canvia_contorn(masks, "erosio", 1), focus_min_mm2=0.0, **RECOMANADA)
    e = np.array(list(errors_pp(r, ver).values()))
    assert np.abs(e).mean() < 6.0


def test_dilatacio_cap_a_greix_intermuscular_sobreestima():
    """Troballa: una màscara 1 px massa gran entra al greix intermuscular i infla la fracció.
    El contorn importa molt més que el mètode."""
    rel, masks, ver = fantoma_rel(seed=0, sigma=0.05)
    biaixos = []
    for it in (1, 2):
        r = fat_t1_tots(rel, _canvia_contorn(masks, "dilatacio", it), focus_min_mm2=0.0, **RECOMANADA)
        biaixos.append(np.mean(list(errors_pp(r, ver).values())))
    assert 5.0 < biaixos[0] < biaixos[1]


def test_dilatacio_amb_intermuscular_de_muscul_mesura_la_nova_area_be():
    """Si fora del múscul no hi ha greix, la dilatació només dilueix la fracció (i es mesura bé)."""
    rel, masks, ver = fantoma_rel(seed=0, sigma=0.05, intermuscular=I_MUSCUL)
    ms = _canvia_contorn(masks, "dilatacio", 1)
    r = fat_t1_tots(rel, ms, focus_min_mm2=0.0, **RECOMANADA)
    for rid in masks:
        esperat = 100 * ver["fraccio_area_greix"][rid] * masks[rid].data.sum() / ms[rid].data.sum()
        assert r[rid].mesures["fraccio_area_greix_t1"].valor == pytest.approx(esperat, abs=4.0)


# ------------------------------------------------------------------ fantoma v0.3 i focus
def test_funciona_amb_musculs_que_no_ocupen_tots_els_talls():
    rel, masks, ver = fantoma_rel(seed=1, sigma=0.05, talls=(1, 3))
    r = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **RECOMANADA)
    e = np.array(list(errors_pp(r, ver).values()))
    assert np.abs(e).mean() < 2.5


def test_focal_te_un_focus_gran_i_homogeni_molts_petits():
    fr = {n: (0.3, "focal") for n in LAYOUT_CUIXA}
    img, masks, ver = make_phantom(seed=6, shape=(2, 128, 224), sigma_soroll=0.02,
                                   muscles=default_thigh_muscles(fraccions=fr))
    focal = fat_t1_tots(relativa_des_de_veritat(img, ver), masks, focus_min_mm2=4.0, **RECOMANADA)
    fr = {n: (0.3, "homogeni") for n in LAYOUT_CUIXA}
    img, masks, ver = make_phantom(seed=6, shape=(2, 128, 224), sigma_soroll=0.02,
                                   muscles=default_thigh_muscles(fraccions=fr))
    homo = fat_t1_tots(relativa_des_de_veritat(img, ver), masks, focus_min_mm2=4.0, **RECOMANADA)
    rid = "cuixa.adductor_major.D"
    area_greix_tall = 0.3 * masks[rid].data[0].sum()            # mm² (píxel d'1 mm)
    # focal: tot el greix d'un tall en un sol focus; ~1 focus per tall
    assert focal[rid].mesures["focus_max_mm2"].valor > 0.8 * area_greix_tall
    assert focal[rid].mesures["n_focus"].valor <= 2 * 2
    # homogeni: el greix es reparteix en més focus i el més gran és més petit
    assert homo[rid].mesures["n_focus"].valor > focal[rid].mesures["n_focus"].valor
    assert homo[rid].mesures["focus_max_mm2"].valor < focal[rid].mesures["focus_max_mm2"].valor


# ------------------------------------------------------------------ comparadors: només que funcionin
@pytest.mark.parametrize("cfg", [
    dict(metode="gmm2", abast="muscul", ancorar_greix=False, variancia_comuna=False),
    dict(metode="gmm2", abast="conjunt", ancorar_greix=False, variancia_comuna=False),
    dict(metode="gmm2_suau", abast="conjunt", ancorar_greix=False, variancia_comuna=False),
    dict(metode="lineal", abast="conjunt", ancorar_greix=True, variancia_comuna=False), dict(metode="otsu"),
    dict(metode="llindar", llindar=0.65),
    dict(metode="midgrey", radi_mm=15.0, constant_c=0.0, finestra="circular"),
], ids=lambda c: "-".join(str(v) for v in c.values()))
def test_comparadors_retornen_mesures_valides(cfg):
    rel, masks, _ = fantoma_rel(seed=0, sigma=0.05)
    r = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **cfg)
    for res in r.values():
        if res.avaluable:
            assert 0.0 <= res.mesures["fraccio_area_greix_t1"].valor <= 100.0
        else:
            assert res.mesures["fraccio_area_greix_t1"].motiu_codi.value == "DISTRIBUCIO_UNIMODAL"
