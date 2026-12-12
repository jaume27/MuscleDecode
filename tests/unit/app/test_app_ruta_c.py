"""Ruta C (JO-6) i identificació del metge (JO-7): sense Qt i amb dades sintètiques."""
from __future__ import annotations

import pytest

from muscledecode.app import (
    AnalysisFinished,
    AnalyzeExpertAnnotations,
    EventBus,
    OpenStudy,
    RunAnalysis,
    Session,
    valida_usuari,
)
from muscledecode.app.usecases.etapes import Etapes
from muscledecode.app.usecases.run_analysis import AnalysisError
from muscledecode.io import synthetic_ref
from muscledecode.io.sources.expert_annotations import AnotacionsExpertes, parse_graus_experts
from muscledecode.model.validate import validate_fingerprint
from muscledecode.processing.segmentation import ExpertImportSegmenter


def _graus(*extra):
    files = [
        {"id_regio": "cuixa.semitendinos.D", "escala": "mercuri_intern_0_5", "valor": 4, "tall_index": 24,
         "x_mm": -62.1, "y_mm": -8.4, "z_mm": -318.0},
        {"id_regio": "cuixa.gracil.D", "escala": "mercuri_intern_0_5", "valor": 0, "tall_index": 24,
         "x_mm": -40.0, "y_mm": 5.0, "z_mm": -318.0},
    ]
    return parse_graus_experts(files + list(extra))


@pytest.fixture
def ctx():
    s, b = Session(), EventBus()
    seen = []
    b.subscribe(AnalysisFinished, seen.append)
    OpenStudy(s, b).execute(synthetic_ref())
    return s, b, seen


def test_expert_grades_give_a_valid_fingerprint_and_proposed_findings(ctx):
    s, b, seen = ctx
    AnalyzeExpertAnnotations(s, b).execute(_graus())
    validate_fingerprint(s.fingerprint)
    assert s.fingerprint["proveniencia"]["ruta"] == "C"
    assert set(s.regions) == {"cuixa.semitendinos.D", "cuixa.gracil.D"}
    assert s.findings and all(f.estat == "proposada" for f in s.findings.values())
    assert any(f.id_regio == "cuixa.semitendinos.D" for f in s.findings.values())
    assert s.resultat == {"estat": "completa", "pas": "", "motiu": ""} and seen[-1].ok


def test_rejected_rows_make_the_result_partial_and_are_listed(ctx):
    s, b, seen = ctx
    dolenta = {"id_regio": "cuixa.sartori.E", "escala": "mercuri_intern_0_5", "valor": 9, "tall_index": 3,
               "x_mm": 0, "y_mm": 0, "z_mm": 0}
    AnalyzeExpertAnnotations(s, b).execute(_graus(dolenta))
    assert s.resultat["estat"] == "parcial" and "1 files rebutjades" in s.resultat["motiu"]
    err = [st for st in s.analisi if st["estat"] == "error"]
    assert len(err) == 1 and err[0]["detall"].startswith("fila 3:")
    assert "cuixa.sartori.E" not in s.regions and s.findings
    assert any(e.accio == "grau_expert" and e.detall.startswith("fila 1: cuixa.semitendinos.D") for e in s.audit)
    assert any(e.accio == "grau_rebutjat" and e.detall == "fila 3" for e in s.audit)


def test_no_valid_rows_is_not_evaluable_and_clears_previous_results(ctx):
    s, b, seen = ctx
    AnalyzeExpertAnnotations(s, b).execute(_graus())
    assert s.findings
    AnalyzeExpertAnnotations(s, b).execute(AnotacionsExpertes())
    assert s.resultat["estat"] == "no_avaluable" and not seen[-1].ok
    assert s.findings == {} and s.fingerprint is None and s.regions == {}


def test_expert_route_needs_an_open_study():
    with pytest.raises(AnalysisError):
        AnalyzeExpertAnnotations(Session(), EventBus()).execute(_graus())


def test_doctor_id_goes_to_every_audit_entry_and_survives_closing(ctx):
    s, b, _ = ctx
    s.usuari = valida_usuari("dr.x")
    RunAnalysis(s, b, etapes=Etapes(segmentador=ExpertImportSegmenter())).execute()
    AnalyzeExpertAnnotations(s, b).execute(_graus())
    assert [e.usuari for e in s.audit[-2:]] == ["dr.x", "dr.x"]
    s.clear()
    assert s.usuari == "dr.x" and s.audit == []


@pytest.mark.parametrize("text", ["", "   ", "Joan Tejero", "x" * 33, "nom@hospital"])
def test_doctor_id_must_be_short_and_without_spaces(text):
    with pytest.raises(ValueError):
        valida_usuari(text)
