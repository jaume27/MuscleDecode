"""Visor tipus Starviewer (offscreen): eines, cantonades, graella sincronitzada, miniatures, troballes."""
from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
pg = pytest.importorskip("pyqtgraph")

from muscledecode.ui.theme import COLORS, apply_dark_theme, dark_palette  # noqa: E402
from muscledecode.ui.widgets.display import FilaTroballa, finding_rows  # noqa: E402
from muscledecode.ui.widgets.findings_panel import FindingsPanel  # noqa: E402
from muscledecode.ui.widgets.series_strip import SeriesStrip  # noqa: E402
from muscledecode.ui.widgets.slice_viewer import SliceViewer  # noqa: E402
from muscledecode.ui.widgets.viewer_grid import ViewerGrid  # noqa: E402
from muscledecode.ui.widgets.viewer_toolbar import ViewerToolbar  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    pg.setConfigOptions(imageAxisOrder="row-major")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_filtrar_troballes_no_decideix_files_ocultes(qapp):
    p = FindingsPanel()
    decisions = []
    p.decisionRequested.connect(lambda ids, action: decisions.append((ids, action)))
    p.set_rows([
        FilaTroballa("d", "Gràcil", "Suport tècnic", "proposada", 2, "cuixa.gracil.D", "volum de 8 cm³"),
        FilaTroballa("e", "Gràcil", "Altres dades", "corregida", 3, "cuixa.gracil.E", "volum de 9 cm³"),
        FilaTroballa("a", "Gràcil", "Revisada", "acceptada", 4, "cuixa.gracil.D", "volum de 5 cm³"),
    ])
    p.select_pending()
    assert set(p.selected_ids()) == {"d", "e"}
    p.search.setText("GRACIL dreta")
    assert p.visible_count == 2 and p.selected_ids() == ["d"]
    p.status_filter.setCurrentIndex(1)
    assert p.visible_count == 1
    p.select_pending()
    assert "8 cm³" in p.detail.toPlainText()
    p.technical.click()
    assert "Suport tècnic" in p.detail.toPlainText()
    p.accept_button.click()
    assert decisions == [(["d"], "acceptar")]
    p.search.setText("xyz")
    assert not p.accept_button.isEnabled() and not p.selected_ids()
    p.clear()
    assert not p.search.text() and not p.technical.isChecked()


def test_estat_avisos_mesures_i_registre(qapp):
    from types import SimpleNamespace
    from muscledecode.ui.widgets.analysis_panel import AnalysisPanel

    p = AnalysisPanel()
    qc = SimpleNamespace(incidencies=[], capacitats={"pdff": False}, no_avaluat=[
        {"comprovacio": "gruix_tall", "motiu": "Gruix desconegut"}])
    s = SimpleNamespace(resultat={"estat": "parcial"}, incidencies_lectura=[], qc=qc,
                        analisi=[{"pas": "segmentacio", "estat": "pendent", "detall": "Cal revisar"}])
    p.set_session(s, "registre original")
    assert "Parcial" in p.title.text() and "Cal revisar" in p.detail.toPlainText()
    p.buttons[1].click()
    assert p.table.item(0, 0).text() == "Gruix del tall"
    assert "Gruix desconegut" in p.detail.toPlainText()
    p.buttons[2].click()
    assert p.table.item(0, 1).text() == "No disponible"
    p.buttons[3].click()
    assert p.pages.currentWidget() == p.log and p.toPlainText() == "registre original"
    p.clear()
    assert not p.toPlainText() and p.table.rowCount() == 0


def test_contorns_per_costat(qapp):
    from muscledecode.ui.widgets.muscle_list import MuscleList

    panel = MuscleList()
    panel.set_muscles(["cuixa.gracil.D", "cuixa.gracil.E"])
    events = []
    panel.visibleChanged.connect(events.append)
    panel.show_side("D")
    panel.show_side("E")
    panel.show_side("none")
    panel.show_side("all")
    assert events == [{"cuixa.gracil.D"}, {"cuixa.gracil.E"}, set(), {"cuixa.gracil.D", "cuixa.gracil.E"}]


def _vol(nz=10, dz=5.0, z0=0.0):
    rng = np.random.default_rng(0)
    data = rng.uniform(0, 1000, size=(nz, 32, 48)).astype(np.float32)
    aff = np.diag([1.5, 1.5, dz, 1.0])
    aff[2, 3] = z0
    return data, aff


@pytest.fixture
def viewer(qapp):
    v = SliceViewer()
    v.resize(500, 400)
    v.show()
    v.set_volume(*_vol(), title="fusio_T1", pseudonim="sintetic_00")
    yield v
    v.close()


