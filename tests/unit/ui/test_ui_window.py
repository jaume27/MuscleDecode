"""`ui` amb Qt en mode offscreen: obrir, analitzar (en un worker), veure contorns i tancar.

Prova de la secció 9.1: «UI: obrir/tancar estudi i comprovar que Session queda buida».
"""
from __future__ import annotations

import os
import threading
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
pg = pytest.importorskip("pyqtgraph")

from muscledecode.io import StudyRef, synthetic_ref  # noqa: E402
from muscledecode.ui.app_window import AppWindow  # noqa: E402
from muscledecode.ui.main import build_refs  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    pg.setConfigOptions(imageAxisOrder="row-major")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(qapp):
    w = AppWindow(build_refs(None, demo=True))
    w.show()
    yield w
    w.presenter.pool.wait()
    w.close()


def _wait(qapp, presenter, timeout=60.0):
    t0 = time.time()
    while presenter.busy:
        qapp.processEvents()
        time.sleep(0.005)
        assert time.time() - t0 < timeout, "la tasca no ha acabat"
    for _ in range(10):
        qapp.processEvents()


def test_demo_lists_pseudonyms_only(win):
    items = [win.study_list.list.item(i).text() for i in range(win.study_list.list.count())]
    assert items == ["sintetic_00", "sintetic_01", "sintetic_02"]
    assert not win.review.analyze_button.isEnabled()


def test_open_analyze_contours_and_close(qapp, win):
    p = win.presenter
    win.study_list._open()
    assert p.busy                                    # la lectura va al worker, no al fil gràfic
    _wait(qapp, p)
    assert win.session.is_open and win.review.volume_combo.count() == 2
    assert win.review.viewer.image_array().shape == (128, 224)
    assert win.review.muscles.count() == 16
    assert win.review.viewer.overlay_array() is None  # màscares d'una altra graella: no es pinten

    win.review.analyze_button.click()
    _wait(qapp, p)
    task = p.pool.tasks[-1]
    assert task.thread_name != threading.current_thread().name
    assert win.review.volume_combo.currentText() == "fusio_T1"
    assert win.progress.value() == 100
    txt = win.review.qc_text.toPlainText()
    assert "grau_t1: sí" in txt and "segmentacio: fet" in txt     # JO-1: contorns importats amb ExpertImportSegmenter
    assert win.session.resultat["estat"] == "completa"
    assert win.review.fingerprint.table.rowCount() == 8
    assert "Ruta B" in win.review.fingerprint.summary.text()
    assert f"Resultat de l'anàlisi: {win.session.resultat['estat']}" in txt
    win.review.viewer.set_slice(6)
    ov = win.review.viewer.overlay_array()
    assert ov is not None and (ov[..., 3] > 0).sum() > 100

    # contorns del costat dret del pacient a la meitat esquerra de la pantalla
    win.review.muscles.blockSignals(True)
    for i in range(win.review.muscles.count()):
        it = win.review.muscles.item(i)
        it.setCheckState(pg.QtCore.Qt.CheckState.Checked if it.text().endswith(".D")
                         else pg.QtCore.Qt.CheckState.Unchecked)
    win.review.muscles.blockSignals(False)
    win.review.viewer.set_visible_masks(win.review.muscles.visible())
    cols = np.nonzero(win.review.viewer.overlay_array()[..., 3] > 0)[1]
    assert cols.size and cols.max() < 224 / 2

    win.review.volume_combo.setCurrentIndex(win.review.volume_combo.count() - 1)
    win.review.tabs.setCurrentIndex(1)
    win.review.fingerprint.table.cellDoubleClicked.emit(0, 2)
    assert win.review.tabs.currentIndex() == 0 and win.review.volume_combo.currentText() == "fusio_T1"

    # EQ-6: repetir amb una configuració invàlida no deixa cap resultat de la primera anàlisi.
    from muscledecode.app.config import Config
    p.config = Config(data={"qc": {"incorrecte": 1}}, sha256="0" * 64)
    win.review.analyze_button.click()
    _wait(qapp, p)
    assert win.session.resultat["estat"] == "fallida"
    assert "configuracio" in win.review.qc_text.toPlainText()
    assert not win.session.findings and win.session.fingerprint is None
    assert win.review.fingerprint.table.rowCount() == 0

    volumes, masks = win.session.volumes, win.session.masks
    win.review.close_button.click()
    assert not win.session.is_open and volumes == {} and masks == {}
    assert win.review.volume_combo.count() == 0 and win.review.viewer.image_array() is None


