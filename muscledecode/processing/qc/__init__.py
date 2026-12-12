"""R2 · Control de qualitat (secció 9.2 del document mestre)."""

from .compartments import (
    MATRIU_EFECTES,
    MESURES,
    QCCompartiments,
    efectes_compartiments,
    interval_continu,
    qc_compartiments,
)
from .report import DEFAULT_QC_PARAMS, DEFAULT_QC_PARAMS_EXTRA, QCReport, run_qc

__all__ = [
    "DEFAULT_QC_PARAMS", "DEFAULT_QC_PARAMS_EXTRA", "MATRIU_EFECTES", "MESURES", "QCCompartiments", "QCReport",
    "efectes_compartiments", "interval_continu", "qc_compartiments", "run_qc",
]
