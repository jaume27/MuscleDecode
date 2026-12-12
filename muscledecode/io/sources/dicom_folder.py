"""Font «carpeta DICOM» i despatx per tipus de referència."""
from __future__ import annotations

from muscledecode.io.study import StudyReadResult, StudyRef, read_study_detailed


def open_any(ref: StudyRef) -> StudyReadResult:
    """Llegeix una referència de qualsevol font: sintètica (en memòria) o carpeta DICOM."""
    from muscledecode.io.sources.synthetic import SyntheticStudyRef, read_synthetic

    if isinstance(ref, SyntheticStudyRef):
        return read_synthetic(ref)
    return read_study_detailed(ref)
