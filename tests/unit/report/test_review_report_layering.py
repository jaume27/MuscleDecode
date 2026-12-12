"""Capes i seguretat de ``domain.review`` i ``domain.report`` (seccions 7.1 i 13).

- Només importen biblioteca estàndard, ``jinja2``, ``muscledecode.model`` i ``muscledecode.domain``:
  mai ``processing`` (capa germana), ``io``, ``app``, ``ui`` ni Qt.
- Revisar, construir i renderitzar l'informe no escriu res al disc (``sys.addaudithook``).
"""

from __future__ import annotations

import ast
import sys
import textwrap
from pathlib import Path

from tools.subproces_net import executa_python_net  # sys.path i entorn de Windows (guia C17)

ROOT = Path(__file__).resolve().parents[3]
PKGS = [ROOT / "muscledecode" / "domain" / "review", ROOT / "muscledecode" / "domain" / "report"]


def test_review_i_report_no_importen_processing_ni_qt():
    for pkg in PKGS:
        for f in sorted(pkg.rglob("*.py")):
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                mods = []
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    mods = [node.module]
                for mod in mods:
                    top = mod.split(".")[0]
                    if top == "muscledecode":
                        assert mod.startswith(("muscledecode.model", "muscledecode.domain")), f"{f.name} importa {mod}"
                    else:
                        assert top in sys.stdlib_module_names or top == "jinja2", f"{f.name} importa {mod}"


def test_revisio_i_informe_no_escriuen_al_disc():
    here = Path(__file__).parent
    code = textwrap.dedent(f"""
        import sys
        sys.path.insert(0, {str(ROOT)!r}); sys.path.insert(0, {str(here)!r})
        import r4_report_fixtures as rx
        from muscledecode.domain.report import build_report, render_report
        from muscledecode.model.types import ReviewDecision
        fp = rx.fingerprint_b()
        events = []
        def hook(event, args):
            if event == 'open':
                mode = args[1] if len(args) > 1 else 'r'
                flags = args[2] if len(args) > 2 else 0
                if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & 0o3):
                    events.append((event, str(args[0])))
            elif event in ('os.mkdir', 'os.rename', 'os.replace', 'os.remove', 'os.rmdir', 'shutil.rmtree', 'os.truncate'):
                events.append((event, str(args[0])))
        sys.addaudithook(hook)
        sm = rx.reviewed(fp, decide=lambda f: ReviewDecision(f.id, 'corregir', correccio={{'grau': 2}}))
        for f in list(sm.findings):
            sm.reopen_after_recompute(f, 'metge1')
            sm.apply(ReviewDecision(f, 'acceptar'), 'metge1')
        r = build_report(fp, sm.findings.values())
        for fmt in ('text', 'html'):
            render_report(r, fmt)
        print('EVENTS', events)
    """)
    r = executa_python_net(code, cwd=ROOT, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "EVENTS []" in r.stdout, r.stdout
