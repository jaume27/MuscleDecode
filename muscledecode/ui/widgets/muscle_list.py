"""Llista de músculs amb casella per mostrar o amagar cada contorn."""
from __future__ import annotations

from typing import Iterable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import QListWidget, QListWidgetItem

from muscledecode.ui.widgets.display import PALETTE


class MuscleList(QListWidget):
    visibleChanged = Signal(object)          # set[str]

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.itemChanged.connect(lambda *_: self.visibleChanged.emit(self.visible()))

    def set_muscles(self, names: Iterable[str]) -> None:
        self.blockSignals(True)
        self.clear()
        for index, n in enumerate(sorted(names)):
            it = QListWidgetItem(n)
            it.setData(Qt.ItemDataRole.UserRole, n)
            color = QPixmap(12, 12)
            color.fill(QColor(*PALETTE[index % len(PALETTE)]))
            it.setIcon(QIcon(color))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.addItem(it)
        self.blockSignals(False)

    def show_areas(self, preview, k: int | None) -> None:
        """El text pot canviar amb el tall. La clau de cada contorn és estable."""
        self.blockSignals(True)
        for i in range(self.count()):
            item = self.item(i)
            rid = item.data(Qt.ItemDataRole.UserRole)
            muscle = preview.masks[rid].muscle
            side = "dreta" if muscle.lateralitat == "D" else "esquerra"
            value = preview.area_mm2[rid][k] if k is not None else None
            area = f"{value:.1f} mm²" if value else "—"
            item.setText(f"{muscle.compartiment.capitalize()} · {side}    {area}")
        self.blockSignals(False)

    def visible(self) -> set[str]:
        return {self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count())
                if self.item(i).checkState() == Qt.CheckState.Checked}
