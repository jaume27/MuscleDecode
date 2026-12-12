"""Test de no escriptura (R1, secció 9.1 «Test de seguretat», 13.1 i regla 5 de Git).

S'executa el pipeline disponible sobre un estudi DICOM **sintètic** en un procés net amb un
*audit hook* de Python que fa fallar qualsevol escriptura, creació, esborrat o canvi de nom de
fitxers, fitxers temporals, bases de dades i connexions de xarxa. L'única excepció possible és
la carpeta autoritzada per a l'informe final (`allowed_dir`), que de moment no fa servir ningú.

També es comprova que les llibreries no activen caches: el procés corre amb un HOME i un
XDG_CACHE_HOME buits que han de continuar buits, i la carpeta de l'estudi no canvia.

Pipeline cobert ara: `io.list_studies` → `io.read_study` (JPEG Lossless) → `fuse_stations` →
`run_qc`, directament i a través dels casos d'ús d'`app` (obrir, analitzar, tancar). Cada rol hi afegeix la seva peça quan arribi a `main`.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Optional

import pytest

from tools.subproces_net import entorn_minim, prefaci_camins

ARREL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ARREL / "tests" / "unit" / "io"))

GUARD = r'''
import atexit, os, sys, traceback
ALLOWED = {allowed!r}
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
VIOLATIONS = []

def _deny(what):
    # Es registra i s'avisa per stderr (ja obert) abans de llançar: si una llibreria captura
    # l'excepció i continua, el procés igualment acabarà amb error.
    VIOLATIONS.append(what)
    sys.stderr.write("MUSCLEDECODE_ESCRIPTURA_PROHIBIDA " + what + "\n")
    # Qui ho ha fet (només camins de codi i línies; cap dada): per diagnosticar-ho sense repetir.
    sys.stderr.write("".join(traceback.format_stack(limit=14)[:-2]))
    raise PermissionError("MUSCLEDECODE_ESCRIPTURA_PROHIBIDA " + what)

@atexit.register
def _final():
    if VIOLATIONS:
        sys.stderr.flush()
        os._exit(97)

def _allowed(path):
    if ALLOWED is None or not isinstance(path, (str, bytes, os.PathLike)):
        return False
    p = os.path.realpath(os.fsdecode(path))
    return p == ALLOWED or p.startswith(ALLOWED + os.sep)

def _hook(event, args):
    if event == "open":
        path, mode, flags = (list(args) + [None, None, None])[:3]
        writes = (isinstance(mode, str) and any(c in mode for c in "wax+")) or \
                 (isinstance(flags, int) and flags & WRITE_FLAGS)
        if writes and not _allowed(path):
            _deny(f"open {{path!r}} {{mode!r}} {{flags!r}}")
    elif event in ("os.mkdir", "os.remove", "os.rmdir", "os.rename", "os.replace", "os.truncate",
                   "os.link", "os.symlink", "shutil.rmtree", "shutil.copyfile", "shutil.copytree",
                   "shutil.move", "shutil.make_archive"):
        if not (args and _allowed(args[0])):
            _deny(event)
    elif event in ("tempfile.mkstemp", "tempfile.mkdtemp", "sqlite3.connect", "socket.connect",
                   "socket.bind", "socket.getaddrinfo", "urllib.Request", "http.client.connect",
                   "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.fork"):
        _deny(event)
'''


def run_guarded(body: str, *, study: Path, home: Path, allowed_dir: Optional[Path] = None,
                pre_imports: str = "", extra_env: Optional[dict] = None) -> subprocess.CompletedProcess:
    """Executa `body` en un procés net: primer els imports, després el hook, després `body`."""
    allowed = None if allowed_dir is None else os.path.realpath(allowed_dir)
    code = "\n".join([
        prefaci_camins((str(ARREL),)),          # mateixos camins que pytest (C17)
        "import numpy as np",
        "import pydicom, pydicom.pixels",
        "from muscledecode.io import list_studies, read_study",
        "from muscledecode.processing.preproc import fuse_stations",
        "from muscledecode.processing.qc import run_qc",
        "from muscledecode.app import Session, EventBus, OpenStudy, RunAnalysis, CloseStudy, load_config, SegmentThighs",
        "from muscledecode.io import synthetic_ref",
        "CONFIG = load_config()",
        # Windows + Python ≤ 3.11: la primera crida a `platform.uname()` (la fan llibreries per
        # saber el sistema) executa «cmd /c ver» amb subprocess i obre `nul`. No escriu res, però
        # el hook ho prohibeix; es fa aquí, abans del hook, com la resta d'inicialitzacions.
        "import platform; platform.uname()",
        # numpy.testing, en importar-se, prova d'executar `lscpu` (per saber si la CPU té SVE).
        # A Windows no existeix i no escriu res; alguna llibreria l'importa tard, després del hook.
        "import numpy.testing",
        textwrap.dedent(pre_imports),
        GUARD.format(allowed=allowed),
        "sys.addaudithook(_hook)",
        f"STUDY_ROOT = {str(study.parent)!r}",
        textwrap.dedent(body),
    ])
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(home),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "TMPDIR": str(home / "tmp"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        **(extra_env or {}),
    }
    env = entorn_minim(env)                     # SYSTEMROOT i companyia a Windows (C17)
    if os.name == "nt":                         # a Windows les caches i temporals van per aquí
        env.setdefault("TEMP", str(home / "tmp"))
        env.setdefault("TMP", str(home / "tmp"))
        env.setdefault("USERPROFILE", str(home))   # `Path.home()` a Windows (equival a HOME)
    return subprocess.run([sys.executable, "-I", "-B", "-c", code], cwd=home, capture_output=True,
                          text=True, env=env, timeout=600)


def _snapshot(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


@pytest.fixture(scope="module")
def synthetic_study(tmp_path_factory):
    pytest.importorskip("pydicom")
    from dicom_factory import SeriesSpec, phantom_uint16, write_series
    from tools.synthetic import make_phantom

    root = tmp_path_factory.mktemp("estudis")
    img, _, _ = make_phantom(seed=0, shape=(12, 128, 224), sigma_soroll=0.02)
    ph = phantom_uint16(img)
    study = root / "cas_sintetic"
    write_series(study / "pelvis", SeriesSpec(data=ph[:8], step_mm=-8.4, centre_lps=(0, 0, 100), transfer="jpegll"),
                 seed=1)
    write_series(study / "cames", SeriesSpec(data=ph[6:], step_mm=-8.4, centre_lps=(0, 0, 100 - 6 * 8.4),
                                             transfer="jpegll"), seed=2)
    return study


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    (h / "tmp").mkdir(parents=True)
    return h


PIPELINE = """
refs = list_studies(STUDY_ROOT)
study, vols = read_study(refs[0])
t1 = [v for v in vols.values() if v.series.sequence.value == "T1"]
fused = fuse_stations(t1, weighted=True)
qc = run_qc(study.series, vols, fused)
assert fused.volume.data.shape[0] == 12, fused.volume.data.shape
print("OK", len(vols), qc.capacitats["grau_t1"])
"""


def test_pipeline_writes_nothing_and_opens_no_network(synthetic_study, home):
    before = _snapshot(synthetic_study.parent)
    r = run_guarded(PIPELINE, study=synthetic_study, home=home)
    assert "MUSCLEDECODE_ESCRIPTURA_PROHIBIDA" not in r.stderr, r.stderr[-3000:]   # ni intents capturats
    assert r.returncode == 0, r.stderr[-3000:]
    assert r.stdout.strip().splitlines()[-1] == "OK 2 True"
    assert _snapshot(synthetic_study.parent) == before          # l'estudi és de només lectura
    leftovers = [p for p in home.rglob("*") if p.is_file()]
    assert leftovers == [], f"caches o temporals creats: {leftovers}"


APP_PIPELINE = """
session, bus = Session(), EventBus()
OpenStudy(session, bus).execute(list_studies(STUDY_ROOT)[0])
RunAnalysis(session, bus, CONFIG).execute()
assert session.qc is not None and session.derived["fusio_T1"].data.shape[0] == 12
assert SegmentThighs(session).available()   # sense contorns: pla B (la cuixa pot venir ja proposada, PO-13)
preview = SegmentThighs(session).execute(2, 8)
assert len(preview.masks) == 6 and preview.slices
assert not session.masks and not session.fingerprint
OpenStudy(session, bus).execute(synthetic_ref())      # estudi sintètic en memòria, amb màscares
RunAnalysis(session, bus, CONFIG).execute()
assert len(session.masks) == 16 and session.qc is not None
assert session.compartiments is None and not SegmentThighs(session).available()
assert session.resultat["estat"] == "completa", session.resultat
assert session.fingerprint and session.findings
CloseStudy(session, bus).execute()
assert not session.is_open and not session.volumes and not session.masks
print("OK app")
"""


def test_app_use_cases_write_nothing(synthetic_study, home):
    before = _snapshot(synthetic_study.parent)
    r = run_guarded(APP_PIPELINE, study=synthetic_study, home=home)
    assert "MUSCLEDECODE_ESCRIPTURA_PROHIBIDA" not in r.stderr, r.stderr[-3000:]
    assert r.returncode == 0 and r.stdout.strip().endswith("OK app"), r.stderr[-3000:]
    assert _snapshot(synthetic_study.parent) == before
    assert [p for p in home.rglob("*") if p.is_file()] == []


UI_IMPORTS = """
from PySide6.QtWidgets import QApplication
import pyqtgraph as pg
from muscledecode.ui.app_window import AppWindow
from muscledecode.ui.main import build_refs
"""

UI_PIPELINE = """
import time
pg.setConfigOptions(imageAxisOrder="row-major")
app = QApplication([])
w = AppWindow(build_refs(__import__("pathlib").Path(STUDY_ROOT), demo=True))
w.show()

