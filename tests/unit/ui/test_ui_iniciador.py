"""JO-17 · L'iniciador de Windows troba el codi des d'una carpeta amb espais i accents."""
import importlib.util
import shutil
from pathlib import Path

ARREL = Path(__file__).resolve().parents[3]


def _carrega(path):
    spec = importlib.util.spec_from_loader("iniciador", importlib.machinery.SourceFileLoader("iniciador", str(path)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_iniciador_amb_espais_i_accents(tmp_path):
    dest = tmp_path / "Carpeta amb espais i accents àèíòú" / "tools"
    dest.mkdir(parents=True)
    shutil.copy(ARREL / "tools" / "r1_MuscleDecode.pyw", dest)
    mod = _carrega(dest / "r1_MuscleDecode.pyw")
    assert mod.ARREL == dest.parent.resolve()
    assert mod.run(["--usuari", "nom amb espais"]) == 2          # argparse rebutja l'usuari i no obre res


def test_missatge_d_error_sense_rutes():
    mod = _carrega(ARREL / "tools" / "r1_MuscleDecode.pyw")
    err = ImportError("No module named 'PySide6'", name="PySide6")
    text = mod.missatge_error(err)
    assert "PySide6" in text and "pip install" in text and "\\" not in text.split("\n")[0]
