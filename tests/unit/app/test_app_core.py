"""`app`: sessió, bus d'esdeveniments, configuració i casos d'ús (sense Qt, dades sintètiques)."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest

from muscledecode.app import (
    AnalysisFinished,
    AnalysisProgress,
    CloseStudy,
    ConfigError,
    EventBus,
    OpenStudy,
    RunAnalysis,
    Session,
    StudyClosed,
    StudyOpened,
    load_config,
)
from muscledecode.app.config import DEFAULT_CONFIG_PATH
from tools.subproces_net import executa_python_net
from muscledecode.app.usecases.run_analysis import PENDING_STEPS, AnalysisError, validated_sections
from muscledecode.io import StudyReadError, StudyRef, synthetic_ref
from muscledecode.processing.qc.report import DEFAULT_QC_PARAMS

ARREL = Path(__file__).resolve().parents[3]


class Recorder:
    def __init__(self, bus, *types):
        self.events = []
        for t in types:
            bus.subscribe(t, self.events.append)


@pytest.fixture
def app_ctx():   # no es diu «app»: el connector pytest-flask (si està instal·lat) en segresta el nom
    s, b = Session(), EventBus()
    rec = Recorder(b, StudyOpened, StudyClosed, AnalysisProgress, AnalysisFinished)
    return s, b, rec


# --- sessió i esdeveniments ----------------------------------------------------------------------

def test_session_clear_empties_containers_in_place(app_ctx):
    s, b, _ = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    vols, masks = s.volumes, s.masks          # referències que podria guardar una vista
    assert vols and masks and s.is_open
    s.clear()
    assert not s.is_open and vols == {} and masks == {} and s.audit == [] and s.qc is None


def test_event_bus_order_unsubscribe_and_errors():
    b, seen = EventBus(), []
    b.subscribe(StudyClosed, lambda e: seen.append(1))

    def boom(e):
        seen.append(2)
        raise RuntimeError("x")
    b.subscribe(StudyClosed, boom)
    b.subscribe(StudyClosed, lambda e: seen.append(3))
    with pytest.raises(RuntimeError):
        b.publish(StudyClosed())
    assert seen == [1, 2, 3]                   # un subscriptor que falla no talla els altres
    b.unsubscribe(StudyClosed, boom)
    b.publish(StudyClosed())
    assert seen == [1, 2, 3, 1, 3]
    b.publish(StudyOpened("x", 1))             # sense subscriptors: res


# --- configuració --------------------------------------------------------------------------------

def test_default_config_hash_and_values_match_code():
    c = load_config()
    assert c.sha256 == hashlib.sha256(DEFAULT_CONFIG_PATH.read_bytes()).hexdigest()
    qc, fus = validated_sections(c)
    assert qc == {k: DEFAULT_QC_PARAMS[k] for k in qc} and set(qc) == set(DEFAULT_QC_PARAMS)
    assert fus == {"z_tol_frac": 0.25, "motion_threshold_vox": 1.0}
    with pytest.raises(TypeError):
        c.data["qc"]["marge_cos_px"] = 9       # la configuració carregada és immutable


@pytest.mark.parametrize("text, err", [("qc: [1, 2", "YAML"), ("- a\n- b\n", "diccionari"), ("", "diccionari")])
def test_invalid_config_fails_closed(tmp_path, text, err):
    p = tmp_path / "c.yaml"
    p.write_text(text)
    with pytest.raises(ConfigError, match=err):
        load_config(p)


def test_unknown_config_key_is_refused(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("qc:\n  gruix_max_topografi_mm: 5\n")   # errada tipogràfica
    with pytest.raises(ConfigError, match="desconegudes"):
        validated_sections(load_config(p))


# --- obrir i tancar --------------------------------------------------------------------------------

def test_open_synthetic_study_fills_session_and_publishes(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    assert s.study.id_pseudonim == "sintetic_00" and list(s.volumes) == ["serie_01", "serie_02"]
    assert len(s.masks) == 16 and all(not np.asarray(v.data).flags.writeable for v in s.volumes.values())
    assert rec.events == [StudyOpened("sintetic_00", 2)]


def test_opening_a_second_study_closes_the_first(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref(seed=0))
    OpenStudy(s, b).execute(synthetic_ref(seed=1))
    assert [type(e).__name__ for e in rec.events] == ["StudyOpened", "StudyClosed", "StudyOpened"]
    assert s.study.id_pseudonim == "sintetic_01" and len(s.audit) == 1


def test_failed_open_leaves_session_empty(app_ctx, tmp_path):
    s, b, _ = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    with pytest.raises(StudyReadError):
        OpenStudy(s, b).execute(StudyRef("x", tmp_path / "no_existeix"))
    assert not s.is_open and not s.volumes and not s.masks


def test_close_study_empties_and_only_publishes_if_open(app_ctx):
    s, b, rec = app_ctx
    CloseStudy(s, b).execute()
    assert rec.events == []
    OpenStudy(s, b).execute(synthetic_ref())
    CloseStudy(s, b).execute()
    assert not s.is_open and isinstance(rec.events[-1], StudyClosed)


# --- anàlisi -------------------------------------------------------------------------------------

def test_run_analysis_on_synthetic_study(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    originals = {k: np.asarray(v.data).copy() for k, v in s.volumes.items()}
    seen = []
    RunAnalysis(s, b).execute(seen.append)
    fused = s.derived["fusio_T1"]
    assert fused.data.shape == (14, 128, 224) and not fused.es_original
    assert all(np.asarray(m.data).shape == fused.data.shape for m in s.masks.values())
    assert s.qc is not None and s.qc.capacitats["grau_t1"] is True
    pct = [e.percent for e in seen]
    assert pct == sorted(pct) and pct[-1] == 100.0
    assert [st["pas"] for st in s.analisi if st["estat"] == "pendent"] == list(PENDING_STEPS)
    assert isinstance(rec.events[-1], AnalysisFinished) and rec.events[-1].ok
    assert "sha256=" in s.audit[-1].detall
    for k, v in s.volumes.items():                       # els originals no es toquen
        np.testing.assert_array_equal(np.asarray(v.data), originals[k])


def test_analysis_without_study_is_refused(app_ctx):
    s, b, _ = app_ctx
    with pytest.raises(AnalysisError):
        RunAnalysis(s, b).execute()


def test_z_restart_study_reports_error_without_crashing(app_ctx, tmp_path):
    pytest.importorskip("pydicom")
    sys.path.insert(0, str(ARREL / "tests" / "unit" / "io"))
    from dicom_factory import SeriesSpec, phantom_uint16, write_series
    from tools.synthetic import make_phantom
    img, _, _ = make_phantom(seed=0, shape=(12, 128, 224))
    ph = phantom_uint16(img)
    write_series(tmp_path / "cas" / "b1", SeriesSpec(data=ph[:6], step_mm=-8.4), seed=1)
    write_series(tmp_path / "cas" / "b2", SeriesSpec(data=ph[6:], step_mm=-8.4, pixel_spacing=(0.6, 0.6)), seed=2)
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(StudyRef("estudi_01", tmp_path / "cas"))
    RunAnalysis(s, b).execute()
    fusio = next(st for st in s.analisi if st["pas"] == "fusio_T1" and st["estat"] == "error")
    assert fusio["detall"].startswith("Z_REINICIA")
    assert s.qc is None and rec.events[-1] == AnalysisFinished(ok=False)


def test_app_does_not_import_qt():
    code = ("import sys; sys.path.insert(0, %r); import muscledecode.app, muscledecode.io;"
            "print([m for m in sys.modules if m.startswith(('PySide', 'PyQt', 'pyqtgraph'))])") % str(ARREL)
    out = executa_python_net(code, timeout=120)   # mateixos camins que pytest (C17)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"
