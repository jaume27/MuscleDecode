"""Presenter: connecta les vistes amb els casos d'ús d'`app`. No calcula res d'anàlisi.

Els esdeveniments de l'`EventBus` poden arribar des del fil del worker: es reemeten com a
senyals Qt, que Qt lliura al fil gràfic (connexió en cua).
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal

from muscledecode.app import (
    AnalysisProgress,
    AnalyzeExpertAnnotations,
    ApplyDecision,
    BuildReport,
    CloseStudy,
    Config,
    EstatMuscleMap,
    EventBus,
    OpenStudy,
    ReviewError,
    RunAnalysis,
    SaveFinalReport,
    SegmentThighs,
    Session,
    estat_musclemap,
    load_config,
    valida_usuari,
)
from muscledecode.app.usecases.run_analysis import VERSIO_MUSCLEDECODE
from muscledecode.app.usecases.segment_thighs import CorrectThighContour, ReviewCompartments
from muscledecode.model.types import ReviewDecision
from muscledecode.ui.report_pdf import (build_compartments_html, build_report_html, reference_slice, render_pdf,
                                        study_images, study_section_html)
from muscledecode.ui.views.review import ReviewView
from muscledecode.ui.views.study_list import StudyListView
from muscledecode.ui.widgets.display import finding_rows, fingerprint_rows, same_grid, thumbnail
from muscledecode.ui.workers.pool import WorkerPool


class _Bridge(QObject):
    progress = Signal(object)


class ReviewPresenter(QObject):
    busyChanged = Signal(bool)
    statusChanged = Signal(str)
    progressChanged = Signal(int)
    stepChanged = Signal(str, str)        # pas i estat de l'anàlisi en curs (pantalla «Analitzant…»)
    openFailed = Signal(str, str)            # (codi, missatge) quan no s'ha pogut obrir l'estudi
    studyShown = Signal()                    # estudi obert i a punt per mirar
    analyzed = Signal()                      # l'anàlisi ha acabat (bé o amb error): pantalla «Estudi»

    # Diàlegs injectables (els tests els substitueixen per funcions sense finestres)
    ask_user: Optional[Callable[[], Optional[str]]] = None
    ask_reason: Optional[Callable[[int], Optional[str]]] = None
    ask_save_path: Optional[Callable[[str], Optional[str]]] = None
    ask_confirm: Optional[Callable[[str], bool]] = None

    def __init__(self, session: Session, bus: EventBus, study_list: StudyListView, review: ReviewView,
                 pool: Optional[WorkerPool] = None, config: Optional[Config] = None) -> None:
        super().__init__()
        self.session, self.bus, self.config = session, bus, config
        self.study_list, self.review = study_list, review
        self.pool = pool or WorkerPool()
        self.busy = False
        self.auto_analyze = False                # «Obrir» → «Analitzar» sense cap clic més (ui.main)
        self._report_key = None
        self._report_html: Optional[str] = None
        self._report_img = None
        self._report_extra: dict = {}
        self.last_saved: Optional[Path] = None
        self._bounds: list[Optional[int]] = [None, None]
        self._bridge = _Bridge()
        bus.subscribe(AnalysisProgress, self._bridge.progress.emit)
        self._bridge.progress.connect(self._on_progress)

        study_list.openRequested.connect(self.open_study)
        review.volume_combo.currentIndexChanged.connect(self._show_selected)
        review.analyze_button.clicked.connect(lambda: self.analyze())
        review.musclemap_button.clicked.connect(self.analyze_musclemap)
        review.first_button.clicked.connect(lambda: self._mark(0))
        review.last_button.clicked.connect(lambda: self._mark(1))
        review.segment_button.clicked.connect(self.segment)
        review.next_issue_button.clicked.connect(self.go_next_issue)
        for v in review.grid.viewers:
            v.sliceChanged.connect(lambda k, v=v: self._slice_changed(k) if v is review.viewer else None)
        review.grid.activeChanged.connect(lambda _i: self._slice_changed(review.viewer.current_slice))
        review.expert_button.clicked.connect(self._ask_expert_file)
        review.close_button.clicked.connect(self.close_study)
        review.series.seriesChosen.connect(self._choose_series)
        review.grid.activeChanged.connect(self._on_active_changed)
        review.toolbar.layoutChosen.connect(lambda _n: self._autofill())
        review.fingerprint.sliceRequested.connect(self._show_evidence)
        review.findings.sliceRequested.connect(self._show_evidence)
        review.findings.decisionRequested.connect(self.decide)
        review.report.saveRequested.connect(self.save_report)
        cp = review.compartments                                  # JO-11, JO-13 i JO-14
        cp.regionActivated.connect(self._go_region)
        cp.decideRequested.connect(self.decide_compartments)
        cp.reopenRequested.connect(self.reopen_compartments)
        cp.drawRequested.connect(self.start_drawing)
        cp.applyRequested.connect(self.apply_contour)
        cp.cancelRequested.connect(self.cancel_drawing)
        cp.deleteRequested.connect(self.delete_contour)
        cp.undoRequested.connect(self.undo_contour)
        cp.goToReportRequested.connect(lambda: review.tabs.setCurrentWidget(review.report))
        self._draw_region: Optional[str] = None
        self._draft = None
        for v in review.grid.viewers:
            v.contourDrawn.connect(self._contour_drawn)
        review.report.openSavedRequested.connect(self._open_saved)
        review.tabs.currentChanged.connect(lambda i: self.refresh_report() if review.tabs.widget(i) is review.report else None)

    def _show_evidence(self, tall: int) -> None:
        if self.busy or not self.session.fingerprint:
            return
        if self.session.fingerprint["proveniencia"]["ruta"] == "B":
            self.review.volume_combo.setCurrentText("fusio_T1")
        vol = self._volume(self.review.volume_combo.currentText())
        if vol is None or not 0 <= tall < vol.data.shape[0]:
            self.statusChanged.emit(f"El tall {tall} no és al volum seleccionat")
            return
        self.review.viewer.set_slice(tall)
        self.review.tabs.setCurrentIndex(0)

    # --- accions -----------------------------------------------------------------------------
    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.study_list.setEnabled(not busy)
        self.review.set_enabled(self.session.is_open and not busy)
        self._refresh_musclemap()
        self.busyChanged.emit(busy)

    def _config(self) -> Config:
        if self.config is None:
            self.config = load_config()
        return self.config

    def _refresh_musclemap(self) -> None:
        """PO-14: el botó surt si MuscleMap està configurat i l'estudi no porta contorns experts."""
        s, b = self.session, self.review.musclemap_button
        try:
            estat = estat_musclemap(self._config())
        except Exception as exc:  # noqa: BLE001 - una configuració il·legible no ha de tombar la UI
            estat = EstatMuscleMap(True, False, f"configuració il·legible ({type(exc).__name__})")
        visible = estat.configurat and s.is_open and not s.anotacions
        treballant = self.busy and s.font_contorns == "musclemap"
        b.setText("MuscleMap treballant…" if treballant else "Segmentar músculs (MuscleMap)")
        b.setVisible(visible)
        b.setEnabled(visible and estat.disponible and not self.busy)
        b.setToolTip(("Contorns per múscul de MuscleMap (model local). Cal revisar-los. "
                      if estat.disponible else "No disponible: ") + estat.motiu)

    def open_study(self, ref) -> None:
        if self.busy:
            return
        self._set_busy(True)
        self.review.clear()
        self.statusChanged.emit(f"Obrint {ref.id_pseudonim}…")
        self.pool.submit(lambda: OpenStudy(self.session, self.bus).execute(ref),
                         lambda _: self._on_opened(), self._on_error)

    def analyze(self, font: str = "expert") -> None:
        if self.busy or not self.session.is_open:
            return
        self.session.font_contorns = font if font in ("expert", "musclemap") else "expert"
        self._set_busy(True)
        self.progressChanged.emit(0)
        self.pool.submit(lambda: RunAnalysis(self.session, self.bus, self.config).execute(),
                         lambda _: self._on_analyzed(), self._on_error)

    def analyze_musclemap(self) -> None:
        """Torna a analitzar amb els contorns de MuscleMap (en una imatge real pot trigar uns minuts a la CPU).
        Mentre treballa, el botó ho diu i la barra d'estat mostra per quin tall va."""
        self.analyze("musclemap")
        if self.busy:
            self.statusChanged.emit("MuscleMap: preparant el model i la imatge… (pot trigar uns minuts)")

    def _mark(self, index: int) -> None:
        if self.busy:
            return
        self._bounds[index] = self.review.viewer.current_slice
        self._update_interval()

    def _update_interval(self) -> None:
        view = self.review
        a, b = self._bounds
        ready = a is not None and b is not None
        if ready:
            lo, hi = sorted((a, b))
            text = f"Talls {lo + 1}–{hi + 1} · {hi - lo + 1} seleccionats"
        else:
            text = " – ".join(str(k + 1) if k is not None else "…" for k in (a, b))
        preview = self.session.compartiments
        if preview and ready and (lo, hi) != (preview.first, preview.last):
            text += f" · el resultat anterior (talls {preview.first + 1}–{preview.last + 1}) està desactualitzat"
        elif preview:
            text += " · calculat"
        view.interval.setText(text)
        view.segment_button.setEnabled(ready)
        view.next_issue_button.setEnabled(bool(preview and preview.omissions))
        view.warn_label.setText(self._warnings_text())

    def _warnings_text(self) -> str:
        """Avisos de lectura i de QC en una línia: només codis i abast, mai dades del pacient."""
        s = self.session
        if not s.is_open:
            return ""
        items = [f"{i.codi} ({i.abast})" for i in s.incidencies_lectura]
        if s.qc is not None:
            items += [f"{i['tipus']} ({i['abast']})" for i in s.qc.incidencies]
        return ("Avisos: " + " · ".join(items)) if items else "Cap avís de lectura ni de qualitat."

    def go_next_issue(self) -> None:
        """Salta al següent tall de la cuixa amb omissions (i torna al primer si ja és l'últim)."""
        preview = self.session.compartiments
        if self.busy or not preview or not preview.omissions:
            return
        if self.review.volume_combo.currentText() not in ("fusio_T1", "n4_T1"):
            self.review.volume_combo.setCurrentText(preview.source)
        ks = sorted(preview.omissions)
        cur = self.review.viewer.current_slice
        self.review.viewer.set_slice(next((k for k in ks if k > cur), ks[0]))

    def segment(self) -> None:
        if self.busy or None in self._bounds or self.review.volume_combo.currentText() not in ("fusio_T1", "n4_T1"):
            return
        first, last = sorted(self._bounds)
        self._set_busy(True)
        self.statusChanged.emit("Segmentant els compartiments de la cuixa…")
        self.review.viewer.set_masks({})
        self.review.muscles.set_muscles([])
        self.review.thigh_info.setText("Calculant els contorns…")
        self.pool.submit(lambda: SegmentThighs(self.session).execute(first, last),
                         lambda _: self._show_preview(), self._segment_error)

    def _segment_error(self, code, message) -> None:
        self._show_preview()
        self.review.thigh_info.setText(f"{message} · Revisa l’interval de cuixa i torna-ho a provar.")
        self.statusChanged.emit(f"Sense contorns de cuixa · {code}")

    def _show_preview(self) -> None:
        view = self.review
        self._set_busy(False)
        if self._draw_region is not None:
            self._end_drawing()
        self._set_masks()
        self._show_selected()
        self._focus_preview()
        self._refresh_compartments()
        if self.session.compartiments:
            self.statusChanged.emit("Compartiments calculats. Cal revisar els contorns.")

    def _focus_preview(self) -> None:
        preview = self.session.compartiments
        if preview:
            self._bounds = [preview.first, preview.last]
            self.review.viewer.set_slice(preview.slices[len(preview.slices) // 2])
        self._update_interval()
        self._slice_changed(self.review.viewer.current_slice)

    def _set_masks(self) -> None:
        preview = self.session.compartiments
        model = any(getattr(m, "font", None) == "preentrenat" for m in self.session.masks.values())
        self.review.mask_title.setText("Compartiments · àrea del tall" if preview else
                                       "Músculs · MuscleMap (cal revisar-los)" if model else "Músculs")
        self.review.muscles.set_muscles(preview.masks if preview else self.session.masks)

    def _slice_changed(self, k: int) -> None:
        if self.busy:
            return
        view, preview = self.review, self.session.compartiments
        fused = view.volume_combo.currentText() in ("fusio_T1", "n4_T1")
        if not preview:
            view.thigh_info.setText("Mostra el primer i l’últim tall de cuixa i marca els dos límits al visor.")
            return
        view.muscles.show_areas(preview, k if fused else None)
        if not fused:
            return
        note = ""
        if not preview.first <= k <= preview.last:
            note = " · Fora de l’interval segmentat"
        elif k in preview.omissions:
            reasons = {"SENSE_COS": "sense cos visible", "UNA_SOLA_CUIXA": "no es distingeixen les dues cuixes",
                       "CUIXA_SENSE_CONTRAST": "contrast insuficient", "SENSE_FEMUR": "fèmur no identificat",
                       "SENSE_ENVOLUPANT": "no s’ha pogut delimitar el contorn"}
            reason = preview.omissions[k]
            note = f" · Tall {k + 1} amb omissions ({reasons.get(reason, reason)})"
        omesos = ""
        if preview.omissions:
            ks = sorted(preview.omissions)
            omesos = " · Talls omesos: " + ", ".join(str(k + 1) for k in ks[:8]) + ("…" if len(ks) > 8 else "")
        view.thigh_info.setText(f"Proposta per revisar · {preview.summary}{omesos}{note}")

    # --- JO-11 / JO-13 / JO-14 · compartiments -------------------------------------------------------
    def _refresh_compartments(self) -> None:
        s, cp = self.session, self.review.compartments
        p = s.compartiments
        rv = ReviewCompartments(s)
        cp.set_result(p, {rid: rv.status(rid) for rid in rv.regions()}, CorrectThighContour(s).can_undo())
        if p is not None and s.fingerprint is None:
            first = self.review.pending_target != "compartiments"
            self.review.pending_target = "compartiments"
            self.review.report.set_pending_label("Anar als compartiments pendents")
            if first:                      # via de compartiments: la taula és la feina del metge
                self.review.side_tabs.setCurrentWidget(cp)
                total = sum(self.review.split.sizes()) or 1200
                self.review.split.setSizes([150, max(400, total - 150 - 520), 520])
        else:
            self.review.pending_target = "troballes"
            self.review.report.set_pending_label("Anar a les troballes pendents")

    def _show_source(self) -> bool:
        p = self.session.compartiments
        if p is None:
            return False
        if self.review.volume_combo.currentText() != p.source:
            self.review.volume_combo.setCurrentText(p.source)
        return self.review.volume_combo.currentText() == p.source

    def _go_region(self, rid: str, tall) -> None:
        if self.busy or not self._show_source():
            return
        if tall is not None:
            self.review.viewer.set_slice(int(tall))
        self.statusChanged.emit(f"{rid} · tall {int(tall) + 1}" if tall is not None else f"{rid} · sense tall vàlid")

    def decide_compartments(self, ids, decisio: str) -> None:
        if self.busy or not ids or self.session.compartiments is None:
            return
        if self._ensure_user() is None:
            self.statusChanged.emit("Cal dir qui revisa abans de decidir")
            return
        motiu = None
        if decisio == "no_avaluable":
            motiu = self.ask_reason(len(ids)) if self.ask_reason else self._dialog_reason(len(ids))
            if not motiu:
                return
        try:
            ReviewCompartments(self.session).decide(ids, decisio, motiu)
        except ValueError as e:
            self.statusChanged.emit(f"No s'ha pogut aplicar: {e}")
            return
        self._refresh_compartments()
        self.statusChanged.emit(f"{len(ids)} regions: {decisio.replace('_', ' ')}")
        self.refresh_report()

    def reopen_compartments(self, ids) -> None:
        if self.busy or not ids:
            return
        ReviewCompartments(self.session).reopen(ids)
        self._refresh_compartments()
        self.refresh_report()

    def start_drawing(self, rid: str) -> None:
        if self.busy or not self._show_source():
            return
        self._draw_region, self._draft = rid, None
        self.review.grid.set_tool("contorn")
        self.review.compartments.set_drawing(True, False, "Clica els punts del contorn al tall actual. "
                                             "Doble clic o botó dret per tancar-lo.")

    def _contour_drawn(self, pts) -> None:
        if self._draw_region is None:
            return
        self._draft = (self.review.viewer.current_slice, [tuple(p) for p in pts])
        self.review.compartments.set_drawing(True, True, f"Contorn de {len(pts)} punts al tall "
                                             f"{self._draft[0] + 1}: prem «Aplicar» o «Cancel·lar».")

    def _end_drawing(self) -> None:
        self._draw_region, self._draft = None, None
        self.review.grid.set_tool("wl")
        self.review.toolbar.set_tool("wl")
        self.review.compartments.set_drawing(False)

    def cancel_drawing(self) -> None:
        self._end_drawing()
        self.statusChanged.emit("Contorn cancel·lat: no s'ha canviat res")

    def apply_contour(self) -> None:
        if self.busy or self._draw_region is None or self._draft is None:
            return
        rid, (k, pts) = self._draw_region, self._draft
        self._end_drawing()
        self._run_correction(rid, k, pts)

    def delete_contour(self, rid: str) -> None:
        if self.busy or not self._show_source():
            return
        k = self.review.viewer.current_slice
        q = f"Vols esborrar el contorn de {rid} al tall {k + 1}?"
        ok = self.ask_confirm(q) if self.ask_confirm else self._dialog_confirm(q)
        if ok:
            self._run_correction(rid, k, [])

    def _dialog_confirm(self, text: str) -> bool:
        from PySide6.QtWidgets import QMessageBox
        r = QMessageBox.question(self.review, "Confirmar", text)
        return r == QMessageBox.StandardButton.Yes

    def _run_correction(self, rid: str, k: int, pts) -> None:
        self._set_busy(True)
        self.statusChanged.emit("Aplicant la correcció i recalculant les mesures…")
        self.pool.submit(lambda: CorrectThighContour(self.session).execute(rid, k, pts),
                         self._correction_done, self._correction_error)

    def _correction_done(self, corr) -> None:
        self._set_busy(False)
        if not corr.acceptada:
            regs = ", ".join(sorted(corr.solapaments))
            self.statusChanged.emit(f"Correcció rebutjada: trepitja {regs}. Les dades no han canviat.")
            self.review.compartments.set_drawing(False, False, f"Rebutjada: el contorn trepitja {regs}.")
        else:
            self.statusChanged.emit(f"Correcció aplicada · versió {corr.versio} dels contorns")
        self._after_masks_changed()

    def _correction_error(self, code, message) -> None:
        self._set_busy(False)
        self.statusChanged.emit(f"No s'ha aplicat la correcció ({code}): {message}")
        self.review.compartments.set_drawing(False, False, f"No s'ha aplicat: {message}")
        self._after_masks_changed()

    def undo_contour(self) -> None:
        if self.busy:
            return
        if CorrectThighContour(self.session).undo() is not None:
            self.statusChanged.emit(f"Correcció desfeta · versió {self.session.compartiments.versio}")
        self._after_masks_changed()

    def _after_masks_changed(self) -> None:
        k = self.review.viewer.current_slice
        self._set_masks()
        self._show_selected()
        self.review.viewer.set_slice(k)
        self._refresh_compartments()
        self._slice_changed(k)
        self.refresh_report()

    def load_expert_grades(self, path) -> None:
        """Ruta C (JO-6): llegeix (només lectura) un CSV de graus experts i en fa l'empremta."""
        if self.busy or not self.session.is_open:
            return
        self._set_busy(True)
        self.progressChanged.emit(0)

        def job():
            AnalyzeExpertAnnotations(self.session, self.bus, self.config).execute_file(path)
        self.pool.submit(job, lambda _: self._on_analyzed(), self._on_error)

    def _ask_expert_file(self) -> None:
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self.review, "Graus experts (CSV)", "", "CSV (*.csv *.txt)")
        if path:
            self.load_expert_grades(path)

    def close_study(self) -> None:
        if self.busy:
            return
        CloseStudy(self.session, self.bus).execute()
        self._draw_region, self._draft = None, None
        self.review.clear()
        self._report_key, self._report_html, self._report_img, self.last_saved = None, None, None, None
        self.progressChanged.emit(0)
        self.statusChanged.emit("Estudi tancat: sessió buida")

    # --- respostes (fil gràfic) -------------------------------------------------------------------
    def _volume_keys(self) -> list[str]:
        return sorted(self.session.derived) + sorted(self.session.volumes)

    def _fill_volumes(self, select: Optional[str] = None) -> None:
        combo = self.review.volume_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(self._volume_keys())
        combo.blockSignals(False)
        idx = combo.findText(select) if select else 0
        combo.setCurrentIndex(max(idx, 0))
        self._show_selected()
        self._fill_series()
        self._refresh_other_viewers()

    def _volume(self, key: str):
        return self.session.derived.get(key) or self.session.volumes.get(key)

    def _show_selected(self, *_):
        key = self.review.volume_combo.currentText()
        self._load(self.review.viewer, key)
        self.review.series.select_key(key)

    def _load(self, viewer, key: str) -> None:
        """Posa el volum `key` en un visor, amb els contorns que són a la mateixa graella."""
        vol = self._volume(key) if key else None
        if vol is None:
            viewer.clear()
            return
        pseudo = self.session.study.id_pseudonim if self.session.study is not None else ""
        viewer.set_volume(vol.data, vol.geometry.affine_ras, key, pseudo)
        preview = self.session.compartiments
        fused = key in ("fusio_T1", "n4_T1")
        if viewer is self.review.viewer:         # el panell de cuixes segueix la vista activa
            self.review.thigh_panel.setVisible(fused and SegmentThighs(self.session).available())
            self.review.muscles.setEnabled(not preview or fused)
        masks = (preview.masks if fused else {}) if preview else self.session.masks
        same = {k: m.data for k, m in masks.items()
                if same_grid(m.geometry.affine_ras, m.data.shape, vol.geometry.affine_ras, vol.data.shape)}
        viewer.set_masks(same)
        viewer.set_visible_masks(self.review.muscles.visible() & set(same))

    # Volums derivats que fa l'anàlisi: què són, en paraules del metge
    DERIVATS = {"fusio": "estacions unides", "n4": "sense biaix de bobina (N4)", "relativa": "intensitat relativa"}

    def _subtitle(self, key: str) -> str:
        v = self.session.volumes.get(key)
        if v is not None and getattr(v, "series", None) is not None:
            return f"{v.series.sequence.value} · {v.series.n_talls} talls"
        d = self._volume(key)
        if d is None:
            return ""
        what = self.DERIVATS.get(key.split("_")[0], "derivat")
        return f"{what} · {d.data.shape[0]} talls"

    def _fill_series(self) -> None:
        items = []
        for k in self._volume_keys():
            vol = self._volume(k)
            items.append((k, thumbnail(vol.data, vol.geometry.affine_ras), self._subtitle(k)))
        self.review.series.set_series(items)
        self.review.series.select_key(self.review.volume_combo.currentText())

    def _choose_series(self, key: str) -> None:
        """Clic a una miniatura: la sèrie va a la vista activa."""
        if self.review.volume_combo.currentText() == key:
            self._show_selected()
        else:
            self.review.volume_combo.setCurrentText(key)

    def _on_active_changed(self, _i: int) -> None:
        title = self.review.viewer.title
        if title and self.review.volume_combo.findText(title) >= 0:
            combo = self.review.volume_combo
            combo.blockSignals(True)
            combo.setCurrentText(title)
            combo.blockSignals(False)
            self.review.series.select_key(title)

    def _autofill(self) -> None:
        """Vistes noves (1×2, 2×2) buides: hi posa les sèries que encara no es veuen, en ordre."""
        if not self.session.is_open:
            return
        grid = self.review.grid
        shown = {v.title for v in grid.visible_viewers() if v.has_volume}
        pending = [k for k in self._volume_keys() if k not in shown]
        for v in grid.visible_viewers():
            if not v.has_volume and pending:
                self._load(v, pending.pop(0))
        if grid.sync:
            grid.set_sync(True)

    def _refresh_other_viewers(self) -> None:
        """Després d'una anàlisi, les altres vistes tornen a carregar la seva sèrie (o una de nova)."""
        keys = set(self._volume_keys())
        for v in self.review.grid.visible_viewers():
            if v is self.review.viewer:
                continue
            if v.title in keys:
                k = v.current_slice
                self._load(v, v.title)
                v.set_slice(k)
            else:
                v.clear()
        self._autofill()

    def _on_opened(self) -> None:
        s = self.session
        self._bounds = [None, None]
        self._set_masks()
        self._fill_volumes()
        lines = [f"Estudi {s.study.id_pseudonim}: {len(s.volumes)} sèries"]
        lines += [f"  {u}: {v.series.sequence.value}, {v.series.n_talls} talls" for u, v in sorted(s.volumes.items())]
        lines += [f"Incidència de lectura: {i.codi} ({i.abast})" for i in s.incidencies_lectura]
        if s.masks:
            lines.append("Els contorns es veuen sobre el volum fusionat, després d'«Analitzar».")
        self.review.qc_text.setPlainText("\n".join(lines))
        self._set_busy(False)
        self.statusChanged.emit(f"{s.study.id_pseudonim} obert")
        self._report_key, self._report_html, self._report_img, self.last_saved = None, None, None, None
        self.refresh_report()
        self.studyShown.emit()
        if self.auto_analyze:
            self.analyze(self._auto_font())

    def _auto_font(self) -> str:
        """Interfície simple: sense contorns experts i amb MuscleMap a punt, l'anàlisi el fa servir sol.
        Als fantomes sintètics no (MuscleMap no hi reconeix res); el botó del mode expert continua."""
        s = self.session
        if s.anotacions or s.sintetic:
            return "expert"
        try:
            return "musclemap" if estat_musclemap(self._config()).disponible else "expert"
        except Exception:  # noqa: BLE001 - una configuració il·legible no ha d'aturar l'obertura
            return "expert"

    def _on_progress(self, ev: AnalysisProgress) -> None:
        self.progressChanged.emit(int(round(ev.percent)))
        self.stepChanged.emit(ev.pas, ev.estat)
        self.statusChanged.emit(f"{ev.pas}: {ev.estat}")

    def _on_analyzed(self) -> None:
        s = self.session
        self._bounds = [None, None]
        self._set_masks()
        self._fill_volumes(select="fusio_T1")
        r = s.resultat or {}
        lines = [f"Resultat de l'anàlisi: {r.get('estat', '—')}" + (f" ({r['pas']}: {r['motiu']})" if r.get("pas") else ""),
                 f"Troballes proposades: {len(s.findings)}", "", "Passos de l'anàlisi:"]
        lines += [f"  {st['pas']}: {st['estat']}" + (f" — {st['detall']}" if st["detall"] else "")
                  for st in s.analisi if st["estat"] != "en_curs"]
        if s.qc is not None:
            lines.append("Capacitats:")
            lines += [f"  {k}: {'sí' if v else 'no'}" for k, v in s.qc.capacitats.items()]
            lines.append("Incidències de QC:")
            lines += [f"  {i['tipus']} ({i['abast']}): {i['efecte']}" for i in s.qc.incidencies] or ["  cap"]
            lines += [f"No avaluat: {k}" for k in s.qc.no_avaluat]
        self.review.qc_text.setPlainText("\n".join(lines))
        files = fingerprint_rows(s.fingerprint)
        resum = (f"Empremta ({'Ruta C · graus experts' if (s.fingerprint or {}).get('proveniencia', {}).get('ruta') == 'C' else 'Ruta B · Motor 1'}): "
                 f"{len(files)} músculs · resultat {r.get('estat', '—')}") if files else ""
        self.review.fingerprint.set_rows(files, resum)
        self.review.findings.set_rows(finding_rows(s.findings))
        self._refresh_compartments()
        self._set_busy(False)
        self.refresh_report()
        if SegmentThighs(s).available():
            self.review.tabs.setCurrentIndex(0)
            self._focus_preview()
        model = any(getattr(m, "font", None) == "preentrenat" for m in s.masks.values())
        seg = next((st for st in s.analisi if st["pas"] == "segmentacio"), {})
        if model and "ATENCIÓ" not in (seg.get("detall") or ""):
            self.statusChanged.emit(f"Contorns de MuscleMap ({len(s.masks)} músculs): cal revisar-los.")
        elif s.font_contorns == "musclemap":
            # Poc o res trobat: es diu clarament i es mostra el detall a la pestanya «Anàlisi»
            n = len(s.masks) if model else 0
            avis = (f"MuscleMap només ha trobat {n} músculs de cuixa: comprova que la imatge sigui una cuixa en T1."
                    if model else f"MuscleMap no ha trobat cap múscul. {seg.get('detall') or ''}")
            self.review.qc_text.setPlainText(avis + "\n\n" + self.review.qc_text.toPlainText())
            self.review.side_tabs.setCurrentWidget(self.review.qc_text)
            self.statusChanged.emit(avis)
        elif s.fingerprint is None and s.compartiments is not None:
            self.statusChanged.emit("Anàlisi feta: sense contorns de cada múscul, es mesuren els compartiments "
                                    "de la cuixa.")
        elif r.get("estat") == "completa":
            self.statusChanged.emit("Anàlisi completa.")
        else:
            self.statusChanged.emit(f"Anàlisi: {r.get('estat', 'acabada')}")
        self.analyzed.emit()

    def _on_error(self, codi: str, missatge: str) -> None:
        if not self.session.is_open:
            self.review.clear()
        else:
            self._set_masks()
            self._fill_volumes(select="fusio_T1")
            self.review.fingerprint.clear()
        self.review.qc_text.setPlainText(f"Error {codi}: {missatge}")
        self._set_busy(False)
        self.statusChanged.emit(f"Error: {codi}")
        if not self.session.is_open:
            self.openFailed.emit(codi, missatge)
        else:
            self.analyzed.emit()

    # --- revisió (JO-2) i informe (JO-4) --------------------------------------------------------
    def _ensure_user(self) -> Optional[str]:
        if self.session.usuari:
            return self.session.usuari
        u = self.ask_user() if self.ask_user else self._dialog_user()
        if not u:
            return None
        try:
            self.session.usuari = valida_usuari(u)
        except ValueError as e:
            self.statusChanged.emit(f"Usuari no vàlid: {e}")
            return None
        return self.session.usuari

    def _dialog_user(self) -> Optional[str]:
        from PySide6.QtWidgets import QInputDialog
        t, ok = QInputDialog.getText(self.review, "Qui revisa?", "Les teves inicials (sense espais):")
        return t.strip() if ok else None

    def _dialog_reason(self, n: int) -> Optional[str]:
        from PySide6.QtWidgets import QInputDialog
        t, ok = QInputDialog.getText(self.review, "No avaluable", f"Motiu per a {n} troballa(es):")
        return t.strip() if ok and t.strip() else None

    def decide(self, ids, decisio: str) -> None:
        """Aplica la mateixa decisió a cada troballa seleccionada (una entrada d'auditoria per troballa)."""
        if self.busy or not self.session.is_open or not ids:
            return
        if self._ensure_user() is None:
            self.statusChanged.emit("Cal dir qui revisa abans de decidir")
            return
        motiu = None
        if decisio == "no_avaluable":
            motiu = self.ask_reason(len(ids)) if self.ask_reason else self._dialog_reason(len(ids))
            if not motiu:
                return
        ap = ApplyDecision(self.session, self.bus)
        fets, sense_canvi = 0, 0
        for fid in ids:
            try:
                ap.execute(ReviewDecision(fid, decisio, motiu=motiu))
                fets += 1
            except ReviewError as e:
                self.statusChanged.emit(f"No s'ha pogut aplicar: {e}")
                break
            except ValueError:                          # mateixa decisió que ja tenia (D15)
                sense_canvi += 1
        self.review.findings.set_rows(finding_rows(self.session.findings))
        verb = {"acceptar": "acceptades", "rebutjar": "rebutjades", "no_avaluable": "no avaluables"}[decisio]
        self.statusChanged.emit(f"{fets} troballes {verb}" + (f" ({sense_canvi} ja ho eren)" if sense_canvi else ""))
        self.refresh_report()

    def _review_key(self):
        s = self.session
        return (id(s.fingerprint), tuple(sorted((f.id, f.estat) for f in s.findings.values())))

    def refresh_report(self) -> None:
        """Estat de la pestanya «Informe»: què falta o la vista prèvia, i si es pot desar."""
        rv, s = self.review.report, self.session
        saver = SaveFinalReport(s, self.bus, self.config)
        motiu = saver.blocking_reason()
        if s.is_open and saver.route() == "compartiments":
            self._refresh_compartments_report(saver, motiu)
            return
        if not s.is_open or s.fingerprint is None:
            rv.set_preview(None)
            rv.set_state(self._no_report_text(motiu), pending=False, can_save=False)
            return
        if not BuildReport(s, self.bus).can_close_report():
            pend = self.review.findings.pending_count()
            rv.set_preview(None)
            rv.set_state(motiu or "Falten troballes per revisar.", pending=pend > 0, can_save=False)
            return
        key = self._review_key()
        if key != self._report_key:
            built = BuildReport(s, self.bus).execute(("html",))
            ref = reference_slice(s)
            self._report_img = ref[0] if ref else None
            self._report_extra = study_images(s)
            self._report_html = build_report_html(s, built.rendered["html"].decode("utf-8"),
                                                  image=ref is not None, versio=VERSIO_MUSCLEDECODE,
                                                  extra_html=study_section_html(s, self._report_extra))
            self._report_key = key
            self.last_saved = None
        rv.set_preview(self._report_html, self._report_img, self._report_extra)
        if motiu:                                       # p. ex. exportació no autoritzada (cas clínic)
            rv.set_state(motiu, pending=False, can_save=False)
        else:
            rv.set_state("Informe a punt: revisa'l aquí sota i desa'l en PDF." if self.last_saved is None
                         else f"Informe desat: {self.last_saved.name}", pending=False, can_save=True,
                         saved=self.last_saved is not None)

    def _refresh_compartments_report(self, saver, motiu: Optional[str]) -> None:
        """JO-15: informe dels compartiments revisats. Mai amb regions pendents o desactualitzades."""
        rv, s = self.review.report, self.session
        rc = ReviewCompartments(s)
        if not rc.complete():
            rv.set_preview(None)
            rv.set_state(motiu or "Falten regions de compartiment per revisar.", pending=bool(rc.pending()),
                         can_save=False)
            return
        p = s.compartiments
        key = ("compartiments", id(p), tuple((r, rc.status(r)) for r in rc.regions()), s.usuari)
        if key != self._report_key:
            ref = reference_slice(s, p.source, p.masks)
            self._report_img = ref[0] if ref else None
            self._report_extra = study_images(s)
            self._report_html = build_compartments_html(s, image=ref is not None, versio=VERSIO_MUSCLEDECODE,
                                                        extra_html=study_section_html(s, self._report_extra,
                                                                                      table=False))
            self._report_key = key
            self.last_saved = None
        rv.set_preview(self._report_html, self._report_img, self._report_extra)
        if motiu:
            rv.set_state(motiu, pending=False, can_save=False)
        else:
            rv.set_state("Informe de compartiments a punt: revisa'l aquí sota i desa'l en PDF."
                         if self.last_saved is None else f"Informe desat: {self.last_saved.name}",
                         pending=False, can_save=True, saved=self.last_saved is not None)

    def _no_report_text(self, motiu: Optional[str]) -> str:
        """Per què encara no hi ha informe i què fer a continuació (en paraules del metge)."""
        s = self.session
        if not s.is_open:
            return motiu or "Obre la carpeta d'un pacient per començar."
        if s.resultat is None:
            return "Prem «Analitzar» al Visor: l'informe es construeix a partir de l'anàlisi."
        if SegmentThighs(s).available():
            return ("L'anàlisi és parcial: no hi ha contorns de cada múscul, i sense ells encara no es pot fer "
                    "l'informe muscular d'aquest cas. Al Visor pots delimitar la cuixa («Segmentar cuixes»), "
                    "revisar les sis regions a la pestanya «Compartiments» i fer-ne l'informe de compartiments.")
        if (s.resultat or {}).get("estat") == "parcial":
            return "L'anàlisi és parcial: falten dades per a l'empremta, i sense empremta no hi ha informe. Mira la pestanya «Anàlisi»."
        return motiu or "Cal analitzar l'estudi."

    def _dialog_save_path(self, default_name: str) -> Optional[str]:
        from PySide6.QtWidgets import QFileDialog
        start = str(Path.home() / "Documents" / default_name)
        path, _ = QFileDialog.getSaveFileName(self.review, "Desar informe", start, "PDF (*.pdf)")
        return path or None

    def save_report(self) -> None:
        self.refresh_report()
        s = self.session
        if self._report_html is None or SaveFinalReport(s, self.bus, self.config).blocking_reason():
            return
        default = f"informe_{s.study.id_pseudonim}.pdf"
        path = self.ask_save_path(default) if self.ask_save_path else self._dialog_save_path(default)
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            pdf = render_pdf(self._report_html, self._report_img, title=f"Informe {s.study.id_pseudonim}",
                             extra=self._report_extra)
            self.last_saved = SaveFinalReport(s, self.bus, self.config).execute(pdf, path)
        except (OSError, ValueError, PermissionError) as e:
            self.statusChanged.emit(f"No s'ha pogut desar l'informe: {e}")
            return
        self.statusChanged.emit(f"Informe desat: {self.last_saved.name}")
        self.refresh_report()

    def _open_saved(self) -> None:
        if self.last_saved is not None:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_saved)))
