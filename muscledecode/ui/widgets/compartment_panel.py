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

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QGridLayout, QHBoxLayout, QLabel, QPushButton,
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
COLORS_ESTAT = {"pendent": "#E0A030", "acceptada": "#4CAF6A", "rebutjada": "#E05A4F", "no_avaluable": "#8A939B"}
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
        self.table.setAlternatingRowColors(True)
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
        rev = QHBoxLayout()
        for b in (self.accept_button, self.reject_button, self.na_button, self.reopen_button):
            rev.addWidget(b)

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
        self.report_button.setStyleSheet("QPushButton { background: #378ADD; color: white; font-weight: 600;"
                                         " border-radius: 6px; padding: 5px 14px; }")
        self.report_button.clicked.connect(self.goToReportRequested.emit)
        self.report_button.hide()
        nxt = QHBoxLayout()
        nxt.addWidget(self.next_step, 1)
        nxt.addWidget(self.report_button)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.info)
        lay.addWidget(self.table, 1)
        lay.addWidget(QLabel("Revisió del metge (files seleccionades):"))
        lay.addLayout(rev)
        lay.addWidget(QLabel("Corregir contorns:"))
        lay.addLayout(ed)
        lay.addWidget(self.edit_info)
        lay.addLayout(nxt)
        self._rids: list[str] = []
        self._preview = None
        self.drawing = False
        self.has_draft = False
        self.can_undo = False
        self._update_buttons()

    # --- dades --------------------------------------------------------------------------------
    def set_result(self, preview, statuses: dict[str, str], can_undo: bool = False) -> None:
        sel = set(self.selected())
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
                cells.append(f"{len(region.talls_valids)}/{len(region.talls_seleccionats)} talls")
                cells += [measure_text(region.mesures.get(n), d) for n, d in _MESURES]
            else:
                cells += ["pendent"] * (1 + len(_MESURES))
            cells.append(comparison_text(c2, rid) if c2 is not None and rid.endswith(".D") else "")
            for c, text in enumerate(cells):
                it = QTableWidgetItem(text)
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
            if rid in sel:
                self.table.selectRow(r)
        self.table.resizeColumnsToContents()
        pend_n = sum(1 for rid in self._rids if statuses.get(rid, "pendent") == "pendent")
        done = preview is not None and preview.c2 is not None and self._rids and pend_n == 0
        self.report_button.setVisible(bool(done))
        if preview is None:
            self.next_step.setText("")
        elif done:
            self.next_step.setText("<b>Revisió completa.</b> Ja pots veure i desar l'informe PDF.")
        else:
            self.next_step.setText(f"<b>Pas següent:</b> revisa les {pend_n} regions pendents. Clica una fila per "
                                   "veure-la al visor; selecciona-les i prem «Acceptar», «Rebutjar» o "
                                   "«No avaluable». Si un contorn no és bo, corregeix-lo abans d'acceptar.")
        if preview is None:
            self.info.setText("Segmenta les cuixes per veure les mesures per compartiment.")
        elif preview.c2_error:
            self.info.setText(preview.c2_error + " · Els contorns es poden revisar igualment.")
        else:
            pend = sum(1 for rid in self._rids if statuses.get(rid, "pendent") == "pendent")
            self.info.setText(f"Proposta per revisar · versió {preview.versio} dels contorns · "
                              f"{pend} regions pendents de revisar" if pend else
                              f"Versió {preview.versio} dels contorns · totes les regions revisades")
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
        self.edit_info.setText(text)
        self._update_buttons()

    def clear(self) -> None:
        self.set_result(None, {})
        self.set_drawing(False)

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
        n = len(self.selected())
        ready = self._preview is not None
        for b in (self.accept_button, self.reject_button, self.na_button, self.reopen_button):
            b.setEnabled(ready and n > 0 and not self.drawing)
        self.draw_button.setEnabled(ready and n == 1 and not self.drawing)
        self.delete_button.setEnabled(ready and n == 1 and not self.drawing)
        self.apply_button.setEnabled(self.drawing and self.has_draft)
        self.cancel_button.setEnabled(self.drawing)
        self.undo_button.setEnabled(ready and self.can_undo and not self.drawing)


__all__ = ["CompartmentPanel", "COLUMNES", "comparison_text", "evidence_slice", "measure_text", "region_label"]
