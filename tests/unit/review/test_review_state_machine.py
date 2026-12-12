"""Tests de ``domain.review``: transicions vàlides i invàlides, auditoria completa i
``can_close_report`` (secció 9.4, D14–D15)."""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from muscledecode.domain.review import AuditLog, InvalidTransition, ReviewStateMachine, describe_correction
from muscledecode.model.types import AuditEntry, EvidenciaVisual, Finding, ReviewDecision


def _finding(fid: str, estat: str = "proposada") -> Finding:
    return Finding(fid, "cuixa.sartori.D", f"Afirmació {fid}.", [f"regions[cuixa.sartori.D].mesures.{fid}"],
                   [EvidenciaVisual("cuixa.sartori.D", 1, (0.0, 0.0, 0.0), 10)], "motor1", estat)  # type: ignore[arg-type]


def _clock():
    c = itertools.count()
    return lambda: f"2026-12-12T10:00:{next(c):02d}+00:00"


@pytest.fixture
def sm():
    findings = {k: _finding(k) for k in ("volum", "pdff", "fraccio_area_greix_t1")}
    return ReviewStateMachine(findings, [], clock=_clock()), findings


@pytest.mark.parametrize("decisio,estat", [("acceptar", "acceptada"), ("rebutjar", "rebutjada")])
def test_transicions_basiques(sm, decisio, estat):
    m, _ = sm
    f = m.apply(ReviewDecision("volum", decisio), "metge1")  # type: ignore[arg-type]
    assert f.estat == estat
    [e] = m.audit
    assert (e.usuari, e.finding_id, e.abans, e.despres) == ("metge1", "volum", "proposada", estat)
    assert e.detall == f"decisio={decisio}; versio={m.version('volum')[:12]}"  # JR-12: versió calculada


def test_no_avaluable_exigeix_motiu_i_l_audita(sm):
    m, _ = sm
    with pytest.raises(ValueError):
        ReviewDecision("pdff", "no_avaluable")
    m.apply(ReviewDecision("pdff", "no_avaluable", motiu="artefacte de moviment"), "metge1")
    assert "motiu=artefacte de moviment" in m.audit[-1].detall


def test_correccio_i_reobertura_despres_del_recalcul(sm):
    m, _ = sm
    contorn = {"tall_index": 3, "poligon": [[float(i), float(i)] for i in range(50)]}
    f = m.apply(ReviewDecision("volum", "corregir", correccio=contorn), "metge1")
    assert f.estat == "corregida" and not m.can_close_report()
    assert "<50 elements>" in m.audit[-1].detall  # el contorn no es copia a l'auditoria
    assert m.decision_for("volum").correccio is contorn
    f = m.reopen_after_recompute("volum", "metge1")
    assert f.estat == "proposada" and m.decision_for("volum") is None
    assert [(e.abans, e.despres) for e in m.audit] == [("proposada", "corregida"), ("corregida", "proposada")]
    assert "volum" in [x.id for x in m.pending()]


def test_tornar_a_corregir_es_permet(sm):
    m, _ = sm
    m.apply(ReviewDecision("volum", "corregir", correccio={"grau": 2}), "metge1")
    m.apply(ReviewDecision("volum", "corregir", correccio={"grau": 3}), "metge1")
    assert [e.detall.rsplit("; versio=", 1)[0] for e in m.audit] == ["decisio=corregir; correccio={grau: 2}", "decisio=corregir; correccio={grau: 3}"]


def test_canviar_una_decisio_ja_presa(sm):
    m, _ = sm
    m.apply(ReviewDecision("volum", "acceptar"), "metge1")
    m.apply(ReviewDecision("volum", "rebutjar", motiu="error de lateralitat"), "metge2")
    assert m.findings["volum"].estat == "rebutjada"
    assert [(e.usuari, e.abans, e.despres) for e in m.audit] == [
        ("metge1", "proposada", "acceptada"), ("metge2", "acceptada", "rebutjada")]