def test_read_error_is_shown_and_session_stays_empty(qapp, win, tmp_path):
    win.presenter.open_study(StudyRef("estudi_x", tmp_path / "no_existeix"))
    _wait(qapp, win.presenter)
    assert "CARPETA_INEXISTENT" in win.review.qc_text.toPlainText()
    assert not win.session.is_open and win.study_list.isEnabled()


def test_closing_the_window_empties_the_session(qapp):
    w = AppWindow([synthetic_ref()])
    w.show()
    w.study_list._open()
    _wait(qapp, w.presenter)
    assert w.session.is_open
    w.close()
    assert not w.session.is_open


def test_main_opens_without_arguments_or_with_a_patient_folder(tmp_path):
    from muscledecode.ui.main import build_parser
    assert build_parser().parse_args([]).carpeta is None            # pantalla d'inici
    args = build_parser().parse_args([str(tmp_path), "--usuari", "jtv"])
    assert args.carpeta == tmp_path and args.usuari == "jtv"


def test_expert_grades_fill_the_fingerprint_tab(qapp, win, tmp_path):
    """Ruta C (JO-6) + vista d'empremta (JO-5) amb un CSV sintètic."""
    csv = tmp_path / "graus.csv"
    csv.write_text("id_regio,escala,valor,tall_index,x_mm,y_mm,z_mm\n"
                   "cuixa.semitendinos.D,mercuri_intern_0_5,4,24,-62.1,-8.4,-318\n"
                   "cuixa.gracil.D,mercuri_intern_0_5,0,24,-40,5,-318\n"
                   "cuixa.sartori.E,mercuri_intern_0_5,9,3,0,0,0\n", encoding="utf-8")
    p = win.presenter
    win.study_list._open()
    _wait(qapp, p)
    p.load_expert_grades(csv)
    _wait(qapp, p)
    fv = win.review.fingerprint
    assert win.session.resultat["estat"] == "parcial"                    # la fila 3 és fora d'escala
    assert "Ruta C" in fv.summary.text() and fv.table.rowCount() == 2
    cells = {fv.cell_text(r, 1): (fv.cell_text(r, 2), fv.cell_text(r, 3)) for r in range(fv.table.rowCount())}
    assert cells["gracil"] == ("0 (expert)", "—") and cells["semitendinos"] == ("4 (expert)", "—")
    row = next(r for r in range(fv.table.rowCount()) if fv.cell_text(r, 1) == "semitendinos")
    seen = []
    fv.sliceRequested.connect(seen.append)
    anterior = win.review.viewer.current_slice
    fv.table.cellDoubleClicked.emit(row, 2)
    assert win.review.viewer.current_slice == anterior  # 24 queda fora del volum
    assert seen == [24]
    assert "fila 3" in win.review.qc_text.toPlainText()
    p.load_expert_grades(tmp_path / "inexistent.csv")
    _wait(qapp, p)
    assert win.session.resultat["estat"] == "fallida"
    assert fv.table.rowCount() == 0 and not win.session.findings and win.session.fingerprint is None
    p.close_study()
    assert fv.table.rowCount() == 0 and win.session.fingerprint is None


def test_main_rejects_a_doctor_id_with_spaces():
    with pytest.raises(SystemExit):
        from muscledecode.ui.main import main
        main(["--demo", "--usuari", "Joan Tejero"])


def test_starviewer_layout_thumbnails_multiview_and_findings(qapp, win, tmp_path):
    """Visor tipus Starviewer dins de la finestra: miniatures, 1×2 sincronitzat i panell de troballes."""
    p, rv = win.presenter, win.review
    win.study_list._open()
    _wait(qapp, p)
    assert rv.series.keys() == [rv.volume_combo.itemText(i) for i in range(rv.volume_combo.count())]
    first, second = rv.series.keys()[:2]
    assert rv.viewer.title == first and rv.viewer.corner_text("sup_esq").startswith("sintetic_00\n")

    rv.series.itemClicked.emit(rv.series.item(1))           # miniatura → vista activa
    assert rv.viewer.title == second and rv.volume_combo.currentText() == second

    rv.toolbar.layout_combo.setCurrentText("1×2")           # la vista nova s'omple sola
    a, b = rv.grid.visible_viewers()
    assert a.has_volume and b.has_volume and a.title != b.title
    a.set_slice(0)
    a.set_slice(a.shape[0] - 1)
    assert b.current_slice > 0                               # sincronitzats per posició
    rv.grid.set_active(1)
    assert rv.volume_combo.currentText() == b.title          # el selector segueix la vista activa
    assert b.title in win.viewer_status.text()               # barra d'estat: tall, W/L i zoom

    csv = tmp_path / "graus.csv"
    csv.write_text("id_regio,escala,valor,tall_index,x_mm,y_mm,z_mm\n"
                   "cuixa.semitendinos.D,mercuri_intern_0_5,4,3,-62.1,-8.4,-318\n", encoding="utf-8")
    p.load_expert_grades(csv)
    _wait(qapp, p)
    assert rv.findings.list.count() == len(win.session.findings) > 0
    item = next(rv.findings.list.item(i) for i in range(rv.findings.list.count())
                if "semitendinos" in rv.findings.list.item(i).text())
    rv.findings.list.itemClicked.emit(item)
    assert rv.viewer.current_slice == min(3, rv.viewer.shape[0] - 1)
    p.close_study()
    assert rv.series.count() == 0 and rv.findings.list.count() == 0 and not b.has_volume


