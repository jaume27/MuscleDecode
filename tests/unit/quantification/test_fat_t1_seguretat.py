"""Seguretat de la quantificació (R3): no escriu al disc ni obre la xarxa; l'eina de comparació
només imprimeix agregats."""
from __future__ import annotations

import ast
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ARREL = Path(__file__).resolve().parents[3]

HOOK = """
import sys
def hook(event, args):
    if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
        raise RuntimeError(f"escriptura prohibida: {args[0]}")
    if event in ("socket.connect", "socket.bind"):
        raise RuntimeError("xarxa prohibida")
    if event in ("os.mkdir", "os.remove", "os.rename", "shutil.rmtree"):
        raise RuntimeError(f"operació de fitxers prohibida: {event}")
"""


def _executa(codi: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-c", textwrap.dedent(codi)], cwd=ARREL, capture_output=True,
                          text=True, env=env, timeout=170)


def test_fat_t1_tots_els_metodes_sense_escriure_ni_xarxa():
    codi = HOOK + """
from tools.synthetic import make_phantom, default_thigh_muscles
from tools.synthetic.relativa import relativa_des_de_veritat
from muscledecode.processing.quantification import fat_t1_tots
import skimage.filters, scipy.ndimage                          # imports abans del hook
img, masks, ver = make_phantom(seed=0, shape=(2, 96, 208), spacing_mm=(8.4, 1.0, 1.0),
                               muscles=default_thigh_muscles(talls=None))
rel = relativa_des_de_veritat(img, ver)
sys.addaudithook(hook)
for cfg in [dict(metode="gmm2"), dict(metode="gmm2", abast="conjunt", ancorar_greix=True, variancia_comuna=True),
            dict(metode="gmm2_suau", abast="conjunt"), dict(metode="lineal", ancorar_greix=True),
            dict(metode="llindar", llindar=0.65), dict(metode="otsu"),
            dict(metode="midgrey", radi_mm=5.0, constant_c=0.0, finestra="circular")]:
    fat_t1_tots(rel, masks, focus_min_mm2=1.0, **cfg)
print("OK")
"""
    r = _executa(codi)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip().endswith("OK")


def test_eina_de_comparacio_nomes_imprimeix():
    codi = HOOK + """
import tools.synthetic.comparacio_greix_t1 as c
import skimage.filters
c.CONFIGURACIONS = c.CONFIGURACIONS[:1] + c.CONFIGURACIONS[-1:]
c.ESCENARIS = c.ESCENARIS[:1]
sys.addaudithook(hook)
c.main(["--llavors", "1"])
"""
    r = _executa(codi)
    assert r.returncode == 0, r.stderr
    assert "| Mètode |" in r.stdout and "gmm2" in r.stdout


def test_no_crea_fitxers_al_directori_de_treball(tmp_path, monkeypatch):
    from muscledecode.processing.quantification import fat_t1_tots
    from r3_quant_helpers import RECOMANADA, fantoma_rel
    rel, masks, _ = fantoma_rel(seed=0, sigma=0.05)
    monkeypatch.chdir(tmp_path)
    fat_t1_tots(rel, masks, focus_min_mm2=0.0, **RECOMANADA)
    assert list(tmp_path.iterdir()) == []


def test_el_paquet_no_importa_tools():
    for path in (ARREL / "muscledecode").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                noms = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                noms = [node.module or ""]
            else:
                continue
            assert all(n.split(".")[0] != "tools" for n in noms), (path, node.lineno)


def test_demo_i_quantificacio_sense_tools():
    r = _executa("""
        import sys
        sys.modules["tools"] = None
        from muscledecode.app import RunAnalysis
        from muscledecode.io import open_any, synthetic_ref
        from muscledecode.model.types import ImageVolume, MuscleMask
        from muscledecode.processing.quantification import fat_t1_tots

        estudi = open_any(synthetic_ref())
        assert estudi.volumes and all(isinstance(v, ImageVolume) for v in estudi.volumes.values())
        assert estudi.anotacions and all(isinstance(m, MuscleMask) for m in estudi.anotacions.values())
    """)
    assert r.returncode == 0, r.stderr


def test_quantificacio_no_importa_qt():
    carpeta = ARREL / "muscledecode" / "processing" / "quantification"
    for f in carpeta.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "PySide" not in text and "PyQt" not in text, f.name


@pytest.mark.parametrize("modul", ["fat_t1.py", "gmm1d.py"])
def test_sense_open_ni_escriptures_al_codi(modul):
    text = (ARREL / "muscledecode" / "processing" / "quantification" / modul).read_text(encoding="utf-8")
    for prohibit in ("open(", "np.save", "savez", "to_csv", "imwrite", "tofile", "pickle", "logging"):
        assert prohibit not in text, (modul, prohibit)
