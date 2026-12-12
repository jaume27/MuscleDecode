"""Les regles musculars no consumeixen mai sectors de compartiment (R4 · JR-10).

Convenció 2 del pla de la segona ronda: les claus ``cuixa.compartiment_*`` no entren a les regles
musculars. Una regla o una característica del Motor 2 que en citi una falla en carregar, i un
fingerprint que en porti una (no hauria de passar: el validador la rebutja) no canvia cap signe.
Dades fictícies.
"""

from __future__ import annotations

import copy

import pytest

from muscledecode.domain.knowledge import KnowledgeBase, RuleError, evaluate_signs, load_default_rules
from muscledecode.domain.knowledge.rules import _region_index, parse_rules
from muscledecode.model.compartments import COMPARTMENT_REGION_IDS

import r4_kb_fixtures as fx

FIVE = ["sartori", "gracil", "adductor_llarg", "semitendinos", "semimembranos"]


def _rule(conds):
    return {"signe": "signe_fictici", "font": "Font fictícia", "nivell": "cuixa_mitja", "condicions": conds}


@pytest.mark.parametrize("cond", [
    {"muscul": "cuixa.compartiment_anterior", "metrica": "mesures.greix_t1", "op": ">", "valor": 1},
    {"muscul": "cuixa.compartiment_medial", "metrica": "mesures.area_mitjana", "op": ">",
     "comparar_amb": "cuixa.compartiment_posterior"},
    {"muscul": "cuixa.sartori", "metrica": "mesures.volum", "op": ">", "comparar_amb": "cuixa.compartiment_anterior"},
])
def test_regla_amb_un_sector_falla_en_carregar(cond) -> None:
    with pytest.raises(RuleError, match="sectors de compartiment"):
        parse_rules([_rule([cond])])


def test_regla_bilateral_amb_un_sector_falla_en_carregar() -> None:
    cond = {"muscul": "cuixa.compartiment_anterior.D", "metrica": "mesures.greix_t1", "op": ">", "valor": 1}
    with pytest.raises(RuleError, match="sectors de compartiment"):
        parse_rules([dict(_rule([cond]), lateralitat="bilateral")])


def test_caracteristica_del_motor2_amb_un_sector_falla_en_carregar() -> None:
    rec = fx.feature("f1", "h1", "cuixa.compartiment_anterior", "mesures.greix_t1", ">", 1)
    with pytest.raises(RuleError, match="sectors de compartiment"):
        KnowledgeBase.from_records("0", [rec])


def test_les_regles_del_paquet_no_citen_cap_sector() -> None:
    for rule in load_default_rules():
        for c in rule.condicions:
            assert "compartiment_" not in c.muscul and "compartiment_" not in (c.comparar_amb or "")


def test_un_sector_colat_al_fingerprint_s_ignora() -> None:
    regs = [fx.region(f"cuixa.{m}.{s}", mercuri=0) for m in FIVE for s in ("D", "E")]
    clean = fx.fp(*regs)
    dirty = fx.fp(*copy.deepcopy(regs), *[fx.region(rid, mercuri=4) for rid in COMPARTMENT_REGION_IDS])
    assert not set(COMPARTMENT_REGION_IDS) & set(_region_index(dirty))
    rules = parse_rules([{"signe": "signe_fictici", "font": "Font fictícia", "nivell": "cuixa_mitja",
                          "condicions": [{"muscul": f"cuixa.{m}", "metrica": "escales.mercuri_intern_0_5",
                                          "op": "<=", "valor": 1} for m in FIVE]}])
    assert [s.to_dict() for s in evaluate_signs(dirty, rules)] == [s.to_dict() for s in evaluate_signs(clean, rules)]
