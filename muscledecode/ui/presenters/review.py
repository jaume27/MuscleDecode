"""Presenter: connecta les vistes amb els casos d'ús d'`app`. No calcula res d'anàlisi.

Els esdeveniments de l'`EventBus` poden arribar des del fil del worker: es reemeten com a
senyals Qt, que Qt lliura al fil gràfic (connexió en cua).
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QObject, Signal

from muscledecode.app import (
    AnalysisProgress,
    AnalyzeExpertAnnotations,
    CloseStudy,
    Config,
    EventBus,
    OpenStudy,
    RunAnalysis,
    SegmentThighs,
    Session,
)
from muscledecode.ui.views.review import ReviewView
from muscledecode.ui.views.study_list import StudyListView
from muscledecode.ui.widgets.display import fingerprint_rows, same_grid
from muscledecode.ui.workers.pool import WorkerPool


class _Bridge(QObject):
    progress = Signal(object)


class ReviewPresenter(QObject):
    busyChanged = Signal(bool)
    statusChanged = Signal(str)
    progressChanged = Signal(int)

    def __init__(self, session: Session, bus: EventBus, study_list: StudyListView, review: ReviewView,
                 pool: Optional[WorkerPool] = None, config: Optional[Config] = None) -> None:
        super().__init__()
        self.session, self.bus, self.config = session, bus, config
        self.study_list, self.review = study_list, review
        self.pool = pool or WorkerPool()
        self.busy = False
        self._bounds: list[Optional[int]] = [None, None]
        self._bridge = _Bridge()
        bus.subscribe(AnalysisProgress, self._bridge.progress.emit)
        self._bridge.progress.connect(self._on_progress)

        study_list.openRequested.connect(self.open_study)
        review.volume_combo.currentIndexChanged.connect(self._show_selected)
        review.analyze_button.clicked.connect(self.analyze)
        review.first_button.clicked.connect(lambda: self._mark(0))
        review.last_button.clicked.connect(lambda: self._mark(1))
        review.segment_button.clicked.connect(self.segment)
        review.viewer.sliceChanged.connect(self._slice_changed)
        review.expert_button.clicked.connect(self._ask_expert_file)
        review.close_button.clicked.connect(self.close_study)
        review.fingerprint.sliceRequested.connect(self._show_evidence)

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
        self.busyChanged.emit(busy)

    def open_study(self, ref) -> None:
        if self.busy:
            return
        self._set_busy(True)
        self.review.clear()
        self.statusChanged.emit(f"Obrint {ref.id_pseudonim}…")
        self.pool.submit(lambda: OpenStudy(self.session, self.bus).execute(ref),
                         lambda _: self._on_opened(), self._on_error)

    def analyze(self) -> None:
        if self.busy or not self.session.is_open:
            return
        self._set_busy(True)
        self.progressChanged.emit(0)
        self.pool.submit(lambda: RunAnalysis(self.session, self.bus, self.config).execute(),
                         lambda _: self._on_analyzed(), self._on_error)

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
        view.interval.setText(text)
        view.segment_button.setEnabled(ready)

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
        self._set_masks()
        self._show_selected()
        self._focus_preview()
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
        self.review.mask_title.setText("Compartiments · àrea del tall" if preview else "Músculs")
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
        view.thigh_info.setText(f"Proposta per revisar · {preview.summary}{note}")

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
        self.review.clear()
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

    def _volume(self, key: str):
        return self.session.derived.get(key) or self.session.volumes.get(key)

    def _show_selected(self, *_):
        key = self.review.volume_combo.currentText()
        vol = self._volume(key) if key else None
        if vol is None:
            self.review.viewer.clear()
            return
        preview = self.session.compartiments
        fused = key in ("fusio_T1", "n4_T1")
        self.review.thigh_panel.setVisible(fused and SegmentThighs(self.session).available())
        self.review.muscles.setEnabled(not preview or fused)
        self.review.viewer.set_volume(vol.data, vol.geometry.affine_ras, key)
        masks = (preview.masks if fused else {}) if preview else self.session.masks
        same = {k: m.data for k, m in masks.items()
                if same_grid(m.geometry.affine_ras, m.data.shape, vol.geometry.affine_ras, vol.data.shape)}
        self.review.viewer.set_masks(same)
        self.review.viewer.set_visible_masks(self.review.muscles.visible() & set(same))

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

    def _on_progress(self, ev: AnalysisProgress) -> None:
        self.progressChanged.emit(int(round(ev.percent)))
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
        self._set_busy(False)
        if SegmentThighs(s).available():
            self.review.tabs.setCurrentIndex(0)
            self._focus_preview()
        self.statusChanged.emit(f"Anàlisi: {r.get('estat', 'acabada')}")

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
