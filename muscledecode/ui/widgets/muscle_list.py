"""Llista de músculs amb casella per mostrar o amagar cada contorn."""
from __future__ import annotations

from typing import Iterable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem


class MuscleList(QListWidget):
    visibleChanged = Signal(object)          # set[str]

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.itemChanged.connect(lambda *_: self.visibleChanged.emit(self.visible()))

    def set_muscles(self, names: Iterable[str]) -> None:
        self.blockSignals(True)
        self.clear()
        for n in sorted(names):
            it = QListWidgetItem(n)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.addItem(it)
        self.blockSignals(False)

    def visible(self) -> set[str]:
        return {self.item(i).text() for i in range(self.count())
                if self.item(i).checkState() == Qt.CheckState.Checked}
