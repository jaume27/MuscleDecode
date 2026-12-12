"""Finestra principal: llista d'estudis + revisió, barra d'estat amb progrés."""
from __future__ import annotations

from typing import Optional, Sequence

from PySide6.QtWidgets import QMainWindow, QProgressBar, QSplitter

from muscledecode.app import Config, EventBus, Session
from muscledecode.ui.presenters.review import ReviewPresenter
from muscledecode.ui.views.review import ReviewView
from muscledecode.ui.views.study_list import StudyListView
from muscledecode.ui.workers.pool import WorkerPool


class AppWindow(QMainWindow):
    def __init__(self, refs: Sequence = (), session: Optional[Session] = None, bus: Optional[EventBus] = None,
                 config: Optional[Config] = None, pool: Optional[WorkerPool] = None) -> None:
        super().__init__()
        self.setWindowTitle("MuscleDecode")
        self.session = session or Session()
        self.bus = bus or EventBus()
        self.study_list = StudyListView()
        self.review = ReviewView()
        split = QSplitter()
        split.addWidget(self.study_list)
        split.addWidget(self.review)
        split.setStretchFactor(1, 4)
        self.setCentralWidget(split)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.statusBar().addPermanentWidget(self.progress)
        self.presenter = ReviewPresenter(self.session, self.bus, self.study_list, self.review, pool, config)
        self.presenter.statusChanged.connect(lambda t: self.statusBar().showMessage(t))
        self.presenter.progressChanged.connect(self.progress.setValue)
        self.study_list.set_studies(refs)
        self.resize(1200, 800)

    def closeEvent(self, event) -> None:  # noqa: N802 - API de Qt
        self.presenter.pool.wait()
        self.presenter.close_study()        # tancar la finestra buida la sessió
        super().closeEvent(event)
