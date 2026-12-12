"""Tests del Motor 2 (``kb.py``, ``scoring.py``) amb perfils **ficticis**.

Inclou l'exemple il·lustratiu del sartori de [GA §8.4] (secció 6.4): A = 50, B = 100, C = 50 amb
discrepància binària, i cobertura 8/8, 6/8 i 4/8. També pesos zero, evidències absents, duplicats,
límit per grup, abstenció i que el Motor 2 no modifica el fingerprint.
"""

from __future__ import annotations

import copy
import warnings

import pytest

from muscledecode.domain.knowledge import KnowledgeBase, RuleError, ScoringPolicy, score_compatibility
from muscledecode.domain.knowledge.scoring import HeuristicWeightWarning, default_quality, score_compatibility_detailed

import r4_kb_fixtures as fx

POLICY = ScoringPolicy(cobertura_minima=0.0, limit_pes_grup=None)


def _kb(records):
    return KnowledgeBase.from_records("fictici-0", records)


def _by(scores):
    return {s.hipotesi: s for s in scores}


# --------------------------------------------------------------------------------------------- exemple del sartori

@pytest.mark.parametrize("pesos", ["ordinal", "factors"])
def test_exemple_sartori_ga(pesos):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", HeuristicWeightWarning)
        s = _by(score_compatibility(fx.sartori_case(), _kb(fx.sartori_records()), pesos, policy=POLICY))
    assert s["A"].S == pytest.approx(50.0) and s["A"].cobertura == pytest.approx(8 / 8)
    assert s["B"].S == pytest.approx(100.0) and s["B"].cobertura == pytest.approx(6 / 8)
    assert s["C"].S == pytest.approx(50.0) and s["C"].cobertura == pytest.approx(4 / 8)
    # Un desconegut no és ni coincidència ni discrepància.
    assert s["B"].desconeguts == ["b_gracil"] and "b_gracil" not in s["B"].a_favor + s["B"].en_contra
    assert s["A"].a_favor == ["a_gracil", "a_sartori"] and s["A"].en_contra == ["a_radial"]
    assert s["C"].en_contra == ["c_sartori"]


def test_ranquing_ordenat_i_mai_probabilitat():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", HeuristicWeightWarning)
        scores = score_compatibility(fx.sartori_case(), _kb(fx.sartori_records()), "ordinal", policy=POLICY)
    assert [s.hipotesi for s in scores] == ["B", "A", "C"]
    assert all(0 <= s.S <= 100 for s in scores)


def test_pesos_iguals_baseline():
    s = _by(score_compatibility(fx.sartori_case(), _kb(fx.sartori_records()), "iguals", policy=POLICY))
    # A: 2 de 3 concordants → s = 1/3 → S ≈ 66,7; cobertura 3/3
    assert s["A"].S == pytest.approx(100 * (1 - 1 / 3)) and s["A"].cobertura == pytest.approx(1.0)
    assert s["B"].S == pytest.approx(100.0) and s["B"].cobertura == pytest.approx(2 / 3)


def test_pesos_ordinals_avisen_que_son_heuristics():
    with pytest.warns(HeuristicWeightWarning):
        score_compatibility(fx.sartori_case(), _kb(fx.sartori_records()), "ordinal", policy=POLICY)


# --------------------------------------------------------------------------------------------- abstenció

def test_sense_politica_tot_s_absten():
    scores = score_compatibility(fx.sartori_case(), _kb(fx.sartori_records()), policy=None)
    assert all(s.abstencio and s.S is None for s in scores)
    assert "no configurada" in scores[0].motiu_abstencio


def test_cobertura_insuficient():
    pol = ScoringPolicy(cobertura_minima=0.8, limit_pes_grup=None)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", HeuristicWeightWarning)
        s = _by(score_compatibility(fx.sartori_case(), _kb(fx.sartori_records()), "ordinal", policy=pol))
    assert not s["A"].abstencio
    assert s["B"].abstencio and s["C"].abstencio
    assert s["C"].cobertura == pytest.approx(0.5)  # la cobertura es mostra encara que s'abstingui
    scores = score_compatibility(fx.sartori_case(), _kb(fx.sartori_records()), "iguals", policy=pol)
    assert [x.abstencio for x in scores] == [False, True, True]  # abstencions al final


