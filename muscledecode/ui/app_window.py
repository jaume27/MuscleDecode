"""Finestra principal: pantalla d'inici ↔ treball (pacients + revisió), barra d'estat amb progrés.

Entrada del metge: **la carpeta d'un pacient** (botó «Obrir carpeta del pacient…» o arrossegant-la
a la finestra). Cada carpeta rep un pseudònim (`pacient_01`, …): el nom de la carpeta no es mostra
mai, perquè pot portar el nom del pacient.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from muscledecode.app import Config, EventBus, Session
from muscledecode.io import StudyRef
from muscledecode.ui.presenters.review import ReviewPresenter
from muscledecode.ui.views.review import ReviewView
from muscledecode.ui.views.study_list import StudyListView
from muscledecode.ui.views.welcome import WelcomeView, missatge_lectura
from muscledecode.ui.workers.pool import WorkerPool


class AppWindow(QMainWindow):
    def __init__(self, refs: Sequence = (), session: Optional[Session] = None, bus: Optional[EventBus] = None,
                 config: Optional[Config] = None, pool: Optional[WorkerPool] = None,
                 auto_analyze: bool = False) -> None:
        super().__init__()
        self.setWindowTitle("MuscleDecode")
        self.setAcceptDrops(True)
        self.session = session or Session()
        self.bus = bus or EventBus()
        self._n_pacients = 0
        self._refs: list = list(refs)

        self.welcome = WelcomeView()
        self.study_list = StudyListView()
        self.open_folder_button = QPushButton("Obrir una altra carpeta…")
        self.open_folder_button.clicked.connect(self.choose_folder)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.study_list, 1)
        ll.addWidget(self.open_folder_button)
        self.review = ReviewView()
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(self.review)
        split.setStretchFactor(1, 6)
        split.setSizes([200, 1300])
        self.stack = QStackedWidget()
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(split)
        self.setCentralWidget(self.stack)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.viewer_status = QLabel("")             # tall, W/L i zoom de la vista activa
        self.statusBar().addPermanentWidget(self.viewer_status)
        self.statusBar().addPermanentWidget(self.progress)
        self.review.grid.statusChanged.connect(self.viewer_status.setText)
        self.presenter = ReviewPresenter(self.session, self.bus, self.study_list, self.review, pool, config)
        self.presenter.auto_analyze = auto_analyze
        self.presenter.statusChanged.connect(lambda t: self.statusBar().showMessage(t))
        self.presenter.progressChanged.connect(self.progress.setValue)
        self.presenter.studyShown.connect(self.show_work)
        self.presenter.openFailed.connect(self._on_open_failed)
        self.review.close_button.clicked.connect(self.show_welcome)

        self.welcome.openFolderRequested.connect(self.choose_folder)
        self.welcome.studyRequested.connect(self._open_ref)
        self.welcome.userChanged.connect(self._set_user)
        if self.session.usuari:
            self.welcome.user_edit.setText(self.session.usuari)
        self.welcome.set_demo_studies(self._refs)
        self.study_list.set_studies(self._refs)
        self.resize(1500, 900)

    # --- entrada --------------------------------------------------------------------------------
    def show_welcome(self) -> None:
        self.stack.setCurrentWidget(self.welcome)

    def show_work(self) -> None:
        self.welcome.show_error("")
        self.stack.setCurrentIndex(1)

    def _set_user(self, u: str) -> None:
        self.session.usuari = u
        self.statusBar().showMessage(f"Revisa: {u}")

    def choose_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Carpeta del pacient (fitxers DICOM)", str(Path.home()))
        if path:
            self.open_folder(path)

    def open_folder(self, path) -> StudyRef:
        """Obre la carpeta d'un pacient amb un pseudònim nou (mai el nom de la carpeta)."""
        self._n_pacients += 1
        ref = StudyRef(id_pseudonim=f"pacient_{self._n_pacients:02d}", path=Path(path))
        self._open_ref(ref)
        return ref

    def _open_ref(self, ref) -> None:
        if ref not in self._refs:
            self._refs.append(ref)
            self.study_list.set_studies(self._refs)
        self.study_list.list.setCurrentRow(self._refs.index(ref))
        self.welcome.show_error("")
        self.presenter.open_study(ref)

    def _on_open_failed(self, codi: str, missatge: str) -> None:
        text = missatge_lectura(codi, missatge)
        self.welcome.show_error(text)
        self.show_welcome()
        self.statusBar().showMessage(text)

    # --- arrossegar una carpeta -----------------------------------------------------------------
    @staticmethod
    def _dropped_folder(mime) -> Optional[str]:
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            p = url.toLocalFile()
            if p and Path(p).is_dir():
                return str(Path(p))          # amb els separadors del sistema
        return None

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - API de Qt
        if self._dropped_folder(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        p = self._dropped_folder(event.mimeData())
        if p:
            event.acceptProposedAction()
            self.open_folder(p)

    def closeEvent(self, event) -> None:  # noqa: N802 - API de Qt
        self.presenter.pool.wait()
        self.presenter.close_study()        # tancar la finestra buida la sessió
        super().closeEvent(event)
