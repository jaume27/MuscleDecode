"""Pantalla d'inici: què ha de fer el metge, en tres passos, i on posar l'entrada.

L'entrada és **la carpeta d'un pacient** amb els fitxers DICOM de la ressonància (pot tenir
subcarpetes, una per sèrie). Es pot triar amb el botó o arrossegar-la a la finestra.
"""
from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from muscledecode.app import valida_usuari

PASSOS = (
    ("1", "Obre la carpeta del pacient",
     "La carpeta amb els fitxers DICOM de la ressonància: l'exportació del PACS o la del CD/DVD. "
     "Pot tenir subcarpetes (una per sèrie); serveix la carpeta que conté el fitxer DICOMDIR o "
     "fitxers com IM0001. També la pots arrossegar a aquesta finestra."),
    ("2", "MuscleDecode l'analitza",
     "Llegeix les sèries, uneix les estacions, mira la qualitat de la imatge i mesura cada múscul. "
     "Tot queda a la memòria: no es guarda res del pacient."),
    ("3", "Revisa i desa l'informe",
     "Mira les imatges i l'empremta, accepta o rebutja cada troballa i desa l'informe en PDF on vulguis."),
)


def _card(num: str, title: str, text: str) -> QFrame:
    f = QFrame()
    f.setObjectName("pas")
    f.setStyleSheet("#pas { border: 1px solid palette(mid); border-radius: 10px; }")
    lay = QGridLayout(f)
    n = QLabel(num)
    n.setFixedSize(30, 30)
    n.setAlignment(Qt.AlignmentFlag.AlignCenter)
    n.setStyleSheet("background: #378ADD; color: white; border-radius: 15px; font-weight: 600;")
    t = QLabel(title)
    t.setStyleSheet("font-size: 15px; font-weight: 600;")
    d = QLabel(text)
    d.setWordWrap(True)
    d.setStyleSheet("color: palette(mid);")
    lay.addWidget(n, 0, 0, Qt.AlignmentFlag.AlignTop)
    lay.addWidget(t, 0, 1)
    lay.addWidget(d, 1, 1)
    lay.setColumnStretch(1, 1)
    return f


class WelcomeView(QWidget):
    openFolderRequested = Signal()
    studyRequested = Signal(object)          # StudyRef d'un estudi de prova
    userChanged = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        title = QLabel("MuscleDecode")
        title.setStyleSheet("font-size: 26px; font-weight: 600;")
        sub = QLabel("Anàlisi de la RM muscular pediàtrica, amb el metge al centre. Eina de recerca.")
        sub.setStyleSheet("color: palette(mid); font-size: 14px;")

        self.open_button = QPushButton("Triar la carpeta…")
        self.open_button.setMinimumHeight(44)
        self.open_button.setStyleSheet("QPushButton { background: #378ADD; color: white; font-size: 15px;"
                                       " font-weight: 600; border-radius: 8px; padding: 0 22px; }"
                                       "QPushButton:hover { background: #185FA5; }")
        self.open_button.clicked.connect(self.openFolderRequested.emit)
        self.drop_zone = QFrame()
        self.drop_zone.setObjectName("drop")
        self.drop_zone.setMinimumHeight(260)
        self.drop_zone.setStyleSheet("#drop { border: 2px dashed #378ADD; border-radius: 16px; }")
        dz = QVBoxLayout(self.drop_zone)
        icon = QLabel("📂")
        icon.setStyleSheet("font-size: 46px;")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        big = QLabel("Arrossega aquí la carpeta de RM del pacient")
        big.setStyleSheet("font-size: 19px; font-weight: 600;")
        big.setAlignment(Qt.AlignmentFlag.AlignCenter)
        small = QLabel("La carpeta amb els fitxers DICOM (exportació del PACS o del CD). MuscleDecode l'analitza "
                       "sol i et mostra l'estudi complet, llest per descarregar l'informe en PDF.")
        small.setWordWrap(True)
        small.setAlignment(Qt.AlignmentFlag.AlignCenter)
        small.setStyleSheet("color: palette(mid); font-size: 13px;")
        brow = QHBoxLayout()
        brow.addStretch(1)
        brow.addWidget(self.open_button)
        brow.addStretch(1)
        dz.addStretch(1)
        dz.addWidget(icon)
        dz.addWidget(big)
        dz.addWidget(small)
        dz.addSpacing(6)
        dz.addLayout(brow)
        dz.addStretch(1)

        self.user_edit = QLineEdit()
        self.user_edit.setPlaceholderText("jtv")
        self.user_edit.setMaximumWidth(160)
        self.user_edit.setToolTip("Inicials o codi curt, sense espais. Queda a l'auditoria de cada decisió.")
        self.user_edit.editingFinished.connect(self._user_done)
        self.user_edit.textEdited.connect(lambda *_: self.user_error.setText(""))
        self.user_error = QLabel("")
        self.user_error.setStyleSheet("color: #E24B4A; font-size: 12px;")

        self.error = QLabel("")
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #E24B4A; font-size: 13px;")

        self.demo_box = QWidget()
        self._demo_lay = QHBoxLayout(self.demo_box)
        self._demo_lay.setContentsMargins(0, 0, 0, 0)
        self.demo_buttons: list[QPushButton] = []

        col = QVBoxLayout()
        col.setSpacing(14)
        col.addWidget(title)
        col.addWidget(sub)
        col.addSpacing(8)
        col.addWidget(self.drop_zone)
        col.addWidget(self.error)
        urow = QHBoxLayout()
        urow.addWidget(QLabel("Les teves inicials (per a l'informe):"))
        urow.addWidget(self.user_edit)
        urow.addWidget(self.user_error)
        urow.addStretch(1)
        col.addLayout(urow)
        self.demo_title = QLabel("O prova-ho amb un pacient sintètic de demostració:")
        self.demo_title.setStyleSheet("color: palette(mid);")
        col.addWidget(self.demo_title)
        col.addWidget(self.demo_box)
        col.addStretch(1)
        outer = QHBoxLayout(self)
        outer.addStretch(1)
        inner = QWidget()
        inner.setMaximumWidth(760)
        inner.setLayout(col)
        outer.addWidget(inner, 4)
        outer.addStretch(1)
        self.set_demo_studies([])

    def set_demo_studies(self, refs: Sequence) -> None:
        while self._demo_lay.count():
            it = self._demo_lay.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        self.demo_buttons = []
        for ref in refs:
            b = QPushButton(ref.id_pseudonim)
            b.clicked.connect(lambda _=False, r=ref: self.studyRequested.emit(r))
            self._demo_lay.addWidget(b)
            self.demo_buttons.append(b)
        self._demo_lay.addStretch(1)
        self.demo_title.setVisible(bool(refs))
        self.demo_box.setVisible(bool(refs))

    def show_error(self, text: str) -> None:
        self.error.setText(text)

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
