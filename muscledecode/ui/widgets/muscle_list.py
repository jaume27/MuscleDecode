"""Llista de músculs amb casella per mostrar o amagar cada contorn."""
from __future__ import annotations

from typing import Iterable

from PySide6.QtCore import QRect, QSize, Qt, Signal, QSignalBlocker
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from muscledecode.app.usecases.study_summary import nom_muscul

from muscledecode.ui.widgets.display import PALETTE


AREA = Qt.ItemDataRole.UserRole + 1


class _ContourDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(150, max(32, option.fontMetrics.height() + 13))

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        rid = index.data(Qt.ItemDataRole.UserRole)
        parts = rid.split(".")
        side = {"D": "Dreta", "E": "Esquerra"}.get(parts[-1], "")
        if len(parts) == 3 and side:
            opt.text = nom_muscul(parts[1]).removeprefix("Compartiment ").capitalize()
            if parts[0] != "cuixa":
                opt.text += " · " + parts[0]
        area = index.data(AREA)
        w = (80 if side else 0) + (90 if area else 0)
        opt.rect.adjust(0, 0, -w, 0)
        opt.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        painter.save()
        painter.setClipRect(option.rect)
        align = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
        box = QRect(option.rect.right() - 81, option.rect.y(), 70, option.rect.height())
        painter.setPen(QColor("#9dd2ff" if parts[-1] == "D" else "#ffcc8f"))
        painter.drawText(box, align, side)
        if area:
            painter.setPen(QColor("#d0e0ec"))
            painter.drawText(box.adjusted(-102, 0, -80, 0), align, area)
        painter.restore()


class MuscleList(QListWidget):
    visibleChanged = Signal(object)          # set[str]

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setItemDelegate(_ContourDelegate(self))
        self.setAlternatingRowColors(True)
        self.setUniformItemSizes(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAccessibleName("Contorns visibles per múscul i costat")
        self.itemChanged.connect(lambda *_: self.visibleChanged.emit(self.visible()))

    def set_muscles(self, names: Iterable[str]) -> None:
        self.blockSignals(True)
        self.clear()
        for index, n in enumerate(sorted(names)):
            it = QListWidgetItem(n)
            it.setData(Qt.ItemDataRole.UserRole, n)
            it.setToolTip(n)
            it.setData(Qt.ItemDataRole.AccessibleTextRole, n.replace("_", " "))
            color = QPixmap(12, 12)
            color.fill(QColor(*PALETTE[index % len(PALETTE)]))
            it.setIcon(QIcon(color))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.addItem(it)
        self.blockSignals(False)
        self.visibleChanged.emit(self.visible())

    def show_side(self, side):
        with QSignalBlocker(self):
            for i in range(self.count()):
                it = self.item(i)
                rid = it.data(Qt.ItemDataRole.UserRole)
                show = side == "all" or (side in ("D", "E") and rid.endswith("." + side))
                it.setCheckState(Qt.CheckState.Checked if show else Qt.CheckState.Unchecked)
        self.visibleChanged.emit(self.visible())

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
            item.setData(AREA, area.replace(".", ","))
            item.setText(f"{muscle.compartiment.capitalize()} · {side}    {area}")
        self.blockSignals(False)
        self.viewport().update()

    def visible(self) -> set[str]:
        return {self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count())
                if self.item(i).checkState() == Qt.CheckState.Checked}
