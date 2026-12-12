"""Regles de capes de tot R4 (secció 7.1 i encàrrec de R4), resolent també els imports relatius.

- ``muscledecode.model``: només biblioteca estàndard i ``numpy``; ``jsonschema`` només a ``validate.py``.
- ``muscledecode.processing.fingerprint`` no importa ``domain``; ``muscledecode.domain`` no importa
  ``processing`` (capes germanes).
- Cap mòdul de R4 importa Qt (PySide6, PyQt…), ``io``, ``app`` ni ``ui`` del projecte.
- ``tools.eval`` només importa ``model`` i ``domain`` del projecte, a més de ``numpy`` i ``scipy``.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
QT = ("PySide6", "PySide2", "PyQt5", "PyQt6", "pyqtgraph", "shiboken6")
FORBIDDEN_PROJECT = ("muscledecode.io", "muscledecode.app", "muscledecode.ui")

R4 = {
    "muscledecode/model": ({"numpy", "jsonschema"}, ("muscledecode.model",)),
    "muscledecode/processing/fingerprint": ({"numpy"}, ("muscledecode.model", "muscledecode.processing.fingerprint")),
    "muscledecode/domain": ({"numpy", "yaml", "jinja2"}, ("muscledecode.model", "muscledecode.domain")),
    "tools/eval": ({"numpy", "scipy"}, ("muscledecode.model", "muscledecode.domain", "tools.eval")),
}


def _module_name(path: Path) -> str:
    parts = list(path.relative_to(ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _imports(path: Path) -> list[str]:
    mod = _module_name(path)
    pkg = mod if path.name == "__init__.py" else mod.rsplit(".", 1)[0]
    out = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg.split(".")
                base = base[: len(base) - (node.level - 1)]
                name = ".".join(base + ([node.module] if node.module else []))
            else:
                name = node.module or ""
            out.append(name)
            if node.level and not node.module:  # from . import x
                out += [f"{name}.{a.name}" for a in node.names]
    return out


def _files():
    for d in R4:
        for f in sorted((ROOT / d).rglob("*.py")):
            yield d, f


@pytest.mark.parametrize("d,f", list(_files()), ids=lambda x: str(x).replace(str(ROOT), "") if isinstance(x, Path) else x)
def test_regles_de_capes(d, f):
    third, project = R4[d]
    for name in _imports(f):
        top = name.split(".")[0]
        assert top not in QT, f"{f}: importa Qt ({name})"
        if top in ("muscledecode", "tools"):
            assert not name.startswith(FORBIDDEN_PROJECT), f"{f}: importa {name}"
            assert name.startswith(project), f"{f}: {name} no és a {project}"
        elif top not in sys.stdlib_module_names:
            assert top in third, f"{f}: dependència externa no permesa {name}"
            if top == "jsonschema":
                assert f.name in ("validate.py", "validate_compartments.py"), f"{f}: jsonschema només als validadors de model"


def test_hi_ha_tots_els_paquets_de_r4():
    assert {d for d, _ in _files()} == set(R4)