def test_corners_show_pseudonym_series_slice_and_window(viewer):
    assert viewer.corner_text("sup_esq") == "sintetic_00\nfusio_T1"
    assert viewer.corner_text("sup_dreta") == "Tall 6/10"
    w, l = viewer.window_level()
    assert viewer.corner_text("inf_esq") == f"W {w:.0f}  L {l:.0f}"
    assert [viewer.labels[k].text() for k in ("esquerra", "dreta", "dalt", "baix")] == ["D", "E", "A", "P"]
    viewer.step_slice(-2)
    assert viewer.current_slice == 3 and viewer.corner_text("sup_dreta") == "Tall 4/10"
    viewer.set_slice(99)
    assert viewer.current_slice == 9                         # no surt del volum


def test_window_level_drag_presets_and_reset(viewer):
    w0, l0 = viewer.window_level()
    viewer.drag_wl(20, -20)
    w1, l1 = viewer.window_level()
    assert w1 > w0 and l1 > l0
    assert viewer.image.levels is not None and tuple(np.round(viewer.image.levels, 3)) == tuple(np.round(viewer.levels, 3))
    viewer.apply_preset("Rang complet (0–100 %)")
    lo, hi = viewer.levels
    assert lo == pytest.approx(float(viewer._data.min())) and hi == pytest.approx(float(viewer._data.max()))
    viewer.zoom_by(2.0)
    assert viewer.zoom == pytest.approx(2.0, rel=0.05) and "Zoom 2,0×" in viewer.corner_text("inf_dreta")
    viewer.reset_view()
    assert viewer.zoom == pytest.approx(1.0, rel=0.01) and viewer.window_level() == pytest.approx((w0, l0))


def test_measure_is_in_millimetres(viewer):
    got = []
    viewer.measured.connect(got.append)
    assert viewer.measure((0.0, 0.0), (30.0, 40.0)) == 50.0
    assert got == [50.0] and viewer._line_text.toPlainText() == "50,0 mm"
    viewer.set_volume(*_vol(), title="altre")
    assert viewer.last_measure_mm is None                   # canviar de volum esborra la mesura


def test_tools_are_validated(viewer):
    for t in ("wl", "pan", "zoom", "mesura"):
        viewer.set_tool(t)
        assert viewer.tool == t
    with pytest.raises(ValueError):
        viewer.set_tool("pinzell")


def test_grid_layouts_active_view_and_physical_sync(qapp):
    g = ViewerGrid()
    g.resize(900, 600)
    g.show()
    assert len(g.visible_viewers()) == 1
    g.set_layout("2×2")
    assert len(g.visible_viewers()) == 4 and all(v.isVisible() for v in g.visible_viewers())
    g.set_layout("1×2")
    a, b = g.visible_viewers()
    assert "#378ADD" in a.styleSheet()                       # vora blava a la vista activa
    a.set_volume(*_vol(nz=20, dz=5.0), title="T1")
    b.set_volume(*_vol(nz=10, dz=10.0), title="STIR")
    a.set_slice(14)                                         # z = 70 mm
    assert b.current_slice == 7
    g.set_active(1)
    assert g.active is b
    b.set_slice(2)                                          # z = 20 mm
    assert a.current_slice == 4
    b.set_volume(*_vol(nz=5, dz=10.0), title="STIR curt")  # cobreix de 0 a 40 mm
    a.set_slice(19)                                         # z = 95 mm
    assert b.current_slice == 4 and b.out_of_range and "fora del volum" in b.corner_text("sup_dreta")
    a.set_slice(4)                                          # z = 20 mm
    assert b.current_slice == 2 and not b.out_of_range
    g.set_sync(False)
    b.set_slice(0)
    assert a.current_slice == 4
    g.set_tool("zoom")
    assert all(v.tool == "zoom" for v in g.viewers)
    g.set_layout("1×1")
    assert g.active is a and len(g.visible_viewers()) == 1   # la vista activa amagada torna a la primera
    with pytest.raises(ValueError):
        g.set_layout("3×3")
    g.close()


def test_toolbar_emits_tool_preset_layout_and_reset(qapp):
    tb = ViewerToolbar()
    seen = []
    tb.toolChanged.connect(lambda t: seen.append(("eina", t)))
    tb.layoutChosen.connect(lambda n: seen.append(("vistes", n)))
    tb.resetRequested.connect(lambda: seen.append(("reset",)))
    tb.syncChanged.connect(lambda on: seen.append(("sinc", on)))
    tb.tool_actions["mesura"].trigger()
    tb.layout_actions["2×2"].trigger()                      # drecera «4»
    tb.reset_action.trigger()
    tb.sync_check.setChecked(False)
    assert seen == [("eina", "mesura"), ("vistes", "2×2"), ("reset",), ("sinc", False)]
    assert [a.shortcut().toString() for a in tb.tool_actions.values()] == ["W", "P", "Z", "M"]
    assert tb.reset_action.shortcut().toString() == "R"


