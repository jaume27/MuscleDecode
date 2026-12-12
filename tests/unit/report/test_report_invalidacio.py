"""JR-12 · Versió calculada de les troballes del fingerprint i informe bloquejat per decisions
desfasades (``domain.report.finding_version``, ``build_report(records=...)``). Fingerprints sintètics."""

from __future__ import annotations

import copy

import pytest

import r4_report_fixtures as rx

from muscledecode.domain.report import (
    ReportNotReadyError, build_report, finding_version, findings_from_fingerprint, render_report, version_fn)
from muscledecode.domain.review import DecisionRecord, ReviewStateMachine
from muscledecode.model.types import ReviewDecision

FAT_S = "regions[cuixa.sartori.D].mesures.fraccio_area_greix_t1"
FAT_G = "regions[cuixa.gracil.E].mesures.fraccio_area_greix_t1"
VOL_A = "regions[cuixa.adductor_major.E].mesures.volum"


def _reg(fp: dict, rid: str) -> dict:
    return next(r for r in fp["regions"] if r["id_regio"] == rid)


def _review(fp: dict, records: dict[str, DecisionRecord], audit=None) -> ReviewStateMachine:
    """Revisió en mode persistent amb la versió lligada a ``fp``; tot acceptat."""
    findings = {f.id: f for f in findings_from_fingerprint(fp)}
    m = ReviewStateMachine(findings, [] if audit is None else audit, clock=lambda: "2026-12-12T10:00:00+00:00",
                           version_of=version_fn(fp), records=records)
    for fid in list(findings):
        m.apply(ReviewDecision(fid, "acceptar"), "metge1")
    return m


def _recompute(fp: dict, **changes: float) -> dict:
    """Recàlcul simulat: ``FAT_G=…`` posa aquest valor al camp (mateixa estructura validada)."""
    nou = copy.deepcopy(fp)
    camps = {"FAT_S": FAT_S, "FAT_G": FAT_G, "VOL_A": VOL_A}
    for k, v in changes.items():
        rid = camps[k].split("[", 1)[1].split("]", 1)[0]
        clau = camps[k].rsplit(".", 1)[1]
        _reg(nou, rid)["mesures"][clau]["valor"] = v
    return nou


def test_la_versio_segueix_el_valor_l_evidencia_els_contorns_i_la_configuracio():
    fp = rx.fingerprint_b()
    f = next(x for x in findings_from_fingerprint(fp) if x.id == FAT_S)
    v = finding_version(fp, f)
    assert v == finding_version(copy.deepcopy(fp), f)                         # determinista
    assert v != finding_version(_recompute(fp, FAT_S=20.001), f)              # xifra (mateixa frase)
    ev = copy.deepcopy(fp)
    _reg(ev, "cuixa.sartori.D")["evidencia_visual"][0]["tall_index"] = 0
    assert v != finding_version(ev, f)                                        # evidència
    seg = copy.deepcopy(fp)
    _reg(seg, "cuixa.sartori.D")["segmentacio"]["font"] = "corregit_metge"
    assert v != finding_version(seg, f)                                       # contorn corregit
    cfg = copy.deepcopy(fp)
    cfg["proveniencia"]["config_sha256"] = "f" * 64
    assert v != finding_version(cfg, f)                                       # configuració
    assert v != finding_version(fp, f, {"cuixa.sartori.D": {"versio_contorns": 2}})
    assert v == finding_version(fp, f, {"cuixa.gracil.E": {"versio_contorns": 2}})   # una altra regió
    # Una altra regió que canvia no altera aquesta versió.
    assert v == finding_version(_recompute(fp, FAT_G=33.0), f)


def test_build_report_amb_records_accepta_una_revisio_vigent():
    fp = rx.fingerprint_b()
    records: dict[str, DecisionRecord] = {}
    m = _review(fp, records)
    assert m.can_close_report()
    r = build_report(fp, m.findings.values(), records=records)
    assert render_report(r, "text") and render_report(r, "html")


def test_mateix_id_amb_xifra_nova_no_deixa_tancar_ni_construir_l_informe():
    """El valor canvia molt poc: la frase és la mateixa, però la decisió ja no val."""
    fp = rx.fingerprint_b()
    records: dict[str, DecisionRecord] = {}
    m = _review(fp, records)
    fp2 = _recompute(fp, FAT_G=_reg(fp, "cuixa.gracil.E")["mesures"]["fraccio_area_greix_t1"]["valor"] + 1e-6)
    assert {f.id: f.afirmacio for f in findings_from_fingerprint(fp2)} == {k: f.afirmacio for k, f in m.findings.items()}
    m2 = ReviewStateMachine(m.findings, [], version_of=version_fn(fp2), records=records)
    assert FAT_G in m2.blocking() and not m2.can_close_report()
    with pytest.raises(ReportNotReadyError, match="desfasades"):
        build_report(fp2, m.findings.values(), records=records)


