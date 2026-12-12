"""Casos d'ús de la revisió i l'informe (JR-4): ``ApplyDecision``, ``BuildReport`` i ``ComparePatterns``.

Sense Qt i només amb dades sintètiques: fingerprints de ``tests/unit/report/r4_report_fixtures.py``
(construïts amb el builder de R4) i perfils ficticis de ``tests/unit/knowledge/r4_kb_fixtures.py``.
"""
from __future__ import annotations

import copy
import dataclasses
import json
import os
import sys
import textwrap
from pathlib import Path

import pytest

ARREL = Path(__file__).resolve().parents[3]
UNIT = ARREL / "tests" / "unit"
sys.path.insert(0, str(UNIT / "report"))
sys.path.insert(0, str(UNIT / "knowledge"))

import r4_kb_fixtures as kbx  # noqa: E402
import r4_report_fixtures as rx  # noqa: E402  (afegeix tests/unit/fingerprint al sys.path)
import r4_fp_fixtures as fpx  # noqa: E402

from muscledecode.app import CloseStudy, EventBus, FindingUpdated, ReportReady, Session  # noqa: E402
from muscledecode.app.session import AuditEntry  # noqa: E402
from muscledecode.app.usecases import apply_decision as ad_mod  # noqa: E402
from muscledecode.app.usecases import compare_patterns as cp_mod  # noqa: E402
from muscledecode.app.usecases.apply_decision import ApplyDecision, ReviewError, pending_findings  # noqa: E402
from muscledecode.app.usecases.build_report import BuildReport, BuiltReport, ReportBlockedError  # noqa: E402
from muscledecode.app.usecases.compare_patterns import ComparePatterns, PatternsError  # noqa: E402
from muscledecode.domain.knowledge import KnowledgeBase, ScoringPolicy  # noqa: E402
from muscledecode.domain.report import ReportNotReadyError, findings_from_fingerprint  # noqa: E402
from muscledecode.domain.review import InvalidTransition  # noqa: E402
from muscledecode.model.types import Finding, ReviewDecision  # noqa: E402
from tools.subproces_net import executa_python_net  # noqa: E402

MOMENT = "2026-12-12T10:00:00+00:00"
CLOCK = lambda: MOMENT  # noqa: E731


class Recorder:
    def __init__(self, bus, *types):
        self.events = []
        for t in types:
            bus.subscribe(t, self.events.append)


def _session(fp: dict) -> Session:
    s = Session()
    s.study = fpx.study()
    s.fingerprint = fp
    s.findings.update({f.id: f for f in findings_from_fingerprint(fp)})
    s.audit.append(AuditEntry("obrir_estudi", "sintetic: 1 sèries"))   # com fa OpenStudy
    return s


@pytest.fixture
def ctx():
    s, b = _session(rx.fingerprint_b()), EventBus()
    rec = Recorder(b, FindingUpdated, ReportReady)
    return s, b, rec, ApplyDecision(s, b, usuari="metge1", clock=CLOCK)


def _accept_all(apply: ApplyDecision, s: Session, skip=()) -> None:
    for fid in sorted(s.findings):
        if fid not in skip and s.findings[fid].estat != "acceptada":
            apply.execute(ReviewDecision(fid, "acceptar"))


# --- ApplyDecision: transicions ------------------------------------------------------------------

def test_fixture_has_findings_of_every_kind(ctx):
    s, *_ = ctx
    ids = list(s.findings)
    assert len(ids) >= 4 and all(f.estat == "proposada" for f in s.findings.values())
    assert any(i.startswith("signes[") for i in ids) and any(".mesures." in i for i in ids)


