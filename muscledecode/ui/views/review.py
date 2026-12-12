"""Vista «Revisió» (7.3), disposició del mockup i de Starviewer.

    [ Sèrie ▾ ]          [ Analitzar ] [ Segmentar músculs (MuscleMap) ] [ Graus experts… ] [ Tancar estudi ]
    [ Finestra/nivell | Desplaçar | Zoom | Mesurar | Vista inicial | Finestra ▾ | Vistes ▾ | Sinc. ]
    ┌ sèries ┐┌──────────── visors (1×1 · 1×2 · 2×2) ────────────┐┌ Músculs · Troballes · Anàlisi ┐
    │ miniat.││  text a les cantonades, D/E A/P als costats       ││                               │
    └────────┘└───────────────────────────────────────────────────┘└───────────────────────────────┘
Pestanyes de dalt: «Visor» i «Empremta» (JO-5).
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from muscledecode.ui.views.fingerprint import FingerprintView
from muscledecode.ui.views.report import ReportView
from muscledecode.ui.widgets.compartment_panel import CompartmentPanel
from muscledecode.ui.widgets.findings_panel import FindingsPanel
from muscledecode.ui.widgets.muscle_list import MuscleList
from muscledecode.ui.widgets.series_strip import SeriesStrip
from muscledecode.ui.widgets.slice_viewer import SliceViewer
from muscledecode.ui.widgets.viewer_grid import ViewerGrid
from muscledecode.ui.widgets.viewer_toolbar import ViewerToolbar

# Dreceres de talls (la resta són a la barra d'eines: W P Z M R i 1 2 4)
DRECERES_TALLS = (("Up", 1), ("Down", -1), ("PgUp", 5), ("PgDown", -5))


class ReviewView(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.volume_combo = QComboBox()
        self.volume_combo.setToolTip("Sèrie que es veu a la vista activa")
        self.analyze_button = QPushButton("Analitzar")
        # PO-14: contorns per múscul de MuscleMap quan l'estudi no en porta d'experts (opcional)
        self.musclemap_button = QPushButton("Segmentar músculs (MuscleMap)")
        self.musclemap_button.hide()
        self.expert_button = QPushButton("Graus experts…")      # Ruta C (JO-6)
        self.expert_button.setToolTip("Carregar un CSV de graus experts (format provisional, Q9)")
        self.close_button = QPushButton("Tancar estudi")
        top = QHBoxLayout()
        top.addWidget(QLabel("Sèrie:"))
        top.addWidget(self.volume_combo, 1)
        top.addWidget(self.analyze_button)
        top.addWidget(self.musclemap_button)
        top.addWidget(self.expert_button)
        top.addWidget(self.close_button)

        self.toolbar = ViewerToolbar()
        self.grid = ViewerGrid()
        self.series = SeriesStrip()
        self.toolbar.toolChanged.connect(self.grid.set_tool)
        self.toolbar.presetChosen.connect(self.grid.apply_preset)
        self.toolbar.layoutChosen.connect(self.grid.set_layout)
        self.toolbar.syncChanged.connect(self.grid.set_sync)
        self.toolbar.resetRequested.connect(self.grid.reset_view)
        self.addActions(self.toolbar.extra_actions)

        # «Segmentar cuixes» (Jaume · R2): quan l'anàlisi no ha trobat contorns experts
        self.thigh_panel = QWidget()
        controls = QVBoxLayout(self.thigh_panel)
        controls.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.first_button = QPushButton("Marcar inici")
        self.last_button = QPushButton("Marcar final")
        self.segment_button = QPushButton("Segmentar cuixes")
        self.next_issue_button = QPushButton("Següent tall amb incidència")
        self.next_issue_button.setToolTip("Salta al proper tall de la cuixa amb omissions")
        self.next_issue_button.setEnabled(False)
        self.warn_label = QLabel()
        self.warn_label.setWordWrap(True)
        self.interval = QLabel()
        self.thigh_info = QLabel()
        self.thigh_info.setWordWrap(True)
        row.addWidget(QLabel("Cuixa T1"))
        row.addWidget(self.first_button)
        row.addWidget(self.last_button)
        row.addWidget(self.interval, 1)
        row.addWidget(self.segment_button)
        row.addWidget(self.next_issue_button)
        controls.addLayout(row)
        controls.addWidget(self.thigh_info)
        controls.addWidget(self.warn_label)
        self.thigh_panel.hide()

        self.muscles = MuscleList()
        self.muscles.visibleChanged.connect(self.grid.set_visible_masks)
        self.findings = FindingsPanel()
        self.qc_text = QPlainTextEdit()
        self.qc_text.setReadOnly(True)
        self.mask_title = QLabel("Músculs")
        muscles_page = QWidget()
        ml = QVBoxLayout(muscles_page)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.addWidget(self.mask_title)
        ml.addWidget(self.muscles, 1)
        self.side_tabs = QTabWidget()
        self.side_tabs.addTab(muscles_page, "Músculs")
        self.side_tabs.addTab(self.findings, "Troballes")
        self.compartments = CompartmentPanel()                   # JO-11, JO-13 i JO-14
        self.side_tabs.addTab(self.compartments, "Compartiments")
        self.pending_target = "troballes"                        # on porta «Anar als pendents»
        self.side_tabs.addTab(self.qc_text, "Anàlisi")

        centre = QWidget()
        cl = QVBoxLayout(centre)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(2)
        cl.addWidget(self.toolbar)
        cl.addWidget(self.grid, 1)
        split = self.split = QSplitter()
        split.addWidget(self.series)
        split.addWidget(centre)
        split.addWidget(self.side_tabs)
        split.setStretchFactor(1, 4)
        split.setStretchFactor(2, 1)
        split.setSizes([140, 800, 280])

        self.fingerprint = FingerprintView()                     # pantalla «Empremta» (JO-5)
        self.tabs = QTabWidget()
        page = QWidget()
        content = QVBoxLayout(page)
        content.setContentsMargins(0, 0, 0, 0)
        content.addWidget(self.thigh_panel)
        content.addWidget(split, 1)
        self.tabs.addTab(page, "Visor")
        self.tabs.addTab(self.fingerprint, "Empremta")
        self.report = ReportView()                               # pantalla «Informe» (JO-4)
        self.tabs.addTab(self.report, "Informe")
        self.report.goToPendingRequested.connect(self.show_pending_findings)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.tabs, 1)

        self._shortcuts = []
        for key, d in DRECERES_TALLS:
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(lambda d=d: self.viewer.step_slice(d))
            self._shortcuts.append(sc)
        for key, first in (("Home", True), ("End", False)):
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(lambda f=first: self.viewer.set_slice(0 if f else 10 ** 6))
            self._shortcuts.append(sc)
        self.set_enabled(False)

    @property
    def viewer(self) -> SliceViewer:
        """La vista activa (la que té la vora blava quan n'hi ha més d'una)."""
        return self.grid.active

    def go_to_slice(self, k: int) -> None:
        self.tabs.setCurrentIndex(0)
        self.viewer.set_slice(k)

    def show_pending_findings(self) -> None:
        self.tabs.setCurrentIndex(0)
        if self.pending_target == "compartiments":
            self.side_tabs.setCurrentWidget(self.compartments)
            return
        self.side_tabs.setCurrentWidget(self.findings)
        self.findings.select_pending()

    def set_enabled(self, study_open: bool) -> None:
        self.thigh_panel.setEnabled(study_open)
        for w in (self.volume_combo, self.analyze_button, self.expert_button, self.close_button):
            w.setEnabled(study_open)

    def clear(self) -> None:
        self.volume_combo.blockSignals(True)
        self.volume_combo.clear()
        self.volume_combo.blockSignals(False)
        self.grid.clear()
        self.series.clear()
        self.thigh_panel.hide()
        self.musclemap_button.hide()
        self.mask_title.setText("Músculs")
        self.muscles.set_muscles([])
        self.findings.clear()
        self.compartments.clear()
        self.pending_target = "troballes"
        self.qc_text.clear()
        self.fingerprint.clear()
        self.report.clear()
        self.set_enabled(False)
