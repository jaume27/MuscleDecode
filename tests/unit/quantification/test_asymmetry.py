"""Asimetria dreta/esquerra (R3 · JA-4): fórmula de la secció 5.12, dades absents i fantoma asimètric."""
from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest

from muscledecode.model.types import (
    Estat, EvidenciaVisual, Mesura, MotiuNoAvaluable, MuscleId, RegionObservation, SequenceClass,
)
from muscledecode.processing.quantification.asymmetry import (
    CLAUS_ASIMETRIA, afegeix_contralateral, asymmetry, parelles,
)
from muscledecode.processing.quantification.regions import observa_regions
from r3_quant_helpers import RECOMANADA, fantoma_rel, mascara
from tools.synthetic import default_thigh_muscles, make_phantom
from tools.synthetic.relativa import relativa_des_de_veritat


def _m(valor, unitat, origen="motor1"):
    return Mesura(Estat.AVALUABLE, valor, unitat, sequencia=SequenceClass.T1, origen=origen)


def _na(codi=MotiuNoAvaluable.MASCARA_INSUFICIENT, motiu="massa petita"):
    return Mesura(Estat.NO_AVALUABLE, motiu_codi=codi, motiu=motiu, origen="motor1")


def _regio(lat: str, volum=None, greix=None, muscul="vast_lateral") -> RegionObservation:
    mk = mascara(np.ones((2, 3, 3), bool), muscul=muscul, costat=lat)
    mes = {}
    if volum is not None:
        mes["volum"] = volum
    if greix is not None:
        mes["fraccio_area_greix_t1"] = greix
    rid = mk.muscle.id_regio
    return RegionObservation(mk.muscle, mk, mes, {}, {}, {}, [], {},
                             evidencia_visual=[EvidenciaVisual(rid, 0, (0.0, 0.0, 0.0), mk.etiqueta_mascara)])


def test_formules_de_la_seccio_5_12():
    d = _regio("D", _m(120.0, "cm3"), _m(40.0, "%"))
    e = _regio("E", _m(80.0, "cm3"), _m(25.0, "%"))
    c = asymmetry(d, e)
    assert set(c) == set(CLAUS_ASIMETRIA)
    assert math.isclose(c["index_asimetria_volum"].valor, 100.0 * 40.0 / 100.0) and c["index_asimetria_volum"].unitat == "%"
    assert math.isclose(c["delta_greix_pp"].valor, 15.0) and c["delta_greix_pp"].unitat == "pp"
    assert c["delta_greix_pp"].parametres["parella"] == ["cuixa.vast_lateral.D", "cuixa.vast_lateral.E"]
    assert c["delta_greix_pp"].parametres["definicio"] == "D − E"


def test_signe_negatiu_si_l_esquerra_es_mes_gran():
    c = asymmetry(_regio("D", _m(80.0, "cm3"), _m(10.0, "%")), _regio("E", _m(120.0, "cm3"), _m(30.0, "%")))
    assert c["index_asimetria_volum"].valor == pytest.approx(-40.0)
    assert c["delta_greix_pp"].valor == pytest.approx(-20.0)


def test_simetric_es_zero_i_no_es_marca_rellevant():
    c = asymmetry(_regio("D", _m(100.0, "cm3"), _m(20.0, "%")), _regio("E", _m(100.0, "cm3"), _m(20.0, "%")))
    assert c["index_asimetria_volum"].valor == 0.0 and c["delta_greix_pp"].valor == 0.0
    assert all("rellevant" not in m.parametres for m in c.values())