@pytest.mark.parametrize("decision, kw, target", [
    ("acceptar", {}, "acceptada"),
    ("corregir", {"correccio": {"grau": 2}}, "corregida"),
    ("rebutjar", {"motiu": "artefacte"}, "rebutjada"),
    ("no_avaluable", {"motiu": "moviment"}, "no_avaluable"),
])
def test_each_decision_reaches_its_state_with_audit_and_event(ctx, decision, kw, target):
    s, b, rec, apply = ctx
    fid = sorted(s.findings)[0]
    n_audit = len(s.audit)
    out = apply.execute(ReviewDecision(fid, decision, **kw))
    assert out.estat == target and s.findings[fid] is out
    assert rec.events == [FindingUpdated(fid)]
    assert len(s.audit) == n_audit + 1
    e = s.audit[-1]
    assert isinstance(e, AuditEntry) and e.accio == "revisio" and e.usuari == "metge1"
    assert e.detall.startswith(f"{fid}: proposada -> {target}; moment={MOMENT}")
    assert f"decisio={decision}" in e.detall
    assert s.audit[0].accio == "obrir_estudi"          # el registre és només d'afegir


def test_finding_objects_are_replaced_not_mutated(ctx):
    s, _, _, apply = ctx
    fid = sorted(s.findings)[0]
    before = s.findings[fid]
    apply.execute(ReviewDecision(fid, "acceptar"))
    assert before.estat == "proposada" and s.findings[fid] is not before


def test_decision_can_change_later_and_is_audited(ctx):
    s, _, rec, apply = ctx
    fid = sorted(s.findings)[0]
    apply.execute(ReviewDecision(fid, "acceptar"))
    apply.execute(ReviewDecision(fid, "rebutjar"), usuari="metge2")
    assert s.findings[fid].estat == "rebutjada"
    assert s.audit[-1].usuari == "metge2" and "acceptada -> rebutjada" in s.audit[-1].detall
    assert len(rec.events) == 2


@pytest.mark.parametrize("make", [
    lambda fid: ReviewDecision("regions[cuixa.no_existeix.D].mesures.volum", "acceptar"),
    lambda fid: ReviewDecision(fid, "acceptar"),          # repetida després d'acceptar-la (D15)
])
def test_invalid_transitions_leave_session_unchanged(ctx, make):
    s, _, rec, apply = ctx
    fid = sorted(s.findings)[0]
    apply.execute(ReviewDecision(fid, "acceptar"))
    snapshot, n_audit, n_ev = dict(s.findings), len(s.audit), len(rec.events)
    with pytest.raises(InvalidTransition):
        apply.execute(make(fid))
    assert s.findings == snapshot and len(s.audit) == n_audit and len(rec.events) == n_ev


def test_reopen_only_from_corrected(ctx):
    s, _, _, apply = ctx
    fid = sorted(s.findings)[0]
    with pytest.raises(InvalidTransition):
        apply.reopen(fid)                                  # és proposada, no corregida
    apply.execute(ReviewDecision(fid, "corregir", correccio={"grau": 2}))
    out = apply.reopen(fid)
    assert out.estat == "proposada" and "corregida -> proposada" in s.audit[-1].detall


def test_bad_inputs_are_refused(ctx):
    s, b, _, apply = ctx
    with pytest.raises(TypeError):
        apply.execute({"finding_id": "x", "decisio": "acceptar"})   # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ReviewDecision(sorted(s.findings)[0], "corregir")            # correcció sense contingut (T14)


def test_correction_audit_summarises_contours_without_image_data(ctx):
    s, _, _, apply = ctx
    fid = sorted(s.findings)[0]
    contorn = [[float(i), float(i)] for i in range(40)]
    apply.execute(ReviewDecision(fid, "corregir", correccio={"contorn": contorn, "tall": 3}))
    assert "<40 elements>" in s.audit[-1].detall and "39.0" not in s.audit[-1].detall


# --- ApplyDecision: usuari i estudi --------------------------------------------------------------

def test_user_is_required_and_never_invented(ctx):
    s, b, rec, _ = ctx
    fid = sorted(s.findings)[0]
    anonymous = ApplyDecision(s, b, clock=CLOCK)
    for u in (None, "", "   "):
        with pytest.raises(ReviewError, match="usuari"):
            anonymous.execute(ReviewDecision(fid, "acceptar"), usuari=u)
    assert s.findings[fid].estat == "proposada" and rec.events == [] and len(s.audit) == 1
    anonymous.execute(ReviewDecision(fid, "acceptar"), usuari="metge3")   # el de la crida
    assert s.audit[-1].usuari == "metge3"


