"""Panell de troballes amb la revisió del metge (JO-2): acceptar, rebutjar o marcar no avaluable.

Un clic en una troballa porta la vista activa al seu tall. Es poden seleccionar diverses troballes
(Ctrl/Maj + clic) i decidir-les juntes: cada decisió passa igualment per ``app.ApplyDecision`` i
queda a l'auditoria, una per troballa. La selecció en bloc respecta els filtres actius.
"""
from __future__ import annotations

from typing import Sequence
import unicodedata

from PySide6.QtCore import QRect, QSize, Qt, Signal, QSignalBlocker
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar, QPushButton,
                               QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from muscledecode.app.usecases.study_summary import nom_muscul
from muscledecode.ui.widgets.display import FilaTroballa

ROL_TALL = Qt.ItemDataRole.UserRole
ROL_ID = ROL_TALL + 1
ROL_ESTAT = ROL_TALL + 2
ROL_FILA = ROL_TALL + 3
ROL_CERCA = ROL_TALL + 4
PENDENTS = ("proposada", "corregida")
_COLORS = {"acceptada": "#65dec6", "rebutjada": "#ff9f91", "no_avaluable": "#bdcde0"}
_ETIQUETA = {"proposada": "Pendent", "corregida": "Corregida", "acceptada": "Acceptada",
             "rebutjada": "Rebutjada", "no_avaluable": "No avaluable"}


