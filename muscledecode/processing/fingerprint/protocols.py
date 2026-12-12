"""Interfícies estructurals dels objectes de R2 que llegeix el builder [PROPOSTA D5].

``build_fingerprint`` rep el ``FusedVolume`` i el ``QCReport`` de R2 (``processing.preproc`` i
``processing.qc``). Per no acoblar R4 al codi intern de R2, aquí només es declaren els camps de la
PROPOSTA de la secció 9.2 que es fan servir. Qualsevol objecte amb aquests atributs serveix (duck
typing); R2 no ha de canviar res.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Protocol, Sequence, runtime_checkable

__all__ = ["FusedLike", "QCLike"]


@runtime_checkable
class FusedLike(Protocol):
    """Camps de ``FusedVolume`` (R2) que van al bloc ``adquisicio``."""

    estacions: Sequence[tuple[Optional[str], str]]  # (estació, series_uid), ordre pelvis → peu
    buits_mm: Sequence[tuple[float, float]]  # (min, max) de la coordenada S, mm
    moviment_entre_estacions: bool


@runtime_checkable
class QCLike(Protocol):
    """Camps de ``QCReport`` (R2) que van als blocs ``qc`` i ``capacitats``.

    ``no_avaluat`` (comprovacions de QC no fetes) és opcional: si hi és, es copia a ``qc``.
    """

    puntuacio_estacio: Mapping[str, float]
    incidencies: Sequence[Mapping[str, Any]]  # {"tipus", "abast", "efecte", "detall"?}
    capacitats: Mapping[str, bool]
    error_orientacio: bool