def test_no_open_study_is_refused():
    s, b = Session(), EventBus()
    with pytest.raises(ReviewError, match="estudi"):
        ApplyDecision(s, b, usuari="metge1").execute(ReviewDecision("x", "acceptar"))


def test_review_survives_preexisting_app_audit_entries(ctx):
    """Desajust de tipus: Session.audit té app.AuditEntry i la màquina vol model.AuditEntry."""
    s, _, _, apply = ctx
    assert type(s.audit[0]).__module__ == "muscledecode.app.session"
    _accept_all(apply, s)
    assert all(type(e).__module__ == "muscledecode.app.session" for e in s.audit)
    assert len(s.audit) == 1 + len(s.findings)


def test_close_study_clears_review_state(ctx):
    s, b, _, apply = ctx
    _accept_all(apply, s)
    CloseStudy(s, b).execute()
    assert s.findings == {} and s.audit == []
    with pytest.raises(ReviewError):
        apply.execute(ReviewDecision("x", "acceptar"))


# --- BuildReport: bloqueig ----------------------------------------------------------------------

def test_report_blocked_while_findings_are_proposed(ctx):
    s, b, rec, apply = ctx
    _accept_all(apply, s, skip={sorted(s.findings)[-1]})
    rec.events.clear()
    n_audit = len(s.audit)
    br = BuildReport(s, b)
    assert not br.can_close_report()
    with pytest.raises(ReportBlockedError) as exc:
        br.execute()
    assert exc.value.pending == (sorted(s.findings)[-1],)
    assert isinstance(exc.value, ReportNotReadyError)
    assert rec.events == [] and len(s.audit) == n_audit


def test_report_blocked_by_correction_not_recomputed_d14(ctx):
    s, b, rec, apply = ctx
    fid = sorted(s.findings)[0]
    _accept_all(apply, s, skip={fid})
    apply.execute(ReviewDecision(fid, "corregir", correccio={"grau": 2}))
    assert [f.id for f in pending_findings(s)] == [fid]
    with pytest.raises(ReportBlockedError) as exc:
        BuildReport(s, b).execute()
    assert exc.value.pending == (fid,)
    n_audit, n_events = len(s.audit), len(rec.events)
    with pytest.raises(InvalidTransition, match="recalcular"):
        apply.execute(ReviewDecision(fid, "acceptar"))
    assert len(s.audit) == n_audit and len(rec.events) == n_events
    assert s.findings[fid].estat == "corregida" and not BuildReport(s, b).can_close_report()
    apply.reopen(fid)                                      # recàlcul fet → torna a proposada
    with pytest.raises(ReportBlockedError):
        BuildReport(s, b).execute()
    apply.execute(ReviewDecision(fid, "acceptar"))
    assert isinstance(BuildReport(s, b).execute(), BuiltReport)
    assert any("corregida -> proposada" in e.detall for e in s.audit)    # la correcció queda a l'auditoria


def test_report_refused_without_study_or_fingerprint():
    b = EventBus()
    rec = Recorder(b, ReportReady)
    with pytest.raises(ReportNotReadyError, match="estudi"):
        BuildReport(Session(), b).execute()
    s = Session()
    s.study = fpx.study()
    assert not BuildReport(s, b).can_close_report()
    with pytest.raises(ReportNotReadyError, match="fingerprint"):
        BuildReport(s, b).execute()
    assert rec.events == []


def test_session_user_and_study_are_checked_during_review(ctx):
    s, b, _, _ = ctx
    s.usuari = "dr.prova"
    apply = ApplyDecision(s, b)
    with pytest.raises(ReviewError):
        apply.execute(ReviewDecision(next(iter(s.findings)), "acceptar"), usuari="nom amb espais")
    _accept_all(apply, s)
    br = BuildReport(s, b)
    assert br.can_close_report()
    assert br.execute().rendered["text"]
    assert all(e.usuari == "dr.prova" for e in s.audit[1:])
    s.fingerprint["estudi"]["id_pseudonim"] = "SINT-9999"
    assert not br.can_close_report()
    with pytest.raises(ReportNotReadyError, match="estudi"):
        br.execute()


