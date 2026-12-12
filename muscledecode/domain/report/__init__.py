"""Informe traçable (R4, secció 9.4): troballes, frases ancorades i plantilles Jinja2. Sense disc."""

from .builder import ReportNotReadyError, build_report
from .contract import Report, ReportContractError, ReportSentence, check_report, resolve_camp
from .findings import findings_from_fingerprint
from .render import render_report

__all__ = [
    "Report", "ReportContractError", "ReportNotReadyError", "ReportSentence", "build_report", "check_report",
    "findings_from_fingerprint", "render_report", "resolve_camp",
]
