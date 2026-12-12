"""Capa `app` (R1): orquestra `io`, `processing` i `domain` sense Qt (secció 7.1)."""
from muscledecode.app.config import Config, ConfigError, load_config
from muscledecode.app.events import (
    AnalysisFinished,
    AnalysisProgress,
    EventBus,
    FindingUpdated,
    ReportReady,
    StudyClosed,
    StudyOpened,
)
from muscledecode.app.session import AuditEntry, Session
from muscledecode.app.usecases import CloseStudy, OpenStudy, RunAnalysis

__all__ = [
    "AnalysisFinished", "AnalysisProgress", "AuditEntry", "CloseStudy", "Config", "ConfigError",
    "EventBus", "FindingUpdated", "OpenStudy", "ReportReady", "RunAnalysis", "Session",
    "StudyClosed", "StudyOpened", "load_config",
]
