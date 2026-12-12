"""JR-12 · Revisió i invalidació de decisions (``domain.review``): versió calculada, decisions
desfasades, reobertura i conciliació amb un recàlcul. Troballes sintètiques escrites a mà."""

from __future__ import annotations

import dataclasses
import itertools
import math

import numpy as np
import pytest

from muscledecode.domain.review import (
    DecisionRecord, InvalidTransition, ReviewStateMachine, canonical_json, content_version)
from muscledecode.model.types import AuditEntry, EvidenciaVisual, Finding, ReviewDecision

RID = "cuixa.sartori.D"
_STATE = {"acceptar": "acceptada", "rebutjar": "rebutjada", "no_avaluable": "no_avaluable"}


def _f(fid: str, text: str = "", tall: int = 1, estat: str = "proposada", rid: str = RID) -> Finding:
    return Finding(fid, rid, text or f"Afirmació {fid}.", [f"regions[{rid}].mesures.{fid}"],
                   [EvidenciaVisual(rid, tall, (0.0, 0.0, 0.0), 10)], "motor1", estat)  # type: ignore[arg-type]


def _clock():
    c = itertools.count()
    return lambda: f"2026-12-12T10:00:{next(c):02d}+00:00"


def _values_fn(values: dict[str, float]):
    """``VersionFn`` sintètica: el «resultat calculat» de cada troballa és ``values[id]``."""
    return lambda f: content_version(f, {"valor": values.get(f.id)})


def _machine(ids=("a", "b", "c"), *, values=None, records=None, audit=None):
    findings = {k: _f(k) for k in ids}
    vfn = _values_fn(values) if values is not None else None
    audit = [] if audit is None else audit
    return ReviewStateMachine(findings, audit, clock=_clock(), version_of=vfn, records=records), findings, audit


# ------------------------------------------------------------------------------- versió calculada

def test_la_versio_no_depen_de_l_estat_i_si_del_contingut():
    base = _f("a")
    v = content_version(base)
    assert len(v) == 64 and v == content_version(dataclasses.replace(base, estat="acceptada"))
    assert v != content_version(_f("a", text="Una altra xifra."))
    assert v != content_version(_f("a", tall=2))                                    # evidència
    assert v != content_version(base, {"valor": 1.0})
    assert content_version(base, {"valor": 1.0}) != content_version(base, {"valor": 1.0000001})
    assert content_version(base, {"valor": 1.0}, {"versio_contorns": 1}) != \
        content_version(base, {"valor": 1.0}, {"versio_contorns": 2})
    # numpy i Python donen la mateixa versió; l'ordre de les claus no compta.
    assert content_version(base, {"x": np.float64(2.5), "y": np.int64(3)}) == content_version(base, {"y": 3, "x": 2.5})


@pytest.mark.parametrize("bad", [math.nan, math.inf, np.float32("nan")])
def test_un_valor_no_finit_no_te_versio(bad):
    with pytest.raises(ValueError):
        content_version(_f("a"), {"valor": bad})


def test_canonical_json_es_determinista():
    assert canonical_json({"b": [1, (2, 3)], "a": None}) == '{"a":null,"b":[1,[2,3]]}'
    with pytest.raises(TypeError):
        canonical_json({"x": object()})


# ------------------------------------------------------------------------------- decisions (5 vies)

@pytest.mark.parametrize("decision", [
    ReviewDecision("a", "acceptar"),
    ReviewDecision("a", "rebutjar", motiu="lateralitat"),
    ReviewDecision("a", "no_avaluable", motiu="artefacte"),
    ReviewDecision("a", "corregir", correccio={"grau": 2}),
])
def test_cada_decisio_queda_lligada_a_revisor_evidencia_i_versio(decision):
    m, findings, audit = _machine(values={"a": 1.0})
    v = m.version("a")
    out = m.apply(decision, "metge1")
    r = m.record_for("a")
    assert isinstance(r, DecisionRecord)
    assert (r.finding_id, r.decision, r.estat, r.usuari, r.versio) == ("a", decision, out.estat, "metge1", v)
    assert r.evidencia == tuple(findings["a"].evidencia) and r.moment == audit[-1].moment
    assert f"versio={v[:12]}" in audit[-1].detall
    assert m.decision_for("a") is decision


