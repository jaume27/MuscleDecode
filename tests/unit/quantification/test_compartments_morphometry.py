"""JA-12 · Mesures d'interval amb geometria coneguda i segmentació sintètica de R2."""
import json
from dataclasses import replace

import numpy as np
import pytest

from muscledecode.model.types import Estat, MotiuNoAvaluable, MuscleId, SequenceClass
from muscledecode.processing.quantification.compartments import morfometria_compartiment
from muscledecode.processing.quantification.morphometry import morphometry
from muscledecode.processing.segmentation import CompartmentSegmenter
from r3_quant_helpers import geometria, mascara
from tools.synthetic import make_phantom


def _compartiment(pixels=(100, 100, 100)):
    data = np.arange(144).reshape(1, 12, 12) < np.array(pixels)[:, None, None]
    m = mascara(data, geometria(spacing_xy=(0.5, 0.8), dz=5.0))
    return replace(m, muscle=MuscleId("cuixa", "compartiment_anterior", "D", "anterior"),
                   font="compartiments", revisio_requerida=True, confianca=None)


def _mesura(m, inici=0, fi=2, **opcions):
    params = {"volum_permes": True, "unions_estimades": (), **opcions}
    return morfometria_compartiment(m, inici, fi, **params)


def test_tres_talls_anisotrops_i_primer_maxim():
    m = _compartiment()
    r = _mesura(m)
    assert r.id_regio == "cuixa.compartiment_anterior.D"
    assert r.arees_mm2 == {0: 40, 1: 40, 2: 40}
    assert r.talls_valids == (0, 1, 2) and r.cobertura == 1
    assert r.trams == ((0, 2),) and r.tall_max == 0
    assert r.area_mitjana.valor == r.area_maxima.valor == 40
    assert r.area_mitjana.unitat == r.area_maxima.unitat == "mm2"
    assert r.volum.valor == pytest.approx(0.60) and r.volum.unitat == "cm3"
    assert r.volum.parametres["pas_mm"] == 5 and "Cavalieri" in r.volum.metode
    assert r.area_maxima.valor == pytest.approx(100 * morphometry(m)["csa_max"].valor)
    assert r.volum.valor == pytest.approx(morphometry(m)["volum"].valor)


def test_interval_inclusiu_i_maxim_en_indexs_globals():
    m = _compartiment((144, 50, 90, 90, 144))
    r = _mesura(m, 1, 3)
    assert r.arees_mm2 == {1: 20, 2: 36, 3: 36}
    assert r.tall_max == r.area_maxima.parametres["tall_index"] == 2
    assert r.area_mitjana.valor == pytest.approx(92 / 3)
    assert r.volum.valor == pytest.approx(0.46)
    assert r.volum.parametres["n_talls_seleccionats"] == 3


def test_buit_central_conserva_arees_sense_inventar_volum():
    r = _mesura(_compartiment((100, 0, 100)))
    assert r.cobertura == pytest.approx(2 / 3)
    assert r.arees_mm2 == {0: 40, 1: None, 2: 40} and r.omissions == {1: "SENSE_CONTORN"}
    assert r.talls_valids == (0, 2) and r.trams == ((0, 0), (2, 2))
    assert r.area_mitjana.valor == r.area_maxima.valor == 40
    assert r.volum.estat is Estat.NO_AVALUABLE and r.volum.valor is None
    assert "cobertura incompleta" in r.volum.motiu
    assert r.volum.motiu_codi is MotiuNoAvaluable.MASCARA_INSUFICIENT


@pytest.mark.parametrize("pixels", [(0, 100, 100), (100, 100, 0)])
def test_extrem_absent_tambe_impedeix_el_total(pixels):
    r = _mesura(_compartiment(pixels))
    assert len(r.trams) == 1 and r.volum.valor is None
    assert r.area_mitjana.valor == 40


def test_un_sol_tall_usa_el_pas_de_la_graella():
    r = _mesura(_compartiment(), 1, 1)
    assert r.cobertura == 1 and r.tall_max == 1
    assert r.volum.valor == pytest.approx(0.2) and r.trams == ((1, 1),)