def test_changed_statement_requires_review_even_with_same_id(ctx):
    s, b, rec, apply = ctx
    _accept_all(apply, s)
    fid = next(iter(s.findings))
    s.findings[fid] = dataclasses.replace(s.findings[fid], afirmacio="Valor anterior a la correcció")
    br = BuildReport(s, b)
    assert not br.can_close_report()
    with pytest.raises(ReportNotReadyError, match="ha canviat"):
        br.execute()
    assert not any(isinstance(ev, ReportReady) for ev in rec.events)


def test_report_refuses_findings_of_another_fingerprint(ctx):
    s, b, _, apply = ctx
    _accept_all(apply, s)
    extra = Finding("regions[cuixa.sartori.D].mesures.altra", "cuixa.sartori.D", "Fictícia.",
                    ["regions[cuixa.sartori.D].mesures.altra"], [], "motor1", estat="acceptada")
    s.findings[extra.id] = extra
    assert not BuildReport(s, b).can_close_report()
    with pytest.raises(ReportNotReadyError, match="ja no proposa"):
        BuildReport(s, b).execute()


@pytest.mark.parametrize("formats", [(), ("pdf",), ("html", "html")])
def test_bad_formats_fail_before_anything(ctx, formats):
    s, b, rec, apply = ctx
    _accept_all(apply, s)
    rec.events.clear()
    n = len(s.audit)
    with pytest.raises(ValueError):
        BuildReport(s, b).execute(formats)
    assert rec.events == [] and len(s.audit) == n


# --- BuildReport: informe -----------------------------------------------------------------------

def test_report_after_full_review_in_memory(ctx):
    s, b, rec, apply = ctx
    fp_before = json.dumps(s.fingerprint, sort_keys=True)
    _accept_all(apply, s)
    findings_before = dict(s.findings)
    rec.events.clear()
    br = BuildReport(s, b)
    assert br.can_close_report()
    out = br.execute(usuari="metge1")
    assert tuple(out.rendered) == ("text", "html")
    text, html = (out.rendered[k].decode("utf-8") for k in ("text", "html"))
    assert "TROBALLES" in text.upper() and "data-camp=" in html
    with pytest.raises(TypeError):
        out.rendered["text"] = b""                         # type: ignore[index]
    assert rec.events == [ReportReady()]
    assert s.audit[-1].accio == "informe" and s.audit[-1].usuari == "metge1"
    assert "formats=text,html" in s.audit[-1].detall
    assert json.dumps(s.fingerprint, sort_keys=True) == fp_before and s.findings == findings_before
    again = BuildReport(s, b).execute(("html",))           # determinista
    assert tuple(again.rendered) == ("html",) and again.rendered["html"] == out.rendered["html"]


def test_rejected_and_not_evaluable_findings_in_report(ctx):
    s, b, _, apply = ctx
    ids = sorted(s.findings)
    apply.execute(ReviewDecision(ids[0], "rebutjar", motiu="artefacte"))
    apply.execute(ReviewDecision(ids[1], "no_avaluable", motiu="moviment"))
    _accept_all(apply, s, skip=set(ids[:2]))
    rep = BuildReport(s, b).execute(("text",)).report
    camps = {sent.finding_id: sec for sec, sents in rep.seccions.items() for sent in sents if sent.finding_id}
    assert ids[0] not in camps and camps[ids[1]] == "limitacions"


def test_route_c_review_and_report():
    s, b = _session(rx.fingerprint_c()), EventBus()
    apply = ApplyDecision(s, b, usuari="metge1", clock=CLOCK)
    _accept_all(apply, s)
    assert BuildReport(s, b).execute(("html",)).rendered["html"]


# --- Motor 2 ------------------------------------------------------------------------------------

def test_review_and_report_work_with_motor2_disabled(ctx, monkeypatch):
    s, b, rec, apply = ctx

    def boom(*a, **k):
        raise AssertionError("el Motor 2 no s'ha de cridar")
    monkeypatch.setattr(cp_mod, "score_compatibility", boom)
    assert ComparePatterns(s, b).execute() is None         # desactivat per defecte
    _accept_all(apply, s)
    out = BuildReport(s, b).execute()
    assert not any(f.origen == "motor2" for f in s.findings.values())
    assert not any(sent.camp.startswith("motor2[") for sents in out.report.seccions.values() for sent in sents)