def _normal(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def _labels(row):
    parts = (row.id_regio or "").split(".")
    side = {"D": "dreta", "E": "esquerra"}.get(parts[-1])
    title = f"{nom_muscul(parts[1])} · {side}" if len(parts) == 3 and side else row.id_regio or "Global"
    text = row.afirmacio or row.detall.split("\n")[0]
    if side and ": " in text:
        text = text.split(": ", 1)[1]
    brief = (text.replace("«csa_max» de ", "Àrea màxima · ")
             .replace("«focus_max_mm2» de ", "Focus més gran · ")
             .replace("«n_focus» de ", "Nombre de focus · ")
             .replace("proporció de l'àrea muscular amb senyal de greix en T1 de ", "Greix T1 · ")
             .replace("volum de ", "Volum · ").replace("cm2", "cm²").rstrip("."))
    return title, brief.replace(",0 focus", " focus")


class _FindingDelegate(QStyledItemDelegate):
    """Dues línies per troballa. El detall conserva sempre l'afirmació sencera."""
    def sizeHint(self, option, index):
        return QSize(100, max(55, option.fontMetrics.height() * 2 + 16))

    def paint(self, painter, opt, index):
        painter.save()
        rect = opt.rect
        painter.setClipRect(rect)
        selected = opt.state & QStyle.StateFlag.State_Selected
        bg = "#195461" if selected else ("#132235" if index.row() % 2 else "#0e1a2a")
        painter.fillRect(rect, QColor(bg))
        title, measure = index.data(ROL_FILA)
        state, k = index.data(ROL_ESTAT), index.data(ROL_TALL)
        right = _ETIQUETA.get(state, state)
        color = _COLORS.get(state, "#ffcb81")
        x, y = rect.x() + 10, rect.y() + 5
        width, h = rect.width() - 20, (rect.height() - 10) // 2
        for line, left, end in ((0, title, right), (1, measure, f"Tall {k+1}" if k is not None else "")):
            font = QFont(opt.font)
            font.setBold(line == 0)
            painter.setFont(font)
            metrics = painter.fontMetrics()
            limit = width - metrics.horizontalAdvance(end) - 8
            flags = Qt.AlignmentFlag.AlignVCenter
            painter.setPen(QColor("#f0f7ff" if line == 0 else "#bfd1e3"))
            painter.drawText(QRect(x, y + line*h, limit, h), flags | Qt.AlignmentFlag.AlignLeft,
                             metrics.elidedText(left, Qt.TextElideMode.ElideRight, limit))
            painter.setPen(QColor(color if line == 0 else "#aac0d7"))
            painter.drawText(QRect(x, y + line*h, width, h), flags | Qt.AlignmentFlag.AlignRight, end)
        painter.restore()


class FindingsPanel(QWidget):
    sliceRequested = Signal(int)
    decisionRequested = Signal(object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.summary = QLabel()
        self.summary.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.progress = QProgressBar()
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Cerca múscul, costat o mesura")
        self.status_filter = QComboBox()
        self.status_filter.addItems(["Totes", "Pendents", "Acceptades", "Rebutjades", "No avaluables"])
        self.status_filter.setAccessibleName("Filtra per estat")
        self.list = QListWidget()
        self.list.setItemDelegate(_FindingDelegate(self.list))
        self.list.setUniformItemSizes(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(self._on_click)
        self.list.itemSelectionChanged.connect(self._selection)
        self.search.textChanged.connect(self._filter)
        self.status_filter.currentIndexChanged.connect(self._filter)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFixedHeight(83)
        self.detail.setAccessibleName("Detall de la troballa")
        self.accept_button = QPushButton("Acceptar")
        self.accept_button.setObjectName("accept")
        self.reject_button = QPushButton("Rebutjar")
        self.reject_button.setObjectName("reject")
        self.na_button = QPushButton("No avaluable…")
        self.pending_button = QPushButton()
        self.pending_button.setToolTip("Selecciona només les propostes pendents que passen els filtres")
        self.pending_button.clicked.connect(self.select_pending)
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.technical = QCheckBox("Detall tècnic")
        self.technical.toggled.connect(self._selection)
        counts = QHBoxLayout()
        counts.addWidget(self.hint, 1)
        counts.addWidget(self.technical)
        row = QHBoxLayout()
        for b, action in ((self.accept_button, "acceptar"), (self.reject_button, "rebutjar"),
                          (self.na_button, "no_avaluable")):
            b.clicked.connect(lambda _, a=action: self._decide(a))
            row.addWidget(b)
        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.status_filter)
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        lay.addWidget(self.summary)
        lay.addWidget(self.progress)
        lay.addLayout(filters)
        lay.addWidget(self.list, 1)
        lay.addWidget(self.detail)
        lay.addLayout(counts)
        lay.addWidget(self.pending_button)
        lay.addLayout(row)
        self.clear()

    def set_rows(self, rows: Sequence[FilaTroballa]) -> None:
        sel = set(self.selected_ids())
        pos = self.list.verticalScrollBar().value()
        with QSignalBlocker(self.list):
            self.list.clear()
            for row in rows:
                it = QListWidgetItem(row.text)
                labels = _labels(row)
                it.setToolTip(row.detall)
                it.setData(ROL_TALL, row.tall_index)
                it.setData(ROL_ID, row.id)
                it.setData(ROL_ESTAT, row.estat)
                it.setData(ROL_FILA, labels)
                it.setData(ROL_CERCA, _normal(" ".join(labels) + " " + row.text))
                self.list.addItem(it)
                it.setSelected(row.id in sel)
        n, pend = len(rows), self.pending_count()
        self.progress.setRange(0, max(1, n))
        self.progress.setValue(n - pend)
        self.summary.setText(f"{n} troballes   ·   {n - pend} revisades" if n else "Sense troballes individuals")
        self._filter()
        self.list.verticalScrollBar().setValue(pos)

    def reset_filters(self):
        self.search.clear()
        self.status_filter.setCurrentIndex(0)

    def _filter(self):
        query = _normal(self.search.text()).split()
        states = ((), PENDENTS, ("acceptada",), ("rebutjada",), ("no_avaluable",))[self.status_filter.currentIndex()]
        visible = pending = 0
        with QSignalBlocker(self.list):
            for i in range(self.list.count()):
                it = self.list.item(i)
                state = it.data(ROL_ESTAT)
                match = (not states or state in states) and all(t in it.data(ROL_CERCA) for t in query)
                if not match:
                    it.setSelected(False)
                it.setHidden(not match)
                visible += int(match)
                pending += int(match and state in PENDENTS)
        self.pending_button.setText(f"Selecciona pendents visibles ({pending})")
        self.pending_button.setEnabled(pending > 0)
        self.visible_count = visible
        self._selection()

    def _selection(self):
        items = [i for i in self.list.selectedItems() if not i.isHidden()]
        for b in (self.accept_button, self.reject_button, self.na_button):
            b.setEnabled(bool(items))
        self.hint.setText(f"Visibles · {self.visible_count}     Selecció · {len(items)}")
        self.technical.setEnabled(len(items) == 1)
        if not self.visible_count:
            text = "Cap coincidència. Canvia els filtres." if self.list.count() else "Les regions de cuixa es revisen a Compartiments."
        elif not items:
            text = "Tria una troballa per veure’n el detall i anar al tall. Amb Ctrl o Maj pots seleccionar més files."
        elif len(items) == 1:
            item = items[0]
            text = item.toolTip()
            if not self.technical.isChecked():
                title, measure = item.data(ROL_FILA)
                state = item.data(ROL_ESTAT)
                k = item.data(ROL_TALL)
                place = f"Tall {k + 1}" if k is not None else "Sense tall associat"
                text = f"{title}\n{measure}\n{place}   ·   {_ETIQUETA.get(state, state)}"
        else:
            text = f"La decisió s’aplicarà a les {len(items)} troballes seleccionades."
        self.detail.setPlainText(text)

    def selected_ids(self):
        return [it.data(ROL_ID) for it in self.list.selectedItems() if not it.isHidden()]

    def select_pending(self):
        with QSignalBlocker(self.list):
            self.list.clearSelection()
            for i in range(self.list.count()):
                it = self.list.item(i)
                it.setSelected(not it.isHidden() and it.data(ROL_ESTAT) in PENDENTS)
        self._selection()
        self.list.setFocus()

    def pending_count(self):
        return sum(self.list.item(i).data(ROL_ESTAT) in PENDENTS for i in range(self.list.count()))

    def _decide(self, decisio):
        ids = self.selected_ids()
        if ids:
            self.decisionRequested.emit(ids, decisio)

    def _on_click(self, it):
        tall = it.data(ROL_TALL)
        if tall is not None and len(self.selected_ids()) <= 1:
            self.sliceRequested.emit(int(tall))

    def clear(self):
        self.technical.setChecked(False)
        self.reset_filters()
        self.set_rows([])
