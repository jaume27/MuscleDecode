"""Capa `io` (R1): obrir estudis DICOM en memòria, sense escriure res al disc (secció 9.1).

`io` no importa `processing` ni `domain` (capes germanes) ni Qt.
"""
from muscledecode.io.anonymity import safe_header
from muscledecode.io.dicom.sequence import classify_sequence
from muscledecode.io.sources.dicom_folder import open_any
from muscledecode.io.sources.synthetic import SyntheticStudyRef, synthetic_ref
from muscledecode.io.study import (
    ReadIncidence,
    StudyReadError,
    StudyReadResult,
    StudyRef,
    list_studies,
    read_study,
    read_study_detailed,
)

__all__ = [
    "ReadIncidence",
    "StudyReadError",
    "StudyReadResult",
    "StudyRef",
    "SyntheticStudyRef",
    "classify_sequence",
    "list_studies",
    "open_any",
    "read_study",
    "read_study_detailed",
    "safe_header",
    "synthetic_ref",
]
