"""Bus d'esdeveniments síncron (secció 9.1). `app` no coneix Qt: la `ui` s'hi subscriu."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class StudyOpened:
    id_pseudonim: str
    n_series: int


@dataclass(frozen=True)
class StudyClosed:
    pass


@dataclass(frozen=True)
class AnalysisProgress:
    pas: str
    percent: float
    estat: str = "en_curs"            # en_curs | fet | pendent | error


@dataclass(frozen=True)
class AnalysisFinished:
    """`ok` = hi ha resultats utilitzables (`estat` completa o parcial).

    `estat`: completa | parcial | fallida | no_avaluable (JO-8). `pas` i `motiu` diuen on i per què
    s'ha aturat o què ha quedat pendent; són buits si l'anàlisi és completa.
    """

    ok: bool
    estat: str = ""
    pas: str = ""
    motiu: str = ""


@dataclass(frozen=True)
class FindingUpdated:
    finding_id: str


@dataclass(frozen=True)
class ReportReady:
    pass


class EventBus:
    """Publica cada esdeveniment als subscriptors del seu tipus, en ordre de subscripció.

    Si un subscriptor falla, els altres igualment el reben; després es rellança el primer error.
    """

    def __init__(self) -> None:
        self._subs: dict[type, list[Callable[[Any], None]]] = defaultdict(list)

    def subscribe(self, event_type: type, callback: Callable[[Any], None]) -> None:
        self._subs[event_type].append(callback)

    def unsubscribe(self, event_type: type, callback: Callable[[Any], None]) -> None:
        if callback in self._subs.get(event_type, []):
            self._subs[event_type].remove(callback)

    def publish(self, event: Any) -> None:
        first_error: BaseException | None = None
        for cb in list(self._subs.get(type(event), [])):
            try:
                cb(event)
            except Exception as exc:  # noqa: BLE001 - es rellança després
                first_error = first_error or exc
        if first_error is not None:
            raise first_error