@pytest.mark.parametrize("decisio,kw", [("acceptar", {}), ("rebutjar", {"motiu": "x"}), ("no_avaluable", {"motiu": "x"})])
def test_una_correccio_s_ha_de_recalcular_abans_de_decidir_la(decisio, kw):
    m, _, audit = _machine()
    m.apply(ReviewDecision("a", "corregir", correccio={"grau": 2}), "metge1")
    with pytest.raises(InvalidTransition, match="recalcular"):
        m.apply(ReviewDecision("a", decisio, **kw), "metge1")  # type: ignore[arg-type]
    assert m.findings["a"].estat == "corregida" and len(audit) == 1
    m.apply(ReviewDecision("a", "corregir", correccio={"grau": 3}), "metge1")         # correcció nova: sí
    m.reopen_after_recompute("a", "metge1")
    m.apply(ReviewDecision("a", decisio, **kw), "metge1")  # type: ignore[arg-type]
    assert m.findings["a"].estat != "corregida"


@pytest.mark.parametrize("decision", [
    ReviewDecision("a", "acceptar"), ReviewDecision("a", "rebutjar"), ReviewDecision("a", "no_avaluable", motiu="x")])
def test_el_metge_pot_reobrir_una_decisio_amb_auditoria(decision):
    m, _, audit = _machine()
    m.apply(decision, "metge1")
    out = m.reopen("a", "metge2", motiu="revisió de segona opinió")
    assert out.estat == "proposada" and m.record_for("a") is None
    assert (audit[-1].usuari, audit[-1].abans, audit[-1].despres) == ("metge2", _STATE[decision.decisio], "proposada")
    assert "revisió de segona opinió" in audit[-1].detall
    assert not m.can_close_report()


@pytest.mark.parametrize("fn", [
    lambda m: m.reopen("a", "metge1", motiu="x"),                     # és proposada
    lambda m: m.reopen("a", "metge1", motiu="  "),
    lambda m: m.reopen("z", "metge1", motiu="x"),
    lambda m: m.reconcile([], "metge1", motiu=""),
    lambda m: m.reconcile([], "", motiu="x"),
])
def test_reobertures_invalides_no_canvien_res(fn):
    m, findings, audit = _machine()
    before = dict(findings)
    with pytest.raises(InvalidTransition):
        fn(m)
    assert findings == before and audit == []


# ------------------------------------------------------------------------------- decisions desfasades

def test_mateix_id_amb_xifra_nova_bloqueja_el_tancament():
    values = {"a": 1.0, "b": 2.0}
    records: dict[str, DecisionRecord] = {}
    m, findings, _ = _machine(("a", "b"), values=values, records=records)
    for k in ("a", "b"):
        m.apply(ReviewDecision(k, "acceptar"), "metge1")
    assert m.can_close_report() and m.stale() == []
    # Recàlcul: mateix id i mateixa frase, però el valor calculat de «b» canvia.
    m2 = ReviewStateMachine(findings, [], version_of=_values_fn({"a": 1.0, "b": 2.5}), records=records)
    assert [f.id for f in m2.stale()] == ["b"] and m2.blocking() == ["b"]
    assert not m2.can_close_report() and m2.pending() == []


def test_mateix_id_amb_evidencia_nova_bloqueja_el_tancament():
    records: dict[str, DecisionRecord] = {}
    m, findings, _ = _machine(("a",), records=records)
    m.apply(ReviewDecision("a", "acceptar"), "metge1")
    findings["a"] = _f("a", tall=4, estat="acceptada")       # algú hi posa el resultat nou sense conciliar
    assert not ReviewStateMachine(findings, [], records=records).can_close_report()


def test_en_mode_persistent_una_decisio_sense_registre_bloqueja():
    findings = {"a": _f("a", estat="acceptada")}
    assert ReviewStateMachine(findings, []).can_close_report()                   # mode intern (JR-4)
    m = ReviewStateMachine(findings, [], records={})
    assert [f.id for f in m.stale()] == ["a"] and not m.can_close_report()


def test_registre_amb_un_altre_estat_es_desfasat():
    records: dict[str, DecisionRecord] = {}
    m, findings, _ = _machine(("a",), records=records)
    m.apply(ReviewDecision("a", "acceptar"), "metge1")
    findings["a"] = dataclasses.replace(findings["a"], estat="rebutjada")         # canvi fora de la màquina
    assert not ReviewStateMachine(findings, [], records=records).can_close_report()


