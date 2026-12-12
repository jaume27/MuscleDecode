"""Pestanya «Informe» (JO-4): estat, vista prèvia i «Desar informe PDF…».

L'informe només es pot desar quan totes les troballes estan revisades; fins llavors la pestanya
diu què falta i porta a les troballes pendents. La vista prèvia és el mateix document que el PDF.
"""
from __future__ import annotations

from typing import Optional

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from muscledecode.ui.report_pdf import make_document

GUIA = (
    "<div style='font-family:Segoe UI,Arial;color:#3a4249;margin:40px'>"
    "<h2 style='color:#185FA5'>L'informe apareixerà aquí</h2>"
    "<p>Quan la revisió estigui completa, aquí veuràs el mateix document que es desarà en PDF.</p>"
    "<ol style='line-height:170%'>"
    "<li>Obre la <b>carpeta DICOM del pacient</b> (pantalla d'inici o «Obrir una altra carpeta…»).</li>"
    "<li>L'<b>anàlisi</b> es fa sola: lectura, qualitat, fusió i contorns.</li>"
    "<li>Al <b>Visor</b>, revisa les propostes: pestanya «Troballes» o, si no hi ha contorns de cada "
    "múscul, pestanya «Compartiments» (acceptar, rebutjar o no avaluable).</li>"
    "<li>Torna aquí i prem <b>«Desar informe PDF…»</b>: tu tries la carpeta on es desa.</li>"
    "</ol><p style='color:#6b747c'>Res no es desa sense que ho demanis.</p></div>"
)


class ReportView(QWidget):
    saveRequested = Signal()
    goToPendingRequested = Signal()
    openSavedRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.status = QLabel("Obre la carpeta d'un pacient per començar.")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("font-size: 14px;")
        self.pending_button = QPushButton("Anar a les troballes pendents")
        self.pending_button.clicked.connect(self.goToPendingRequested.emit)
        self.save_button = QPushButton("Desar informe PDF…")
        self.save_button.setStyleSheet("QPushButton { background: #378ADD; color: white; font-weight: 600;"
                                       " border-radius: 6px; padding: 6px 16px; }")
        self.save_button.clicked.connect(self.saveRequested.emit)
        self.open_button = QPushButton("Obrir el PDF desat")
        self.open_button.clicked.connect(self.openSavedRequested.emit)
        self.preview = QTextBrowser()
        self.preview.setOpenLinks(False)
        # com un full de paper, igual que el PDF (no hereta el tema fosc)
        self.preview.setStyleSheet("QTextBrowser { background: #ffffff; color: #16191c; padding: 18px; }")
        top = QHBoxLayout()
        top.addWidget(self.status, 1)
        top.addWidget(self.pending_button)
        top.addWidget(self.open_button)
        top.addWidget(self.save_button)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.preview, 1)
        self.set_state("Obre la carpeta d'un pacient per començar.", pending=False, can_save=False)

    def set_state(self, text: str, *, pending: bool, can_save: bool, saved: bool = False) -> None:
        self.status.setText(text)
        self.pending_button.setVisible(pending)
        self.save_button.setVisible(can_save)
        self.open_button.setVisible(saved)

    def set_pending_label(self, text: str) -> None:
        self.pending_button.setText(text)

    def set_preview(self, html: Optional[str], image_rgb: Optional[np.ndarray] = None, extra=None) -> None:
        if not html:
            self._doc = None
            self.preview.setHtml(GUIA)
            return
        self._doc = make_document(html, image_rgb, extra)        # es guarda: el QTextBrowser no se'n fa amo
        self.preview.setDocument(self._doc)

    def clear(self) -> None:
        self.set_preview(None)
        self.set_state("Obre la carpeta d'un pacient per començar.", pending=False, can_save=False)
