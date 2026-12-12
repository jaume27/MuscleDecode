"""Regles de capes i de seguretat de ``muscledecode.model`` (seccions 7.1 i 13).

- ``model`` no importa cap altre paquet del projecte ni Qt; només biblioteca estàndard, ``numpy``
  i, exclusivament a ``validate.py``, ``jsonschema``.
- ``import muscledecode.model.types`` no necessita ``jsonschema``.
- Validar un fingerprint no obre cap fitxer en escriptura ni crea, mou o esborra res
  (``sys.addaudithook`` en un subprocés net, perquè el hook no afecti pytest).
"""

from __future__ import annotations

import ast
import subprocess
import sys
import textwrap
from pathlib import Path

from tools.subproces_net import executa_python_net  # sys.path i entorn de Windows (guia C17)

ROOT = Path(__file__).resolve().parents[3]
MODEL = ROOT / "muscledecode" / "model"
STDLIB = set(sys.stdlib_module_names)
ALLOWED_THIRD_PARTY = {"numpy"}
ONLY_IN_VALIDATE = {"jsonschema"}
VALIDATION_MODULES = {"validate.py", "validate_compartments.py"}  # JR-10: validador del contracte C2


def _top_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module.split(".")[0])
    return out


def test_model_nomes_depen_de_stdlib_numpy_i_jsonschema_a_validate():
    files = sorted(MODEL.rglob("*.py"))
    assert files, "no s'ha trobat cap fitxer de model"
    for f in files:
        extra = _top_imports(f) - STDLIB - ALLOWED_THIRD_PARTY
        if f.name in VALIDATION_MODULES:
            extra -= ONLY_IN_VALIDATE
        assert not extra, f"{f.relative_to(ROOT)} importa {sorted(extra)}"


def test_model_no_importa_cap_paquet_del_projecte_ni_qt():
    for f in sorted(MODEL.rglob("*.py")):
        imps = _top_imports(f)
        assert "muscledecode" not in imps, f"{f.name}: model no pot importar muscledecode.* (fes servir imports relatius interns)"
        assert not imps & {"PySide6", "pyqtgraph", "PyQt5", "PyQt6"}, f.name


def _run_clean(code: str) -> subprocess.CompletedProcess:
    return executa_python_net(textwrap.dedent(code), cwd=ROOT, timeout=120)


def test_types_no_necessita_jsonschema():
    r = _run_clean(f"""
        import sys
        sys.path.insert(0, {str(ROOT)!r})
        sys.modules['jsonschema'] = None  # qualsevol import de jsonschema fallaria
        import muscledecode.model, muscledecode.model.types, muscledecode.model.labels
        print('ok')
    """)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr


def test_validar_no_escriu_al_disc():
    r = _run_clean(f"""
        import sys
        sys.path.insert(0, {str(ROOT)!r})
        sys.path.insert(0, {str(Path(__file__).parent)!r})
        import r4_model_fixtures as fx
        from muscledecode.model.validate import validate_fingerprint, FingerprintValidationError
        fp = fx.fingerprint()
        events = []
        WRITE_FLAGS = ('w', 'a', 'x', '+')
        def hook(event, args):
            if event == 'open':
                mode = args[1] if len(args) > 1 else 'r'
                flags = args[2] if len(args) > 2 else 0
                if (isinstance(mode, str) and any(c in mode for c in WRITE_FLAGS)) or (isinstance(flags, int) and flags & 0o3):
                    events.append((event, str(args[0]), mode))
            elif event in ('os.mkdir', 'os.rename', 'os.replace', 'os.remove', 'os.rmdir', 'shutil.rmtree', 'os.truncate'):
                events.append((event, str(args[0]), ''))
        sys.addaudithook(hook)
        validate_fingerprint(fp)
        bad = fx.clone(fp); bad['regions'][0]['evidencia_visual'] = []
        try:
            validate_fingerprint(bad)
        except FingerprintValidationError:
            pass
        print('EVENTS', events)
    """)
    assert r.returncode == 0, r.stderr
    assert "EVENTS []" in r.stdout, r.stdout
