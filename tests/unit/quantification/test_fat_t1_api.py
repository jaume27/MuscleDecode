"""fat_t1: contracte de sortida, validació d'entrades, no_avaluable i immutabilitat (R3)."""
from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest

from muscledecode.processing.quantification import (CLAUS, METODES, AjustT1, ResultatGreixT1, ajusta_gmm_t1,
                                                    fat_t1, fat_t1_tots)
from muscledecode.model.types import MOTIUS_PROVISIONALS, Estat, Mesura, MotiuNoAvaluable, SequenceClass
from muscledecode.model.validate import load_schema
from r3_quant_helpers import RECOMANADA, fantoma_rel, geometria, mascara, volum

PARAMS = {"llindar": dict(llindar=0.65), "midgrey": dict(radi_mm=3.0, constant_c=0.0, finestra="quadrada")}


def cas_simple(seed=0, n=2000):
    """Un tall amb un múscul quadrat: 70 % múscul (0,3) i 30 % greix (1,0), amb soroll petit."""
    rng = np.random.default_rng(seed)
    d = np.zeros((1, 60, 60))
    m = np.zeros_like(d, bool)
    m[0, 10:50, 10:50] = True
    vals = np.where(rng.random(1600) < 0.3, 1.0, 0.3) + rng.normal(0, 0.03, 1600)
    d[0, 10:50, 10:50] = vals.reshape(40, 40)
    return volum(d), mascara(m)


# ------------------------------------------------------------------ contracte de sortida
@pytest.mark.parametrize("metode", METODES)
def test_sortida_te_les_tres_mesures_ben_formades(metode):
    rel, mk = cas_simple()
    r = fat_t1(rel, mk, metode, focus_min_mm2=0.0, **PARAMS.get(metode, {}))
    assert isinstance(r, ResultatGreixT1)
    assert set(r.mesures) == set(CLAUS)
    assert r.id_regio == "cuixa.vast_lateral.D"
    for clau, m in r.mesures.items():
        assert isinstance(m, Mesura)
        assert m.estat is Estat.AVALUABLE
        assert m.capa == "semiquantitativa"
        assert m.sequencia is SequenceClass.T1
        assert m.metode and isinstance(m.parametres, dict)
        assert math.isfinite(m.valor)
    assert r.mesures["fraccio_area_greix_t1"].unitat == "%"
    assert r.mesures["n_focus"].unitat == "focus"
    assert r.mesures["focus_max_mm2"].unitat == "mm2"
    assert r.mesures["fraccio_area_greix_t1"].criteri_ref == ["lawal_2021"]
    assert 0.0 <= r.mesures["fraccio_area_greix_t1"].valor <= 100.0
    assert r.avaluable


def test_el_nom_del_metode_no_diu_fraccio_de_greix():
    """Secció 5.7: no és PDFF i mai s'anomena «fracció de greix»."""
    rel, mk = cas_simple()
    for metode in METODES:
        r = fat_t1(rel, mk, metode, focus_min_mm2=0.0, **PARAMS.get(metode, {}))
        assert "fracció de greix" not in r.mesures["fraccio_area_greix_t1"].metode.lower()
        assert "pdff" not in r.mesures["fraccio_area_greix_t1"].metode.lower()


def test_mapa_de_probabilitat_retallat_nomes_lectura_i_nan_fora():
    rel, mk = cas_simple()
    r = fat_t1(rel, mk, focus_min_mm2=0.0)
    assert r.retall == (slice(0, 1), slice(10, 50), slice(10, 50))
    assert r.prob_greix.shape == (1, 40, 40)
    assert r.prob_greix.dtype == np.float32
    assert not r.prob_greix.flags.writeable
    assert np.all((r.prob_greix >= 0) & (r.prob_greix <= 1))
    m = np.zeros((1, 60, 60), bool)
    m[0, 10:50, 10:50] = True
    m[0, 20, 20] = False
    r2 = fat_t1(rel, mascara(m), focus_min_mm2=0.0)
    assert math.isnan(r2.prob_greix[0, 10, 10])


def test_fraccio_per_tall_amb_nan_als_talls_sense_muscul():
    rel, masks, ver = fantoma_rel(seed=0, sigma=0.03, talls=(1, 3))
    r = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **RECOMANADA)
    for res in r.values():
        f = res.fraccio_per_tall
        assert f.shape == (4,) and not f.flags.writeable
        assert math.isnan(f[0]) and math.isnan(f[3]) and np.isfinite(f[1:3]).all()