def wait():
    t0 = time.time()
    while w.presenter.busy and time.time() - t0 < 120:
        app.processEvents(); time.sleep(0.01)
    for _ in range(10):
        app.processEvents()

for row in (0, 3):                          # estudi sintètic i estudi DICOM (JPEG Lossless)
    w.study_list.list.setCurrentRow(row)
    w.study_list._open(); wait()
    w.review.analyze_button.click(); wait()
    assert w.session.qc is not None, w.review.qc_text.toPlainText()
    w.review.viewer.set_slice(3); app.processEvents()
w.close()
assert not w.session.is_open
print("OK ui")
"""


def test_ui_writes_nothing(synthetic_study, home):
    pytest.importorskip("PySide6.QtWidgets")
    pytest.importorskip("pyqtgraph")
    before = _snapshot(synthetic_study.parent)
    r = run_guarded(UI_PIPELINE, study=synthetic_study, home=home, pre_imports=UI_IMPORTS,
                    extra_env={"QT_QPA_PLATFORM": "offscreen"})
    assert "MUSCLEDECODE_ESCRIPTURA_PROHIBIDA" not in r.stderr, r.stderr[-3000:]
    assert r.returncode == 0 and r.stdout.strip().endswith("OK ui"), r.stderr[-3000:]
    assert _snapshot(synthetic_study.parent) == before
    # Qt escriu des de C++ (l'audit hook no ho veu): com a mínim, res a HOME (caches, preferències)
    assert [p for p in home.rglob("*") if p.is_file()] == []


@pytest.mark.parametrize("attempt", [
    "open(STUDY_ROOT + '/fuga.png', 'wb').write(b'x')",
    "import os; os.close(os.open(STUDY_ROOT + '/fuga', os.O_CREAT | os.O_WRONLY))",
    "import tempfile; tempfile.NamedTemporaryFile()",
    "import os; os.mkdir(STUDY_ROOT + '/cache')",
    "import numpy as np; np.save(STUDY_ROOT + '/mascara.npy', np.zeros(3))",
    "import socket; socket.create_connection(('127.0.0.1', 9))",
    # escriptura que algú captura i ignora: el procés ha d'acabar malament igualment
    "try:\n    open(STUDY_ROOT + '/silenci', 'w')\nexcept Exception:\n    pass",
])
def test_guard_catches_writes_and_network(synthetic_study, home, attempt):
    """Control negatiu: si el hook no funcionés, el test de dalt no demostraria res."""
    r = run_guarded(attempt, study=synthetic_study, home=home)
    assert r.returncode != 0 and "MUSCLEDECODE_ESCRIPTURA_PROHIBIDA" in r.stderr, r.stderr[-2000:]


def test_only_the_authorized_report_folder_is_writable(synthetic_study, home, tmp_path):
    informes = tmp_path / "informes"
    informes.mkdir()
    ok = run_guarded(f"open({str(informes / 'informe.txt')!r}, 'w').write('informe validat')\nprint('OK')",
                     study=synthetic_study, home=home, allowed_dir=informes)
    assert ok.returncode == 0 and ok.stdout.strip() == "OK", ok.stderr[-2000:]
    ko = run_guarded(f"open({str(tmp_path / 'fora.txt')!r}, 'w')", study=synthetic_study, home=home,
                     allowed_dir=informes)
    assert ko.returncode != 0 and "MUSCLEDECODE_ESCRIPTURA_PROHIBIDA" in ko.stderr


# --- JO-4: desar l'informe final és l'única escriptura, i només on ha triat el metge -----------
SAVE_PIPELINE = """
import time
from muscledecode.app import ApplyDecision, BuildReport, SaveFinalReport
from muscledecode.model.types import ReviewDecision
from muscledecode.ui.report_pdf import pdf_for_session
pg.setConfigOptions(imageAxisOrder="row-major")
app = QApplication([])
s, b = Session(), EventBus()
s.usuari = "jtv"
OpenStudy(s, b).execute(synthetic_ref())
RunAnalysis(s, b, CONFIG).execute()
ap = ApplyDecision(s, b)
for fid in list(s.findings):
    ap.execute(ReviewDecision(fid, "acceptar"))
