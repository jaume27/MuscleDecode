"""Tasques llargues fora del fil gràfic (QThreadPool). El resultat torna per senyals."""
from __future__ import annotations

import threading
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class TaskSignals(QObject):
    finished = Signal(object)        # resultat
    failed = Signal(str, str)        # (tipus d'error, missatge sense dades del pacient)


class Task(QRunnable):
    """Executa `fn()` en un fil del pool. Desa el nom del fil (per als tests)."""

    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.fn = fn
        self.signals = TaskSignals()
        self.thread_name: str | None = None
        self.setAutoDelete(False)

    def run(self) -> None:  # noqa: D401 - API de Qt
        self.thread_name = threading.current_thread().name
        try:
            result = self.fn()
        except Exception as exc:  # noqa: BLE001 - es comunica a la ui
            codi = getattr(exc, "codi", type(exc).__name__)
            self.signals.failed.emit(str(codi), str(exc))
            return
        self.signals.finished.emit(result)


class WorkerPool:
    def __init__(self, pool: QThreadPool | None = None) -> None:
        self.pool = pool or QThreadPool.globalInstance()
        self.tasks: list[Task] = []

    def submit(self, fn: Callable[[], Any], on_done: Callable[[Any], None],
               on_error: Callable[[str, str], None]) -> Task:
        task = Task(fn)
        task.signals.finished.connect(on_done)
        task.signals.failed.connect(on_error)
        self.tasks = [t for t in self.tasks if t.thread_name is None] + [task]
        self.pool.start(task)
        return task

    def wait(self, msecs: int = -1) -> bool:
        return self.pool.waitForDone(msecs)
