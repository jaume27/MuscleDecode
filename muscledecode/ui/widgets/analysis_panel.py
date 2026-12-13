"""Anàlisi en quatre vistes. El registre original continua disponible per copiar."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QHBoxLayout, QHeaderView, QLabel,
                               QPlainTextEdit, QPushButton, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

NOMS = {
    "fusio_T1": "Fusió de les sèries T1", "segmentacio": "Contorns musculars",
    "qc": "Qualitat de la imatge", "n4": "Correcció N4", "intensitat_relativa": "Intensitat relativa",
    "observacions": "Mesures per regió", "escales": "Graus", "fingerprint": "Empremta muscular",
    "signes": "Signes", "troballes": "Troballes", "localitzacio_cuixa": "Interval de cuixa",
    "compartiments": "Compartiments", "series_repetides": "Sèries repetides",
    "gruix_tall": "Gruix del tall", "grau_t1": "Grau T1", "grau_atrofia": "Grau d’atròfia",
    "pdff": "PDFF", "dti": "DTI", "biaix_n4": "Biaix N4", "regio_per_bloc": "Regió per bloc",
}
ESTATS = {"fet": "Fet", "pendent": "Pendent", "error": "Error", "completa": "Completa",
          "parcial": "Parcial", "aturada": "Aturada"}
COLORS = {"Fet": "#68e2cb", "Disponible": "#68e2cb", "Pendent": "#ffca7b",
          "Avís": "#ffca7b", "Error": "#ff938c", "No avaluat": "#c0cfe2", "No disponible": "#c0cfe2"}


def _nom(value):
    return NOMS.get(value, str(value).replace("_", " ").capitalize())


class AnalysisPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: 600; font-size: 16px;")
        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.setTextFormat(Qt.TextFormat.PlainText)
        self.warning.setStyleSheet("color: #ffce8b; background: #362d26; padding: 7px; border-radius: 6px;")
        self.pages = QStackedWidget()
        self.tabs = QButtonGroup(self)
        self.buttons = []
        nav = QHBoxLayout()
        nav.setSpacing(4)
        for i, caption in enumerate(("Procés", "Avisos", "Mesures", "Registre")):
            button = QPushButton(caption)
            button.setCheckable(True)
            button.setObjectName("section")
            self.tabs.addButton(button, i)
            nav.addWidget(button, 1)
            self.buttons.append(button)
        self.tabs.idClicked.connect(self._select)
        self.table = QTableWidget(0, 2)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.currentCellChanged.connect(self._detail)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.table, 1)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFixedHeight(82)
        self.detail.setAccessibleName("Detall de la fila seleccionada")
        layout.addWidget(self.detail)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.pages.addWidget(body)
        self.pages.addWidget(self.log)
        outer = QVBoxLayout(self)
        outer.addWidget(self.title)
        outer.addWidget(self.warning)
        outer.addLayout(nav)
        outer.addWidget(self.pages)
        self.clear()

    def _select(self, i):
        self.buttons[i].setChecked(True)
        self.pages.setCurrentIndex(int(i == 3))
        if i == 3:
            return
        self.table.setRowCount(0)
        self.table.setHorizontalHeaderLabels([("Etapa", "Comprovació", "Mesura")[i], "Estat"])
        self.rows = self.groups[i]
        self.table.setRowCount(len(self.rows))
        for r, (label, state, detail) in enumerate(self.rows):
            for col, value in enumerate((label, state)):
                item = QTableWidgetItem(value)
                item.setToolTip(detail or label)
                if col:
                    item.setForeground(QColor(COLORS.get(state, "#dce8f4")))
                self.table.setItem(r, col, item)
        if self.rows:
            row = next((r for r, (_, state, _) in enumerate(self.rows) if state == "Error"), None)
            if row is None:
                row = next((r for r, (_, state, _) in enumerate(self.rows) if state == "Pendent"), 0)
            self.table.setCurrentCell(row, 0)
            self._detail(row)
        else:
            self.detail.setPlainText(("Sense passos registrats.", "Sense avisos registrats.",
                                      "No hi ha dades de qualitat disponibles.")[i])

    def _detail(self, row, *_):
        if 0 <= row < len(self.rows):
            label, state, detail = self.rows[row]
            self.detail.setPlainText(f"{label} · {state}" + (f"\n{detail}" if detail else ""))

    def set_notice(self, text):
        self.warning.setText(text)
        self.warning.setVisible(bool(text))
        if text:
            self.log.setPlainText(text + "\n\n" + self.log.toPlainText())

    def set_session(self, s, log):
        self.log.setPlainText(log)
        self.set_notice("")
        result = s.resultat or {}
        state = result.get("estat", "")
        self.title.setText("Anàlisi · " + ESTATS.get(state, _nom(state)) if state else "Sèries de l’estudi")
        steps = [(_nom(t["pas"]), ESTATS.get(t["estat"], _nom(t["estat"])), t.get("detall", ""))
                 for t in s.analisi if t["estat"] != "en_curs"]
        if not result:
            steps = [(name, vol.series.sequence.value, f"{vol.series.n_talls} talls")
                     for name, vol in sorted(s.volumes.items())]
        def issue(code, scope, effect=""):
            label = _nom(code)
            scope = str(scope).replace("serie_", "Sèrie ")
            if scope:
                label += f" · {scope}"
            return label, "Avís", effect

        alerts = [issue(i.codi, i.abast) for i in s.incidencies_lectura]
        capabilities = []
        if s.qc is not None:
            alerts.extend(issue(i["tipus"], i["abast"], i["efecte"]) for i in s.qc.incidencies)
            for item in s.qc.no_avaluat:
                if isinstance(item, dict):
                    alerts.append((_nom(item.get("comprovacio", "Comprovació")), "No avaluat", item.get("motiu")))
                else:
                    alerts.append(("Comprovació", "No avaluat", str(item)))
            capabilities = [(_nom(key), "Disponible" if val else "No disponible", "Segons el control de qualitat.")
                            for key, val in s.qc.capacitats.items()]
        if getattr(s, "compartiments", None) is not None:
            steps = [(label, state, "Sense contorns individuals. Revisa les regions a Compartiments."
                      if label == "Contorns musculars" and state == "Pendent" else detail)
                     for label, state, detail in steps]
        self.groups = (steps, alerts, capabilities)
        self.buttons[1].setText(f"Avisos ({len(alerts)})")
        self._select(0)

    def toPlainText(self):
        return self.log.toPlainText()

    def setPlainText(self, text):
        self.clear()
        self.title.setText("Incidència")
        self.log.setPlainText(text)
        self._select(3)

    def clear(self):
        self.groups = ([], [], [])
        self.title.setText("Anàlisi")
        self.warning.hide()
        self.warning.clear()
        self.log.clear()
        self.buttons[1].setText("Avisos")
        self._select(0)
