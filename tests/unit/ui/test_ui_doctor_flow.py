"""Recorregut del metge (offscreen): inici → carpeta DICOM → anàlisi automàtica → revisió → PDF."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
pg = pytest.importorskip("pyqtgraph")
pytest.importorskip("pydicom")

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import r1_estudis_demo as demo  # noqa: E402

from muscledecode.app import load_config  # noqa: E402
from muscledecode.ui.app_window import AppWindow  # noqa: E402
from muscledecode.ui.report_pdf import build_report_html, render_pdf  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    pg.setConfigOptions(imageAxisOrder="row-major")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture(scope="module")
def pacient(tmp_path_factory):
    folder = tmp_path_factory.mktemp("proves") / "Cognom Nom 2026"     # nom de carpeta «sensible»
    demo.escriu_pacient(folder, seed=2)
    return folder


@pytest.fixture
def win(qapp):
    w = AppWindow(config=load_config(), auto_analyze=True)
    w.show()
    yield w
    w.presenter.pool.wait()
    w.close()


def _wait(qapp, w, timeout=60.0):
    t0 = time.time()
    for _ in range(3):                                  # obrir → analitzar s'encadenen
        while w.presenter.busy:
            qapp.processEvents()
            time.sleep(0.005)
            assert time.time() - t0 < timeout
        for _ in range(10):
            qapp.processEvents()


def test_starts_on_the_welcome_screen_and_validates_the_user(win):
    assert win.stack.currentWidget() is win.welcome
    w = win.welcome
    w.user_edit.setText("Joan Tejero")
    w.user_edit.editingFinished.emit()
    assert "sense espais" in w.user_error.text() and win.session.usuari is None
    w.user_edit.setText("jtv")
    w.user_edit.editingFinished.emit()
    assert win.session.usuari == "jtv" and w.user_error.text() == ""


@pytest.mark.parametrize("make, text", [
    (lambda tmp: tmp / "no_existeix", "no existeix"),
    (lambda tmp: tmp, "no té fitxers DICOM"),
])
def test_wrong_folders_explain_what_to_choose(qapp, win, tmp_path, make, text):
    win.open_folder(make(tmp_path))
    _wait(qapp, win)
    assert win.stack.currentWidget() is win.welcome and text in win.welcome.error.text()
    assert not win.session.is_open


def test_folder_to_reviewed_pdf(qapp, win, pacient, tmp_path):
    rv, p = win.review, win.presenter
    win.session.usuari = "jtv"
    ref = win.open_folder(pacient)
    _wait(qapp, win)
    assert ref.id_pseudonim == "pacient_01"
    # sense clicar «Analitzar»: en acabar es mostra la pantalla «Estudi»; el flux expert segueix a sota
    assert win.stack.currentWidget() is win.study and win.session.resultat["estat"] == "completa"
    assert win.study.table.rowCount() > 0
    win.show_expert()
    items = [win.study_list.list.item(i).text() for i in range(win.study_list.list.count())]
    assert items == ["pacient_01"] and "Cognom" not in rv.viewer.corner_text("sup_esq")
    n = len(win.session.findings)
    assert rv.findings.pending_count() == n > 0
    rv.tabs.setCurrentWidget(rv.report)
    assert rv.report.pending_button.isVisibleTo(rv.report) and not rv.report.save_button.isVisibleTo(rv.report)

    rv.show_pending_findings()                          # «Anar a les troballes pendents»
    assert len(rv.findings.selected_ids()) == n
    first = rv.findings.selected_ids()[0]
    rv.findings.list.clearSelection()
    rv.findings.list.item(0).setSelected(True)
    p.ask_reason = lambda k: "artefacte de moviment"
    rv.findings.na_button.click()
    assert win.session.findings[first].estat == "no_avaluable"
    rv.findings.select_pending()
    rv.findings.accept_button.click()
    assert rv.findings.pending_count() == 0
    assert sum(1 for a in win.session.audit if a.accio == "revisio") == n

    rv.tabs.setCurrentWidget(rv.report)
    assert rv.report.save_button.isVisibleTo(rv.report) and "ESTUDI SINTÈTIC" in rv.report.preview.toPlainText()
    desti = tmp_path / "informe_pacient_01"             # sense extensió: se li posa .pdf
    p.ask_save_path = lambda default: str(desti)
    rv.report.save_button.click()
    pdf = desti.with_suffix(".pdf")
    assert pdf.read_bytes().startswith(b"%PDF-") and p.last_saved == pdf
    assert rv.report.open_button.isVisibleTo(rv.report) and "desat" in rv.report.status.text()


def test_dropping_a_folder_on_the_window(qapp, win, pacient):
    from PySide6.QtCore import QMimeData, QUrl
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(str(pacient))])
    assert AppWindow._dropped_folder(m) == str(pacient)
    f = QMimeData()
    f.setUrls([QUrl.fromLocalFile(str(next(pacient.rglob("IM*"))))])   # un fitxer, no una carpeta
    assert AppWindow._dropped_folder(f) is None


def test_report_html_and_pdf_are_built_in_memory(qapp, win, pacient):
    from muscledecode.app import ApplyDecision, BuildReport
    from muscledecode.model.types import ReviewDecision
    win.session.usuari = "jtv"
    win.open_folder(pacient)
    _wait(qapp, win)
    s = win.session
    ap = ApplyDecision(s, win.bus)
    for fid in list(s.findings):
        ap.execute(ReviewDecision(fid, "acceptar"))
    html = build_report_html(s, BuildReport(s, win.bus).execute(("html",)).rendered["html"].decode(), versio="t")
    assert "ESTUDI SINTÈTIC" in html and "Empremta muscular" in html and "Revisat per: jtv" in html
    assert "Cognom" not in html and str(pacient) not in html
    assert render_pdf(html).startswith(b"%PDF-")
