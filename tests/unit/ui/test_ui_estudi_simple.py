"""Interfície simple (offscreen): carpeta → «Analitzant…» → «Estudi» (taula, heatmap, perfil) → PDF.

Fantomes sintètics de `tools/r1_estudis_demo.py`; cap dada real.
"""
from __future__ import annotations

import dataclasses
import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
pg = pytest.importorskip("pyqtgraph")
pytest.importorskip("pydicom")

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import r1_estudis_demo as demo  # noqa: E402

from muscledecode.app import load_config  # noqa: E402
from muscledecode.app.usecases.study_summary import (mapa_greix, perfil_greix, resum_estudi,  # noqa: E402
                                                     volum_base)
from muscledecode.ui.app_window import AppWindow  # noqa: E402
from muscledecode.ui.main import build_refs  # noqa: E402
from muscledecode.ui.report_pdf import HEAT_URL, PERFIL_URL, profile_rgb  # noqa: E402
from muscledecode.ui.widgets.display import heat_overlay, heat_rgb  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    pg.setConfigOptions(imageAxisOrder="row-major")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(qapp):
    w = AppWindow(build_refs(None, True, compartiments=True), config=load_config(), auto_analyze=True)
    w.show()
    yield w
    w.presenter.pool.wait()
    w.close()


def _wait(qapp, w, timeout=90.0):
    t0 = time.time()
    for _ in range(3):
        while w.presenter.busy:
            qapp.processEvents()
            time.sleep(0.005)
            assert time.time() - t0 < timeout
        for _ in range(10):
            qapp.processEvents()


def test_heat_colors_go_from_blue_to_red_and_nan_is_transparent(qapp):
    rgb = heat_rgb(np.array([0.0, 0.5, 1.0]))
    assert rgb[0][2] > rgb[0][0] and rgb[2][0] > rgb[2][2]          # blau → vermell
    ov = heat_overlay(np.array([[np.nan, 0.2]]))
    assert ov[0, 0, 3] == 0 and ov[0, 1, 3] > 0
    img = profile_rgb([0, 1, 2], [10.0, np.nan, 30.0], [20.0, 25.0, 30.0], w=300, h=120)
    assert img.shape == (120, 300, 3) and img.dtype == np.uint8


def test_folder_goes_straight_to_the_study_and_downloads_the_pdf(qapp, win, tmp_path):
    folder = tmp_path / "Cognom Nom 2026"
    demo.escriu_pacient(folder, seed=2)
    p = win.presenter
    p.ask_user = lambda: "jtv"
    asked = []
    p.ask_confirm = lambda q: asked.append(q) or True
    p.ask_save_path = lambda nom: str(tmp_path / nom)
    win.open_folder(folder)
    _wait(qapp, win)
    s = win.session
    assert win.stack.currentWidget() is win.study and s.resultat["estat"] == "completa"
    resum = resum_estudi(s)
    assert resum.ruta == "muscular" and resum.files and resum.pendents > 0
    assert win.study.table.rowCount() == len(resum.files)
    d, e = resum.mitjana
    assert 0 <= d <= 100 and 0 <= e <= 100
    heat = mapa_greix(s)                                           # heatmap a la graella del volum
    assert heat is not None and heat.shape == volum_base(s).data.shape
    fin = heat[np.isfinite(heat)]
    assert fin.size and fin.min() >= 0 and fin.max() <= 1
    talls, pd, pe = perfil_greix(s)
    assert len(talls) == len(pd) == len(pe) > 0
    assert win.study.mode_heat.isEnabled()
    win.study.mode_heat.setChecked(True)
    win.study.table.selectRow(0)
    assert win.study.selected_row().nom == resum.files[0].nom
    assert win.study.all_rows.isEnabled()
    win.study.all_rows.click()
    assert win.study.selected_row() is None
    assert not resum.no_trobats and resum.automatics == 0          # contorns d'experts
    assert "contorns d'experts" in win.study.subtitle.text()
    # Sense la marca de revisió, el botó no valida res
    assert win.study.reviewed_check.isVisibleTo(win.study) and not win.study.download_button.isEnabled()
    win.study.reviewed_check.setChecked(True)
    assert win.study.download_button.isEnabled()
    win.study.download_button.click()                              # inicials + confirmació + PDF
    _wait(qapp, win)
    assert asked and str(resum.pendents) in asked[0]
    assert resum_estudi(s).pendents == 0
    assert p.last_saved is not None and p.last_saved.read_bytes().startswith(b"%PDF")
    assert {HEAT_URL, PERFIL_URL} <= set(p._report_extra)
    assert "Resultats per múscul" in p._report_html and "Cognom" not in p._report_html
    assert "Informe desat" in win.study.status.text()
    win.new_patient()
    assert win.stack.currentWidget() is win.welcome and not s.is_open