def test_disabled_compare_patterns_does_nothing():
    s, b = Session(), EventBus()                            # ni estudi ni fingerprint
    kb = KnowledgeBase.from_records("fictici", kbx.sartori_records())
    for cp in (ComparePatterns(s, b), ComparePatterns(s, b, kb, policy=ScoringPolicy(0.0, None))):
        assert cp.enabled is False and cp.execute() is None
    assert s.audit == [] and s.findings == {}


def test_enabled_without_kb_or_study_fails_closed():
    s, b = Session(), EventBus()
    with pytest.raises(TypeError, match="enabled"):
        ComparePatterns(s, b, enabled="false")
    with pytest.raises(ValueError):
        ComparePatterns(s, b, enabled=True)
    with pytest.raises(TypeError):
        ComparePatterns(s, b, {"no": "kb"}, enabled=True)  # type: ignore[arg-type]
    kb = KnowledgeBase.from_records("fictici", kbx.sartori_records())
    with pytest.raises(PatternsError, match="estudi"):
        ComparePatterns(s, b, kb, enabled=True).execute()
    s.study = fpx.study()
    with pytest.raises(PatternsError, match="fingerprint"):
        ComparePatterns(s, b, kb, enabled=True).execute()


def test_enabled_without_policy_abstains_and_report_ignores_it(ctx):
    s, b, _, apply = ctx
    kb = KnowledgeBase.from_records("fictici", kbx.sartori_records())
    fp_before = copy.deepcopy(s.fingerprint)
    sug = ComparePatterns(s, b, kb, enabled=True).execute()
    assert sug is not None and sug.scores and all(sc.abstencio and sc.S is None for sc in sug.scores)
    assert s.fingerprint == fp_before and s.audit[-1].accio == "motor2" and "abstencions=3" in s.audit[-1].detall
    assert {f.id for f in findings_from_fingerprint(s.fingerprint, [sug])} == set(s.findings)   # cap troballa nova
    _accept_all(apply, s)
    assert BuildReport(s, b).execute(("text",))


def test_enabled_with_fictitious_profiles_scores_without_touching_findings():
    s, b = Session(), EventBus()
    s.study = fpx.study()
    s.fingerprint = kbx.sartori_case()                     # perfil fictici de [GA §8.4]
    kb = KnowledgeBase.from_records("fictici", kbx.sartori_records())
    sug = ComparePatterns(s, b, kb, enabled=True, policy=ScoringPolicy(0.0, None)).execute()
    assert sug is not None and "no és una probabilitat" in sug.text
    scored = [sc for sc in sug.scores if not sc.abstencio]
    assert scored and all(0.0 <= sc.S <= 100.0 for sc in scored)
    assert sug.referencies == ["Perfil fictici"] and s.findings == {}


def test_motor2_requires_version_and_reference_evidence_to_show_results():
    s, b = Session(), EventBus()
    s.study = fpx.study()
    s.fingerprint = kbx.sartori_case()
    records = kbx.sartori_records()
    def engine():
        kb = KnowledgeBase.from_records("v2", records)
        return ComparePatterns(s, b, kb, enabled=True, policy=ScoringPolicy(0.0, None))
    assert engine().for_review(approved_version="v2") is None
    for row in records:
        row["font"] = "Referència de prova"
    assert engine().for_review() is None
    assert engine().for_review(approved_version="v1") is None
    assert engine().for_review(approved_version="v2").scores
    s.fingerprint = {"regions": []}
    assert engine().for_review(approved_version="v2") is None
    assert not s.findings


# --- capes i seguretat --------------------------------------------------------------------------

MODULES = ("apply_decision", "build_report", "compare_patterns")