def test_mateix_id_amb_frase_nova_es_refusa_tambe_sense_records():
    fp = rx.fingerprint_b()
    m = _review(fp, {})
    fp2 = _recompute(fp, VOL_A=123.0)
    with pytest.raises(ReportNotReadyError, match="resultat diferent"):
        build_report(fp2, m.findings.values())


def test_canvi_d_evidencia_es_refusa_sense_records():
    fp = rx.fingerprint_b()
    m = _review(fp, {})
    fp2 = copy.deepcopy(fp)
    _reg(fp2, "cuixa.sartori.D")["evidencia_visual"][0]["tall_index"] = 0
    with pytest.raises(ReportNotReadyError, match="resultat diferent"):
        build_report(fp2, m.findings.values())


def test_ajust_conjunt_reobre_altres_regions_i_l_informe_espera_la_nova_revisio():
    fp = rx.fingerprint_b()
    records: dict[str, DecisionRecord] = {}
    audit: list = []
    m = _review(fp, records, audit)
    # El metge corregeix el contorn del sartori; l'ajust conjunt canvia també el gràcil.
    m.apply(ReviewDecision(FAT_S, "corregir", correccio={"contorn": {"tall": 1, "poligons": []}}), "metge1")
    fp2 = _recompute(fp, FAT_S=15.0, FAT_G=21.0)
    n = len(audit)
    res = m.reconcile(findings_from_fingerprint(fp2), "metge1", motiu="ajust conjunt de la GMM (prova)",
                      version_of=version_fn(fp2))
    assert set(res.reopened) == {FAT_S, FAT_G} and not res.retired and not res.added
    assert VOL_A in res.kept and records.keys() == set(res.kept)
    assert len(audit) == n + 2 and all(e.detall.startswith("automàtic") for e in audit[n:])
    with pytest.raises(ReportNotReadyError):
        build_report(fp2, m.findings.values(), records=records)
    for fid in res.reopened:
        m.apply(ReviewDecision(fid, "acceptar"), "metge1")
    assert m.can_close_report()
    r = build_report(fp2, m.findings.values(), records=records)
    text = render_report(r, "text").decode("utf-8")
    assert "15,0" in text and "21,0" in text


def test_un_recalcul_sense_canvis_conserva_les_decisions_i_l_informe():
    fp = rx.fingerprint_b()
    records: dict[str, DecisionRecord] = {}
    m = _review(fp, records)
    before = render_report(build_report(fp, m.findings.values(), records=records), "html")
    fp2 = copy.deepcopy(fp)
    res = m.reconcile(findings_from_fingerprint(fp2), "metge1", motiu="recàlcul", version_of=version_fn(fp2))
    assert not res.changed and m.can_close_report()
    assert render_report(build_report(fp2, m.findings.values(), records=records), "html") == before


def test_el_conjunt_de_troballes_canvia_signes():
    """Amb signes → sense signes: les troballes de signe es retiren; i a la inversa s'afegeixen."""
    fp_s, fp_n = rx.fingerprint_b(), rx.fingerprint_b(with_signs=False)
    signes = {f.id for f in findings_from_fingerprint(fp_s)} - {f.id for f in findings_from_fingerprint(fp_n)}
    assert signes
    records: dict[str, DecisionRecord] = {}
    m = _review(fp_s, records)
    res = m.reconcile(findings_from_fingerprint(fp_n), "metge1", motiu="regles canviades", version_of=version_fn(fp_n))
    assert set(res.retired) == signes and m.can_close_report()
    build_report(fp_n, m.findings.values(), records=records)
    res = m.reconcile(findings_from_fingerprint(fp_s), "metge1", motiu="regles restaurades", version_of=version_fn(fp_s))
    assert set(res.added) == signes and set(m.blocking()) == signes


def test_records_falsos_o_absents_bloquegen():
    fp = rx.fingerprint_b()
    records: dict[str, DecisionRecord] = {}
    m = _review(fp, records)
    falta = dict(records)
    falta.pop(VOL_A)
    with pytest.raises(ReportNotReadyError, match=r"adductor_major"):
        build_report(fp, m.findings.values(), records=falta)
    altre = dict(records)
    altre[VOL_A] = DecisionRecord(VOL_A, ReviewDecision(VOL_A, "acceptar"), "acceptada", "metge1", "t", "0" * 64, ())
    with pytest.raises(ReportNotReadyError):
        build_report(fp, m.findings.values(), records=altre)