def test_compartments_study_has_heatmap_and_downloads(qapp, win, tmp_path):
    p = win.presenter
    p.ask_user = lambda: "jtv"
    p.ask_confirm = lambda q: True
    p.ask_save_path = lambda nom: str(tmp_path / nom)
    win._open_ref(build_refs(None, True, compartiments=True)[-1])
    _wait(qapp, win)
    resum = resum_estudi(win.session)
    assert win.stack.currentWidget() is win.study and resum.ruta == "compartiments"
    assert win.study.mode_heat.isEnabled() and win.study.table.rowCount() == 3       # heatmap per compartiment
    heat = mapa_greix(win.session)
    assert heat is not None and np.nanmax(heat) <= 1 and np.isfinite(heat).any()
    assert win.study.table_title.text() == "Resultats per compartiment"
    assert win.study.table.horizontalHeaderItem(0).text() == "Compartiment"
    assert win.study.table.isColumnHidden(4) and win.study.table.isColumnHidden(5)      # sense grau
    win.study.reviewed_check.setChecked(True)
    win.study.download_button.click()
    _wait(qapp, win)
    assert resum_estudi(win.session).pendents == 0 and p.last_saved is not None


def test_cancelling_the_confirmation_saves_nothing(qapp, win, tmp_path):
    p = win.presenter
    p.ask_user = lambda: "jtv"
    p.ask_confirm = lambda q: False
    p.ask_save_path = lambda nom: str(tmp_path / nom)
    win._open_ref(build_refs(None, True)[0])
    _wait(qapp, win)
    pend = resum_estudi(win.session).pendents
    win.study.reviewed_check.setChecked(True)
    win.study.download_button.click()
    _wait(qapp, win)
    assert resum_estudi(win.session).pendents == pend > 0 and p.last_saved is None
    assert not list(tmp_path.glob("*.pdf"))
    win.study.expert_button.click()
    assert win.stack.currentIndex() == 1 and win.expert_back.isVisible()
    win.expert_back.click()
    assert win.stack.currentWidget() is win.study


def test_musclemap_is_used_automatically_only_when_ready(qapp, win, monkeypatch):
    import muscledecode.ui.presenters.review as rp
    from muscledecode.app import EstatMuscleMap
    p, s = win.presenter, win.session
    s.anotacions.clear()
    s.sintetic = False
    monkeypatch.setattr(rp, "estat_musclemap", lambda cfg: EstatMuscleMap(True, True, "ok"))
    assert p._auto_font() == "musclemap"
    monkeypatch.setattr(rp, "estat_musclemap", lambda cfg: EstatMuscleMap(True, False, "falten fitxers"))
    assert p._auto_font() == "expert"
    monkeypatch.setattr(rp, "estat_musclemap", lambda cfg: EstatMuscleMap(True, True, "ok"))
    s.sintetic = True                                   # el fantoma esquemàtic: MuscleMap no hi veu res
    assert p._auto_font() == "expert"
    s.sintetic = False
    s.anotacions["x"] = object()                        # contorns experts: sempre aquests
    assert p._auto_font() == "expert"
    s.anotacions.clear()


def test_marking_the_thigh_measures_it_from_the_study_screen(qapp, win, tmp_path):
    p = win.presenter
    win._open_ref(build_refs(None, True, compartiments=True)[-1])
    _wait(qapp, win)
    s = win.session
    assert win.stack.currentWidget() is win.study and s.compartiments is not None
    assert win.study.thigh_bar.isVisible() and "proposta automàtica" in win.study.thigh_text.text()
    win.study.viewer.set_slice(3)
    win.study.first_button.click()
    assert not win.study.measure_button.isEnabled()
    win.study.viewer.set_slice(9)
    win.study.last_button.click()
    assert win.study.measure_button.isEnabled() and "del tall 4 al tall 10" in win.study.thigh_text.text()
    win.study.measure_button.click()
    _wait(qapp, win)
    assert (s.compartiments.first, s.compartiments.last) == (3, 9)
    assert resum_estudi(s).ruta == "compartiments" and win.study.table.rowCount() == 3
    assert "talls 4 a 10" in win.study.thigh_text.text()


def test_unknown_station_gets_an_automatic_thigh_interval(qapp, win, monkeypatch):
    import muscledecode.processing.segmentation.localization as loc
    from muscledecode.app.usecases import run_analysis as ra
    calls = []
    real = loc.localitza_cuixa

    def spy(vol, params=None):
        calls.append(vol.data.shape)
        return real(vol, params)

    monkeypatch.setattr(loc, "localitza_cuixa", spy)
    win._open_ref(build_refs(None, True, compartiments=True)[-1])
    _wait(qapp, win)
    s = win.session
    t1 = s.fused["T1"]                                   # estació desconeguda: no se sap quina part és cuixa
    s.fused["T1"] = dataclasses.replace(t1, estacions=tuple((None, uid) for _, uid in t1.estacions))
    s.reset_compartiments()
    interval = ra.RunAnalysis(s, win.bus, win.presenter.config)._interval_cuixa()
    assert calls and (interval is None or 0 <= interval[0] <= interval[1] < s.fused["T1"].volume.data.shape[0])
    assert any(st["pas"] == "localitzacio_cuixa" for st in s.analisi)