def test_records_invalids():
    with pytest.raises(TypeError):
        ReviewStateMachine({}, [], records={"a": "no"})  # type: ignore[dict-item]
    rec = DecisionRecord("a", ReviewDecision("a", "acceptar"), "acceptada", "m", "t", "v" * 64, ())
    with pytest.raises(ValueError):
        ReviewStateMachine({}, [], records={"b": rec})
    with pytest.raises(ValueError):
        DecisionRecord("a", ReviewDecision("b", "acceptar"), "acceptada", "m", "t", "v", ())
    with pytest.raises(ValueError):
        DecisionRecord("a", ReviewDecision("a", "acceptar"), "acceptada", "m", "t", "", ())


# ------------------------------------------------------------------------------- conciliació

def _decide_all(m: ReviewStateMachine) -> None:
    m.apply(ReviewDecision("a", "acceptar"), "metge1")
    m.apply(ReviewDecision("b", "rebutjar", motiu="no plausible"), "metge1")
    m.apply(ReviewDecision("c", "no_avaluable", motiu="artefacte"), "metge1")


def test_recalcul_sense_canvis_conserva_totes_les_decisions():
    values = {"a": 1.0, "b": 2.0, "c": 3.0}
    records: dict[str, DecisionRecord] = {}
    m, findings, audit = _machine(values=values, records=records)
    _decide_all(m)
    n = len(audit)
    res = m.reconcile([_f(k) for k in ("a", "b", "c")], "metge1", motiu="recàlcul", version_of=_values_fn(dict(values)))
    assert res.kept == ("a", "b", "c") and not res.changed
    assert len(audit) == n and m.can_close_report()
    assert {k: f.estat for k, f in findings.items()} == {"a": "acceptada", "b": "rebutjada", "c": "no_avaluable"}


def test_canvi_de_l_ajust_conjunt_reobre_altres_regions_amb_auditoria():
    """Corregir «a» i recalcular amb una GMM conjunta: canvia també el valor de «b» (una altra
    regió) però no el de «c». «a» i «b» tornen a ``proposada``; «c» conserva la decisió."""
    values = {"a": 1.0, "b": 2.0, "c": 3.0}
    records: dict[str, DecisionRecord] = {}
    m, findings, audit = _machine(values=values, records=records)
    m.apply(ReviewDecision("a", "acceptar"), "metge1")
    m.apply(ReviewDecision("b", "acceptar"), "metge1")
    m.apply(ReviewDecision("c", "rebutjar", motiu="x"), "metge1")
    m.apply(ReviewDecision("a", "corregir", correccio={"contorn": {"tall": 1}}), "metge1")
    assert not m.can_close_report()
    n = len(audit)
    nous = {"a": 0.8, "b": 2.1, "c": 3.0}
    res = m.reconcile([_f("a", text="A nova."), _f("b"), _f("c")], "metge1",
                      motiu="ajust conjunt de la GMM després de corregir a", version_of=_values_fn(nous))
    assert res.reopened == ("a", "b") and res.kept == ("c",) and res.retired == res.added == res.updated == ()
    assert {k: f.estat for k, f in findings.items()} == {"a": "proposada", "b": "proposada", "c": "rebutjada"}
    assert findings["a"].afirmacio == "A nova." and records.keys() == {"c"}
    auto = audit[n:]
    assert [(e.finding_id, e.abans, e.despres) for e in auto] == [("a", "corregida", "proposada"),
                                                                  ("b", "acceptada", "proposada")]
    assert all(e.detall.startswith("automàtic: reoberta pel recàlcul") and "ajust conjunt" in e.detall for e in auto)
    assert "correcció recalculada" in auto[0].detall and "versió calculada diferent" in auto[1].detall
    assert m.blocking() == ["a", "b"]
    m.apply(ReviewDecision("a", "acceptar"), "metge1")
    m.apply(ReviewDecision("b", "acceptar"), "metge1")
    assert m.can_close_report() and records["a"].versio == m.version("a")