def test_slice_shortcuts_move_the_active_view(qapp, win):
    win.study_list._open()
    _wait(qapp, win.presenter)
    rv = win.review
    keys = {sc.key().toString(): sc for sc in rv._shortcuts}
    assert set(keys) == {"Up", "Down", "PgUp", "PgDown", "Home", "End"}
    k = rv.viewer.current_slice
    keys["Up"].activated.emit()
    assert rv.viewer.current_slice == k + 1
    keys["Home"].activated.emit()
    assert rv.viewer.current_slice == 0
    keys["End"].activated.emit()
    assert rv.viewer.current_slice == rv.viewer.shape[0] - 1


def test_compartiments_amb_interval_i_revisio(qapp, win):
    from muscledecode.processing.segmentation import SegmentationError
    from muscledecode.app import SegmentThighs
    p, v, s = win.presenter, win.review, win.session
    (ref,) = build_refs(None, False, compartiments=True)
    p.open_study(ref)
    _wait(qapp, p)
    assert not v.thigh_panel.isVisible() and not s.anotacions
    v.analyze_button.click()
    _wait(qapp, p)
    assert v.thigh_panel.isVisible() and v.muscles.count() == 6
    assert "revisar" in v.thigh_info.text() and "mm²" in v.muscles.item(0).text()
    assert v.viewer.overlay_array()[..., 3].any()
    assert s.resultat["estat"] == "parcial" and s.fingerprint is None and not s.findings
    assert s.compartiments.source == "n4_T1" and not s.masks and not s.regions
    v.viewer.set_slice(8)
    v.first_button.click()
    v.viewer.set_slice(3)
    v.last_button.click()
    assert "4–9" in v.interval.text()
    v.segment_button.click()
    assert p.busy and not v.segment_button.isEnabled()
    _wait(qapp, p)
    result = s.compartiments
    assert result.slices == tuple(range(3, 9))
    assert s.audit[-1].accio == "compartiments"
    assert all(m.revisio_requerida and m.font == "compartiments" for m in result.masks.values())
    for rid, m in result.masks.items():
        assert not m.data[:3].any() and not m.data[9:].any() and not m.data.flags.writeable
        assert m.geometry is s.derived["n4_T1"].geometry
        dx, dy, _ = m.geometry.spacing_mm
        assert result.area_mm2[rid][4] == pytest.approx(m.data[4].sum() * dx * dy)
    v.viewer.set_slice(0)
    assert "Fora" in v.thigh_info.text() and "—" in v.muscles.item(0).text()
    assert not v.viewer.overlay_array()[..., 3].any()
    v.volume_combo.setCurrentText("serie_01")
    assert not v.thigh_panel.isVisible() and v.viewer.overlay_array() is None
    v.volume_combo.setCurrentText("n4_T1")
    assert v.thigh_panel.isVisible() and v.viewer.overlay_array()[..., 3].any()
    v.viewer.set_slice(0)
    v.first_button.click()
    v.last_button.click()
    v.segment_button.click()
    _wait(qapp, p)
    assert "SENSE_COMPARTIMENTS" in v.thigh_info.text()
    assert s.compartiments is None and v.muscles.count() == 0 and v.viewer.overlay_array() is None
    assert v.segment_button.isEnabled()
    with pytest.raises(SegmentationError, match="INTERVAL_INVALID"):
        SegmentThighs(s).execute(-1, 0)
    p.close_study()
    assert not v.thigh_panel.isVisible() and s.compartiments is None


