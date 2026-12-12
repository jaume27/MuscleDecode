"""PO-14 a la UI: botó «Segmentar músculs (MuscleMap)» (només sintètics, model fals)."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
pg = pytest.importorskip("pyqtgraph")

from muscledecode.app.config import load_config  # noqa: E402
from muscledecode.app.usecases import musclemap_route  # noqa: E402
from muscledecode.io import synthetic_ref  # noqa: E402
from muscledecode.ui.app_window import AppWindow  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from test_app_musclemap import SHA, _config, _fals_segmentador  # noqa: E402

DEPS = all(importlib.util.find_spec(m) for m in ("torch", "monai"))


@pytest.fixture(scope="module")
def qapp():
    pg.setConfigOptions(imageAxisOrder="row-major")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _wait(qapp, p, timeout=60.0):
    t0 = time.time()
    while p.busy:
        qapp.processEvents()
        time.sleep(0.005)
        assert time.time() - t0 < timeout
    for _ in range(10):
        qapp.processEvents()


def _obre(qapp, w, sense_contorns=True):
    w.presenter.open_study(synthetic_ref(seed=7 if sense_contorns else 0, sense_contorns=sense_contorns))
    _wait(qapp, w.presenter)


def test_sense_configuracio_el_boto_no_surt(qapp):
    w = AppWindow([], config=load_config())
    try:
        _obre(qapp, w)
        assert not w.review.musclemap_button.isVisibleTo(w.review)
    finally:
        w.close()


def test_amb_model_configurat_analitza_amb_musclemap(qapp, tmp_path, monkeypatch):
    (tmp_path / "m.pth").write_bytes(b"pesos sintetics")
    (tmp_path / "m.json").write_text(json.dumps({}))
    monkeypatch.setattr(musclemap_route, "segmentador_musclemap", lambda _c: _fals_segmentador())
    w = AppWindow([], config=_config(model=str(tmp_path / "m.pth"), sha256=SHA))
    v, s = w.review, w.session
    estats = []
    w.presenter.statusChanged.connect(estats.append)
    try:
        _obre(qapp, w)
        b = v.musclemap_button
        assert b.isVisibleTo(v) and b.isEnabled() == DEPS
        if not DEPS:
            assert "cal instal·lar" in b.toolTip()
            return
        b.click()
        assert b.text() == "MuscleMap treballant…" and not b.isEnabled()
        _wait(qapp, w.presenter)
        assert b.text() == "Segmentar músculs (MuscleMap)"
        assert s.font_contorns == "musclemap" and set(s.masks) == {"cuixa.sartori.D", "cuixa.sartori.E"}
        assert v.mask_title.text() == "Músculs · MuscleMap (cal revisar-los)"
        assert any(e.startswith("MuscleMap: preparant") for e in estats)
        assert any("MuscleMap, tall 2 de 2" in e for e in estats)
        # Només 2 músculs: avís clar i la pestanya «Anàlisi» al davant
        assert estats[-1].startswith("MuscleMap només ha trobat 2 músculs")
        assert v.side_tabs.currentWidget() is v.qc_text
        assert v.qc_text.toPlainText().startswith("MuscleMap només ha trobat 2 músculs")
        assert "MuscleMap: 2 màscares" in v.qc_text.toPlainText()
        # «Analitzar» torna als contorns experts (aquí no n'hi ha): es proposen els compartiments
        v.analyze_button.click()
        _wait(qapp, w.presenter)
        assert s.font_contorns == "expert" and not s.masks and s.compartiments is not None
    finally:
        w.close()


def test_un_estudi_amb_contorns_experts_no_ofereix_musclemap(qapp, tmp_path):
    (tmp_path / "m.pth").write_bytes(b"x")
    (tmp_path / "m.json").write_text("{}")
    w = AppWindow([], config=_config(model=str(tmp_path / "m.pth"), sha256=SHA))
    try:
        _obre(qapp, w, sense_contorns=False)
        assert not w.review.musclemap_button.isVisibleTo(w.review)
    finally:
        w.close()