@pytest.mark.parametrize("costat", ["D", "E"])
def test_no_avaluable_propaga_el_codi_del_costat_que_bloqueja(costat):
    codi = MotiuNoAvaluable.VALORS_NO_FINITS
    d = _regio("D", _m(100.0, "cm3"), _na(codi, "sense Ĩ") if costat == "D" else _m(20.0, "%"))
    e = _regio("E", _m(90.0, "cm3"), _na(codi, "sense Ĩ") if costat == "E" else _m(20.0, "%"))
    c = asymmetry(d, e)
    assert c["delta_greix_pp"].estat is Estat.NO_AVALUABLE and c["delta_greix_pp"].motiu_codi is codi
    assert f"costat {costat}" in c["delta_greix_pp"].motiu
    assert c["index_asimetria_volum"].estat is Estat.AVALUABLE


def test_mesura_absent_o_experta_no_dona_asimetria():
    assert asymmetry(_regio("D"), _regio("E")) == {}
    c = asymmetry(_regio("D", _m(100.0, "cm3", origen="expert")), _regio("E", _m(90.0, "cm3")))
    assert "index_asimetria_volum" not in c


def test_rebutja_parelles_incorrectes_i_unitats_diferents():
    with pytest.raises(ValueError):
        asymmetry(_regio("E", _m(1.0, "cm3")), _regio("D", _m(1.0, "cm3")))
    with pytest.raises(ValueError):
        asymmetry(_regio("D", _m(1.0, "cm3")), _regio("E", _m(1.0, "cm3"), muscul="vast_medial"))
    with pytest.raises(ValueError):
        asymmetry(_regio("D", greix=_m(20.0, "%")), _regio("E", greix=_m(0.2, "fraccio")))


def test_afegeix_contralateral_nomes_als_parells_i_sense_modificar_l_entrada():
    d, e = _regio("D", _m(100.0, "cm3")), _regio("E", _m(90.0, "cm3"))
    sol = _regio("D", _m(50.0, "cm3"), muscul="sartori")
    entrada = {d.id_regio: d, e.id_regio: e, sol.id_regio: sol}
    out = afegeix_contralateral(entrada)
    assert parelles(entrada) == [(d.id_regio, e.id_regio)]
    assert out[d.id_regio].contralateral == out[e.id_regio].contralateral != {}
    assert out[sol.id_regio] is sol and out[sol.id_regio].contralateral == {}
    assert d.contralateral == {} and e.contralateral == {} and list(out) == list(entrada)


def test_fantoma_asimetric_recupera_la_diferencia_de_greix():
    """Fantoma amb vast lateral dret 45 % (perifèric) i esquerre 10 %: Δ ≈ 35 pp; volum simètric."""
    img, masks, ver = make_phantom(seed=3, shape=(4, 128, 224), sigma_soroll=0.03,
                                   muscles=default_thigh_muscles(per_costat={"E": {"vast_lateral": (0.10, "homogeni")}}))
    rel = relativa_des_de_veritat(img, ver)
    obs = observa_regions(rel, masks, focus_min_mm2=0.0, **RECOMANADA).observacions
    c = obs["cuixa.vast_lateral.D"].contralateral
    veritat = 100.0 * (ver["fraccio_area_greix"]["cuixa.vast_lateral.D"] - ver["fraccio_area_greix"]["cuixa.vast_lateral.E"])
    assert c["delta_greix_pp"].valor == pytest.approx(veritat, abs=3.0)
    assert abs(c["index_asimetria_volum"].valor) < 1.0
    assert obs["cuixa.vast_lateral.E"].contralateral == c
    # els músculs simètrics del fantoma: Δ petit
    assert abs(obs["cuixa.recte_femoral.D"].contralateral["delta_greix_pp"].valor) < 3.0


def test_sense_l_altre_costat_no_hi_ha_contralateral():
    rel, masks, _ = fantoma_rel(seed=1, sigma=0.05)
    ms = dict(masks)
    ms["cuixa.sartori.E"] = dataclasses.replace(ms["cuixa.sartori.E"], data=np.zeros_like(ms["cuixa.sartori.E"].data))
    obs = observa_regions(rel, ms, focus_min_mm2=0.0, **RECOMANADA).observacions
    assert "cuixa.sartori.E" not in obs and obs["cuixa.sartori.D"].contralateral == {}
