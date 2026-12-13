"""JO-11, JO-13, JO-14 i JO-15 a la UI: taula, editor de contorns, revisió i PDF de compartiments."""
from __future__ import annotations

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
pg = pytest.importorskip("pyqtgraph")

from muscledecode.ui.app_window import AppWindow  # noqa: E402
from muscledecode.ui.main import build_refs  # noqa: E402
from muscledecode.ui.widgets.display import index_to_view, view_to_index  # noqa: E402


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


@pytest.mark.parametrize("fx,fy", [(False, False), (True, False), (False, True), (True, True)])
def test_coordenades_vista_index_amb_espaiat_i_inversions(fx, fy):
    shape, px = (40, 60), (0.8, 1.5)
    for r, c in ((0, 0), (39, 59), (12.5, 7.25)):
        x, y = index_to_view(r, c, shape, px, fx, fy)
        assert view_to_index(x, y, shape, px, fx, fy) == pytest.approx((r, c))
    assert view_to_index(0.4, 0.75, shape, px, False, False) == pytest.approx((0, 0))


def test_flux_compartiments_fins_al_pdf(qapp, tmp_path):
    w = AppWindow(build_refs(None, False, compartiments=True))
    w.show()
    p, v, s = w.presenter, w.review, w.session
    p.ask_user = lambda: "jt"
    p.ask_confirm = lambda _q: True
    try:
        p.open_study(build_refs(None, False, compartiments=True)[0])
        _wait(qapp, p)
        v.analyze_button.click()
        _wait(qapp, p)
        cp = v.compartments
        assert cp.table.rowCount() == 6 and s.compartiments.c2 is not None
        texts = [cp.table.item(r, 1).text() for r in range(6)]
        assert texts == ["pendent"] * 6
        assert not v.report.save_button.isVisibleTo(v.report)

        # JO-13: clicar una fila porta al tall d'evidència del volum de treball
        cp.table.selectRow(0)
        cp.sections.setCurrentIndex(1)
        assert "Àrea màxima" in cp.details.toPlainText() and "Volum" in cp.details.toPlainText()
        cp.sections.setCurrentIndex(0)
        cp._activate(0)
        assert v.volume_combo.currentText() == s.compartiments.source

        # JO-11: dibuixar un quadrat petit dins la regió seleccionada i aplicar
        rid = cp.selected()[0]
        m = s.compartiments.masks[rid].data
        k = int(np.argmax(m.sum(axis=(1, 2))))
        v.viewer.set_slice(k)
        ys, xs = np.nonzero(m[k])
        cy, cx = float(np.median(ys)), float(np.median(xs))
        cp.draw_button.click()
        assert v.viewer.tool == "contorn" and cp.cancel_button.isEnabled()
        ss = v.viewer._screen()
        for dr, dc in ((-1, -1), (-1, 1), (1, 1), (1, -1)):
            v.viewer.add_vertex(*index_to_view(cy + dr, cx + dc, ss.image.shape, ss.pixel_mm, ss.flip_x, ss.flip_y))
        v.viewer.finish_contour()
        assert cp.apply_button.isEnabled()
        cp.apply_button.click()
        _wait(qapp, p)
        assert s.compartiments.versio == 2 and v.viewer.tool == "wl"
        nova = s.compartiments.masks[rid].data[k]
        assert nova.sum() <= 9 and nova[int(round(cy)), int(round(cx))]
        cp.undo_button.click()
        assert s.compartiments.versio == 1

        # JO-14: revisar-les totes; JO-15: l'informe es pot desar
        cp.table.selectAll()
        cp.accept_button.click()
        assert [cp.table.item(r, 1).text() for r in range(6)] == ["acceptada"] * 6
        v.tabs.setCurrentWidget(v.report)
        p.refresh_report()
        assert v.report.save_button.isVisibleTo(v.report)
        dest = tmp_path / "informe_compartiments"
        p.ask_save_path = lambda _d: str(dest)
        p.save_report()
        out = tmp_path / "informe_compartiments.pdf"
        assert out.read_bytes()[:5] == b"%PDF-"
        assert "compartiments" in p._report_html and "Anterior" in p._report_html

        # una correcció posterior torna a deixar regions pendents i bloqueja l'informe
        cp.table.clearSelection()
        cp.select_region(rid)
        v.viewer.set_slice(k)
        cp.delete_button.click()
        _wait(qapp, p)
        assert s.compartiments.versio == 2 and "pendent" in [cp.table.item(r, 1).text() for r in range(6)]
        p.refresh_report()
        assert not v.report.save_button.isVisibleTo(v.report)
    finally:
        p.pool.wait()
        w.close()
