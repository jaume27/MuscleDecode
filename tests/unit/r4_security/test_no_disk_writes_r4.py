"""Test transversal de no escriptura de tot R4 (seccions 7.2 i 13, D18).

Executa, en un subprocés net (``python -B -I``) amb un *audit hook* instal·lat **abans de cap
import**, tot el camí de R4 sobre dades sintètiques: fingerprint (rutes B i C) i validació,
signes, Motor 2, conformal, revisió, informe (text i HTML) i mètriques de ``tools.eval``.
Falla si hi ha cap ``open`` en mode escriptura, ``mkdir``, ``rename``, ``remove``… També
comprova que l'arbre del repositori no canvia. El test de no escriptura de tota l'app és de R1
(``tests/security/test_no_disk_writes.py``).
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
UNIT = ROOT / "tests" / "unit"

CODE = textwrap.dedent(f"""
    import sys
    events = []
    def hook(event, args):
        if event == 'open':
            mode = args[1] if len(args) > 1 else 'r'
            flags = args[2] if len(args) > 2 else 0
            if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & 0o3):
                events.append((event, str(args[0])))
        elif event in ('os.mkdir', 'os.rename', 'os.replace', 'os.remove', 'os.rmdir', 'os.unlink',
                       'shutil.rmtree', 'shutil.copyfile', 'os.truncate', 'os.symlink', 'os.link', 'tempfile.mkstemp',
                       'tempfile.mkdtemp'):
            events.append((event, str(args[0]) if args else ''))
    sys.addaudithook(hook)
    sys.path[:0] = [{str(ROOT)!r}, {str(UNIT / 'knowledge')!r}, {str(UNIT / 'report')!r}]

    import warnings
    warnings.simplefilter('ignore')
    import numpy as np
    import r4_kb_fixtures as kbx
    import r4_report_fixtures as rx
    from muscledecode.domain.knowledge import (ConformalPredictor, CalibrationSet, KnowledgeBase, ScoringPolicy,
        evaluate_signs, load_default_rules, score_compatibility)
    from muscledecode.domain.knowledge.conformal import nonconformity_from_scores
    from muscledecode.domain.report import build_report, findings_from_fingerprint, render_report
    from muscledecode.model.types import ReviewDecision, Suggestion
    from muscledecode.model.validate import validate_fingerprint
    from muscledecode.processing.fingerprint import attach_signs
    from tools.eval import (conformal_metrics, dice, grade_agreement, hd95, ranking_metrics, report_metrics,
        summarize_by_patient, weighted_kappa)

    # Fingerprint (Ruta B) + signes + validació
    fp = rx.fingerprint_b(with_signs=False)
    fp = attach_signs(fp, evaluate_signs(fp, load_default_rules()))
    validate_fingerprint(fp)
    # Ruta C
    fpc = rx.fingerprint_c()
    validate_fingerprint(fpc)
    # Motor 2 i conformal amb perfils ficticis
    kb = KnowledgeBase.from_records('f', kbx.sartori_records())
    scores = score_compatibility(kbx.sartori_case(), kb, 'ordinal', policy=ScoringPolicy(0.0, None))
    cp = ConformalPredictor(CalibrationSet(tuple(np.linspace(0, 1, 20)), independent=True), alpha=0.1)
    conj = cp.predict(scores)
    # Revisió i informe, amb una correcció reoberta
    sug = [Suggestion('fictici', [], scores)]
    sm = rx.reviewed(fp, decide=lambda f: ReviewDecision(f.id, 'corregir', correccio={{'grau': 1}}), suggestions=sug)
    for fid in list(sm.findings):
        sm.reopen_after_recompute(fid, 'metge1')
        sm.apply(ReviewDecision(fid, 'acceptar'), 'metge1')
    rep = build_report(fp, sm.findings.values())
    out = [render_report(rep, f) for f in ('text', 'html')]
    repc = build_report(fpc, rx.reviewed(fpc).findings.values())
    render_report(repc, 'html')
    # Avaluació
    a = np.zeros((3, 8, 8), bool); a[1, 2:5, 2:5] = True
    dice(a, a); hd95(a, np.roll(a, 1, 2), (1.0, 1.0, 5.0))
    weighted_kappa([0, 1, 2], [0, 2, 2]); grade_agreement([0, None], [0, 1])
    ranking_metrics([nonconformity_from_scores(scores)], ['A'])
    conformal_metrics([conj], ['A'])
    report_metrics(rep, [{{'id_regio': 'cuixa.sartori.D', 'clau': 'volum'}}], fp=fp)
    summarize_by_patient({{'P1': [0.9], 'P2': [0.8]}}, min_pacients=2)
    print('EVENTS', events)
""")


def _tree() -> set[str]:
    skip = {".git"}
    out = set()
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in skip]
        out.update(os.path.join(dirpath, f) for f in filenames)
        out.update(os.path.join(dirpath, d) + os.sep for d in dirnames)
    return out


def test_tot_r4_no_escriu_al_disc():
    abans = _tree()
    r = subprocess.run([sys.executable, "-B", "-I", "-c", CODE], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert "EVENTS []" in r.stdout, r.stdout
    assert _tree() == abans


def test_el_hook_detecta_una_escriptura():
    """Control: el mateix hook detecta un ``open`` d'escriptura. El camí és dins d'un directori que
    no existeix, així que l'``open`` falla i no s'escriu res."""
    code = CODE.split("sys.addaudithook(hook)")[0] + textwrap.dedent("""
        sys.addaudithook(hook)
        try:
            open('directori_que_no_existeix_r4/x.txt', 'w')
        except FileNotFoundError:
            pass
        print('EVENTS', events)
    """)
    r = subprocess.run([sys.executable, "-B", "-I", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "directori_que_no_existeix_r4" in r.stdout
