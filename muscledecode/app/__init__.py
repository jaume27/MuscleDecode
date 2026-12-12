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
from muscledecode.app.session import AuditEntry, Session, valida_usuari
from muscledecode.app.usecases import (
    AnalyzeExpertAnnotations, ApplyDecision, BuildReport, BuiltReport, CloseStudy, ComparePatterns,
    OpenStudy, PatternsError, ReportBlockedError, ReviewError, RunAnalysis, SegmentThighs, pending_findings,
    ExportNotAllowedError, SaveFinalReport, EstatMuscleMap, estat_musclemap,
)

__all__ = [
    "SegmentThighs", "EstatMuscleMap", "estat_musclemap",
    "AnalysisFinished", "AnalysisProgress", "AnalyzeExpertAnnotations", "AuditEntry", "CloseStudy", "Config", "ConfigError",
    "ApplyDecision", "BuildReport", "BuiltReport", "ComparePatterns", "PatternsError",
    "ReportBlockedError", "ReviewError", "pending_findings",
    "EventBus", "FindingUpdated", "OpenStudy", "ReportReady", "RunAnalysis", "Session",
    "StudyClosed", "StudyOpened", "load_config", "valida_usuari", "ExportNotAllowedError", "SaveFinalReport",
]