def test_parametres_declaren_el_metode_i_l_ajust():
    rel, mk = cas_simple()
    p = fat_t1(rel, mk, focus_min_mm2=0.0, ancorar_greix=True, variancia_comuna=True).mesures[
        "fraccio_area_greix_t1"].parametres
    assert p["metode_id"] == "gmm2" and p["abast"] == "muscul"
    assert p["ancorat"] is True and p["variancia_comuna"] is True
    assert p["classificacio_monotona"] is True
    assert set(p["gmm"]) >= {"mu_muscul", "mu_greix", "bic", "components_bic", "convergit"}
    assert p["n_voxels_mascara"] == 1600 and p["n_voxels_exclosos_no_finits"] == 0
    assert "ponderacio" in p
    pf = fat_t1(rel, mk, focus_min_mm2=4.0).mesures["n_focus"].parametres
    assert "PROVISIONAL" in pf["definicio"] and pf["focus_min_mm2"] == 4.0 and pf["connectivitat"] == 8


# ------------------------------------------------------------------ validació d'entrades
def test_focus_min_es_obligatori():
    rel, mk = cas_simple()
    with pytest.raises(TypeError):
        fat_t1(rel, mk)  # type: ignore[call-arg]


@pytest.mark.parametrize("kw", [
    dict(metode="kmeans"),
    dict(abast="estacio"),
    dict(focus_min_mm2=-1.0),
    dict(focus_min_mm2=math.nan),
    dict(connectivitat_focus=6),
    dict(min_voxels=0),
    dict(min_voxels=True),
    dict(min_voxels=2.5),
    dict(ancorar_greix=1),
    dict(variancia_comuna="si"),
    dict(metode="llindar"),
    dict(metode="llindar", llindar=math.inf),
    dict(metode="midgrey", constant_c=0.0, finestra="quadrada"),
    dict(metode="midgrey", radi_mm=0.0, constant_c=0.0, finestra="quadrada"),
    dict(metode="midgrey", radi_mm=3.0, finestra="quadrada"),
    dict(metode="midgrey", radi_mm=3.0, constant_c=0.0),
    dict(metode="midgrey", radi_mm=3.0, constant_c=0.0, finestra="hexagonal"),
    dict(metode="otsu", nbins=1),
    dict(metode="lineal", mu_muscul=1.0),
    dict(metode="lineal", mu_muscul=math.nan),
], ids=lambda kw: ",".join(f"{k}={v}" for k, v in kw.items()))
def test_parametres_invalids(kw):
    rel, mk = cas_simple()
    kw = {"focus_min_mm2": 0.0, **kw}
    metode = kw.pop("metode", "gmm2")
    with pytest.raises(ValueError):
        fat_t1(rel, mk, metode, **kw)


def test_forma_diferent_dona_error():
    rel, _ = cas_simple()
    with pytest.raises(ValueError, match="forma"):
        fat_t1(rel, mascara(np.ones((1, 30, 30), bool)), focus_min_mm2=0.0)


def test_afi_diferent_dona_error():
    rel, mk = cas_simple()
    mk2 = dataclasses.replace(mk, geometry=geometria(spacing_xy=(0.9, 0.9)))
    with pytest.raises(ValueError, match="afins"):
        fat_t1(rel, mk2, focus_min_mm2=0.0)


@pytest.mark.parametrize("spacing", [(1.0001, 1, 5), (1, 0.9, 5), (1, 1, 4)])
def test_mateix_afi_amb_espaiat_diferent_es_rebutja(spacing):
    rel, mk = cas_simple()
    mk = dataclasses.replace(mk, geometry=dataclasses.replace(mk.geometry, spacing_mm=spacing))
    with pytest.raises(ValueError, match="spacing_mm"):
        fat_t1(rel, mk, focus_min_mm2=0.0)
    with pytest.raises(ValueError, match="spacing_mm"):
        fat_t1_tots(rel, {mk.muscle.id_regio: mk}, focus_min_mm2=0.0)


def test_espaiat_compartit_incoherent_amb_afi_es_rebutja():
    rel, mk = cas_simple()
    g = dataclasses.replace(rel.geometry, spacing_mm=(1, 1, 7))
    with pytest.raises(ValueError, match="spacing_mm"):
        fat_t1(dataclasses.replace(rel, geometry=g), dataclasses.replace(mk, geometry=g), focus_min_mm2=0.0)