def test_totes_les_evidencies_absents_denominador_zero():
    s = _by(score_compatibility(fx.fp(), _kb(fx.sartori_records()), policy=POLICY))
    assert all(x.abstencio for x in s.values())
    assert "Denominador zero" in s["A"].motiu_abstencio
    assert s["A"].desconeguts == ["a_gracil", "a_radial", "a_sartori"]


def test_pesos_zero():
    recs = [fx.feature("z1", "Z", "cuixa.sartori", "escales.mercuri_intern_0_5", ">=", 2, D=0.0),
            fx.feature("z2", "Z", "cuixa.gracil", "escales.mercuri_intern_0_5", "<=", 1, D=0.0)]
    [z] = score_compatibility(fx.sartori_case(), _kb(recs), "factors", policy=POLICY)
    assert z.abstencio and "Pes bibliogràfic total zero" in z.motiu_abstencio


def test_un_pes_zero_no_altera_la_puntuacio():
    recs = [fx.feature("p1", "P", "cuixa.sartori", "escales.mercuri_intern_0_5", ">=", 2, D=1.0),
            fx.feature("p2", "P", "cuixa.gracil", "escales.mercuri_intern_0_5", ">=", 2, D=0.0)]
    [p] = score_compatibility(fx.sartori_case(), _kb(recs), "factors", policy=POLICY)
    assert p.S == pytest.approx(100.0) and p.desconeguts == ["p2"]


def test_mode_de_pes_amb_factors_absents_s_absten():
    recs = [fx.feature("x1", "X", "cuixa.sartori", "escales.mercuri_intern_0_5", ">=", 2)]  # sense ordinal ni D
    [o] = score_compatibility(fx.sartori_case(), _kb(recs), "factors", policy=POLICY)
    assert o.abstencio and "no s'inventa" in o.motiu_abstencio
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", HeuristicWeightWarning)
        [o2] = score_compatibility(fx.sartori_case(), _kb(recs), "ordinal", policy=POLICY)
    assert o2.abstencio


def test_hipotesi_sense_caracteristiques_verificades():
    recs = [fx.feature("v1", "V", "cuixa.sartori", "escales.mercuri_intern_0_5", ">=", 2, status="pendent")]
    [v] = score_compatibility(fx.sartori_case(), _kb(recs), policy=POLICY)
    assert v.abstencio and "verificada" in v.motiu_abstencio


# --------------------------------------------------------------------------------------------- correlació, duplicats i qualitat

def test_duplicat_de_cohort_es_compta_una_vegada():
    # Mateix article en dos fitxers (com Hayes 2024): la mateixa condició, la mateixa cohort.
    a = fx.feature("h1", "TTN_FICTICI", "cuixa.sartori", "escales.mercuri_intern_0_5", "<=", 1, cohort="hayes_2024")
    b = fx.feature("h2", "TTN_FICTICI", "cuixa.sartori", "escales.mercuri_intern_0_5", "<=", 1, cohort="hayes_2024")
    c = fx.feature("h3", "TTN_FICTICI", "cuixa.gracil", "escales.mercuri_intern_0_5", "<=", 1, cohort="altra")
    kb = _kb([a, b, c])
    assert kb.duplicats == ("h2",)
    [t] = score_compatibility(fx.sartori_case(), kb, policy=POLICY)
    assert t.S == pytest.approx(50.0)  # sense dedup seria 1/3 de concordança


def test_id_repetit_es_rebutja():
    a = fx.feature("r1", "R", "cuixa.sartori", "escales.mercuri_intern_0_5", "<=", 1)
    with pytest.raises(RuleError, match="repetit"):
        _kb([a, dict(a, cohort="altra")])


