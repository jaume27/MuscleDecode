"""Pantalla «Estudi» (interfície simple): el resultat de l'anàlisi d'un pacient d'una ullada.

    [ Pacient pacient_01 · estat ]                               [ Nou pacient ] [ Mode expert ]
    ┌ imatge: músculs / heatmap de greix ┐┌ taula per múscul: greix D, E, D−E, grau, volum ┐
    │                                     ││                                                │
    │                                     │├ gràfica: % de greix per tall, dreta i esquerra ┤
    └─────────────────────────────────────┘└────────────────────────────────────────────────┘
    [ què falta / informe desat ]                  [ ✓ Validar i descarregar l'informe PDF ]

La vista només pinta el que li passen (``set_study``); les accions surten com a senyals.
"""
from __future__ import annotations

from typing import Optional

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QRadioButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from muscledecode.ui.theme import mark
from muscledecode.ui.widgets.display import heat_rgb
from muscledecode.ui.widgets.slice_viewer import SliceViewer

COLUMNES = ("Múscul", "Greix D", "Greix E", "D − E", "Grau D", "Grau E", "Volum D", "Volum E")
AJUDA = (
    "Múscul o compartiment de la cuixa",
    "Proporció de l'àrea del múscul amb senyal de greix en T1, cuixa dreta (%). No és PDFF.",
    "El mateix a la cuixa esquerra (%)",
    "Diferència dreta − esquerra en punts percentuals",
    "Grau Mercuri-equivalent derivat del % de greix (0–5). n/a: fora dels llindars calibrats",
    "Grau Mercuri-equivalent, cuixa esquerra",
    "Volum del múscul a l'interval analitzat (cm³)",
    "Volum del múscul a l'interval analitzat, cuixa esquerra (cm³)",
)
COLOR_D, COLOR_E = "#4C9BE8", "#F0A33C"
# Codis de motiu de grau → text per al metge (la resta es mostra tal qual)
MOTIUS_GRAU = {
    "LLINDAR_NO_CALIBRAT": "el % de greix queda fora del tram calibrat de l'escala",
    "DISTRIBUCIO_UNIMODAL": "no es distingeixen bé múscul i greix en aquest múscul",
    "QC_ARTEFACTE": "la qualitat de la imatge no ho permet",
}
NOTA_GRAU = "Grau n/a · Sense mesura o fora del tram calibrat. Passa el cursor per veure’n el motiu."


def _gradient_css() -> str:
    stops = ", ".join(f"stop:{t:.2f} rgb({int(r)},{int(g)},{int(b)})"
                      for t, (r, g, b) in zip(np.linspace(0, 1, 5), heat_rgb(np.linspace(0, 1, 5))))
    return f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {stops}); border-radius: 3px;"


def _coma(x: float, dec: int = 1) -> str:
    return f"{x:.{dec}f}".replace(".", ",")


def _fat_brush(pct: Optional[float]) -> Optional[QBrush]:
    if pct is None:
        return None
    r, g, b = (int(c) for c in heat_rgb(np.array([pct / 100.0]))[0])
    return QBrush(QColor(r, g, b, 78))


