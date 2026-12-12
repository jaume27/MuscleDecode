"""Tests de ``rules.py`` i ``signs.py``: càrrega en tancat i avaluació de signes sobre fingerprints
fictícis (5/5, 4/5, una condició no avaluable, llindar no calibrat, costats separats)."""

from __future__ import annotations

import copy
from importlib import resources

import pytest

from muscledecode.domain.knowledge import RuleError, evaluate_signs, load_default_rules, load_rules
from muscledecode.domain.knowledge.rules import Condition, evaluate_condition, parse_rules
from muscledecode.model.types import Estat, MotiuNoAvaluable

import r4_kb_fixtures as fx

FIVE = ["sartori", "gracil", "adductor_llarg", "semitendinos", "semimembranos"]


def _rule(conds=None, **over):
    r = {"signe": "signe_fictici", "font": "Font fictícia", "nivell": "cuixa_mitja", "provisional": True,
         "rendiment_publicat": {"especificitat": 0.9},
         "condicions": conds if conds is not None else
         [{"muscul": f"cuixa.{m}", "metrica": "escales.mercuri_intern_0_5", "op": "<=", "valor": 1} for m in FIVE]}
    r.update(over)
    return r


def _case(grades_d: dict, grades_e: dict | None = None):
    grades_e = grades_e if grades_e is not None else grades_d
    regs = [fx.region(f"cuixa.{m}.D", mercuri=g) for m, g in grades_d.items() if g != "absent"]
    regs += [fx.region(f"cuixa.{m}.E", mercuri=g) for m, g in grades_e.items() if g != "absent"]
    return fx.fp(*regs)


# --------------------------------------------------------------------------------------------- càrrega

def test_yaml_provisional_del_paquet():
    rules = load_default_rules()
    assert [r.signe for r in rules] == ["trefoil_single_fruit"]
    r = rules[0]
    assert r.provisional and not r.calibrated
    assert r.rendiment_publicat == {"sensibilitat": 0.416, "especificitat": 0.992}
    assert [c.muscul for c in r.condicions] == ["cuixa.sartori", "cuixa.gracil", "cuixa.adductor_llarg", "cuixa.semitendinos"]


def test_load_rules_des_d_un_fitxer():
    path = resources.files("muscledecode.domain.knowledge").joinpath("data/regles_signes_i_escales.yaml")
    with resources.as_file(path) as p:
        assert [r.signe for r in load_rules(p)] == ["trefoil_single_fruit"]


@pytest.mark.parametrize("bad,match", [
    (_rule(extra=1), "claus desconegudes"),
    (_rule(conds=[]), "almenys una condició"),
    (_rule(font=""), "font"),
    (_rule(signe="Signe X"), "snake_case"),
    (_rule(rendiment_publicat={"especificitat": 99.2}), "rendiment_publicat"),
    (_rule(lateralitat="esquerra"), "lateralitat"),
    (_rule(conds=[{"muscul": "cuixa.sartori", "metrica": "escales.mercuri_intern_0_5", "op": "≈", "valor": 1}]), "operador"),
    (_rule(conds=[{"muscul": "cuixa.sartori", "metrica": "mercuri", "op": "<=", "valor": 1}]), "metrica"),
    (_rule(conds=[{"muscul": "sartori", "metrica": "escales.mercuri_intern_0_5", "op": "<=", "valor": 1}]), "muscul"),
    (_rule(conds=[{"muscul": "cuixa.sartori", "metrica": "escales.mercuri_intern_0_5", "op": "<=", "valor": 1,
                   "comparar_amb": "cuixa.gracil"}]), "excloents"),
    (_rule(conds=[{"muscul": "cuixa.sartori", "metrica": "escales.mercuri_intern_0_5", "op": "<", "valor": "0-1"}]), "text"),
    (_rule(conds=[{"muscul": "cuixa.sartori.D", "metrica": "escales.mercuri_intern_0_5", "op": "<=", "valor": 1}]), "cada_costat"),
    (_rule(lateralitat="bilateral"), "bilateral"),
    (_rule(conds=[{"muscul": "cuixa.sartori", "metrica": "escales.mercuri_intern_0_5", "op": "<=", "valor": 1, "pes": 3}]), "claus desconegudes"),
])
def test_regles_mal_formades_fallen_en_carregar(bad, match):
    with pytest.raises(RuleError, match=match):
        parse_rules([bad])


def test_signes_duplicats():
    with pytest.raises(RuleError, match="duplicats"):
        parse_rules({"regles": [_rule(), _rule()]})


def test_condicio_sense_costat_no_es_pot_avaluar_directament():
    with pytest.raises(RuleError, match="costat"):
        evaluate_condition({}, Condition("cuixa.sartori", "escales.mercuri_intern_0_5", "<=", 1))


# --------------------------------------------------------------------------------------------- avaluació