@pytest.mark.parametrize("estat, pixels, codi", [
    ("ok", (0, 0, 0), MotiuNoAvaluable.MASCARA_INSUFICIENT),
    ("no_identificable", (100, 100, 100), MotiuNoAvaluable.MASCARA_NO_IDENTIFICABLE),
])
def test_sense_dades_no_es_zero(estat, pixels, codi):
    r = _mesura(replace(_compartiment(pixels), estat=estat))
    assert r.cobertura == 0 and not r.trams and not r.talls_valids and r.tall_max is None
    assert all(v is None for v in r.arees_mm2.values())
    for valor in (r.area_mitjana, r.area_maxima, r.volum):
        assert valor.estat is Estat.NO_AVALUABLE and valor.valor is None
        assert valor.motiu_codi is codi and valor.motiu


def test_unio_estimada_nomes_bloqueja_quan_es_travessa():
    m = _compartiment((100,) * 6)
    r = _mesura(m, 1, 4, unions_estimades=[1, 3, 5])
    assert r.cobertura == 1 and r.trams == ((1, 2), (3, 4))
    assert r.area_mitjana.valor == 40 and r.volum.valor is None
    assert "unió estimada" in r.volum.motiu
    assert r.volum.parametres["unions_estimades"] == [3]
    assert _mesura(m, 3, 4, unions_estimades=[1, 3, 5]).volum.valor == pytest.approx(0.4)


def test_qc_pot_bloquejar_nomes_volum_o_excloure_talls():
    m = _compartiment((100, 144, 50))
    r = _mesura(m, volum_permes=False)
    assert r.cobertura == 1 and r.tall_max == 1
    assert r.volum.valor is None and r.volum.motiu_codi is MotiuNoAvaluable.QC_ARTEFACTE
    r = _mesura(m, exclusions_qc={1: "truncament"})
    assert r.omissions == {1: "truncament"} and r.arees_mm2[1] is None
    assert r.area_mitjana.valor == 30 and r.tall_max == 0 and r.volum.valor is None
    r = _mesura(m, 1, 1, exclusions_qc={1: "truncament"})
    assert r.area_maxima.motiu_codi is MotiuNoAvaluable.QC_ARTEFACTE


@pytest.mark.parametrize("inici,fi", [(-1, 2), (1, 3), (2, 1), (False, 1), (1, 1.5)])
def test_rebutja_interval_invalid(inici, fi):
    with pytest.raises(ValueError):
        _mesura(_compartiment(), inici, fi)


@pytest.mark.parametrize("opcions", [
    {"unions_estimades": [0]}, {"unions_estimades": [3]}, {"exclusions_qc": {3: "fora"}},
    {"exclusions_qc": {0: " "}}, {"exclusions_qc": []}, {"volum_permes": "no"},
])
def test_rebutja_metadades_invalides(opcions):
    with pytest.raises((ValueError, TypeError)):
        _mesura(_compartiment(), **opcions)


def test_rebutja_entrades_incompatibles():
    m = _compartiment()
    for malament in (
        replace(m, muscle=MuscleId("cuixa", "vast_lateral", "D", "anterior")),
        replace(m, sequencia_base=SequenceClass.STIR),
        replace(m, data=m.data.astype(float)),
        replace(m, data=m.data[0]),
        replace(m, geometry=replace(m.geometry, spacing_mm=(1, 1, 5))),
    ):
        with pytest.raises(ValueError):
            _mesura(malament)


def test_corregit_conserva_costat_i_metadades_serialitzables():
    m = replace(_compartiment(), muscle=MuscleId("cuixa", "compartiment_medial", "E", "medial"),
                font="corregit_metge", revisio_requerida=False)
    r = _mesura(m, np.int64(1), np.int64(2), unions_estimades=[np.int64(2)])
    assert r.id_regio == "cuixa.compartiment_medial.E"
    assert r.volum.parametres["area_pixel_mm2"] == pytest.approx(0.4)
    for mesura in (r.area_mitjana, r.area_maxima, r.volum):
        json.dumps(mesura.to_dict(), allow_nan=False)


def test_sis_compartiments_del_pol_sense_modificar_les_mascares():
    img, _, _ = make_phantom(seed=7, shape=(6, 128, 224))
    resultat = CompartmentSegmenter().segment(img, {})
    assert len(resultat.masks) == 6
    for rid, m in resultat.masks.items():
        abans = m.data.copy()
        r = _mesura(m, 1, 4)
        assert r.id_regio == rid and r.talls_valids == (1, 2, 3, 4)
        dx, dy, dz = m.geometry.spacing_mm
        assert r.volum.valor == pytest.approx(abans[1:5].sum() * dx * dy * dz / 1000)
        np.testing.assert_array_equal(m.data, abans)
        assert not m.data.flags.writeable
