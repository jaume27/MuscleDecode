"""Fingerprints sintètics per als tests de ``domain.report`` (construïts amb el builder de la Fase 2)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fingerprint"))

import r4_fp_fixtures as fpx  # noqa: E402

from muscledecode.domain.knowledge import evaluate_signs  # noqa: E402
from muscledecode.domain.knowledge.rules import parse_rules  # noqa: E402
from muscledecode.domain.report import findings_from_fingerprint  # noqa: E402
from muscledecode.domain.review import ReviewStateMachine  # noqa: E402
from muscledecode.model.types import Estat, ReviewDecision, ValorEscala  # noqa: E402
from muscledecode.processing.fingerprint import attach_signs, build_fingerprint, build_fingerprint_expert  # noqa: E402

SIGN = {"signe": "signe_fictici", "font": "Font fictícia 2020", "nivell": "cuixa_mitja",
        "rendiment_publicat": {"especificitat": 0.9},
        "condicions": [{"muscul": "cuixa.sartori", "metrica": "escales.mercuri_intern_0_5", "op": "<=", "valor": 1},
                       {"muscul": "cuixa.gracil", "metrica": "escales.mercuri_intern_0_5", "op": "<=", "valor": 1}]}


def _grade(valor: int, **kw) -> ValorEscala:
    base = dict(origen_llindars="publicat", derivat_de=["fraccio_area_greix_t1"], criteri_ref=["li_2015"])
    base.update(kw)
    return ValorEscala("mercuri_intern_0_5", Estat.AVALUABLE, valor, origen="motor1", **base)  # type: ignore[arg-type]


def fingerprint_b(*, with_signs: bool = True) -> dict:
    regions = [
        fpx.region("sartori", "D", 10, compartiment="anterior"),
        fpx.region("gracil", "E", 12, compartiment="medial",
                   escales={"mercuri_intern_0_5": _grade(1, origen_llindars="calibrat_localment")}),
        fpx.region("adductor_major", "E", 11, compartiment="medial",
                   escales={"mercuri_intern_0_5": _grade(3, referencia_adulta=True)}),
    ]
    fp = build_fingerprint(**fpx.build_kwargs(regions=regions))
    if with_signs:
        fp = attach_signs(fp, evaluate_signs(fp, parse_rules([SIGN])))
    return fp


def fingerprint_c() -> dict:
    return build_fingerprint_expert(fpx.study(), [fpx.expert_region("sartori", "D", 2)], fpx.SHA, dict(fpx.VERSIONS),
                                    series=fpx.series(), referencies=fpx.REFS)


def reviewed(fp: dict, decide=None, suggestions=None, usuari: str = "metge1"):
    """Totes les troballes revisades: ``decide(finding) -> ReviewDecision | None`` (per defecte, acceptar)."""
    findings = {f.id: f for f in findings_from_fingerprint(fp, suggestions)}
    sm = ReviewStateMachine(findings, [], clock=lambda: "2026-12-12T10:00:00+00:00")
    for fid in list(findings):
        d: Optional[ReviewDecision] = decide(findings[fid]) if decide else ReviewDecision(fid, "acceptar")
        if d is not None:
            sm.apply(d, usuari)
    return sm