def test_usecases_do_not_import_qt():
    code = ("import sys; sys.path.insert(0, %r);"
            + "".join(f"import muscledecode.app.usecases.{m};" for m in MODULES)
            + "print([m for m in sys.modules if m.startswith(('PySide', 'PyQt', 'pyqtgraph', 'shiboken'))])"
            ) % str(ARREL)
    out = executa_python_net(code, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


def test_usecases_only_import_allowed_layers():
    import ast
    for m in MODULES:
        tree = ast.parse((ARREL / "muscledecode" / "app" / "usecases" / f"{m}.py").read_text(encoding="utf-8"))
        names = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module]
        names += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        bad = [n for n in names if n.startswith(("muscledecode.ui", "muscledecode.io", "PySide", "PyQt", "pyqtgraph"))]
        assert bad == [], (m, bad)


NO_WRITES = textwrap.dedent(f"""
    import sys
    events = []
    def hook(event, args):
        if event == 'open':
            mode = args[1] if len(args) > 1 else 'r'
            flags = args[2] if len(args) > 2 else 0
            if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & 0o3):
                events.append((event, str(args[0])))
        elif event in ('os.mkdir', 'os.rename', 'os.replace', 'os.remove', 'os.rmdir', 'os.unlink', 'shutil.rmtree',
                       'shutil.copyfile', 'os.truncate', 'os.symlink', 'os.link', 'tempfile.mkstemp', 'tempfile.mkdtemp',
                       'socket.connect', 'sqlite3.connect'):
            events.append((event, str(args[0]) if args else ''))
    sys.addaudithook(hook)
    sys.path[:0] = [{str(ARREL)!r}, {str(UNIT / 'knowledge')!r}, {str(UNIT / 'report')!r}]
    import warnings
    warnings.simplefilter('ignore')
    import r4_kb_fixtures as kbx
    import r4_report_fixtures as rx
    import r4_fp_fixtures as fpx
    from muscledecode.app import EventBus, Session, CloseStudy
    from muscledecode.app.usecases.apply_decision import ApplyDecision
    from muscledecode.app.usecases.build_report import BuildReport, ReportBlockedError
    from muscledecode.app.usecases.compare_patterns import ComparePatterns
    from muscledecode.domain.knowledge import KnowledgeBase
    from muscledecode.domain.report import findings_from_fingerprint
    from muscledecode.model.types import ReviewDecision

    s, b = Session(), EventBus()
    s.study, s.fingerprint = fpx.study(), rx.fingerprint_b()
    s.findings.update({{f.id: f for f in findings_from_fingerprint(s.fingerprint)}})
    assert ComparePatterns(s, b).execute() is None
    ComparePatterns(s, b, KnowledgeBase.from_records('f', kbx.sartori_records()), enabled=True).execute()
    apply = ApplyDecision(s, b, usuari='metge1')
    ids = sorted(s.findings)
    apply.execute(ReviewDecision(ids[0], 'corregir', correccio={{'grau': 2}}))
    try:
        BuildReport(s, b).execute()
        raise SystemExit('no bloquejat')
    except ReportBlockedError:
        pass
    apply.reopen(ids[0])
    for fid in ids:
        apply.execute(ReviewDecision(fid, 'acceptar'))
    out = BuildReport(s, b).execute(('text', 'html'))
    assert out.rendered['html'] and out.rendered['text']
    CloseStudy(s, b).execute()
    print('EVENTS', events)
""")


def _tree() -> set[str]:
    out = set()
    for dirpath, dirnames, filenames in os.walk(ARREL):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        out.update(os.path.join(dirpath, f) for f in filenames)
        out.update(os.path.join(dirpath, d) + os.sep for d in dirnames)
    return out


def test_review_report_and_motor2_write_nothing():
    before = _tree()
    r = executa_python_net(NO_WRITES, cwd=ARREL, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    assert "EVENTS []" in r.stdout, r.stdout[-3000:]
    assert _tree() == before


def test_no_writes_hook_detects_a_write():
    """Control: el mateix hook detecta un ``open`` d'escriptura (en un directori que no existeix)."""
    code = NO_WRITES.split("sys.addaudithook(hook)")[0] + textwrap.dedent("""
        sys.addaudithook(hook)
        try:
            open('directori_que_no_existeix_jr4/x.txt', 'w')
        except FileNotFoundError:
            pass
        print('EVENTS', events)
    """)
    r = executa_python_net(code, cwd=ARREL, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "directori_que_no_existeix_jr4" in r.stdout
