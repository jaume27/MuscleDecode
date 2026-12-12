"""Panell de troballes amb la revisió del metge (JO-2): acceptar, rebutjar o marcar no avaluable.

Un clic en una troballa porta la vista activa al seu tall. Es poden seleccionar diverses troballes
(Ctrl/Maj + clic) i decidir-les juntes: cada decisió passa igualment per ``app.ApplyDecision`` i
queda a l'auditoria, una per troballa. La correcció de contorns (``corregir``) arribarà amb
l'edició de contorns (R2).
"""
from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from muscledecode.ui.widgets.display import FilaTroballa

ROL_TALL = Qt.ItemDataRole.UserRole
ROL_ID = Qt.ItemDataRole.UserRole + 1
ROL_ESTAT = Qt.ItemDataRole.UserRole + 2
PENDENTS = ("proposada", "corregida")
_COLORS = {"acceptada": "#5DCAA5", "rebutjada": "#878787", "no_avaluable": "#EF9F27"}
_ETIQUETA = {"proposada": "pendent", "corregida": "corregida", "acceptada": "acceptada",
             "rebutjada": "rebutjada", "no_avaluable": "no avaluable"}


class FindingsPanel(QWidget):
    sliceRequested = Signal(int)
    decisionRequested = Signal(object, str)      # (llista d'id, "acceptar" | "rebutjar" | "no_avaluable")

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.summary = QLabel("Sense troballes: cal analitzar l'estudi.")
        self.summary.setWordWrap(True)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.itemClicked.connect(self._on_click)
        self.accept_button = QPushButton("Acceptar")
        self.reject_button = QPushButton("Rebutjar")
        self.na_button = QPushButton("No avaluable…")
        self.pending_button = QPushButton("Seleccionar pendents")
        self.accept_button.setToolTip("Acceptar les troballes seleccionades")
        self.reject_button.setToolTip("Rebutjar les troballes seleccionades (no sortiran a l'informe)")
        self.na_button.setToolTip("Marcar com a no avaluables (es demana el motiu)")
        self.pending_button.setToolTip("Selecciona totes les troballes que encara no has revisat")
        self.accept_button.clicked.connect(lambda: self._decide("acceptar"))
        self.reject_button.clicked.connect(lambda: self._decide("rebutjar"))
        self.na_button.clicked.connect(lambda: self._decide("no_avaluable"))
        self.pending_button.clicked.connect(self.select_pending)
        self.hint = QLabel("Selecciona una o més troballes (Ctrl/Maj + clic) i decideix.")
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet("color: palette(mid); font-size: 11px;")
        row = QHBoxLayout()
        for b in (self.accept_button, self.reject_button, self.na_button):
            row.addWidget(b)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.summary)
        lay.addWidget(self.pending_button)
        lay.addWidget(self.list, 1)
        lay.addLayout(row)
        lay.addWidget(self.hint)

    def set_rows(self, rows: Sequence[FilaTroballa]) -> None:
        sel = set(self.selected_ids())
        self.list.clear()
        for r in rows:
            it = QListWidgetItem(r.text.replace(f"[{r.estat}] ", f"[{_ETIQUETA.get(r.estat, r.estat)}] "))
            it.setToolTip(r.detall)
            it.setData(ROL_TALL, r.tall_index)
            it.setData(ROL_ID, r.id)
            it.setData(ROL_ESTAT, r.estat)
            if r.estat in _COLORS:
                it.setForeground(QBrush(QColor(_COLORS[r.estat])))
            if r.estat == "rebutjada":
                f = QFont()
                f.setStrikeOut(True)
                it.setFont(f)
            self.list.addItem(it)
            it.setSelected(r.id in sel)
        n = len(rows)
        pend = sum(1 for r in rows if r.estat in PENDENTS)
        if not n:
            self.summary.setText("Sense troballes: cal analitzar l'estudi.")
        elif pend:
            self.summary.setText(f"{n} troballes · <b>{pend} per revisar</b>. Clic: anar al tall.")
        else:
            self.summary.setText(f"{n} troballes · totes revisades. Ja pots desar l'informe.")

    def selected_ids(self) -> list[str]:
        return [it.data(ROL_ID) for it in self.list.selectedItems()]

    def select_pending(self) -> None:
        self.list.clearSelection()
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.data(ROL_ESTAT) in PENDENTS:
                it.setSelected(True)
        self.list.setFocus()

    def pending_count(self) -> int:
        return sum(1 for i in range(self.list.count()) if self.list.item(i).data(ROL_ESTAT) in PENDENTS)

    def _decide(self, decisio: str) -> None:
        ids = self.selected_ids()
        if not ids:
            self.hint.setText("Primer selecciona alguna troballa de la llista.")
            return
        self.hint.setText("Selecciona una o més troballes (Ctrl/Maj + clic) i decideix.")
        self.decisionRequested.emit(ids, decisio)

    def _on_click(self, it: QListWidgetItem) -> None:
        tall = it.data(ROL_TALL)
        if tall is not None and len(self.list.selectedItems()) <= 1:
            self.sliceRequested.emit(int(tall))

    def clear(self) -> None:
        self.set_rows([])
