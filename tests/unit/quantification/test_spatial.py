"""Distribució espacial amb EDT (R3 · JA-7): perifèric vs central amb el mateix histograma global."""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from muscledecode.model.types import Estat, MotiuNoAvaluable
from muscledecode.processing.quantification import fat_t1
from muscledecode.processing.quantification.regions import observa_regions
from muscledecode.processing.quantification.spatial import (
    CLAUS_DISTRIBUCIO, distancia_normalitzada, distribucio_radial,
)
from r3_quant_helpers import RECOMANADA, fantoma_rel, mascara, volum
from tools.synthetic import default_thigh_muscles, make_phantom
from tools.synthetic.relativa import relativa_des_de_veritat


# ---------------------------------------------------------------- EDT normalitzada
def test_distancia_normalitzada_quadrat():
    m = np.zeros((21, 21), bool)
    m[3:18, 3:18] = True
    u = distancia_normalitzada(m, (1.0, 1.0))
    assert np.isnan(u[~m]).all() and np.isfinite(u[m]).all()
    assert u[10, 10] == pytest.approx(1.0) and u[m].min() > 0
    assert u[3, 10] < u[6, 10] < u[10, 10]                 # creix cap al centre


def test_banda_exclou_la_vora_i_si_es_massa_ampla_no_queda_res():
    m = np.zeros((21, 21), bool)
    m[3:18, 3:18] = True
    u = distancia_normalitzada(m, (1.0, 1.0), banda_mm=1.0)
    assert np.isnan(u[3, 10]) and np.isfinite(u[10, 10]) and u[np.isfinite(u)].min() > 0
    assert np.isnan(distancia_normalitzada(m, (1.0, 1.0), banda_mm=50.0)).all()
    assert np.isnan(distancia_normalitzada(np.zeros((5, 5), bool), (1.0, 1.0))).all()


def test_spacing_fisic_canvia_la_distancia():
    m = np.zeros((21, 21), bool)
    m[3:18, 3:18] = True
    iso = distancia_normalitzada(m, (1.0, 1.0))
    ani = distancia_normalitzada(m, (3.0, 1.0))          # píxels 3 vegades més alts
    assert not np.allclose(iso[m], ani[m])


def test_la_mascara_tocant_la_vora_de_l_array_no_falla():
    m = np.ones((9, 9), bool)
    u = distancia_normalitzada(m, (1.0, 1.0))
    assert np.isfinite(u).all() and u[0, 0] < u[4, 4] == pytest.approx(1.0)


# ---------------------------------------------------------------- casos fets a mà (llindar → classificació exacta)
def _cas(greix_a_la_vora: bool):
    d = np.zeros((1, 31, 31), np.float32)
    m = np.zeros((1, 31, 31), bool)
    m[0, 3:28, 3:28] = True
    vora = m.copy()
    vora[0, 6:25, 6:25] = False
    d[m] = 0.3
    d[vora if greix_a_la_vora else (m & ~vora)] = 1.0
    rel, mk = volum(d), mascara(m)
    return mk, fat_t1(rel, mk, "llindar", llindar=0.65, focus_min_mm2=0.0)


def test_greix_a_la_vora_es_periferic():
    mk, g = _cas(True)
    r = distribucio_radial(mk, g)
    assert set(r) == set(CLAUS_DISTRIBUCIO)
    assert r["greix_periferia"].valor > 50 and r["greix_centre"].valor == 0.0
    assert r["radial_periferic_central"].valor == pytest.approx(r["greix_periferia"].valor)
    assert r["radial_periferic_central"].unitat == "pp" and r["greix_centre"].unitat == "%"


def test_greix_al_centre_es_central():
    mk, g = _cas(False)
    r = distribucio_radial(mk, g)
    assert r["greix_periferia"].valor < 10 and r["greix_centre"].valor == 100.0
    assert r["radial_periferic_central"].valor < -90