@pytest.mark.parametrize("fn", [
    lambda m: m.apply(ReviewDecision("inexistent", "acceptar"), "metge1"),
    lambda m: m.apply(ReviewDecision("volum", "acceptar"), ""),
    lambda m: m.apply(ReviewDecision("volum", "acceptar"), "   "),
    lambda m: m.reopen_after_recompute("volum", "metge1"),  # no és corregida
])
def test_transicions_invalides(sm, fn):
    m, _ = sm
    with pytest.raises(InvalidTransition):
        fn(m)
    assert m.audit == ()


def test_repetir_la_mateixa_decisio_es_invalid(sm):
    m, _ = sm
    m.apply(ReviewDecision("volum", "acceptar"), "metge1")
    with pytest.raises(InvalidTransition, match="cap canvi"):
        m.apply(ReviewDecision("volum", "acceptar"), "metge1")
    assert len(m.audit) == 1


def test_can_close_report_fals_amb_pendents(sm):
    m, _ = sm
    assert not m.can_close_report() and len(m.pending()) == 3
    for k in ("volum", "pdff"):
        m.apply(ReviewDecision(k, "acceptar"), "metge1")
    assert not m.can_close_report() and [f.id for f in m.pending()] == ["fraccio_area_greix_t1"]
    m.apply(ReviewDecision("fraccio_area_greix_t1", "rebutjar"), "metge1")
    assert m.can_close_report() and m.pending() == []


def test_auditoria_completa_i_compartida(sm):
    findings = {k: _finding(k) for k in ("a", "b")}
    audit: list[AuditEntry] = []
    m = ReviewStateMachine(findings, audit, clock=_clock())
    m.apply(ReviewDecision("a", "acceptar"), "metge1")
    m.apply(ReviewDecision("b", "corregir", correccio={"grau": 1}), "metge1")
    m.reopen_after_recompute("b", "metge1")
    m.apply(ReviewDecision("b", "acceptar"), "metge1")
    # La màquina escriu a la llista i al dict que rep (Session de R1).
    assert len(audit) == 4 and findings["b"].estat == "acceptada"
    assert [e.moment for e in audit] == sorted(e.moment for e in audit)
    # Una entrada per cada canvi d'estat, i el darrer estat de l'auditoria és el de la troballa.
    for fid, f in findings.items():
        es = [e for e in audit if e.finding_id == fid]
        assert es[0].abans == "proposada" and es[-1].despres == f.estat
        assert all(a.despres == b.abans for a, b in zip(es, es[1:]))


def test_no_muta_les_troballes_originals(sm):
    m, findings = sm
    original = findings["volum"]
    m.apply(ReviewDecision("volum", "acceptar"), "metge1")
    assert original.estat == "proposada" and findings["volum"] is not original


def test_replace_finding_nomes_proposada(sm):
    m, _ = sm
    nou = _finding("volum")
    m.replace_finding(nou, "metge1")
    assert m.audit[-1].abans == m.audit[-1].despres == "proposada"
    m.apply(ReviewDecision("volum", "acceptar"), "metge1")
    with pytest.raises(InvalidTransition):
        m.replace_finding(_finding("volum"), "metge1")


def test_entrades_invalides():
    with pytest.raises(ValueError):
        ReviewStateMachine({"x": _finding("y")}, [])
    with pytest.raises(TypeError):
        ReviewStateMachine({"x": "no"}, [])  # type: ignore[dict-item]
    with pytest.raises(TypeError):
        AuditLog(["no"])  # type: ignore[list-item]


def test_describe_correction_no_copia_dades_d_imatge():
    assert describe_correction({"grau": 2, "escala": "mercuri_intern_0_5"}) == "{escala: 'mercuri_intern_0_5', grau: 2}"
    assert describe_correction({"mascara": np.zeros((4, 5))}) == "{mascara: <array (4, 5)>}"
    assert describe_correction(None) is None
