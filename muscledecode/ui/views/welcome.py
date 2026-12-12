"""Pantalla d'inici: què ha de fer el metge, en tres passos, i on posar l'entrada.

L'entrada és **la carpeta d'un pacient** amb els fitxers DICOM de la ressonància (pot tenir
subcarpetes, una per sèrie). Es pot triar amb el botó o arrossegar-la a la finestra.
"""
from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QScrollArea,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from muscledecode.app import valida_usuari

from muscledecode.ui.theme import mark


def _label(text, style=""):
    w = QLabel(text)
    w.setStyleSheet(style)
    return w


class WelcomeView(QWidget):
    openFolderRequested = Signal()
    studyRequested = Signal(object)          # StudyRef d'un estudi de prova
    userChanged = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(mark(44))
        header.addWidget(logo)
        header.addWidget(_label("MuscleDecode", "font-size: 21px; font-weight: 600;"))
        header.addStretch()
        header.addWidget(_label("Eina de recerca    /    Processament local", "color: palette(mid);"))
        self.model = QLabel()
        self.model.setObjectName("eyebrow")
        header.addSpacing(15)
        header.addWidget(self.model)

        self.drop_zone = QFrame()
        self.drop_zone.setObjectName("drop")
        self.drop_zone.setStyleSheet("""
            #drop { background: #102437; border: 2px dashed #34667b; border-radius: 18px; }
            #drop[active=true] { border-color: #57dfcd; background: #143747; }
        """)
        dz = QVBoxLayout(self.drop_zone)
        dz.setContentsMargins(26, 28, 26, 28)
        dz.setSpacing(10)
        icon = QLabel()
        icon.setPixmap(mark(76))
        self.open_button = QPushButton("Tria la carpeta DICOM")
        self.open_button.setObjectName("primary")
        self.open_button.setMinimumHeight(44)
        self.open_button.setShortcut("Ctrl+O")
        self.open_button.setToolTip("Obre la carpeta d’un estudi (Ctrl+O)")
        self.open_button.clicked.connect(self.openFolderRequested.emit)
        center = Qt.AlignmentFlag.AlignHCenter
        dz.addWidget(icon, 0, center)
        dz.addWidget(_label("Arrossega aquí la carpeta de l’estudi",
                            "font-size: 21px; font-weight: 600;"), 0, center)
        dz.addWidget(_label("Inclou totes les sèries d’un sol pacient. També es llegeixen les subcarpetes.",
                            "color: palette(mid);"), 0, center)
        dz.addSpacing(10)
        dz.addWidget(self.open_button, 0, center)

        self.user_edit = QLineEdit()
        self.user_edit.setPlaceholderText("Ex. JM")
        self.user_edit.setMaximumWidth(160)
        self.user_edit.setToolTip("Inicials o codi curt, sense espais. Queda a l'auditoria de cada decisió.")
        self.user_edit.editingFinished.connect(self._user_done)
        self.user_edit.textEdited.connect(lambda *_: self.user_error.setText(""))
        self.user_error = QLabel("")
        self.user_error.setStyleSheet("color: #ff9186; font-size: 12px;")

        self.error = QLabel("")
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #ff9186; font-size: 13px;")

        self.error.hide()
        self.demo_box = QScrollArea()
        self.demo_box.setWidgetResizable(True)
        self.demo_box.setFrameShape(QFrame.Shape.NoFrame)
        self.demo_box.setFixedHeight(56)
        self.demo_box.setStyleSheet("background: transparent;")
        strip = QWidget()
        self._demo_lay = QHBoxLayout(strip)
        self._demo_lay.setContentsMargins(0, 0, 0, 0)
        self.demo_box.setWidget(strip)
        self.demo_buttons: list[QPushButton] = []

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(9)
        tag = QLabel("RESSONÀNCIA MAGNÈTICA MUSCULAR")
        tag.setObjectName("eyebrow")
        col.addWidget(tag)
        col.addWidget(_label("Obre un estudi", "font-size: 32px; font-weight: 600;"))
        col.addSpacing(9)
        col.addWidget(self.drop_zone)
        col.addWidget(self.error)
        urow = QHBoxLayout()
        urow.addWidget(QLabel("Inicials del revisor"))
        urow.addWidget(self.user_edit)
        self.user_error.setWordWrap(True)
        urow.addWidget(self.user_error, 1)
        urow.addWidget(_label("Opcionals fins a la validació", "color: palette(mid);"))
        col.addLayout(urow)
        self.demo_title = _label("Estudis sintètics de demostració", "font-size: 14px; font-weight: 600;")
        col.addWidget(self.demo_title)
        col.addWidget(self.demo_box)
        inner = QWidget()
        inner.setMaximumWidth(740)
        inner.setLayout(col)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 20, 36, 16)
        outer.addLayout(header)
        outer.addStretch(3)
        outer.addWidget(inner, 0, Qt.AlignmentFlag.AlignHCenter)
        inner.setMinimumWidth(660)
        outer.addStretch(4)
        self.set_demo_studies([])

    def set_drag_active(self, active: bool) -> None:
        w = self.drop_zone
        w.setProperty("active", active)
        w.style().unpolish(w)
        w.style().polish(w)

    def set_demo_studies(self, refs: Sequence) -> None:
        while self._demo_lay.count():
            it = self._demo_lay.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        self.demo_buttons = []
        for ref in refs:
            name = ref.id_pseudonim
            if hasattr(ref, "seed"):
                name = ("Compartiments" if ref.sense_contorns else "Músculs") + f"  ·  {ref.seed:02d}"
            b = QPushButton(name)
            b.setStyleSheet("QPushButton { background: #1b3047; padding: 6px 15px; }"
                            "QPushButton:hover { background: #26475e; }")
            b.setToolTip(ref.id_pseudonim)
            b.clicked.connect(lambda _=False, r=ref: self.studyRequested.emit(r))
            self._demo_lay.addWidget(b)
            self.demo_buttons.append(b)
        self._demo_lay.addStretch(1)
        if any(not hasattr(ref, "seed") for ref in refs):
            self.demo_title.setText("Estudis disponibles")
        self.demo_title.setVisible(bool(refs))
        self.demo_box.setVisible(bool(refs))

    def show_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))

    def _user_done(self) -> None:
        t = self.user_edit.text().strip()
        if not t:
            return
        try:
            u = valida_usuari(t)
        except ValueError:
            self.user_error.setText("Només lletres, xifres, «.», «_» o «-», sense espais (màx. 32).")
            return
        self.user_error.setText("")
        self.userChanged.emit(u)


# Missatges per als errors de lectura d'`io` (codi → què ha de fer el metge)
MISSATGES_LECTURA = {
    "CARPETA_INEXISTENT": "Aquesta carpeta no existeix o no és una carpeta.",
    "SENSE_DICOM": ("Aquesta carpeta no té fitxers DICOM. Tria la carpeta que conté les imatges de la "
                    "ressonància: sovint té fitxers sense extensió (com IM0001) o un fitxer DICOMDIR."),
    "SENSE_SERIES": ("Hi ha fitxers DICOM, però cap sèrie d'imatges que es pugui llegir (potser només "
                     "localitzadors o informes). Comprova que l'exportació inclou les sèries de la RM."),
}


def missatge_lectura(codi: str, missatge: str) -> str:
    return MISSATGES_LECTURA.get(codi, f"No s'ha pogut obrir l'estudi ({codi}): {missatge}")
