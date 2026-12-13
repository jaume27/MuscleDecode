"""Tira de miniatures de les sèries (com la columna de sèries de Starviewer). Un clic = veure-la."""
from __future__ import annotations

from typing import Iterable

import numpy as np
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import QListView, QListWidget, QListWidgetItem

ICON_PX = 96


def _icon(img: np.ndarray) -> QIcon:
    a = np.ascontiguousarray(img, dtype=np.uint8)
    h, w = a.shape
    qimg = QImage(a.data, w, h, w, QImage.Format.Format_Grayscale8).copy()   # copy: no depèn de l'array
    pix = QPixmap.fromImage(qimg).scaled(ICON_PX, ICON_PX, Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation)
    return QIcon(pix)


class SeriesStrip(QListWidget):
    seriesChosen = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.TopToBottom)
        self.setWrapping(False)
        self.setMovement(QListView.Movement.Static)
        self.setIconSize(QSize(ICON_PX, ICON_PX))
        self.setGridSize(QSize(110, 136))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFixedWidth(ICON_PX + 36)
        self.setToolTip("Sèries de l'estudi: clic per veure-la a la vista activa")
        self.itemClicked.connect(lambda it: self.seriesChosen.emit(it.data(Qt.ItemDataRole.UserRole)))

    def set_series(self, items: Iterable[tuple[str, np.ndarray, str]]) -> None:
        """`items`: (clau, miniatura uint8, subtítol). La clau és el nom intern del volum."""
        self.clear()
        for key, img, sub in items:
            label = {"fusio_T1": "Fusió T1", "n4_T1": "Correcció N4", "relativa_T1": "T1 relativa"}.get(
                key, key.replace("serie_", "Sèrie ").replace("_", " "))
            short = sub.rsplit(" · ", 1)[-1] if key.startswith(("fusio_", "n4_", "relativa_")) else sub
            it = QListWidgetItem(_icon(img), f"{label}\n{short}" if short else label)
            it.setData(Qt.ItemDataRole.UserRole, key)
            it.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            it.setToolTip(f"{key} — {sub}" if sub else key)
            self.addItem(it)

    def keys(self) -> list[str]:
        return [self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count())]

    def select_key(self, key: str) -> None:
        for i in range(self.count()):
            if self.item(i).data(Qt.ItemDataRole.UserRole) == key:
                self.blockSignals(True)
                self.setCurrentRow(i)
                self.blockSignals(False)
                return
