"""Vista «Revisió» (7.3): selector de volum, visor amb contorns, músculs i panell de QC."""
from __future__ import annotations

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

from muscledecode.ui.widgets.muscle_list import MuscleList
from muscledecode.ui.widgets.slice_viewer import SliceViewer


class ReviewView(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.volume_combo = QComboBox()
        self.analyze_button = QPushButton("Analitzar")
        self.expert_button = QPushButton("Graus experts…")      # Ruta C (JO-6)
        self.expert_button.setToolTip("Carregar un CSV de graus experts (format provisional, Q9)")
        self.close_button = QPushButton("Tancar estudi")
        top = QHBoxLayout()
        top.addWidget(QLabel("Volum:"))
        top.addWidget(self.volume_combo, 1)
        top.addWidget(self.analyze_button)
        top.addWidget(self.expert_button)
        top.addWidget(self.close_button)

        self.thigh_panel = QWidget()
        controls = QVBoxLayout(self.thigh_panel)
        controls.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.first_button = QPushButton("Marcar inici")
        self.last_button = QPushButton("Marcar final")
        self.segment_button = QPushButton("Segmentar cuixes")
        self.interval = QLabel()
        self.thigh_info = QLabel()
        self.thigh_info.setWordWrap(True)
        row.addWidget(QLabel("Cuixa T1"))
        row.addWidget(self.first_button)
        row.addWidget(self.last_button)
        row.addWidget(self.interval, 1)
        row.addWidget(self.segment_button)
        controls.addLayout(row)
        controls.addWidget(self.thigh_info)
        self.thigh_panel.hide()

        self.viewer = SliceViewer()
        self.muscles = MuscleList()
        self.muscles.visibleChanged.connect(self.viewer.set_visible_masks)
        self.qc_text = QPlainTextEdit()
        self.qc_text.setReadOnly(True)
        side = QWidget()
        sl = QVBoxLayout(side)
        self.mask_title = QLabel("Músculs")
        sl.addWidget(self.mask_title)
        sl.addWidget(self.muscles, 1)
        sl.addWidget(QLabel("Qualitat i anàlisi"))
        sl.addWidget(self.qc_text, 1)
        split = QSplitter()
        split.addWidget(self.viewer)
        side.setMinimumWidth(295)
        split.addWidget(side)
        split.setStretchFactor(0, 3)
        self.fingerprint = FingerprintView()                     # pantalla «Empremta» (JO-5)
        self.tabs = QTabWidget()
        page = QWidget()
        content = QVBoxLayout(page)
        content.setContentsMargins(0, 0, 0, 0)
        content.addWidget(self.thigh_panel)
        content.addWidget(split, 1)
        self.tabs.addTab(page, "Visor")
        self.tabs.addTab(self.fingerprint, "Empremta")
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.tabs, 1)
        self.set_enabled(False)

    def set_enabled(self, study_open: bool) -> None:
        self.thigh_panel.setEnabled(study_open)
        for w in (self.volume_combo, self.analyze_button, self.expert_button, self.close_button):
            w.setEnabled(study_open)

    def clear(self) -> None:
        self.volume_combo.blockSignals(True)
        self.volume_combo.clear()
        self.volume_combo.blockSignals(False)
        self.thigh_panel.hide()
        self.mask_title.setText("Músculs")
        self.viewer.clear()
        self.muscles.set_muscles([])
        self.qc_text.clear()
        self.fingerprint.clear()
        self.set_enabled(False)