class StudyView(QWidget):
    downloadRequested = Signal()
    newPatientRequested = Signal()
    expertRequested = Signal()
    openSavedRequested = Signal()
    thighMarkRequested = Signal(int)        # 0 = inici de la cuixa, 1 = final (al tall que es veu)
    thighMeasureRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.title = QLabel("")
        self.title.setStyleSheet("font-size: 20px; font-weight: 600;")
        self.subtitle = QLabel("")
        self.subtitle.setWordWrap(True)
        self.subtitle.setStyleSheet("color: palette(mid); font-size: 13px;")
        self.new_button = QPushButton("Nou pacient")
        self.new_button.clicked.connect(self.newPatientRequested.emit)
        self.expert_button = QPushButton("Mode expert")
        self.expert_button.setToolTip("Visor complet, edició de contorns, troballes una a una i graus experts")
        self.expert_button.clicked.connect(self.expertRequested.emit)
        head = QHBoxLayout()
        tl = QVBoxLayout()
        tl.addWidget(self.title)
        tl.addWidget(self.subtitle)
        logo = QLabel()
        logo.setPixmap(mark(37))
        head.addWidget(logo)
        head.addSpacing(6)
        head.addLayout(tl, 1)
        head.addWidget(self.new_button, 0, Qt.AlignmentFlag.AlignTop)
        head.addWidget(self.expert_button, 0, Qt.AlignmentFlag.AlignTop)

        # --- imatge -------------------------------------------------------------------------------
        self.viewer = SliceViewer()
        self.viewer.set_tool("wl")
        self.viewer.info.hide()                  # el tall ja surt a la cantonada de la imatge
        self.mode_muscles = QRadioButton("Músculs")
        self.mode_heat = QRadioButton("Mapa de greix")
        for mode in (self.mode_muscles, self.mode_heat):
            mode.setStyleSheet("""
                QRadioButton { background: #1b3047; padding: 6px 12px; border-radius: 6px; color: #b7cddd; }
                QRadioButton::indicator { width: 0; height: 0; }
                QRadioButton:checked { background: #174850; color: #8dffed; font-weight: 600; }
                QRadioButton:hover { background: #255263; }
                QRadioButton:disabled { color: #7f91a4; }
            """)
        self.mode_muscles.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.mode_muscles)
        grp.addButton(self.mode_heat)
        self.mode_heat.toggled.connect(lambda _on: self._apply_mode())
        # Escala contínua de la probabilitat de greix de cada vòxel (no és un judici clínic)
        self.legend = QWidget()
        lg = QHBoxLayout(self.legend)
        lg.setContentsMargins(0, 0, 0, 0)
        bar = QLabel("")
        bar.setFixedSize(84, 9)
        bar.setStyleSheet(_gradient_css())
        lg.addWidget(QLabel("P(greix)   0"))
        lg.addWidget(bar)
        lg.addWidget(QLabel("1"))
        self.legend.setToolTip("Probabilitat de greix de cada vòxel de múscul segons el model de mescla (GMM) en T1")
        self.legend.setVisible(False)
        modes = QHBoxLayout()
        modes.setSpacing(5)
        modes.addWidget(self.mode_muscles)
        modes.addWidget(self.mode_heat)
        modes.addSpacing(12)
        modes.addWidget(self.legend)
        modes.addStretch(1)
        self.reset = QPushButton("Vista inicial")
        self.reset.setToolTip("Restaura el zoom, el contrast i tots els contorns")
        self.reset.clicked.connect(self._reset_view)
        modes.addWidget(self.reset)
        hint = QLabel("Roda · tall      Ctrl + roda · zoom      Botó dret · contrast")
        hint.setObjectName("muted")
        # Marcar la cuixa (quan no hi ha contorns per múscul): inici, final i «Mesurar la cuixa»
        self.thigh_bar = QWidget()
        self.thigh_bar.setObjectName("thigh")
        self.thigh_bar.setStyleSheet("#thigh { border: 1px solid #396880; border-radius: 8px; }")
        tb = QVBoxLayout(self.thigh_bar)
        self.thigh_text = QLabel("")
        self.thigh_text.setWordWrap(True)
        self.first_button = QPushButton("Aquí comença la cuixa")
        self.first_button.setToolTip("Ves amb la roda del ratolí al primer tall de cuixa (sota el maluc) i prem")
        self.last_button = QPushButton("Aquí acaba la cuixa")
        self.last_button.setToolTip("Ves a l'últim tall de cuixa (sobre el genoll) i prem")
        self.measure_button = QPushButton("Mesurar la cuixa")
        self.measure_button.setStyleSheet("QPushButton { font-weight: 600; }")
        self.first_button.clicked.connect(lambda: self.thighMarkRequested.emit(0))
        self.last_button.clicked.connect(lambda: self.thighMarkRequested.emit(1))
        self.measure_button.clicked.connect(self.thighMeasureRequested.emit)
        trow = QHBoxLayout()
        trow.addWidget(self.first_button)
        trow.addWidget(self.last_button)
        trow.addStretch(1)
        trow.addWidget(self.measure_button)
        tb.addWidget(self.thigh_text)
        tb.addLayout(trow)
        self.thigh_bar.hide()
        left = QFrame()
        left.setObjectName("panel")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(12, 12, 12, 12)
        ll.addLayout(modes)
        ll.addWidget(self.viewer, 1)
        ll.addWidget(hint)
        ll.addWidget(self.thigh_bar)

        # --- taula i gràfica ---------------------------------------------------------------------
        self.table_title = QLabel("Resultats per múscul")
        self.table_title.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.table = QTableWidget(0, len(COLUMNES))
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(29)
        self.table.setHorizontalHeaderLabels(list(COLUMNES))
        for c, tip in enumerate(AJUDA):
            self.table.horizontalHeaderItem(c).setToolTip(tip)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._row_selected)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.grade_note = QLabel(NOTA_GRAU)
        self.grade_note.setWordWrap(True)
        self.grade_note.setStyleSheet("color: palette(mid); font-size: 12px;")
        self.grade_note.hide()
        self.plot = pg.PlotWidget()
        fons = QColor("#121f31")
        text = QColor("#abc0d6")
        self.plot.setBackground(fons)
        for ax in ("left", "bottom"):
            self.plot.getAxis(ax).setPen(pg.mkPen(text))
            self.plot.getAxis(ax).setTextPen(pg.mkPen(text))
        self.plot.setMinimumHeight(132)
        self.plot.hideButtons()
        self.plot.setMenuEnabled(False)
        self.plot.setLabel("left", "% greix")
        self.plot.getAxis("bottom").setStyle(autoExpandTextSpace=False)
        self.plot.getAxis("bottom").enableAutoSIPrefix(False)
        self.plot.showGrid(x=False, y=True, alpha=0.2)
        self.plot.setYRange(0, 100, padding=0.02)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.setToolTip("Clica un punt per anar a aquell tall")
        # Línia del tall que es veu a la imatge; clicar la gràfica hi salta
        self.slice_line = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen(text, width=1, style=Qt.PenStyle.DashLine))
        self.plot.scene().sigMouseClicked.connect(self._plot_clicked)
        self.viewer.sliceChanged.connect(self._mark_slice)
        self._talls: np.ndarray = np.array([], dtype=int)
        right = QFrame()
        right.setObjectName("panel")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(14, 12, 14, 10)
        self.all_rows = QPushButton("Mostra-ho tot")
        self.all_rows.setToolTip("Torna a mostrar totes les regions de la imatge")
        self.all_rows.clicked.connect(self.table.clearSelection)
        self.all_rows.setEnabled(False)
        row = QHBoxLayout()
        row.addWidget(self.table_title, 1)
        row.addWidget(self.all_rows)
        rl.addLayout(row)
        rl.addWidget(self.table, 3)
        rl.addWidget(self.grade_note)
        self.summary.setStyleSheet("color: #cfdfed; font-weight: 600;")
        rl.addWidget(self.summary)
        self.plot_title = QLabel("Greix T1 per tall")
        self.plot_title.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.readout = QLabel()
        self.readout.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        chart = QHBoxLayout()
        chart.addWidget(self.plot_title)
        chart.addWidget(self.readout, 1)
        rl.addLayout(chart)
        rl.addWidget(self.plot, 2)

        split = QSplitter()
        split.setHandleWidth(10)
        split.setChildrenCollapsible(False)
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([660, 720])

        # --- informe -----------------------------------------------------------------------------
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("font-size: 13px;")
        self.open_button = QPushButton("Obrir el PDF")
        self.open_button.clicked.connect(self.openSavedRequested.emit)
        self.open_button.hide()
        self.download_button = QPushButton("Valida i desa el PDF")
        self.download_button.setObjectName("primary")
        self.download_button.setMinimumHeight(42)
        self.download_button.clicked.connect(self.downloadRequested.emit)
        # Cal confirmar la revisió abans de validar: el botó no accepta res sense aquesta marca
        self.reviewed_check = QCheckBox("He revisat la imatge i els contorns tall a tall")
        self.reviewed_check.setStyleSheet("QCheckBox { spacing: 8px; padding: 6px; border: 1px solid #405971;"
                                         " border-radius: 6px; background: #192d41; }"
                                         "QCheckBox:checked { border-color: #42cfbf; }")
        self.reviewed_check.setToolTip("Passa pels talls amb la roda del ratolí i clica cada múscul de la taula")
        self.reviewed_check.toggled.connect(lambda _on: self._update_download())
        self.reviewed_check.hide()
        self._can_download = False
        foot = QHBoxLayout()
        foot.addWidget(self.status, 1)
        foot.addWidget(self.reviewed_check)
        foot.addWidget(self.open_button)
        foot.addWidget(self.download_button)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 9)
        lay.setSpacing(10)
        lay.addLayout(head)
        lay.addWidget(split, 1)
        lay.addLayout(foot)
        self._masks: dict = {}
        self._heat = None
        self._rows: list = []
        self._pair: dict[int, list[str]] = {}

    # --- dades --------------------------------------------------------------------------------------
    def set_study(self, *, title: str, subtitle: str, volume, masks: dict, heat, resum, perfil) -> None:
        self.title.setText(title)
        self.subtitle.setText(subtitle)
        comp = resum is not None and resum.ruta == "compartiments"
        self.table_title.setText("Resultats per compartiment" if comp else "Resultats per múscul")
        self.table.horizontalHeaderItem(0).setText("Compartiment" if comp else "Múscul")
        self.mode_muscles.setText("Compartiments" if comp else "Músculs")
        self.reviewed_check.setChecked(False)
        self._masks = {k: np.asarray(m.data, bool) for k, m in masks.items()}
        self._heat = heat
        if volume is not None:
            self.viewer.set_volume(volume.data, volume.geometry.affine_ras, title="", pseudonim="")
            self.viewer.set_masks(self._masks)
            k = self._best_slice(list(self._masks))
            if k is not None:
                self.viewer.set_slice(k)
        else:
            self.viewer.clear()
        self.mode_heat.setEnabled(heat is not None)
        self.mode_heat.setToolTip("" if heat is not None else "Aquest estudi no té mapa de greix per vòxel")
        if heat is None:
            self.mode_muscles.setChecked(True)
        self._apply_mode()
        self._fill_table(resum)
        self._fill_plot(perfil)

    def set_thigh_state(self, text: Optional[str], *, can_measure: bool = False) -> None:
        """Barra «marcar la cuixa»: None l'amaga."""
        self.thigh_bar.setVisible(text is not None)
        self.thigh_text.setText(text or "")
        self.measure_button.setEnabled(can_measure)

    def set_report_state(self, text: str, *, can_download: bool, saved: bool = False,
                         needs_review: bool = False) -> None:
        """``needs_review``: queden propostes per acceptar; el botó espera la marca «He revisat…»."""
        self.status.setText(text)
        self.download_button.setText("Valida i desa el PDF" if needs_review else "Desa el PDF")
        self._can_download = can_download
        self.reviewed_check.setVisible(needs_review and can_download)
        self.open_button.setVisible(saved)
        self._update_download()

    def reviewed(self) -> bool:
        """Cert si no cal la marca de revisió o si el metge l'ha posada."""
        return not self.reviewed_check.isVisibleTo(self) or self.reviewed_check.isChecked()

    def _update_download(self) -> None:
        needs = self.reviewed_check.isVisibleTo(self)
        self.download_button.setEnabled(self._can_download and (not needs or self.reviewed_check.isChecked()))

    def clear(self) -> None:
        self.viewer.clear()
        self._profile = None
        self._rows.clear()
        self._masks.clear()
        self._heat = None
        self.table.setRowCount(0)
        self.plot.clear()
        self._talls = np.array([], dtype=int)
        self.reviewed_check.setChecked(False)
        self.title.setText("")
        self.subtitle.setText("")
        self.set_report_state("", can_download=False)

    # --- intern -------------------------------------------------------------------------------------
    def _reset_view(self) -> None:
        self.table.clearSelection()
        self.viewer.reset_view()

    def _apply_mode(self) -> None:
        heat = self.mode_heat.isChecked() and self._heat is not None
        self.viewer.set_heatmap(self._heat if heat else None)
        self.legend.setVisible(heat)
        self._show_selected(move=False)

    def _best_slice(self, names) -> Optional[int]:
        ms = [self._masks[n] for n in names if n in self._masks]
        if not ms:
            return None
        area = sum(m.reshape(m.shape[0], -1).sum(axis=1) for m in ms)
        return int(np.argmax(area)) if np.any(area) else None

    def _fill_table(self, resum) -> None:
        self.table.clearSelection()
        self.table.blockSignals(True)
        self._rows = list(resum.files) if resum is not None else []
        self.table.setRowCount(len(self._rows))
        for r, f in enumerate(self._rows):
            if not f.trobat:
                self._absent_row(r, f)
                continue
            dif = f.diferencia_pp
            cells = [
                (f.nom, None, None),
                (f"{_coma(f.d.greix_pct)} %" if f.d.greix_pct is not None else "n/a", _fat_brush(f.d.greix_pct), f.d.motiu),
                (f"{_coma(f.e.greix_pct)} %" if f.e.greix_pct is not None else "n/a", _fat_brush(f.e.greix_pct), f.e.motiu),
                (("+" if dif > 0 else "") + _coma(dif) if dif is not None else "—", None, None),
                (str(f.d.grau) if f.d.grau is not None else "n/a", None, _motiu_grau(f.d.motiu_grau)),
                (str(f.e.grau) if f.e.grau is not None else "n/a", None, _motiu_grau(f.e.motiu_grau)),
                (f"{_coma(f.d.volum_cm3)} cm³" if f.d.volum_cm3 is not None else "—", None, None),
                (f"{_coma(f.e.volum_cm3)} cm³" if f.e.volum_cm3 is not None else "—", None, None),
            ]
            for c, (text, brush, tip) in enumerate(cells):
                it = QTableWidgetItem(text)
                if c:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if not c:
                    it.setToolTip(f.nom)
                if c in (1, 2) and tip == "sense contorn":
                    it.setText("Absent")
                    it.setForeground(QBrush(QColor("#ffc984")))
                if brush is not None:
                    it.setBackground(brush)
                if tip:
                    it.setToolTip(f"No avaluable: {tip}")
                if c == 3 and dif is not None and abs(dif) >= 10:
                    f2 = it.font()
                    f2.setBold(True)
                    it.setFont(f2)
                    it.setToolTip("Asimetria ≥ 10 punts entre dreta i esquerra")
                self.table.setItem(r, c, it)
        trobades = [f for f in self._rows if f.trobat]
        amb_volum = any(c.volum_cm3 is not None for f in trobades for c in (f.d, f.e))
        for c in (6, 7):                          # sense cap volum (p. ex. compartiments), sense columnes buides
            self.table.setColumnHidden(c, not amb_volum)
        comp = resum is not None and resum.ruta == "compartiments"
        for c in (4, 5):                          # els compartiments no tenen grau Mercuri
            self.table.setColumnHidden(c, comp)
        sense_grau = any(c.grau is None and c.greix_pct is not None for f in trobades for c in (f.d, f.e))
        self.grade_note.setVisible(bool(trobades) and sense_grau and not comp)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.blockSignals(False)
        if resum is not None and resum.files:
            md, me = resum.mitjana
            parts = []
            if md is not None and me is not None:
                parts.append(f"Mitjana de greix: dreta {_coma(md)} %, esquerra {_coma(me)} %.")
            asim = [f.nom for f in resum.files if f.diferencia_pp is not None and abs(f.diferencia_pp) >= 10]
            if asim:
                parts.append("Asimetria marcada (≥ 10 punts): " + ", ".join(asim) + ".")
            if resum.no_trobats:
                parts.append(f"MuscleMap no ha trobat {len(resum.no_trobats)} músculs de la cuixa (al final de la "
                             "taula, en gris).")
            self.summary.setText(" ".join(parts))
        else:
            self.summary.setText("No hi ha mesures per múscul.")

    def _fill_plot(self, perfil) -> None:
        self.plot.clear()
        self.plot.setYRange(0, 100, padding=0.02)
        self._profile = perfil
        self.readout.clear()
        self.plot.setVisible(perfil is not None)
        self.plot_title.setVisible(perfil is not None)
        self._talls = np.array([], dtype=int)
        if perfil is None:
            return
        talls, d, e = perfil
        self._talls = np.asarray(talls, dtype=int)
        x = np.asarray(talls) + 1
        self.plot.addItem(self.slice_line)
        self._mark_slice(self.viewer.current_slice)
        # Un salt de tall és un buit de dades, no un segment a interpolar.
        gaps = np.where(np.diff(x) > 1)[0] + 1
        for vals, color, symbol in ((d, COLOR_D, "o"), (e, COLOR_E, "s")):
            style = Qt.PenStyle.SolidLine if symbol == "o" else Qt.PenStyle.DashLine
            self.plot.plot(np.insert(x.astype(float), gaps, np.nan),
                           np.insert(np.asarray(vals, dtype=float), gaps, np.nan),
                           pen=pg.mkPen(color, width=2, style=style), symbol=symbol, symbolSize=5,
                           symbolPen=color, symbolBrush=color, connect="finite")
        self.plot.setXRange(0.6, max(x[-1], self.viewer.slider.maximum() + 1) + 0.4, padding=0)

    def _absent_row(self, r: int, f) -> None:
        """Múscul esperat i no trobat: gris, en cursiva i sense dades."""
        for c in range(len(COLUMNES)):
            it = QTableWidgetItem(f.nom if c == 0 else ("no trobat" if c in (1, 2) else ""))
            it.setForeground(QBrush(QColor(140, 140, 140)))
            fo = it.font()
            fo.setItalic(True)
            it.setFont(fo)
            it.setToolTip(f"{f.nom}: {f.d.motiu or 'no trobat'}. No surt a les mesures ni a l'informe com a resultat.")
            if c:
                it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(r, c, it)

    def _mark_slice(self, k: int) -> None:
        if self._talls.size:
            self.slice_line.setPos(int(k) + 1)
            idx = np.flatnonzero(self._talls == k)
            values = []
            for series, side, color in zip(self._profile[1:], ("Dreta", "Esquerra"), (COLOR_D, COLOR_E)):
                value = series[idx[0]] if idx.size else np.nan
                pct = _coma(value) + " %" if np.isfinite(value) else "—"
                values.append(f"<span style='color:{color}'>{side} <b>{pct}</b></span>")
            self.readout.setText(f"Tall {k + 1} &nbsp; · &nbsp; " + " &nbsp; ".join(values))

    def _plot_clicked(self, ev) -> None:
        if not self._talls.size or not self.plot.sceneBoundingRect().contains(ev.scenePos()):
            return
        x = self.plot.getPlotItem().vb.mapSceneToView(ev.scenePos()).x() - 1
        self.viewer.set_slice(int(self._talls[np.argmin(np.abs(self._talls - x))]))

    def _row_selected(self) -> None:
        self.all_rows.setEnabled(bool(self.table.selectedIndexes()))
        self._show_selected(move=True)

    def _show_selected(self, move: bool) -> None:
        """Contorns: el múscul triat a la taula (dreta i esquerra). Sense selecció, tots els músculs; amb el
        heatmap, cap (la vora del múscul és on es veu el greix perifèric)."""
        rows = {i.row() for i in self.table.selectedIndexes()}
        f = self._rows[min(rows)] if rows and min(rows) < len(self._rows) else None
        names = [c.id_regio for c in (f.d, f.e) if c.id_regio in self._masks] if f is not None else []
        if names:
            self.viewer.set_visible_masks(set(names))
            k = self._best_slice(names) if move else None
            if k is not None:
                self.viewer.set_slice(k)
        else:
            self.viewer.set_visible_masks(set() if self.mode_heat.isChecked() else set(self._masks))

    def selected_row(self):
        rows = {i.row() for i in self.table.selectedIndexes()}
        return self._rows[min(rows)] if rows else None


def _motiu_grau(m: Optional[str]) -> Optional[str]:
    return None if m is None else MOTIUS_GRAU.get(m, m)


__all__ = ["StudyView", "COLUMNES"]
