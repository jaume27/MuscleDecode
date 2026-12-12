"""Vista «Llista d'estudis» (7.3): només pseudònims, mai noms de carpeta."""
from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget


class StudyListView(QWidget):
    openRequested = Signal(object)           # StudyRef

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._refs: list = []
        self.list = QListWidget()
        self.open_button = QPushButton("Tornar a obrir")
        self.open_button.clicked.connect(self._open)
        self.list.itemDoubleClicked.connect(lambda *_: self._open())
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Pacients d'aquesta sessió"))
        lay.addWidget(self.list, 1)
        lay.addWidget(self.open_button)

    def set_studies(self, refs: Sequence) -> None:
        self._refs = list(refs)
        self.list.clear()
        self.list.addItems([r.id_pseudonim for r in self._refs])
        if self._refs:
            self.list.setCurrentRow(0)

    def _open(self) -> None:
        row = self.list.currentRow()
        if 0 <= row < len(self._refs):
            self.openRequested.emit(self._refs[row])
