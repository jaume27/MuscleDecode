"""Vista «Revisió» (7.3): selector de volum, visor amb contorns, músculs i panell de QC."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from muscledecode.ui.widgets.muscle_list import MuscleList
from muscledecode.ui.widgets.slice_viewer import SliceViewer


class ReviewView(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.volume_combo = QComboBox()
        self.analyze_button = QPushButton("Analitzar")
        self.close_button = QPushButton("Tancar estudi")
        top = QHBoxLayout()
        top.addWidget(QLabel("Volum:"))
        top.addWidget(self.volume_combo, 1)
        top.addWidget(self.analyze_button)
        top.addWidget(self.close_button)

        self.viewer = SliceViewer()
        self.muscles = MuscleList()
        self.muscles.visibleChanged.connect(self.viewer.set_visible_masks)
        self.qc_text = QPlainTextEdit()
        self.qc_text.setReadOnly(True)
        side = QWidget()
        sl = QVBoxLayout(side)
        sl.addWidget(QLabel("Músculs"))
        sl.addWidget(self.muscles, 1)
        sl.addWidget(QLabel("Qualitat i anàlisi"))
        sl.addWidget(self.qc_text, 1)
        split = QSplitter()
        split.addWidget(self.viewer)
        split.addWidget(side)
        split.setStretchFactor(0, 3)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(split, 1)
        self.set_enabled(False)

    def set_enabled(self, study_open: bool) -> None:
        for w in (self.volume_combo, self.analyze_button, self.close_button):
            w.setEnabled(study_open)

    def clear(self) -> None:
        self.volume_combo.blockSignals(True)
        self.volume_combo.clear()
        self.volume_combo.blockSignals(False)
        self.viewer.clear()
        self.muscles.set_muscles([])
        self.qc_text.clear()
        self.set_enabled(False)