def test_banda_queda_traçada_i_canvia_el_resultat():
    mk, g = _cas(True)
    r0, r2 = distribucio_radial(mk, g), distribucio_radial(mk, g, banda_mm=2.0)
    assert r0["radial_periferic_central"].parametres["banda_mm"] == 0.0
    assert r2["radial_periferic_central"].parametres["banda_mm"] == 2.0
    assert r2["greix_periferia"].valor < r0["greix_periferia"].valor


# ---------------------------------------------------------------- fantoma: mateix greix global, patró oposat
def test_fantoma_periferic_i_central_amb_la_mateixa_fraccio():
    img, ms, ver = make_phantom(seed=5, shape=(4, 128, 224), sigma_soroll=0.03, muscles=default_thigh_muscles(
        per_costat={"D": {"vast_lateral": (0.40, "periferic")}, "E": {"vast_lateral": (0.40, "central")}}))
    obs = observa_regions(relativa_des_de_veritat(img, ver), ms, focus_min_mm2=0.0, **RECOMANADA).observacions
    d, e = obs["cuixa.vast_lateral.D"], obs["cuixa.vast_lateral.E"]
    assert abs(d.mesures["fraccio_area_greix_t1"].valor - e.mesures["fraccio_area_greix_t1"].valor) < 3.0
    assert d.distribucio["radial_periferic_central"].valor > 50
    assert e.distribucio["radial_periferic_central"].valor < -50


def test_fantoma_patro_central_del_semitendinos():
    rel, masks, ver = fantoma_rel(seed=1, sigma=0.05)
    assert ver["patro"]["cuixa.semitendinos.D"] == "central"
    obs = observa_regions(rel, masks, focus_min_mm2=0.0, **RECOMANADA).observacions
    assert obs["cuixa.semitendinos.D"].distribucio["radial_periferic_central"].valor < 0


# ---------------------------------------------------------------- dades absents i entrades
def test_fraccio_no_avaluable_propaga_el_codi():
    mk, _ = _cas(True)
    g = fat_t1(volum(np.full((1, 31, 31), np.nan, np.float32)), mk, "llindar", llindar=0.65, focus_min_mm2=0.0)
    r = distribucio_radial(mk, g)
    assert all(v.estat is Estat.NO_AVALUABLE and v.motiu_codi is MotiuNoAvaluable.VALORS_NO_FINITS for v in r.values())


def test_regio_massa_petita_no_avaluable():
    m = np.zeros((1, 10, 10), bool)
    m[0, 2:6, 2:6] = True                                   # 16 vòxels: el centre en té pocs
    d = np.where(m, 0.3, 0.0).astype(np.float32)
    mk = mascara(m)
    g = fat_t1(volum(d), mk, "llindar", llindar=0.65, focus_min_mm2=0.0)
    r = distribucio_radial(mk, g)
    assert r["greix_centre"].estat is Estat.NO_AVALUABLE
    assert r["radial_periferic_central"].motiu_codi is MotiuNoAvaluable.MASCARA_INSUFICIENT
    assert "centre" in r["radial_periferic_central"].motiu


def test_metode_suau_fa_servir_la_probabilitat():
    rel, masks, _ = fantoma_rel(seed=1, sigma=0.05)
    rid = "cuixa.vast_lateral.D"
    g = fat_t1(rel, masks[rid], "gmm2_suau", focus_min_mm2=0.0)
    r = distribucio_radial(masks[rid], g)
    assert r["greix_periferia"].parametres["classificador"] == "P(greix)"


@pytest.mark.parametrize("kw", [dict(banda_mm=-1.0), dict(banda_mm=float("nan")), dict(banda_mm=True),
                                dict(min_voxels=0), dict(limits=(0.7, 0.3)), dict(limits=(0.0, 0.5))])
def test_parametres_invalids(kw):
    mk, g = _cas(True)
    with pytest.raises(ValueError):
        distribucio_radial(mk, g, **kw)


def test_resultat_d_un_altre_muscul_o_sense_mapa_es_rebutja():
    mk, g = _cas(True)
    with pytest.raises(ValueError):
        distribucio_radial(mascara(mk.data, muscul="sartori"), g)
    with pytest.raises(ValueError):
        distribucio_radial(mk, dataclasses.replace(g, prob_greix=None))