def test_el_conjunt_canvia_retira_i_afegeix_amb_auditoria():
    values = {"a": 1.0, "b": 2.0, "c": 3.0, "d": 4.0}
    records: dict[str, DecisionRecord] = {}
    m, findings, audit = _machine(values=values, records=records)
    _decide_all(m)
    n = len(audit)
    res = m.reconcile([_f("a"), _f("c"), _f("d")], "metge1", motiu="grau que deixa de ser avaluable",
                      version_of=_values_fn(values))
    assert res.retired == ("b",) and res.added == ("d",) and res.kept == ("a", "c")
    assert "b" not in findings and "b" not in records and findings["d"].estat == "proposada"
    by_id = {e.finding_id: e for e in audit[n:]}
    assert (by_id["b"].abans, by_id["b"].despres) == ("rebutjada", "rebutjada") and "retirada" in by_id["b"].detall
    assert (by_id["d"].abans, by_id["d"].despres) == ("proposada", "proposada") and "nova" in by_id["d"].detall
    assert m.blocking() == ["d"]


def test_una_proposada_amb_contingut_nou_s_actualitza():
    m, findings, audit = _machine(("a",), values={"a": 1.0})
    res = m.reconcile([_f("a", text="Text nou.")], "metge1", motiu="recàlcul")
    assert res.updated == ("a",) and findings["a"].afirmacio == "Text nou." and findings["a"].estat == "proposada"
    assert audit[-1].abans == audit[-1].despres == "proposada" and "Text nou." in audit[-1].detall


def test_en_mode_persistent_una_decisio_sense_registre_es_reobre():
    findings = {"a": _f("a", estat="acceptada")}
    audit: list[AuditEntry] = []
    m = ReviewStateMachine(findings, audit, records={})
    res = m.reconcile([_f("a")], "metge1", motiu="recàlcul")
    assert res.reopened == ("a",) and "sense versió registrada" in audit[-1].detall


def test_en_mode_intern_sense_registre_es_conserva_si_el_contingut_no_canvia():
    findings = {"a": _f("a", estat="acceptada"), "b": _f("b", estat="acceptada")}
    m = ReviewStateMachine(findings, [])
    res = m.reconcile([_f("a"), _f("b", text="B ha canviat.")], "metge1", motiu="recàlcul")
    assert res.kept == ("a",) and res.reopened == ("b",)


@pytest.mark.parametrize("computed,exc", [
    ([_f("a"), _f("a")], ValueError),
    ([_f("a", estat="acceptada")], InvalidTransition),
    (["no"], TypeError),
])
def test_la_conciliacio_es_atomica(computed, exc):
    records: dict[str, DecisionRecord] = {}
    m, findings, audit = _machine(values={"a": 1.0, "b": 2.0, "c": 3.0}, records=records)
    _decide_all(m)
    snap, n, recs = dict(findings), len(audit), dict(records)
    with pytest.raises(exc):
        m.reconcile(computed, "metge1", motiu="recàlcul")
    assert findings == snap and len(audit) == n and records == recs


def test_una_versio_que_no_es_pot_calcular_no_canvia_res():
    m, findings, audit = _machine(values={"a": 1.0, "b": 2.0, "c": 3.0})
    _decide_all(m)
    snap, n = dict(findings), len(audit)
    with pytest.raises(ValueError):
        m.reconcile([_f("a"), _f("b"), _f("c")], "metge1", motiu="recàlcul",
                    version_of=_values_fn({"a": 1.0, "b": math.nan, "c": 3.0}))
    assert findings == snap and len(audit) == n


def test_cada_transicio_automatica_queda_a_l_auditoria():
    """L'últim ``despres`` de l'auditoria de cada troballa vigent és el seu estat actual."""
    values = {"a": 1.0, "b": 2.0, "c": 3.0}
    records: dict[str, DecisionRecord] = {}
    m, findings, audit = _machine(values=values, records=records)
    _decide_all(m)
    m.reconcile([_f("a"), _f("b"), _f("e")], "metge1", motiu="recàlcul",
                version_of=_values_fn({"a": 1.5, "b": 2.0, "e": 0.0}))
    for fid, f in findings.items():
        es = [e for e in audit if e.finding_id == fid]
        assert es and es[0].abans == "proposada" and es[-1].despres == f.estat
        assert all(a.despres == b.abans for a, b in zip(es, es[1:]))
    assert any(e.finding_id == "c" and "retirada" in (e.detall or "") for e in audit)