def test_espaiat_amb_arrodoniment_numeric_es_compatible():
    rel, mk = cas_simple()
    g = dataclasses.replace(mk.geometry, spacing_mm=(1.0000001, 1, 5))
    r = fat_t1(rel, dataclasses.replace(mk, geometry=g), focus_min_mm2=0.0)
    assert r.mesures["fraccio_area_greix_t1"].estat is Estat.AVALUABLE


def test_volum_no_3d_dona_error():
    _, mk = cas_simple()
    rel2 = volum(np.zeros((60, 60)))
    with pytest.raises(ValueError):
        fat_t1(rel2, mk, focus_min_mm2=0.0)


def test_conjunt_sense_ajust_dona_error():
    rel, mk = cas_simple()
    with pytest.raises(ValueError, match="ajust"):
        fat_t1(rel, mk, abast="conjunt", focus_min_mm2=0.0)


def test_ajust_incoherent_dona_error():
    rel, mk = cas_simple()
    aj = ajusta_gmm_t1(np.asarray(rel.data)[mk.data], abast="conjunt", ancorar_greix=True)
    with pytest.raises(ValueError):
        fat_t1(rel, mk, abast="conjunt", ajust=aj, ancorar_greix=False, focus_min_mm2=0.0)
    with pytest.raises(ValueError):
        fat_t1(rel, mk, abast="conjunt", ajust=aj, ancorar_greix=True, variancia_comuna=True, focus_min_mm2=0.0)


def test_tots_clau_incoherent_dona_error():
    rel, mk = cas_simple()
    with pytest.raises(ValueError, match="id_regio"):
        fat_t1_tots(rel, {"cuixa.gracil.E": mk}, focus_min_mm2=0.0)


def test_tots_valida_parametres_abans_de_calcular():
    rel, mk = cas_simple()
    with pytest.raises(ValueError):
        fat_t1_tots(rel, {mk.muscle.id_regio: mk}, "midgrey", focus_min_mm2=0.0)


# ------------------------------------------------------------------ no_avaluable
def _comprova_na(r, codi):
    assert not r.avaluable
    for m in r.mesures.values():
        assert m.estat is Estat.NO_AVALUABLE
        assert m.motiu_codi is codi and m.motiu
        assert m.valor is None
    assert r.prob_greix is None


def test_mascara_no_identificable():
    rel, mk = cas_simple()
    _comprova_na(fat_t1(rel, dataclasses.replace(mk, estat="no_identificable"), focus_min_mm2=0.0),
                 MotiuNoAvaluable.MASCARA_NO_IDENTIFICABLE)


@pytest.mark.parametrize("n", [0, 1, 9])
def test_mascara_massa_petita(n):
    rel, _ = cas_simple()
    m = np.zeros((1, 60, 60), bool)
    m[0, 20, 20:20 + n] = True
    _comprova_na(fat_t1(rel, mascara(m), focus_min_mm2=0.0), MotiuNoAvaluable.MASCARA_INSUFICIENT)


def test_mascara_de_10_voxels_ja_es_mesura():
    rel, _ = cas_simple()
    m = np.zeros((1, 60, 60), bool)
    m[0, 20, 20:30] = True
    r = fat_t1(rel, mascara(m), "llindar", llindar=0.65, focus_min_mm2=0.0)
    assert r.avaluable


def test_min_voxels_configurable():
    rel, _ = cas_simple()
    m = np.zeros((1, 60, 60), bool)
    m[0, 20, 20:30] = True
    _comprova_na(fat_t1(rel, mascara(m), "llindar", llindar=0.65, focus_min_mm2=0.0, min_voxels=11),
                 MotiuNoAvaluable.MASCARA_INSUFICIENT)


def test_tot_nan_dona_valors_no_finits():
    rel, mk = cas_simple()
    _comprova_na(fat_t1(volum(np.full((1, 60, 60), np.nan)), mk, focus_min_mm2=0.0),
                 MotiuNoAvaluable.VALORS_NO_FINITS)


def test_nan_parcial_s_exclou_i_es_compta():
    rel, mk = cas_simple()
    d = np.array(rel.data)
    d[0, 10:20, 10:50] = np.nan     # 400 vòxels sense referència
    r = fat_t1(volum(d), mk, "llindar", llindar=0.65, focus_min_mm2=0.0)
    p = r.mesures["fraccio_area_greix_t1"].parametres
    assert p["n_voxels_exclosos_no_finits"] == 400 and p["n_voxels_mesurats"] == 1200
    vals = d[0, 20:50, 10:50]
    assert r.mesures["fraccio_area_greix_t1"].valor == pytest.approx(100 * (vals >= 0.65).mean())


