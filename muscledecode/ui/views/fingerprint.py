"""Vista «Empremta» (JO-5, pantalla 3 de 7.3): taula múscul × costat del fingerprint.

Cada cel·la mostra el grau i la proporció d'àrea amb senyal de greix en T1. «n/a» (no avaluable, amb
el motiu al tooltip) i «—» (sense dada) es veuen diferents d'un 0. Doble clic en una cel·la: el visor
va al tall on es veu aquell múscul. La vista no calcula res: rep files de `widgets.display`.
"""
from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from muscledecode.app.usecases.study_summary import nom_muscul
from muscledecode.ui.widgets.display import GRAU_COLORS, CellaEmpremta, FilaEmpremta

COLUMNES = ("Estació", "Múscul", "Dreta (D)", "Esquerra (E)")


class FingerprintView(QWidget):
    sliceRequested = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.summary = QLabel("Sense empremta: cal «Analitzar» o carregar graus experts.")
        self.summary.setWordWrap(True)
        self.table = QTableWidget(0, len(COLUMNES))
        self.table.setHorizontalHeaderLabels(COLUMNES)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.horizontalHeaderItem(1).setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        for col in (1, 2, 3):
            h.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(self._on_double_click)
        legend = QLabel("Grau Mercuri-equivalent 0–5 · % = proporció de l'àrea amb senyal de greix en T1 (no és PDFF) · "
                        "n/a = no avaluable (motiu al passar-hi el ratolí) · — = sense dada")
        legend.setWordWrap(True)
        legend.setObjectName("muted")
        self.summary.setStyleSheet("font-size: 15px; font-weight: 600;")
        lay = QVBoxLayout(self)
        lay.addWidget(self.summary)
        lay.addWidget(self.table, 1)
        lay.addWidget(legend)
        self._talls: dict[tuple[int, int], int] = {}

    def _item(self, cella: CellaEmpremta) -> QTableWidgetItem:
        it = QTableWidgetItem(cella.text)
        it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        it.setToolTip(cella.detall)
        if cella.grau is not None and cella.grau in GRAU_COLORS:
            bg, fg = GRAU_COLORS[cella.grau]
            it.setBackground(QBrush(QColor(bg)))
            it.setForeground(QBrush(QColor(fg)))
        elif cella.estat == "no_avaluable":
            f = QFont()
            f.setItalic(True)
            it.setFont(f)
        return it

    def set_rows(self, rows: Sequence[FilaEmpremta], resum: str = "") -> None:
        self.table.setRowCount(0)
        self._talls.clear()
        for i, r in enumerate(rows):
            self.table.insertRow(i)
            self.table.setItem(i, 0, QTableWidgetItem((r.estacio or "").capitalize()))
            self.table.setItem(i, 1, QTableWidgetItem(nom_muscul(r.muscul)))
            for col, cella in ((2, r.d), (3, r.e)):
                self.table.setItem(i, col, self._item(cella))
                if cella.tall_index is not None:
                    self._talls[(i, col)] = int(cella.tall_index)
        if resum:
            self.summary.setText(resum)
        elif not rows:
            self.summary.setText("Sense empremta: cal «Analitzar» o carregar graus experts.")

    def cell_text(self, row: int, col: int) -> str:
        it = self.table.item(row, col)
        return it.text() if it is not None else ""

    def _on_double_click(self, row: int, col: int) -> None:
        tall = self._talls.get((row, col))
        if tall is not None:
            self.sliceRequested.emit(tall)

    def clear(self) -> None:
        self.set_rows([])
