"""JA-17 · Contracte R3 del YAML i límits de l'escala interna amb dades sintètiques."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml

from muscledecode.domain.grading import ESCALA_MERCURI, Thresholds, escales_t1, mercuri
from muscledecode.model.types import Estat, MotiuNoAvaluable, MuscleId
from muscledecode.processing.quantification.fat_t1 import fat_t1, fat_t1_tots
from r3_quant_helpers import geometria, mascara, volum


def config():
    return yaml.safe_load((Path(__file__).resolve().parents[3] / "config/default.yaml").read_text(encoding="utf-8"))


def cas(n):
    rel = volum(np.where(np.arange(100).reshape(1, 10, 10) < n, 1.0, 0.3))
    mask = mascara(np.ones_like(rel.data, bool))
    mid = replace(mask.muscle, compartiment="anterior")
    return rel, replace(mask, muscle=mid)


@pytest.mark.parametrize("percentatge,grau", [(0, None), (29, None), (30, 3), (60, 3), (61, None), (100, None)])
def test_limits_musculars_del_yaml_amb_focus_pendents(percentatge, grau):
    c = config()
    assert c["quantificacio_t1"] == dict(metode="gmm2", abast="conjunt", ancorar_greix=True, variancia_comuna=True)
    assert c["grading"]["politica_no_calibrat"] == "no_avaluable"
    assert c["demo"]["focus_min_mm2"] == 0 and "focus_min_mm2" not in c.get("quantificacio", {})
    rel, m = cas(percentatge)
    rid = m.muscle.id_regio
    # El segon múscul aporta ambdues classes fins i tot als extrems 0 i 100.
    rel = volum(np.concatenate([rel.data, cas(50)[0].data], axis=2))
    esquerra = np.indices(rel.data.shape)[2] >= 10
    m = replace(m, data=~esquerra)
    e = replace(m, muscle=replace(m.muscle, lateralitat="E"), data=esquerra)
    out = fat_t1_tots(rel, {rid: m, e.muscle.id_regio: e}, focus_min_mm2="pendent",
                     **c["quantificacio_t1"])[rid].mesures
    assert out["fraccio_area_greix_t1"].valor == pytest.approx(percentatge)
    for k in ("n_focus", "focus_max_mm2"):
        assert out[k].valor is None and out[k].motiu_codi is MotiuNoAvaluable.LLINDAR_NO_CALIBRAT
    g = escales_t1(out, Thresholds.des_de_config(c["grading"]))[ESCALA_MERCURI]
    assert g.valor == grau
    if grau is None:
        assert g.estat is Estat.NO_AVALUABLE and g.motiu_codi is MotiuNoAvaluable.LLINDAR_NO_CALIBRAT


@pytest.mark.parametrize("politica", ["rang", "no_avaluable"])
def test_sector_corregit_no_rep_grau_ni_al_tram_central(politica):
    rel, m = cas(45)
    sector = replace(m, muscle=MuscleId("cuixa", "compartiment_anterior", "D", "anterior"),
                     font="corregit_metge")
    out = fat_t1(rel, sector, metode="llindar", llindar=0.5, focus_min_mm2="pendent").mesures
    llindars = Thresholds(politica_no_calibrat=politica)
    f = out["fraccio_area_greix_t1"]
    assert f.valor == 45 and f.parametres["ambit_regio"] == "compartiment"
    assert escales_t1(out, llindars) == {}
    assert mercuri(f, llindars).motiu_codi is MotiuNoAvaluable.LLINDAR_NO_CALIBRAT


@pytest.mark.parametrize("conn,minim,n,maxim", [(4, 0.4, 4, 0.4), (8, 0.8, 2, 0.8), (8, 0.81, 0, 0)])
def test_focus_per_tall_connectivitat_i_area_fisica(conn, minim, n, maxim):
    geom = geometria((0.5, 0.8), dz=8.4)
    data = np.zeros((2, 5, 5))
    data[:, 1, 1] = data[:, 2, 2] = 1.0
    res = fat_t1(volum(data, geom), mascara(np.ones_like(data, bool), geom),
                 metode="llindar", llindar=0.5, focus_min_mm2=minim, connectivitat_focus=conn).mesures
    assert res["n_focus"].unitat == "focus" and res["n_focus"].valor == n
    assert res["focus_max_mm2"].unitat == "mm2" and res["focus_max_mm2"].valor == pytest.approx(maxim)
    assert res["fraccio_area_greix_t1"].valor == 8


def test_tot_el_senyal_a_la_referencia_no_es_zero():
    rel, m = cas(100)
    out = fat_t1_tots(rel, {m.muscle.id_regio: m}, focus_min_mm2="pendent",
                     **config()["quantificacio_t1"])[m.muscle.id_regio].mesures
    f = out["fraccio_area_greix_t1"]
    assert f.valor is None and f.motiu_codi is MotiuNoAvaluable.DISTRIBUCIO_UNIMODAL
    assert f.parametres["incidencia_calcul"] == "GMM_SENSE_SEPARACIO"