def test_muscul_sa_sense_ancoratge_no_forca_una_classe_de_greix():
    """Secció 5.7: no forçar una classe de greix dins d'un múscul sa."""
    d = np.zeros((1, 60, 60))
    m = np.zeros_like(d, bool)
    m[0, 10:50, 10:50] = True
    d[0, 10:50, 10:50] = np.random.default_rng(0).normal(0.3, 0.03, (40, 40))
    r = fat_t1(volum(d), mascara(m), focus_min_mm2=0.0)
    # La llavor 0 arriba al límit d'iteracions. El BIC de K=2 no és interpretable.
    _comprova_na(r, MotiuNoAvaluable.QC_ARTEFACTE)
    assert r.ajust.k_bloquejants == (2,) and not r.ajust.unimodal
    # Amb senyal constant l'ajust sí que convergeix i el BIC prefereix K=1.
    constant = fat_t1(volum(np.full_like(d, 0.3)), mascara(m), focus_min_mm2=0.0)
    _comprova_na(constant, MotiuNoAvaluable.DISTRIBUCIO_UNIMODAL)
    assert constant.ajust.gmm.convergit and constant.ajust.unimodal
    ra = fat_t1(volum(d), mascara(m), focus_min_mm2=0.0, ancorar_greix=True)
    assert ra.avaluable and ra.mesures["fraccio_area_greix_t1"].valor < 0.5


def test_otsu_amb_valors_constants_no_es_avaluable():
    d = np.zeros((1, 60, 60))
    m = np.zeros_like(d, bool)
    m[0, 10:50, 10:50] = True
    d[m] = 0.3
    _comprova_na(fat_t1(volum(d), mascara(m), "otsu", focus_min_mm2=0.0), MotiuNoAvaluable.DISTRIBUCIO_UNIMODAL)


def test_codis_provisionals_son_strings_estables():
    """D8: els 4 codis del greix T1 són al model i a l'esquema, marcats com a provisionals."""
    esperats = {"MASCARA_NO_IDENTIFICABLE", "MASCARA_INSUFICIENT", "VALORS_NO_FINITS", "DISTRIBUCIO_UNIMODAL"}
    assert MOTIUS_PROVISIONALS == esperats
    assert all(MotiuNoAvaluable(c).provisional for c in esperats)
    assert not MotiuNoAvaluable.SEQUENCIA_ABSENT.provisional
    assert esperats <= set(load_schema()["$defs"]["motiu_codi"]["enum"])


# ------------------------------------------------------------------ immutabilitat i coherència
def test_no_modifica_les_entrades():
    rel, mk = cas_simple()
    d0, m0 = np.array(rel.data), np.array(mk.data)
    for metode in METODES:
        fat_t1(rel, mk, metode, focus_min_mm2=0.0, **PARAMS.get(metode, {}))
    np.testing.assert_array_equal(rel.data, d0)
    np.testing.assert_array_equal(mk.data, m0)
    assert rel.transformacions == ["prova"]


def test_resultat_determinista():
    rel, masks, _ = fantoma_rel(seed=2, sigma=0.05)
    a = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **RECOMANADA)
    b = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **RECOMANADA)
    for rid in a:
        assert a[rid].mesures["fraccio_area_greix_t1"].valor == b[rid].mesures["fraccio_area_greix_t1"].valor
        np.testing.assert_array_equal(a[rid].prob_greix, b[rid].prob_greix)


def test_tots_amb_abast_muscul_igual_que_un_per_un():
    rel, masks, _ = fantoma_rel(seed=1, sigma=0.05)
    tots = fat_t1_tots(rel, masks, focus_min_mm2=1.0, abast="muscul",
                       ancorar_greix=True, variancia_comuna=False)
    for rid, mk in masks.items():
        u = fat_t1(rel, mk, focus_min_mm2=1.0, ancorar_greix=True)
        for c in CLAUS:
            assert tots[rid].mesures[c].valor == u.mesures[c].valor


