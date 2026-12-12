"""Integració amb la Fase 2: signes avaluats sobre un fingerprint real del ``builder``, adjuntats amb
``attach_signs`` i validats amb l'esquema. Els tests poden importar ``processing``; el paquet
``domain`` no (ho comprova ``test_knowledge_layering``)."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fingerprint"))

import r4_fp_fixtures as fpx  # noqa: E402

from muscledecode.domain.knowledge import (  # noqa: E402
    KnowledgeBase, ScoringPolicy, evaluate_signs, load_default_rules, score_compatibility)
from muscledecode.domain.knowledge.rules import parse_rules  # noqa: E402
from muscledecode.model.validate import validate_fingerprint  # noqa: E402
from muscledecode.processing.fingerprint import attach_signs, build_fingerprint  # noqa: E402


def _fp():
    return build_fingerprint(**fpx.build_kwargs())


def test_signes_sobre_fingerprint_real_i_attach_valida():
    fp = _fp()
    rule = {"signe": "signe_fictici", "font": "Font fictícia", "nivell": "cuixa_mitja", "condicions": [
        {"muscul": "cuixa.sartori", "metrica": "escales.mercuri_intern_0_5", "op": "<=", "valor": 1},
        {"muscul": "cuixa.gracil", "metrica": "mesures.fraccio_area_greix_t1", "op": "<", "valor": 30},
        {"muscul": "cuixa.adductor_major", "metrica": "mesures.pdff", "op": "<", "valor": 10}]}
    res = evaluate_signs(fp, parse_rules([rule]) + load_default_rules())
    d = {r.signe: r for r in res}
    assert len(d["signe_fictici_d"].condicions_complertes) == 1  # sartori D
    assert len(d["signe_fictici_e"].condicions_complertes) == 1  # gràcil E
    # pdff no avaluable (SEQUENCIA_ABSENT) → condició no avaluable, no «preservat»
    assert any("SEQUENCIA_ABSENT" in x or "no avaluable" in x for x in d["signe_fictici_e"].condicions_no_avaluables)
    fp2 = attach_signs(fp, res)
    validate_fingerprint(fp2)
    noav = [e for e in fp2["no_avaluable"] if e["motiu_codi"] == "LLINDAR_NO_CALIBRAT"]
    assert len(noav) == 2  # trefoil D i E


def test_motor2_sobre_fingerprint_real_no_el_modifica():
    fp = _fp()
    abans = copy.deepcopy(fp)
    kb = KnowledgeBase.from_records("f", [
        {"id": "f1", "hipotesi": "H", "condicio": {"muscul": "cuixa.adductor_major", "metrica": "mesures.fraccio_area_greix_t1",
                                                  "op": ">", "valor": 30}, "grup": "g", "font": "fictici", "cohort": "c1",
         "evidence_status": "verificat"},
        {"id": "f2", "hipotesi": "H", "condicio": {"muscul": "cuixa.sartori", "metrica": "mesures.pdff", "op": "<", "valor": 5},
         "grup": "g2", "font": "fictici", "cohort": "c1", "evidence_status": "verificat"}])
    [h] = score_compatibility(fp, kb, policy=ScoringPolicy(0.0, None))
    assert h.S == 100.0 and h.desconeguts == ["f2"] and h.cobertura < 1  # pdff absent → desconegut
    assert fp == abans
    validate_fingerprint(fp)
