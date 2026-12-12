"""Punt únic dels tipus (tools/synthetic/tipus.py, guia P1/C1): mai es barregen dos jocs de tipus."""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

from tools.synthetic import make_phantom, tipus

ARREL = Path(__file__).resolve().parents[3]


def _executa(codi: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-c", textwrap.dedent(codi)], cwd=ARREL, capture_output=True,
                          text=True, env=env, timeout=60, check=False)


def test_tots_els_noms_hi_son():
    for nom in tipus.NOMS:
        assert hasattr(tipus, nom)


def test_el_fantoma_fa_servir_els_mateixos_tipus():
    img, masks, _ = make_phantom(seed=0, shape=(2, 96, 208))
    assert isinstance(img, tipus.ImageVolume)
    assert all(isinstance(m, tipus.MuscleMask) for m in masks.values())


def test_sense_model_fa_servir_la_copia_provisional():
    r = _executa("""
        import importlib.util
        from tools.synthetic import tipus
        hi_ha_model = importlib.util.find_spec("muscledecode.model") is not None
        print(tipus.PROVISIONAL, tipus.ORIGEN, hi_ha_model)
    """)
    assert r.returncode == 0, r.stderr
    provisional, origen, hi_ha_model = r.stdout.split()
    if hi_ha_model == "False":
        assert provisional == "True" and origen.endswith("_model_stub")
    else:
        assert provisional == "False" and origen == "muscledecode.model.types"


def test_model_incomplet_falla_fort():
    """Si el contracte real no té algun nom, ImportError (no es torna en silenci al stub)."""
    r = _executa("""
        import sys, types, importlib.machinery
        import muscledecode
        pkg = types.ModuleType("muscledecode.model"); pkg.__path__ = []
        pkg.__spec__ = importlib.machinery.ModuleSpec("muscledecode.model", None, is_package=True)
        mod = types.ModuleType("muscledecode.model.types")
        mod.__spec__ = importlib.machinery.ModuleSpec("muscledecode.model.types", None)
        import importlib.util
        spec = importlib.util.spec_from_file_location("stub_prova", "tools/synthetic/_model_stub.py")
        s = importlib.util.module_from_spec(spec); sys.modules["stub_prova"] = s
        spec.loader.exec_module(s)                      # sense carregar tools.synthetic
        for nom in ("Geometry", "SeriesInfo", "ImageVolume", "Study", "MuscleId", "MuscleMask", "SequenceClass",
                    "Estat"):
            setattr(mod, nom, getattr(s, nom))               # falten MotiuNoAvaluable i Mesura
        pkg.types = mod
        sys.modules["muscledecode.model"] = pkg
        sys.modules["muscledecode.model.types"] = mod
        try:
            from tools.synthetic import tipus
        except ImportError as e:
            print("IMPORTERROR", e)
        else:
            print("SILENCI", tipus.ORIGEN)
    """)
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("IMPORTERROR") and "Mesura" in r.stdout and "MotiuNoAvaluable" in r.stdout


def test_model_complet_es_fa_servir():
    r = _executa("""
        import sys, types, importlib.machinery
        import muscledecode
        pkg = types.ModuleType("muscledecode.model"); pkg.__path__ = []
        pkg.__spec__ = importlib.machinery.ModuleSpec("muscledecode.model", None, is_package=True)
        mod = types.ModuleType("muscledecode.model.types")
        mod.__spec__ = importlib.machinery.ModuleSpec("muscledecode.model.types", None)
        import importlib.util
        spec = importlib.util.spec_from_file_location("stub_prova", "tools/synthetic/_model_stub.py")
        s = importlib.util.module_from_spec(spec); sys.modules["stub_prova"] = s
        spec.loader.exec_module(s)                      # sense carregar tools.synthetic
        for nom in ("Geometry", "SeriesInfo", "ImageVolume", "Study", "MuscleId", "MuscleMask", "SequenceClass",
                    "Estat", "MotiuNoAvaluable", "Mesura"):
            setattr(mod, nom, getattr(s, nom))
        pkg.types = mod
        sys.modules["muscledecode.model"] = pkg
        sys.modules["muscledecode.model.types"] = mod
        from tools.synthetic import tipus
        print(tipus.PROVISIONAL, tipus.ORIGEN)
    """)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["False", "muscledecode.model.types"]
