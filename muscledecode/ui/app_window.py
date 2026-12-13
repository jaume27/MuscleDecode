"""Finestra principal. Camí del metge (interfície simple):

    Inici (arrossegar o triar la carpeta) → «Analitzant…» → «Estudi» (imatge, heatmap, taula, gràfica)
    → «Validar i descarregar l'informe PDF».

El «Mode expert» és la pantalla de treball anterior (visor complet, troballes, compartiments, graus
experts); s'hi entra i se'n surt des de la pantalla «Estudi».

Entrada del metge: **la carpeta d'un pacient** (botó «Obrir carpeta del pacient…» o arrossegant-la
a la finestra). Cada carpeta rep un pseudònim (`pacient_01`, …): el nom de la carpeta no es mostra
mai, perquè pot portar el nom del pacient.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QMessageBox,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from muscledecode.app import Config, EventBus, SaveFinalReport, SegmentThighs, Session
from muscledecode.app.usecases.study_summary import (ValidateStudy, mapa_greix, mascares_estudi, perfil_greix,
                                                     resum_estudi, volum_base)
from muscledecode.io import StudyRef
from muscledecode.ui.presenters.review import ReviewPresenter
from muscledecode.ui.theme import mark
from muscledecode.ui.views.review import ReviewView
from muscledecode.ui.views.study import StudyView
from muscledecode.ui.views.study_list import StudyListView
from muscledecode.ui.views.welcome import WelcomeView, missatge_lectura
from muscledecode.ui.widgets.display import finding_rows
from muscledecode.ui.workers.pool import WorkerPool


# Pas de l'anàlisi → text per a la pantalla «Analitzant…»
PASSOS = {
    "fusio_T1": "Unint les estacions de la imatge",
    "segmentacio": "Trobant els músculs",
    "qc": "Comprovant la qualitat de la imatge",
    "n4": "Corregint la intensitat",
    "intensitat_relativa": "Normalitzant la intensitat",
    "observacions": "Mesurant el greix de cada múscul",
    "escales": "Calculant els graus",
    "fingerprint": "Preparant els resultats",
    "signes": "Avaluant els signes",
    "troballes": "Preparant les propostes per revisar",
}


def text_pas(pas: str, estat: str) -> str:
    """(«segmentacio», «MuscleMap, tall 3 de 8») → «Trobant els músculs · MuscleMap, tall 3 de 8»."""
    nom = PASSOS.get(pas, pas)
    if estat in ("en_curs", "fet"):
        return f"{nom}…"
    if estat == "pendent":
        return f"{nom}: queda pendent"
    if estat == "error":
        return f"{nom}: no s'ha pogut fer"
    return f"{nom} · {estat}"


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
        self.study = StudyView()
        self.busy_page = QWidget()
        bl = QVBoxLayout(self.busy_page)
        inner = QFrame()
        inner.setObjectName("panel")
        inner.setFixedWidth(560)
        il = QVBoxLayout(inner)
        il.setContentsMargins(34, 30, 34, 32)
        il.setSpacing(14)
        logo = QLabel()
        logo.setPixmap(mark(56))
        il.addWidget(logo)
        self.busy_title = QLabel("Analitzant l’estudi")
        self.busy_title.setStyleSheet("font-size: 25px; font-weight: 600;")
        il.addWidget(self.busy_title)
        row = QHBoxLayout()
        self.busy_step = QLabel()
        self.busy_step.setWordWrap(True)
        self.percent = QLabel()
        self.percent.setObjectName("eyebrow")
        row.addWidget(self.busy_step, 1)
        row.addWidget(self.percent)
        il.addLayout(row)
        self.busy_progress = QProgressBar()
        self.busy_progress.setFixedHeight(8)
        self.busy_progress.setTextVisible(False)
        il.addWidget(self.busy_progress)
        self.busy_text = QLabel("L’anàlisi es fa en aquest equip i pot trigar uns minuts. "
                                "Mantén la carpeta connectada fins que s’obri l’estudi.")
        self.busy_text.setWordWrap(True)
        self.busy_text.setObjectName("muted")
        il.addWidget(self.busy_text)
        bl.addWidget(inner, 0, Qt.AlignmentFlag.AlignCenter)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.welcome)      # 0
        self.stack.addWidget(split)             # 1 · mode expert
        self.stack.addWidget(self.study)        # 2 · estudi
        self.stack.addWidget(self.busy_page)    # 3 · analitzant
        self.setCentralWidget(self.stack)
        self.expert_back = QPushButton("← Tornar a l'estudi")
        self.expert_back.clicked.connect(self.show_study)
        self.expert_back.hide()

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setFixedSize(125, 8)
        self.progress.setTextVisible(False)
        self.viewer_status = QLabel("")             # tall, W/L i zoom de la vista activa
        self.statusBar().addPermanentWidget(self.viewer_status)
        self.statusBar().addPermanentWidget(self.progress)
        # Tall, W/L i zoom: només de la vista que es veu (l'estudi o el mode expert)
        self.review.grid.statusChanged.connect(lambda t: self._viewer_status(1, t))
        self.presenter = ReviewPresenter(self.session, self.bus, self.study_list, self.review, pool, config)
        self.presenter.auto_analyze = auto_analyze
        if config is not None:
            from muscledecode.app.usecases import estat_musclemap
            model = estat_musclemap(config)
            self.welcome.model.setText("MUSCLEMAP DISPONIBLE" if model.disponible else "SENSE MUSCLEMAP")
            self.welcome.model.setToolTip(model.motiu)
        self.presenter.busyChanged.connect(self._busy_changed)
        # A «Analitzant…» el pas ja surt al centre, en text per al metge
        self.presenter.statusChanged.connect(lambda t: self.statusBar().showMessage(t)
                                             if self.stack.currentWidget() is not self.busy_page else None)
        self.presenter.stepChanged.connect(lambda pas, estat: self.busy_step.setText(text_pas(pas, estat)))
        self.presenter.progressChanged.connect(self.progress.setValue)
        self.presenter.progressChanged.connect(self._show_progress)
        self.presenter.studyShown.connect(self.show_work)
        self.presenter.analyzed.connect(self._on_analyzed)
        self.presenter.openFailed.connect(self._on_open_failed)
        self.review.close_button.clicked.connect(self.show_welcome)
        self.review.top.insertWidget(0, self.expert_back)
        self.expert_back.setStyleSheet("color: #86eadb; font-weight: 600;")
        self.patients_button = QPushButton("Pacients")
        self.patients_button.setCheckable(True)
        self.patients_button.setToolTip("Mostra o amaga els estudis de la sessió")
        self.patients_button.toggled.connect(left.setVisible)
        self.review.top.insertWidget(1, self.patients_button)
        left.hide()
        self.study.downloadRequested.connect(self.download_report)
        self.study.newPatientRequested.connect(self.new_patient)
        self.study.expertRequested.connect(self.show_expert)
        self.study.openSavedRequested.connect(self.presenter._open_saved)
        self.study.thighMarkRequested.connect(self._thigh_mark)
        self.study.thighMeasureRequested.connect(self._thigh_measure)
        self.study.viewer.statusChanged.connect(lambda t: self._viewer_status(2, t))
        self.stack.currentChanged.connect(self._page_changed)
        self._page_changed(self.stack.currentIndex())
        self._thigh_bounds: list = [None, None]

        self.welcome.openFolderRequested.connect(self.choose_folder)
        self.welcome.studyRequested.connect(self._open_ref)
        self.welcome.userChanged.connect(self._set_user)
        if self.session.usuari:
            self.welcome.user_edit.setText(self.session.usuari)
        self.welcome.set_demo_studies(self._refs)
        self.study_list.set_studies(self._refs)
        screen = self.screen().availableGeometry()
        self.resize(min(1500, screen.width() - 34), min(900, screen.height() - 60))

    def _busy_changed(self, active: bool) -> None:
        self.progress.setVisible(active and self.stack.currentIndex() in (1, 2))
        self.study.setEnabled(not active)
        self.expert_back.setEnabled(not active)

    def _show_progress(self, value: int) -> None:
        self.busy_progress.setRange(0, 100)
        self.busy_progress.setValue(value)
        self.percent.setText(f"{value} %")

    # --- barra d'estat ---------------------------------------------------------------------------
    def _viewer_status(self, page: int, text: str) -> None:
        if self.stack.currentIndex() == page:
            self.viewer_status.setText(text)

    def _page_changed(self, index: int) -> None:
        """Una sola barra de progrés: a «Analitzant…» ja n'hi ha una al centre; a l'inici no cal."""
        self.progress.setVisible(self.presenter.busy and index in (1, 2))
        self.viewer_status.setVisible(index in (1, 2))
        if index == 2:
            self.viewer_status.setText(self.study.viewer.status_text())
        elif index == 1:
            self.viewer_status.setText(self.review.grid.active.status_text())
        elif index == 3:
            self.busy_step.setText("Llegint les sèries DICOM…")
            self.busy_progress.setRange(0, 0)
            self.percent.clear()
            self.statusBar().clearMessage()

    # --- entrada --------------------------------------------------------------------------------
    def show_welcome(self) -> None:
        self.stack.setCurrentWidget(self.welcome)

    def show_work(self) -> None:
        self.welcome.show_error("")
        if self.presenter.auto_analyze:
            self.busy_progress.setValue(0)
            self.stack.setCurrentWidget(self.busy_page)
        else:
            self.show_expert()

    def show_expert(self) -> None:
        self.stack.setCurrentIndex(1)
        self.expert_back.setVisible(self.session.resultat is not None)

    def show_study(self) -> None:
        self.refresh_study()
        self.expert_back.hide()
        self.stack.setCurrentWidget(self.study)

    def _on_analyzed(self) -> None:
        if self.stack.currentWidget() is self.busy_page or self.presenter.auto_analyze:
            self.show_study()

    def new_patient(self) -> None:
        self.presenter.close_study()
        self.study.clear()
        self.show_welcome()

    # --- pantalla «Estudi» ----------------------------------------------------------------------
    def refresh_study(self) -> None:
        s = self.session
        if not s.is_open:
            self.study.clear()
            return
        resum = resum_estudi(s)
        r = s.resultat or {}
        model = any(getattr(m, "font", None) == "preentrenat" for m in s.masks.values())
        if resum.ruta == "muscular" and model:
            sub = f"MuscleMap · {resum.bilaterals} músculs amb contorns bilaterals. Revisa els contorns."
            if resum.no_trobats:
                sub += f" No ha trobat {len(resum.no_trobats)} músculs (en gris a la taula)."
            seg = next((st for st in s.analisi if st.get("pas") == "segmentacio"), {})
            if "ATENCIÓ" in (seg.get("detall") or ""):
                sub = f"ATENCIÓ · Només {len(s.masks)} contorns. Comprova la sèrie T1 de cuixa. " + sub
        elif resum.ruta == "muscular":
            sub = f"{resum.bilaterals} músculs amb contorns bilaterals · contorns d'experts."
        elif resum.ruta == "compartiments":
            sub = ("Sense contorns de cada múscul: es mesuren els compartiments anterior, medial i posterior "
                   "de cada cuixa (proposta automàtica).")
        elif SegmentThighs(s).available():
            sub = "No s'han trobat els contorns de cada múscul. Marca on comença i on acaba la cuixa per mesurar-la."
        else:
            obs = next((st for st in s.analisi if st.get("pas") == "observacions" and st.get("estat") != "fet"), {})
            if "focus_min_mm2" in (obs.get("detall") or ""):
                sub = ("Hi ha contorns, però no s'ha mesurat el greix: en un estudi no sintètic cal fixar "
                       "quantificacio.focus_min_mm2 (Q2) a la configuració local (vegeu el README).")
            else:
                sub = (f"L'anàlisi no ha pogut mesurar els músculs ({r.get('pas') or r.get('estat') or '—'}: "
                       f"{r.get('motiu') or 'vegeu el mode expert'}).")
        if resum.unilaterals:
            sub += " Falta contorn a " + ", ".join(resum.unilaterals) + "."
        if resum.ruta == "compartiments" and s.font_contorns == "musclemap":
            sub = "MuscleMap sense contorns útils. " + sub
        title = ("Estudi sintètic" if s.sintetic else "Estudi") + f"   /   {s.study.id_pseudonim}"
        self.study.set_study(title=title, subtitle=sub, volume=volum_base(s),
                             masks=mascares_estudi(s), heat=mapa_greix(s), resum=resum, perfil=perfil_greix(s))
        self._thigh_bounds = [None, None]
        self._refresh_thigh()
        self._refresh_study_report(resum)

    # --- marcar la cuixa (sense contorns per múscul) ------------------------------------------------
    def _refresh_thigh(self) -> None:
        s = self.session
        if not SegmentThighs(s).available():
            self.study.set_thigh_state(None)
            return
        a, b = self._thigh_bounds
        p = s.compartiments
        if a is None and b is None:
            if p is not None:
                text = (f"Cuixa · talls {p.first + 1} a {p.last + 1} (proposta automàtica). "
                        "Per ajustar-la, marca els dos extrems i torna a mesurar.")
            else:
                text = ("1. Amb la roda del ratolí, ves al primer tall de cuixa (just sota el maluc) i prem "
                        "«Aquí comença la cuixa».  2. Ves a l'últim tall (just sobre el genoll) i prem «Aquí acaba "
                        "la cuixa».  3. Prem «Mesurar la cuixa».")
        else:
            fa = "—" if a is None else str(a + 1)
            fb = "—" if b is None else str(b + 1)
            text = f"Cuixa marcada: del tall {fa} al tall {fb}." + (
                "  Prem «Mesurar la cuixa»." if None not in (a, b) else "  Falta l'altre extrem.")
        self.study.set_thigh_state(text, can_measure=None not in (a, b) and not self.presenter.busy)

    def _thigh_mark(self, which: int) -> None:
        self._thigh_bounds[which] = int(self.study.viewer.current_slice)
        self._refresh_thigh()

    def _thigh_measure(self) -> None:
        p, s = self.presenter, self.session
        if p.busy or None in self._thigh_bounds:
            return
        first, last = sorted(self._thigh_bounds)
        p._set_busy(True)
        self.study.set_thigh_state("Mesurant la cuixa…", can_measure=False)
        self.statusBar().showMessage("Segmentant els compartiments de la cuixa…")

        def ok(_):
            p._show_preview()
            self.refresh_study()

        def err(code, message):
            p._set_busy(False)
            self._thigh_bounds = [None, None]
            self._refresh_thigh()
            self.study.set_thigh_state(f"No s'ha pogut mesurar: {message}. Revisa els talls i torna-ho a provar.",
                                       can_measure=False)

        p.pool.submit(lambda: SegmentThighs(s).execute(first, last), ok, err)

    def _refresh_study_report(self, resum=None) -> None:
        s, p = self.session, self.presenter
        resum = resum or resum_estudi(s)
        saver = SaveFinalReport(s, self.bus, p.config)
        if resum.ruta is None and SegmentThighs(s).available():
            self.study.set_report_state("Primer marca la cuixa i mesura-la; després podràs descarregar l'informe.",
                                        can_download=False)
        elif resum.ruta is None:
            self.study.set_report_state("Sense resultats no es pot fer l'informe.", can_download=False)
        elif not saver.export_allowed():
            self.study.set_report_state("Exportació desactivada per als casos clínics fins que l'organització "
                                        "l'autoritzi (informe.exportacio_autoritzada).", can_download=False)
        elif p.last_saved is not None:
            self.study.set_report_state("Informe desat", can_download=True, saved=True)
        elif resum.pendents:
            auto = (f" Els contorns de {resum.automatics} músculs són automàtics (MuscleMap)."
                    if resum.automatics else "")
            self.study.set_report_state(
                f"En validar, acceptes {resum.pendents} propostes amb les teves inicials.{auto} "
                "Pots revisar-les una a una al mode expert.",
                can_download=True, needs_review=True)
        else:
            self.study.set_report_state("Revisió feta: ja pots descarregar l'informe.", can_download=True)

    def download_report(self) -> None:
        p, s = self.presenter, self.session
        if p.busy or not s.is_open or not SaveFinalReport(s, self.bus, p.config).export_allowed():
            return
        if p._ensure_user() is None:
            self.statusBar().showMessage("Cal posar les teves inicials per fer l'informe")
            return
        resum = resum_estudi(s)
        pend = resum.pendents
        if pend and not self.study.reviewed():
            self.statusBar().showMessage("Primer marca «He revisat la imatge i els contorns tall a tall».")
            return
        if pend:
            detalls = []
            if resum.automatics:
                detalls.append(f"· Els contorns de {resum.automatics} músculs són automàtics (MuscleMap).")
            if resum.unilaterals:
                detalls.append("· Contorns absents per costat: " + ", ".join(resum.unilaterals) + ".")
            if resum.no_trobats:
                detalls.append(f"· MuscleMap no ha trobat {len(resum.no_trobats)} músculs: "
                               + ", ".join(resum.no_trobats) + ".")
            extra = ("\n\n" + "\n".join(detalls)) if detalls else ""
            q = (f"Confirmes que has revisat les imatges i els resultats?{extra}\n\nS'acceptaran les {pend} propostes "
                 f"automàtiques amb les inicials «{s.usuari}» i quedarà registrat.")
            ok = p.ask_confirm(q) if p.ask_confirm else (
                QMessageBox.question(self, "Validar l'estudi", q) == QMessageBox.StandardButton.Yes)
            if not ok:
                return
            try:
                ValidateStudy(s, self.bus).execute()
            except (ValueError, PermissionError) as e:
                self.statusBar().showMessage(f"No s'ha pogut validar: {e}")
                return
            p.review.findings.set_rows(finding_rows(s.findings))
            p._refresh_compartments()
        p.refresh_report()
        motiu = SaveFinalReport(s, self.bus, p.config).blocking_reason()
        if motiu:
            self.study.set_report_state(motiu, can_download=False)
            return
        p.save_report()
        self._refresh_study_report()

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
        if self.presenter.busy:
            return
        if self.presenter.auto_analyze:
            self.stack.setCurrentWidget(self.busy_page)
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
        if not self.presenter.busy and self._dropped_folder(event.mimeData()):
            self.welcome.set_drag_active(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self.welcome.set_drag_active(False)
        event.accept()

    def dropEvent(self, event) -> None:  # noqa: N802
        self.welcome.set_drag_active(False)
        if self.presenter.busy:
            return
        p = self._dropped_folder(event.mimeData())
        if p:
            event.acceptProposedAction()
            self.open_folder(p)

    def closeEvent(self, event) -> None:  # noqa: N802 - API de Qt
        self.presenter.pool.wait()
        self.presenter.close_study()        # tancar la finestra buida la sessió
        super().closeEvent(event)
