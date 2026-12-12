"""Obrir un estudi (flux 10.1): llegir en memòria i omplir la sessió."""
from __future__ import annotations

from typing import Callable

from muscledecode.app.events import EventBus, StudyOpened
from muscledecode.app.session import AuditEntry, Session
from muscledecode.app.usecases.close_study import CloseStudy
from muscledecode.io import StudyReadResult, StudyRef, SyntheticStudyRef, open_any
from muscledecode.io.sources.synthetic import attach_synthetic_truth, synthetic_marker


class OpenStudy:
    def __init__(self, session: Session, bus: EventBus,
                 reader: Callable[[StudyRef], StudyReadResult] = open_any) -> None:
        self.session, self.bus, self.reader = session, bus, reader

    def execute(self, ref: StudyRef) -> None:
        """Si ja hi havia un estudi obert, es tanca abans (mai dos estudis a la sessió).

        Si la lectura falla (`StudyReadError`), l'error es propaga i la sessió queda buida.
        """
        CloseStudy(self.session, self.bus).execute()
        res = self.reader(ref)
        marcat = synthetic_marker(res) is not None        # DICOM sintètic de `tools/r1_estudis_demo.py`
        if marcat:
            res = attach_synthetic_truth(res)
        s = self.session
        s.study = res.study
        s.sintetic = isinstance(ref, SyntheticStudyRef) or marcat
        s.volumes.update(res.volumes)
        s.masks.update(res.anotacions)
        s.anotacions.update(res.anotacions)
        s.referencies_expertes.update(res.referencies)
        s.geometria_referencies = res.geometria_referencies
        s.incidencies_lectura.extend(res.incidencies)
        s.series_repetides.extend(res.series_repetides)
        s.audit.append(AuditEntry("obrir_estudi", f"{res.study.id_pseudonim}: {len(res.volumes)} sèries",
                                  usuari=s.usuari))
        self.bus.publish(StudyOpened(res.study.id_pseudonim, len(res.volumes)))