def test_series_strip_click_chooses_series(qapp):
    st = SeriesStrip()
    st.set_series([("fusio_T1", np.zeros((40, 60), np.uint8), "fusió · 14 talls"),
                   ("T1_st1", np.full((40, 60), 200, np.uint8), "T1 · 8 talls")])
    got = []
    st.seriesChosen.connect(got.append)
    st.itemClicked.emit(st.item(1))
    assert st.keys() == ["fusio_T1", "T1_st1"] and got == ["T1_st1"]
    assert not st.item(0).icon().isNull()


def test_findings_panel_lists_and_jumps(qapp):
    p = FindingsPanel()
    got = []
    p.sliceRequested.connect(got.append)
    p.set_rows([FilaTroballa("t1", "[proposada] cuixa.st.D: x · tall 25", "x", "proposada", 24),
                FilaTroballa("t2", "[proposada] global: y", "y", "proposada", None)])
    assert p.list.count() == 2 and p.summary.text().startswith("2 troballes")
    p.list.itemClicked.emit(p.list.item(0))
    p.list.itemClicked.emit(p.list.item(1))                 # sense tall: no es mou
    assert got == [24]
    p.clear()
    assert p.list.count() == 0


def test_finding_rows_order_and_text():
    from muscledecode.model.types import EvidenciaVisual, Finding
    f1 = Finding("b", "cuixa.semitendinos.D", "Afectació greu", ["regions[0]"],
                 [EvidenciaVisual("cuixa.semitendinos.D", 24, (0.0, 0.0, 0.0), None)], "motor1")
    f2 = Finding("a", None, "Patró global", ["agregats"], [], "motor1")
    rows = finding_rows({"b": f1, "a": f2})
    assert [r.id for r in rows] == ["b", "a"]
    assert rows[0].text == "[proposada] cuixa.semitendinos.D: Afectació greu  · tall 25" and rows[0].tall_index == 24
    assert rows[1].tall_index is None and "Suport: agregats" in rows[1].detall


def test_dark_theme(qapp):
    pal = dark_palette()
    assert pal.color(pal.ColorRole.Window).name() == COLORS["fons"]
    app = QtWidgets.QApplication.instance()
    old_style, old_pal, old_qss = app.style().name(), app.palette(), app.styleSheet()
    apply_dark_theme(app)
    assert app.palette().color(pal.ColorRole.Window).name() == COLORS["fons"] and "QToolBar" in app.styleSheet()
    app.setStyleSheet(old_qss)
    app.setPalette(old_pal)
    if old_style:
        app.setStyle(old_style)


def test_real_mouse_wheel_and_drags(viewer):
    """Esdeveniments de ratolí de debò sobre el visor (no només les funcions)."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtTest import QTest

    vp = viewer.graphics.viewport()
    c = QPoint(vp.width() // 2, vp.height() // 2)
    k0 = viewer.current_slice
    ev = QWheelEvent(QPointF(c), QPointF(vp.mapToGlobal(c)), QPoint(0, 0), QPoint(0, 120), Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(vp, ev)
    assert viewer.current_slice == k0 + 1

    def drag(button, dx, dy):
        QTest.qWait(600)                                    # si no, es llegeix com a doble clic
        QTest.mousePress(vp, button, Qt.KeyboardModifier.NoModifier, c)
        for i in range(1, 11):
            QTest.mouseMove(vp, c + QPoint(dx * i // 10, dy * i // 10))
            QTest.qWait(5)
        QTest.mouseRelease(vp, button, Qt.KeyboardModifier.NoModifier, c + QPoint(dx, dy))

    w0, _ = viewer.window_level()
    drag(Qt.MouseButton.RightButton, 40, 0)                 # botó dret = finestra/nivell amb qualsevol eina
    assert viewer.window_level()[0] > w0
    viewer.set_tool("zoom")
    drag(Qt.MouseButton.LeftButton, 0, -60)
    assert viewer.zoom > 1.5
    viewer.set_tool("mesura")
    drag(Qt.MouseButton.LeftButton, 80, 0)
    assert viewer.last_measure_mm is not None and viewer.last_measure_mm > 0