def test_sense_marca_de_revisio_no_es_valida_res(qapp, win, tmp_path):
    p = win.presenter
    p.ask_user = lambda: "jtv"
    asked = []
    p.ask_confirm = lambda q: asked.append(q) or True
    p.ask_save_path = lambda nom: str(tmp_path / nom)
    win._open_ref(build_refs(None, True)[0])
    _wait(qapp, win)
    pend = resum_estudi(win.session).pendents
    assert pend > 0 and not win.study.download_button.isEnabled()
    win.download_report()                                          # encara que algú el cridi directament
    _wait(qapp, win)
    assert not asked and resum_estudi(win.session).pendents == pend and p.last_saved is None


def test_talls_grafica_i_barra_d_estat(qapp, win):
    win._open_ref(build_refs(None, True)[0])
    _wait(qapp, win)
    v = win.study
    assert win.stack.currentWidget() is v and not win.progress.isVisibleTo(win)
    assert win.progress.value() == 100
    v.viewer.set_slice(4)
    qapp.processEvents()
    assert v.slice_line.value() == 5                               # la gràfica marca el tall que es veu
    assert "Tall 5" in v.readout.text()
    assert "tall 5/" in win.viewer_status.text()                   # la barra d'estat diu el mateix tall
    assert not v.viewer.info.isVisibleTo(v)                        # sense el número repetit sota la imatge
    win.show_welcome()
    assert not win.progress.isVisibleTo(win)


def test_musculs_no_trobats_per_musclemap(qapp, win):
    """Amb contorns de MuscleMap, els músculs de cuixa que falten surten en gris a la taula i a l'informe."""
    import dataclasses
    from muscledecode.app.usecases.study_summary import musculs_cuixa_musclemap
    from muscledecode.ui.report_pdf import study_section_html
    win._open_ref(build_refs(None, True)[0])
    _wait(qapp, win)
    s = win.session
    for rid, m in list(s.masks.items()):
        s.masks[rid] = dataclasses.replace(m, font="preentrenat")
    resum = resum_estudi(s)
    trobats = {f.nom for f in resum.files if f.trobat}
    assert resum.automatics == len(trobats) and resum.no_trobats      # per múscul, no per costat
    assert len(trobats) + len(resum.no_trobats) == len(musculs_cuixa_musclemap())
    win.refresh_study()
    v = win.study
    files = [v.table.item(r, 0).text() for r in range(v.table.rowCount())]
    assert files[-len(resum.no_trobats):] == list(resum.no_trobats)
    assert v.table.item(v.table.rowCount() - 1, 1).text() == "no trobat"
    assert "No ha trobat" in v.subtitle.text() and "MuscleMap no ha trobat" in v.summary.text()
    assert "no trobat" in study_section_html(s, {})


def test_pas_de_l_analisi_en_text_per_al_metge():
    from muscledecode.ui.app_window import text_pas
    assert text_pas("segmentacio", "MuscleMap, tall 3 de 8") == "Trobant els músculs · MuscleMap, tall 3 de 8"
    assert text_pas("observacions", "en_curs") == "Mesurant el greix de cada múscul…"
    assert text_pas("observacions", "pendent") == "Mesurant el greix de cada múscul: queda pendent"


def test_unilateral_missing_side_is_visible(qapp, win):
    win._open_ref(build_refs(None, True)[0])
    _wait(qapp, win)
    s = win.session
    row = resum_estudi(s).files[0]
    del s.regions[row.e.id_regio]
    del s.masks[row.e.id_regio]
    for rid, m in list(s.masks.items()):
        s.masks[rid] = dataclasses.replace(m, font="preentrenat")
    result = resum_estudi(s)
    assert result.unilaterals == (f"{row.nom} (E)",)
    assert result.bilaterals == result.automatics - 1
    win.refresh_study()
    assert result.unilaterals[0] in win.study.subtitle.text()
    assert win.study.table.item(0, 2).text() == "Absent"
    assert win.study.table.item(0, 3).text() == "—"


def test_compartments_hide_inconsistent_heatmap_slices(qapp, win):
    win._open_ref(build_refs(None, True, compartiments=True)[-1])
    _wait(qapp, win)
    s = win.session
    p = s.compartiments
    rid, g = next(iter(p.c2.greix.items()))
    k = next(k for k, pct in g.percentatge_per_tall.items() if pct is not None)
    m = p.masks[rid].data[k]
    assert np.isfinite(mapa_greix(s)[k][m]).any()
    g.percentatge_per_tall[k] = None
    assert not np.isfinite(mapa_greix(s)[k][m]).any()
