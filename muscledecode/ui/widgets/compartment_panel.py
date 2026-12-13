"""Panell «Compartiments» (JO-11, JO-13 i JO-14).

- **Taula C2** (JO-13): sis regions, revisió, cobertura, àrea màxima i mitjana, volum de l'interval,
  greix T1 i comparació D/E. Cada cel·la diu l'estat en text (no només amb color): un zero mesurat
  es veu «0,0», una dada pendent «pendent» i una no avaluable «n/a» amb el motiu al costat.
  Clicar una fila porta al tall d'evidència (el de l'àrea màxima o el primer vàlid).
- **Revisió** (JO-14): acceptar, rebutjar, marcar no avaluable o reobrir les regions seleccionades.
- **Editor** (JO-11): dibuixar el contorn de la regió seleccionada al tall actual, aplicar, cancel·lar,
  esborrar-lo del tall (amb confirmació a qui escolta el senyal) i desfer l'última correcció.
"""
from __future__ import annotations

from html import escape
from typing import Optional

from PySide6.QtCore import Qt, Signal, QSignalBlocker
from PySide6.QtWidgets import (QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QTextEdit,
                               QPushButton, QTabWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from muscledecode.ui.widgets.display import _coma

COLUMNES = ("Regió", "Revisió", "Cobertura", "Àrea màx.\nmm²", "Àrea mitj.\nmm²", "Volum\ncm³",
            "Greix T1\n%", "Dreta − esquerra")
AJUDA_COLUMNES = (
    "Compartiment i costat del pacient",
    "Decisió del metge sobre aquesta versió dels contorns",
    "Talls amb mesura vàlida / talls de l'interval de cuixa",
    "Àrea més gran d'un tall (mm²)",
    "Mitjana de les àrees dels talls vàlids (mm²)",
    "Volum de l'interval (cm³): només si l'interval és continu i complet",
    "Proporció de l'àrea amb senyal de greix en T1 (%). No és PDFF",
    "Diferència entre la dreta i l'esquerra del mateix compartiment (volum i greix)",
)
COLORS_ESTAT = {"pendent": "#ffca7b", "acceptada": "#68e2cb", "rebutjada": "#ff9f91", "no_avaluable": "#c0cfe2"}
_MESURES = (("area_maxima", 1), ("area_mitjana", 1), ("volum_interval", 2), ("greix_t1", 1))
_ESTATS = {"pendent": "pendent", "acceptada": "acceptada", "rebutjada": "rebutjada",
           "no_avaluable": "no avaluable"}
MOTIUS = {
    "SENSE_CONTORN": "talls sense contorn", "SENSE_FONS": "sense fons", "SENSE_GREIX_SUBCUTANI": "sense greix subcutani",
    "CONTRAST_INVALID": "contrast insuficient", "FORA_INTERVAL": "fora de l'interval",
    "EXCLUSIO_QC": "exclòs pel QC", "VOLUM_NO_PERMES": "interval no continu", "COSTAT_ABSENT": "costat absent",
}


def region_label(rid: str) -> str:
    """``cuixa.compartiment_anterior.D`` → ``Anterior · dreta``."""
    parts = rid.split(".")
    comp = parts[1].replace("compartiment_", "") if len(parts) > 1 else rid
    side = {"D": "dreta", "E": "esquerra"}.get(parts[-1], parts[-1])
    return f"{comp.capitalize()} · {side}"


def _motiu(code: Optional[str]) -> str:
    if not code:
        return ""
    return MOTIUS.get(code, code.lower().replace("_", " "))


def measure_text(m, decimals: int = 1) -> str:
    """Text d'una mesura C2 que es llegeix sense color."""
    if m is None:
        return "pendent"
    estat = getattr(m.estat, "value", m.estat)
    if m.valor is not None and estat == "avaluable":
        return f"{_coma(float(m.valor), decimals)}"
    if estat in ("pendent",):
        return "pendent"
    return f"n/a ({_motiu(m.motiu)})" if m.motiu else "n/a"


def comparison_text(c2, rid: str) -> str:
    comp = rid.split(".")[1].replace("compartiment_", "") if "." in rid else rid
    out = []
    for nom, curt in (("volum_interval", "vol"), ("greix_t1", "greix")):
        try:
            c = c2.comparison(comp, nom)
        except (KeyError, ValueError, AttributeError):
            c = None
        if c is not None:
            out.append(f"{curt} {measure_text(c)}")
    return " · ".join(out) or "—"


def evidence_slice(region) -> Optional[int]:
    """Tall (índex 0) on mirar una regió: el de l'àrea màxima o el primer vàlid."""
    m = region.mesures.get("tall_area_maxima") if region is not None else None
    if m is not None and m.valor is not None:
        return int(m.valor)
    return region.talls_valids[0] if region is not None and region.talls_valids else None


class CompartmentPanel(QWidget):
    regionActivated = Signal(str, object)     # id_regio, tall (o None)
    decideRequested = Signal(object, str)     # ids, decisió
    reopenRequested = Signal(object)
    drawRequested = Signal(str)
    applyRequested = Signal()
    cancelRequested = Signal()
    deleteRequested = Signal(str)
    undoRequested = Signal()
    goToReportRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.info = QLabel("Segmenta les cuixes per veure les mesures per compartiment.")
        self.info.setWordWrap(True)
        self.table = QTableWidget(0, len(COLUMNES))
        self.table.setHorizontalHeaderLabels(list(COLUMNES))
        for c, tip in enumerate(AJUDA_COLUMNES):
            self.table.horizontalHeaderItem(c).setToolTip(tip)
        self.info.setStyleSheet("font-weight: 600; font-size: 14px;")
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setDefaultSectionSize(29)
        self.table.setMinimumHeight(124)
        # La taula principal sempre cap al lateral. El detall de la fila inclou
        # àrees, volum, motius de no avaluabilitat i comparació bilateral.
        for c in (3, 4, 5, 7):
            self.table.hideColumn(c)
        self.table.horizontalHeaderItem(2).setText("Talls")
        self.table.horizontalHeaderItem(6).setText("T1 (%)")
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(6, 65)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.cellClicked.connect(lambda r, _c: self._activate(r))
        self.table.itemSelectionChanged.connect(self._update_buttons)

        self.accept_button = QPushButton("Acceptar")
        self.reject_button = QPushButton("Rebutjar")
        self.na_button = QPushButton("No avaluable")
        self.reopen_button = QPushButton("Reobrir")
        self.accept_button.clicked.connect(lambda: self._decide("acceptada"))
        self.reject_button.clicked.connect(lambda: self._decide("rebutjada"))
        self.na_button.clicked.connect(lambda: self._decide("no_avaluable"))
        self.reopen_button.clicked.connect(lambda: self.reopenRequested.emit(self.selected()))
        self.accept_button.setObjectName("accept")
        self.reject_button.setObjectName("reject")
        rev = QGridLayout()
        for i, b in enumerate((self.accept_button, self.reject_button, self.na_button, self.reopen_button)):
            rev.addWidget(b, i // 2, i % 2)

        self.draw_button = QPushButton("Dibuixar contorn")
        self.draw_button.setToolTip("Clica els punts del contorn de la regió seleccionada al tall actual; "
                                    "doble clic o botó dret per tancar-lo")
        self.apply_button = QPushButton("Aplicar")
        self.cancel_button = QPushButton("Cancel·lar")
        self.delete_button = QPushButton("Esborrar del tall")
        self.undo_button = QPushButton("Desfer")
        self.draw_button.clicked.connect(lambda: self._with_region(self.drawRequested))
        self.apply_button.clicked.connect(self.applyRequested.emit)
        self.cancel_button.clicked.connect(self.cancelRequested.emit)
        self.delete_button.clicked.connect(lambda: self._with_region(self.deleteRequested))
        self.undo_button.clicked.connect(self.undoRequested.emit)
        ed = QGridLayout()
        for i, b in enumerate((self.draw_button, self.apply_button, self.cancel_button,
                               self.delete_button, self.undo_button)):
            ed.addWidget(b, i // 3, i % 3)
        self.edit_info = QLabel("")
        self.edit_info.setWordWrap(True)
        self.next_step = QLabel("")
        self.next_step.setWordWrap(True)
        self.report_button = QPushButton("Anar a l'informe")
        self.report_button.setObjectName("accept")
        self.report_button.clicked.connect(self.goToReportRequested.emit)
        self.report_button.hide()
        nxt = QHBoxLayout()
        nxt.addWidget(self.next_step, 1)
        nxt.addWidget(self.report_button)

        self.sections = QTabWidget()
        review = QWidget()
        rl = QVBoxLayout(review)
        self.selection = QLabel()
        self.selection.setObjectName("muted")
        self.selection.setWordWrap(True)
        rl.addWidget(self.selection)
        rl.addLayout(rev)
        rl.addStretch()
        self.sections.addTab(review, "Revisió")
        self.details = QTextEdit()
        self.details.setReadOnly(True)
        self.details.setMinimumHeight(110)
        self.sections.addTab(self.details, "Mesures")
        editor = QWidget()
        el = QVBoxLayout(editor)
        el.addLayout(ed)
        el.addWidget(self.edit_info)
        el.addStretch()
        self.sections.addTab(editor, "Contorns")
        lay = QVBoxLayout(self)
        lay.addWidget(self.info)
        lay.addWidget(self.table, 3)
        lay.addWidget(self.sections, 2)
        lay.addLayout(nxt)
        self._values = {}
        self._rids: list[str] = []
        self._preview = None
        self.drawing = False
        self.has_draft = False
        self.can_undo = False
        self.clear()

    # --- dades --------------------------------------------------------------------------------
    def set_result(self, preview, statuses: dict[str, str], can_undo: bool = False) -> None:
        sel = set(self.selected())
        self._values.clear()
        self.table.clearSelection()
        self._preview, self.can_undo = preview, can_undo
        self._rids = sorted(preview.masks) if preview else []
        self.table.setRowCount(len(self._rids))
        c2 = preview.c2.c2 if preview is not None and preview.c2 is not None else None
        for r, rid in enumerate(self._rids):
            region = None
            if c2 is not None:
                try:
                    region = c2.region(rid)
                except (KeyError, ValueError):
                    region = None
            cells = [region_label(rid), _ESTATS.get(statuses.get(rid, "pendent"), statuses.get(rid, ""))]
            if region is not None:
                cells.append(f"{len(region.talls_valids)}/{len(region.talls_seleccionats)}")
                cells += [measure_text(region.mesures.get(n), d) for n, d in _MESURES]
            else:
                cells += ["pendent"] * (1 + len(_MESURES))
            cells.append(comparison_text(c2, rid) if c2 is not None and rid.endswith(".D") else "")
            self._values[rid] = cells
            for c, text in enumerate(cells):
                it = QTableWidgetItem("n/a" if c == 6 and text.startswith("n/a") else text)
                it.setToolTip(text)
                it.setData(Qt.ItemDataRole.UserRole, rid)
                if c == 1:
                    st = statuses.get(rid, "pendent")
                    from PySide6.QtGui import QBrush, QColor
                    it.setForeground(QBrush(QColor(COLORS_ESTAT.get(st, "#c0c6cc"))))
                    f = it.font()
                    f.setBold(st == "pendent")
                    it.setFont(f)
                if text.startswith("n/a"):
                    it.setToolTip("No avaluable: " + text[5:-1] if "(" in text else "No avaluable")
                self.table.setItem(r, c, it)
        with QSignalBlocker(self.table):
            for r, rid in enumerate(self._rids):
                if rid in sel:
                    for col in range(len(COLUMNES)):
                        self.table.item(r, col).setSelected(True)
        self.table.setVisible(bool(self._rids))
        self.sections.setVisible(bool(self._rids))
        pend_n = sum(1 for rid in self._rids if statuses.get(rid, "pendent") == "pendent")
        done = preview is not None and preview.c2 is not None and self._rids and pend_n == 0
        self.report_button.setVisible(bool(done))
        if preview is None:
            self.next_step.setText("")
        elif done:
            self.next_step.setText("Revisió completa")
        else:
            self.next_step.setText("Revisa els contorns abans de validar cada regió.")
        if preview is None:
            self.info.setText("Sense mesures per compartiment. Aquesta vista s’utilitza quan falten contorns musculars individuals.")
        elif preview.c2_error:
            self.info.setText(preview.c2_error + " · Els contorns es poden revisar igualment.")
        else:
            self.info.setText(f"Cuixa   ·   Versió {preview.versio}   ·   {pend_n} de {len(self._rids)} per revisar")
        self._update_buttons()

    def selected(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self._rids[r] for r in rows if r < len(self._rids)]

    def select_region(self, rid: str) -> None:
        if rid in self._rids:
            self.table.selectRow(self._rids.index(rid))

    def select_pending(self, statuses: dict[str, str]) -> None:
        self.table.clearSelection()
        for r, rid in enumerate(self._rids):
            if statuses.get(rid, "pendent") == "pendent":
                self.table.selectRow(r)
                break

    def set_drawing(self, drawing: bool, has_draft: bool = False, text: str = "") -> None:
        self.drawing, self.has_draft = drawing, has_draft
        if drawing or text:
            self.sections.setCurrentIndex(2)
        self.table.setEnabled(not drawing)
        self.sections.setTabEnabled(0, not drawing)
        self.edit_info.setText(text)
        self._update_buttons()

    def clear(self) -> None:
        self.set_result(None, {})
        self.set_drawing(False)
        self.sections.setCurrentIndex(0)

    # --- intern -------------------------------------------------------------------------------
    def _activate(self, row: int) -> None:
        if not 0 <= row < len(self._rids):
            return
        rid = self._rids[row]
        region = None
        if self._preview is not None and self._preview.c2 is not None:
            try:
                region = self._preview.c2.c2.region(rid)
            except (KeyError, ValueError):
                region = None
        self.regionActivated.emit(rid, evidence_slice(region))

    def _decide(self, decisio: str) -> None:
        ids = self.selected()
        if ids:
            self.decideRequested.emit(ids, decisio)

    def _with_region(self, signal) -> None:
        ids = self.selected()
        if len(ids) == 1:
            signal.emit(ids[0])

    def _update_buttons(self) -> None:
        ids = self.selected()
        n = len(ids)
        if n == 1 and ids[0] in self._values:
            rid = ids[0]
            vals = self._values[rid]
            self.selection.setText(vals[0] + "   ·   " + vals[1])
            diff = self._values.get(rid[:-1] + "D", vals)[7] or "—"
            rows = ((vals[0], vals[2] + " talls"), ("Àrea màxima (mm²)", vals[3]),
                    ("Àrea mitjana (mm²)", vals[4]), ("Volum (cm³)", vals[5]),
                    ("Greix T1 (%)", vals[6]), ("Dreta − esquerra", diff))
            self.details.setHtml('<table width="100%" cellspacing="2">' + "".join(
                f'<tr><td width="45%" style="color:#acc3d8">{escape(label)}</td>'
                f'<td style="color:#f0f7ff">{escape(value)}</td></tr>' for label, value in rows
            ) + '</table>')
        else:
            self.selection.setText(f"{n} regions seleccionades" if n else "Selecciona una o més regions a la taula.")
            self.details.setPlainText("Selecciona una sola regió per consultar les mesures i la diferència entre costats.")
        if not self.drawing and not self.edit_info.text():
            self.edit_info.setText("Tria una regió i el tall a corregir.")
        ready = self._preview is not None
        for b in (self.accept_button, self.reject_button, self.na_button, self.reopen_button):
            b.setEnabled(ready and n > 0 and not self.drawing)
        self.draw_button.setEnabled(ready and n == 1 and not self.drawing)
        self.delete_button.setEnabled(ready and n == 1 and not self.drawing)
        self.apply_button.setEnabled(self.drawing and self.has_draft)
        self.cancel_button.setEnabled(self.drawing)
        self.undo_button.setEnabled(ready and self.can_undo and not self.drawing)


__all__ = ["CompartmentPanel", "COLUMNES", "comparison_text", "evidence_slice", "measure_text", "region_label"]
