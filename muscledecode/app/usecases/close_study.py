"""Tancar l'estudi: la sessió queda buida (secció 9.1, flux 10.6)."""
from __future__ import annotations

from muscledecode.app.events import EventBus, StudyClosed
from muscledecode.app.session import Session


class CloseStudy:
    def __init__(self, session: Session, bus: EventBus) -> None:
        self.session, self.bus = session, bus

    def execute(self) -> None:
        was_open = self.session.is_open
        self.session.clear()
        if was_open:
            self.bus.publish(StudyClosed())