html = BuildReport(s, b).execute(("html",)).rendered["html"].decode()
pdf, _ = pdf_for_session(s, html)                    # PDF fet en memòria (QBuffer)
SaveFinalReport(s, b, CONFIG).execute(pdf, DESTI)
CloseStudy(s, b).execute()
print("OK desat")
"""


def test_final_report_pdf_is_written_only_where_the_doctor_chose(synthetic_study, home, tmp_path):
    pytest.importorskip("PySide6.QtWidgets")
    informes = tmp_path / "informes"
    informes.mkdir()
    desti = informes / "informe_sintetic_00.pdf"
    ok = run_guarded(f"DESTI = {str(desti)!r}\n" + SAVE_PIPELINE, study=synthetic_study, home=home,
                     allowed_dir=informes, pre_imports=UI_IMPORTS, extra_env={"QT_QPA_PLATFORM": "offscreen"})
    assert ok.returncode == 0 and ok.stdout.strip().endswith("OK desat"), ok.stderr[-3000:]
    assert desti.read_bytes().startswith(b"%PDF-") and [p.name for p in informes.iterdir()] == [desti.name]
    assert [p for p in home.rglob("*") if p.is_file()] == []
    fora = tmp_path / "fora.pdf"                     # el mateix flux cap a una carpeta no autoritzada
    ko = run_guarded(f"DESTI = {str(fora)!r}\n" + SAVE_PIPELINE, study=synthetic_study, home=home,
                     allowed_dir=informes, pre_imports=UI_IMPORTS, extra_env={"QT_QPA_PLATFORM": "offscreen"})
    assert ko.returncode != 0 and "MUSCLEDECODE_ESCRIPTURA_PROHIBIDA" in ko.stderr and not fora.exists()
