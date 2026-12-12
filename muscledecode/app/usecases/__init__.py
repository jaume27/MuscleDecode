"""Casos d'ús de l'app (secció 9.1). Cap importa Qt."""
from muscledecode.app.usecases.apply_decision import ApplyDecision, ReviewError, pending_findings
from muscledecode.app.usecases.build_report import BuildReport, BuiltReport, ReportBlockedError
from muscledecode.app.usecases.compare_patterns import ComparePatterns, PatternsError
from muscledecode.app.usecases.close_study import CloseStudy
from muscledecode.app.usecases.expert_route import AnalyzeExpertAnnotations
from muscledecode.app.usecases.musclemap_route import EstatMuscleMap, estat_musclemap
from muscledecode.app.usecases.open_study import OpenStudy
from muscledecode.app.usecases.run_analysis import RunAnalysis
from muscledecode.app.usecases.save_report import ExportNotAllowedError, SaveFinalReport
from muscledecode.app.usecases.segment_thighs import SegmentThighs

__all__ = [
    "SegmentThighs", "EstatMuscleMap", "estat_musclemap",
    "AnalyzeExpertAnnotations", "ApplyDecision", "BuildReport", "BuiltReport", "CloseStudy",
    "ComparePatterns", "OpenStudy", "PatternsError", "ReportBlockedError", "ReviewError",
    "RunAnalysis", "pending_findings", "ExportNotAllowedError", "SaveFinalReport",
]