def test_seleccio_manual_si_estacio_desconeguda(qapp, win):
    from dataclasses import replace
    p, v, s = win.presenter, win.review, win.session
    p.open_study(synthetic_ref(seed=7, sense_contorns=True))
    _wait(qapp, p)
    for uid, vol in s.volumes.items():
        s.volumes[uid] = replace(vol, series=replace(vol.series, estacio_estimada=None))
    v.analyze_button.click()
    _wait(qapp, p)
    # Estació desconeguda: la localització automàtica (PO-13) proposa l'interval i el metge el pot canviar
    assert s.compartiments is not None and v.thigh_panel.isVisible()
    assert any(st["pas"] == "localitzacio_cuixa" and st["estat"] == "fet" for st in s.analisi)
    v.viewer.set_slice(3)
    v.first_button.click()
    v.viewer.set_slice(8)
    v.last_button.click()
    v.segment_button.click()
    _wait(qapp, p)
    assert (s.compartiments.first, s.compartiments.last) == (3, 8)
    assert len(s.compartiments.masks) == 6 and v.muscles.count() == 6
    assert not s.masks and not s.fingerprint and v.viewer.overlay_array()[..., 3].any()
    p.close_study()
    assert not v.thigh_panel.isVisible() and s.compartiments is None
    assert v.viewer.overlay_array() is None and v.muscles.count() == 0


def _segmented_thigh(qapp, win, first=3, last=8):
    p, v = win.presenter, win.review
    p.open_study(synthetic_ref(seed=7, sense_contorns=True))
    _wait(qapp, p)
    v.analyze_button.click()
    _wait(qapp, p)
    v.viewer.set_slice(last)
    v.first_button.click()
    v.viewer.set_slice(first)
    v.last_button.click()
    v.segment_button.click()
    _wait(qapp, p)
    return p, v, win.session


def test_jo10_stale_interval_next_incident_and_warnings(qapp, win):
    from dataclasses import replace
    p, v, s = _segmented_thigh(qapp, win)
    assert "calculat" in v.interval.text() and "desactualitzat" not in v.interval.text()
    assert v.warn_label.text().startswith(("Avisos:", "Cap avís"))
    assert not v.next_issue_button.isEnabled()                      # cap omissió: res on saltar

    s.compartiments = replace(s.compartiments, omissions={4: "SENSE_COS", 7: "SENSE_FEMUR"})
    v.viewer.set_slice(0)
    p._update_interval()
    assert v.next_issue_button.isEnabled()
    for esperat in (4, 7, 4):                                       # torna al primer
        v.next_issue_button.click()
        assert v.viewer.current_slice == esperat
    assert "Talls omesos: 5, 8" in v.thigh_info.text()

    v.viewer.set_slice(1)                                           # moure un límit
    v.last_button.click()
    assert "desactualitzat" in v.interval.text()
    p.close_study()
    assert not v.next_issue_button.isEnabled()


def test_jo10_single_slice_and_reversed_interval(qapp, win):
    p, v, s = _segmented_thigh(qapp, win, first=8, last=3)          # límits en ordre invers
    assert "4–9" in v.interval.text()
    v.viewer.set_slice(5)
    v.first_button.click()
    v.last_button.click()                                           # un únic tall
    assert v.segment_button.isEnabled() and "6–6" in v.interval.text()


def test_report_tab_explains_why_there_is_no_report(qapp, win):
    p, v, s = win.presenter, win.review, win.session
    assert "Obre la carpeta" in v.report.status.text()
    p.open_study(synthetic_ref(seed=7, sense_contorns=True))
    _wait(qapp, p)
    p.refresh_report()
    assert "Analitzar" in v.report.status.text()
    v.analyze_button.click()
    _wait(qapp, p)
    p.refresh_report()
    assert "regions de compartiment" in v.report.status.text() and "Compartiments" in v.report.status.text()
    assert not v.report.save_button.isVisible()


def test_t1_three_demo_studies_in_a_row_do_not_mix_sessions(qapp, win):
    p, s = win.presenter, win.session
    vistos = []
    for i in range(3):
        win.study_list.list.setCurrentRow(i)
        win.study_list._open()
        _wait(qapp, p)
        win.review.analyze_button.click()
        _wait(qapp, p)
        assert s.study.id_pseudonim == f"sintetic_{i:02d}" and s.compartiments is None
        vistos.append(len(s.findings))
        p.close_study()
        assert not s.is_open and not s.findings and not s.masks and s.fingerprint is None
    assert all(n > 0 for n in vistos)