def test_limit_de_pes_per_grup():
    # Tres evidències correlacionades del mateix grup (concordants) davant d'una discordant.
    recs = [fx.feature(f"g{i}", "G", "cuixa.sartori", "escales.mercuri_intern_0_5", ">=", i, grup="global") for i in (1, 2, 3)]
    recs.append(fx.feature("g_sel", "G", "cuixa.gracil", "escales.mercuri_intern_0_5", ">=", 2, grup="selectivitat"))
    [sense] = score_compatibility(fx.sartori_case(), _kb(recs), policy=POLICY)
    [amb] = score_compatibility(fx.sartori_case(), _kb(recs), policy=ScoringPolicy(0.0, limit_pes_grup=1.0))
    assert sense.S == pytest.approx(75.0)  # 3 de 4
    assert amb.S == pytest.approx(50.0)    # el grup «global» val com una sola evidència


def test_mitjana_entre_costats_no_dobla_l_evidencia():
    case = fx.sartori_case()
    for r in case["regions"]:
        if r["id_regio"] == "cuixa.sartori.E":
            r["escales"]["mercuri_intern_0_5"]["valor"] = 0
    recs = [fx.feature("s1", "S", "cuixa.sartori", "escales.mercuri_intern_0_5", ">=", 2)]
    [s], det = score_compatibility_detailed(case, _kb(recs), policy=POLICY)
    assert s.S == pytest.approx(50.0) and det["S"][0].l == pytest.approx(0.5)
    assert s.a_favor == ["s1"] and s.en_contra == ["s1"]


def test_qualitat_zero_exclou_la_mesura():
    case = fx.fp(fx.region("cuixa.sartori.D", mercuri=3, confianca=0.9, seg_estat="no_identificable"),
                 fx.region("cuixa.sartori.E", mercuri=3, confianca=0.6))
    assert default_quality(case, "cuixa.sartori.D") == 0.0
    recs = [fx.feature("q1", "Q", "cuixa.sartori", "escales.mercuri_intern_0_5", ">=", 2)]
    [q], det = score_compatibility_detailed(case, _kb(recs), policy=POLICY)
    assert q.S == pytest.approx(100.0)
    assert q.cobertura == pytest.approx(0.6)  # Q = 0,6 del costat avaluable
    assert any("exclòs per qualitat" in d for d in det["Q"][0].detall)


def test_qualitat_del_muscul_comparador_tambe_compta():
    """Preservació relativa: amb el comparador poc fiable, la condició no pot pesar com si fos fiable."""
    case = fx.fp(fx.region("cuixa.semitendinos.D", mercuri=1, confianca=0.9),
                 fx.region("cuixa.semimembranos.D", mercuri=3, confianca=0.1))
    recs = [fx.feature("r1", "R", "cuixa.semitendinos.D", "escales.mercuri_intern_0_5", "<",
                       None, comparar_amb="cuixa.semimembranos.D")]
    [r], _ = score_compatibility_detailed(case, _kb(recs), policy=POLICY)
    assert r.S == pytest.approx(100.0)
    assert r.cobertura == pytest.approx(0.1)  # min(0,9; 0,1), no 0,9


def test_el_motor2_no_modifica_el_fingerprint():
    case = fx.sartori_case()
    abans = copy.deepcopy(case)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", HeuristicWeightWarning)
        for pesos in ("iguals", "ordinal", "factors"):
            score_compatibility(case, _kb(fx.sartori_records()), pesos, policy=POLICY)
    assert case == abans


def test_caracteristica_sense_llindar_no_s_admet_a_la_base():
    rec = fx.feature("n1", "N", "cuixa.sartori", "escales.mercuri_intern_0_5", ">=", None)
    with pytest.raises(RuleError, match="llindar"):
        _kb([rec])


@pytest.mark.parametrize("bad", [{"D": 1.5}, {"ordinal": 4}, {"evidence_status": "fiable"}, {"grup": "Grup X"}])
def test_caracteristiques_invalides(bad):
    rec = {**fx.feature("i1", "I", "cuixa.sartori", "escales.mercuri_intern_0_5", ">=", 2), **bad}
    with pytest.raises(RuleError):
        _kb([rec])


def test_politica_invalida():
    with pytest.raises(ValueError):
        ScoringPolicy(cobertura_minima=1.5, limit_pes_grup=None)
    with pytest.raises(ValueError):
        ScoringPolicy(cobertura_minima=0.5, limit_pes_grup=0.0)