def test_d1_massa_poques_mostres_per_a_l_ajust_conjunt():
    data = np.ones((1, 1, 5))
    mk = mascara(data.astype(bool))
    rid = mk.muscle.id_regio
    r = fat_t1_tots(volum(data), {rid: mk}, min_voxels=1, focus_min_mm2=0)[rid]
    _comprova_na(r, MotiuNoAvaluable.MASCARA_INSUFICIENT)
    assert r.mesures["fraccio_area_greix_t1"].parametres["abast"] == "conjunt"


def test_d1_configuracio_i_signatura_coincideixen():
    from inspect import signature
    from muscledecode.app.config import load_config

    config = load_config().section("quantificacio_t1")
    assert config == RECOMANADA
    params = signature(fat_t1_tots).parameters
    assert {k: params[k].default for k in config} == config


def test_d1_per_defecte_equival_a_configuracio_explicita():
    rel, masks, _ = fantoma_rel(seed=2, sigma=0.05)
    defecte = fat_t1_tots(rel, masks, focus_min_mm2=0.0)
    explicit = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **RECOMANADA)
    assert len({id(r.ajust) for r in defecte.values()}) == 1
    for rid, r in defecte.items():
        assert r.avaluable and r.ajust.ancorat and r.ajust.variancia_comuna
        assert r.ajust.abast == "conjunt" and r.ajust.mu_greix == 1.0
        assert r.mesures == explicit[rid].mesures
        np.testing.assert_array_equal(r.prob_greix, explicit[rid].prob_greix)


def test_conjunt_comparteix_un_sol_ajust_amb_totes_les_regions():
    rel, masks, _ = fantoma_rel(seed=1, sigma=0.05)
    r = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **RECOMANADA)
    ajustos = {id(x.ajust) for x in r.values()}
    assert len(ajustos) == 1
    aj = next(iter(r.values())).ajust
    assert isinstance(aj, AjustT1) and set(aj.regions) == set(masks) and aj.abast == "conjunt"
    assert aj.mu_greix == 1.0 and aj.ancorat


def test_conjunt_exclou_mascares_no_avaluables_de_l_ajust():
    rel, masks, _ = fantoma_rel(seed=1, sigma=0.05)
    ms = dict(masks)
    rid = "cuixa.sartori.D"
    ms[rid] = dataclasses.replace(ms[rid], estat="no_identificable")
    r = fat_t1_tots(rel, ms, focus_min_mm2=0.0, **RECOMANADA)
    assert rid not in r["cuixa.gracil.D"].ajust.regions
    assert r[rid].mesures["n_focus"].motiu_codi is MotiuNoAvaluable.MASCARA_NO_IDENTIFICABLE


def test_conjunt_sense_cap_mascara_avaluable():
    rel, masks, _ = fantoma_rel(seed=1, sigma=0.05)
    ms = {rid: dataclasses.replace(m, estat="no_identificable") for rid, m in masks.items()}
    r = fat_t1_tots(rel, ms, focus_min_mm2=0.0, **RECOMANADA)
    assert all(not x.avaluable for x in r.values())


def test_tots_amb_diccionari_buit():
    rel, _ = cas_simple()
    assert fat_t1_tots(rel, {}, focus_min_mm2=0.0, **RECOMANADA) == {}


def test_ajust_amb_abast_muscul_dona_error():
    rel, mk = cas_simple()
    aj = ajusta_gmm_t1(np.asarray(rel.data)[mk.data], abast="conjunt")
    with pytest.raises(ValueError, match="abast='conjunt'"):
        fat_t1(rel, mk, focus_min_mm2=0.0, ajust=aj)


def test_focus_min_bool_dona_error():
    rel, mk = cas_simple()
    with pytest.raises(ValueError):
        fat_t1(rel, mk, focus_min_mm2=True)


def test_parametres_de_cada_mesura_son_independents():
    rel, mk = cas_simple()
    r = fat_t1(rel, mk, focus_min_mm2=0.0)
    r.mesures["n_focus"].parametres["prova"] = 1
    assert "prova" not in r.mesures["focus_max_mm2"].parametres
    assert "prova" not in r.mesures["fraccio_area_greix_t1"].parametres


def test_ajust_conjunt_gran_fa_servir_histograma():
    rel, masks, _ = fantoma_rel(seed=0, sigma=0.05, shape=(26, 128, 224))
    r = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **RECOMANADA)
    aj = next(iter(r.values())).ajust
    assert aj.gmm.n > 50_000 and aj.gmm.n_bins == 4096