def test_signe_fictici_5_de_5():
    res = evaluate_signs(_case(dict.fromkeys(FIVE, 0)), parse_rules([_rule()]))
    d = {r.signe: r for r in res}
    assert set(d) == {"signe_fictici_d", "signe_fictici_e"}  # un resultat per costat
    assert len(d["signe_fictici_d"].condicions_complertes) == 5
    assert d["signe_fictici_d"].estat is Estat.AVALUABLE
    assert d["signe_fictici_d"].rendiment_publicat == {"especificitat": 0.9}
    assert "no és un diagnòstic" not in (d["signe_fictici_d"].avis or "")  # l'avís el posa la regla


def test_signe_fictici_4_de_5():
    grades = {**dict.fromkeys(FIVE, 0), "semimembranos": 3}
    d = evaluate_signs(_case(grades), parse_rules([_rule()]))[0]
    assert len(d.condicions_complertes) == 4
    assert d.condicions_no_complertes == ["cuixa.semimembranos.D.escales.mercuri_intern_0_5 <= 1"]


def test_una_condicio_no_avaluable():
    grades = {**dict.fromkeys(FIVE, 0), "gracil": None}
    case = _case({m: g for m, g in grades.items() if g is not None})
    case["regions"].insert(0, fx.region("cuixa.gracil.D", mercuri_codi="QC_ARTEFACTE"))
    d = evaluate_signs(case, parse_rules([_rule()]))[0]
    assert d.estat is Estat.AVALUABLE
    assert len(d.condicions_complertes) == 4 and len(d.condicions_no_avaluables) == 1
    assert "no avaluable" in d.condicions_no_avaluables[0]


def test_muscul_absent_es_desconegut_no_preservat():
    grades = {**dict.fromkeys(FIVE, 0), "adductor_llarg": "absent"}
    d = evaluate_signs(_case(grades), parse_rules([_rule()]))[0]
    assert len(d.condicions_complertes) == 4
    assert "desconegut, no preservat" in d.condicions_no_avaluables[0]


def test_costats_independents():
    res = evaluate_signs(_case(dict.fromkeys(FIVE, 0), {**dict.fromkeys(FIVE, 0), "sartori": 4}), parse_rules([_rule()]))
    d = {r.signe: r for r in res}
    assert len(d["signe_fictici_d"].condicions_complertes) == 5
    assert len(d["signe_fictici_e"].condicions_complertes) == 4


def test_llindar_no_calibrat():
    res = evaluate_signs(_case(dict.fromkeys(FIVE, 0)), load_default_rules())
    assert [r.signe for r in res] == ["trefoil_single_fruit_d", "trefoil_single_fruit_e"]
    for r in res:
        assert r.estat is Estat.NO_AVALUABLE and r.motiu_codi is MotiuNoAvaluable.LLINDAR_NO_CALIBRAT
        assert r.condicions_complertes == [] and len(r.condicions_no_avaluables) == 4
        assert "no és un diagnòstic" in r.avis


def test_cap_condicio_avaluable_amb_codis_propaga_el_codi():
    case = fx.fp(*[fx.region(f"cuixa.{m}.{lat}", mercuri_codi="SEQUENCIA_ABSENT") for m in FIVE for lat in "DE"])
    r = evaluate_signs(case, parse_rules([_rule()]))[0]
    assert r.estat is Estat.NO_AVALUABLE and r.motiu_codi is MotiuNoAvaluable.SEQUENCIA_ABSENT


def test_cap_condicio_avaluable_per_absencia_no_inventa_codi():
    r = evaluate_signs(fx.fp(), parse_rules([_rule()]))[0]
    assert r.estat is Estat.AVALUABLE and r.motiu_codi is None
    assert "Cap condició avaluable" in r.avis


def test_preservacio_relativa_i_regla_bilateral():
    rule = _rule(lateralitat="bilateral", conds=[
        {"muscul": "cuixa.semitendinos.D", "metrica": "escales.mercuri_intern_0_5", "op": ">", "comparar_amb": "cuixa.semimembranos.D"},
        {"muscul": "cuixa.semitendinos.E", "metrica": "escales.mercuri_intern_0_5", "op": ">", "comparar_amb": "cuixa.semimembranos.E"},
    ])
    case = _case({"semitendinos": 3, "semimembranos": 1}, {"semitendinos": 1, "semimembranos": 1})
    [r] = evaluate_signs(case, parse_rules([rule]))
    assert r.signe == "signe_fictici"
    assert len(r.condicions_complertes) == 1 and len(r.condicions_no_complertes) == 1


def test_valors_no_comparables_son_no_avaluables():
    case = fx.fp(fx.region("cuixa.sartori.D"))
    case["regions"][0]["escales"]["mercuri_intern_0_5"] = {"escala": "mercuri_intern_0_5", "estat": "avaluable",
                                                          "origen": "motor1", "valor": "0-1"}
    o = evaluate_condition(case, Condition("cuixa.sartori.D", "escales.mercuri_intern_0_5", "<=", 1))
    assert o.estat == "no_avaluable"


def test_evaluate_signs_no_modifica_el_fingerprint():
    case = _case(dict.fromkeys(FIVE, 0))
    abans = copy.deepcopy(case)
    evaluate_signs(case, parse_rules([_rule()]) + load_default_rules())
    assert case == abans
