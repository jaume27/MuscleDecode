"""Capes i seguretat de ``domain.knowledge`` (seccions 7.1 i 13).

- Només importa biblioteca estàndard, ``numpy``, ``yaml`` i ``muscledecode.model``: mai
  ``processing`` (capa germana), ``io``, ``app``, ``ui`` ni Qt.
- Avaluar signes i puntuar no escriu res al disc (``sys.addaudithook`` en un subprocés net).
"""

from __future__ import annotations

import ast
import sys
import textwrap
from pathlib import Path

from tools.subproces_net import executa_python_net  # sys.path i entorn de Windows (guia C17)

ROOT = Path(__file__).resolve().parents[3]
PKG = ROOT / "muscledecode" / "domain" / "knowledge"


def test_knowledge_no_importa_processing_ni_qt():
    for f in sorted(PKG.rglob("*.py")):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                mods = [node.module]
            for mod in mods:
                top = mod.split(".")[0]
                if top == "muscledecode":
                    assert mod.startswith("muscledecode.model"), f"{f.name} importa {mod}"
                else:
                    assert top in sys.stdlib_module_names or top in {"numpy", "yaml"}, f"{f.name} importa {mod}"


def test_avaluar_i_puntuar_no_escriu_al_disc():
    code = textwrap.dedent(f"""
        import sys, warnings
        sys.path.insert(0, {str(ROOT)!r}); sys.path.insert(0, {str(Path(__file__).parent)!r})
        import r4_kb_fixtures as fx
        from muscledecode.domain.knowledge import (KnowledgeBase, ScoringPolicy, evaluate_signs,
            load_default_rules, score_compatibility, ConformalPredictor)
        rules = load_default_rules()
        kb = KnowledgeBase.from_records('f', fx.sartori_records())
        case = fx.sartori_case()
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
        warnings.simplefilter('ignore')
        evaluate_signs(case, rules)
        for p in ('iguals', 'ordinal', 'factors'):
            score_compatibility(case, kb, p, policy=ScoringPolicy(0.0, None))
        ConformalPredictor().predict([])
        load_default_rules()
        print('EVENTS', events)
    """)
    r = executa_python_net(code, cwd=ROOT, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "EVENTS []" in r.stdout, r.stdout
