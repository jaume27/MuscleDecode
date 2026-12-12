"""Conformal Prediction (opcional, secció 6.4, [GA §9]; Angelopoulos i Bates, arXiv:2107.07511).

Mòdul separat i **inactiu per defecte**: sense un calibratge independent declarat, no produeix cap
conjunt i ``Suggestion.conjunt_conformal`` queda a ``None``. Complementa els pesos del Motor 2, però
no els determina.

Procediment (split conformal):

1. Congelar Motor 1, base de coneixement, pesos i la no-conformitat ``s(x,d)``.
2. ``n`` pacients de calibratge **independents**, amb diagnòstic de referència dins del catàleg,
   processats amb la mateixa pipeline. ``s_i = s(x_i, y_i)``.
3. ``k = ⌈(n + 1)(1 − α)⌉``. Si ``k ≤ n``, ``q`` és el ``k``-èssim valor ordenat; si ``k > n``,
   ``q = +∞`` (conjunt trivial: totes les classes).
4. RM nova: conjunt = classes amb ``s(x,d) ≤ q``.

Garantia: **marginal**, ``P(Y ∈ C(X)) ≥ 1 − α`` sota intercanviabilitat. No és per pacient, ni per
malaltia, ni per a classes fora del catàleg. La cota superior ``1 − α + 1/(n+1)`` del paper només
val sense empats; amb discrepàncies binàries hi haurà molts empats i només es manté la inferior.

Mínim teòric de ``n`` perquè ``q`` sigui finit: 9 (α = 0,10), 19 (α = 0,05), 99 (α = 0,01).
**No** són mides recomanades. Talls i músculs d'un mateix pacient no són pacients independents.

Diferència amb el codi de [GA §9.1]: ``k`` es calcula amb aritmètica racional exacta
(``fractions.Fraction``) perquè l'error de coma flotant no canviï ``k`` (p. ex. ``150 · (1 − 0,18)`` dona
123,00000000000001 i ``ceil`` en fa 124).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Iterable, Mapping, Optional, Sequence

import numpy as np

from muscledecode.model.types import DiseaseScore

__all__ = [
    "conformal_threshold", "prediction_set", "min_calibration_size", "CalibrationSet", "ConformalPredictor",
    "nonconformity_from_scores", "THEORETICAL_MINIMUMS",
]


def _alpha(alpha: float) -> Fraction:
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1")
    return Fraction(str(alpha))


def _k(n: int, alpha: float) -> int:
    return math.ceil((n + 1) * (1 - _alpha(alpha)))


def min_calibration_size(alpha: float) -> int:
    """Mínim ``n`` amb ``k ≤ n`` (llindar finit). No és una mida recomanada."""
    a = _alpha(alpha)
    return math.ceil((1 - a) / a)


THEORETICAL_MINIMUMS: Mapping[float, int] = {0.10: min_calibration_size(0.10), 0.05: min_calibration_size(0.05),
                                             0.01: min_calibration_size(0.01)}


def conformal_threshold(calibration_scores: Sequence[float], alpha: float = 0.1) -> float:
    """Quantil conformal ``q`` de les puntuacions de no-conformitat de calibratge.

    Raises:
        ValueError: vector buit, no finit o ``alpha`` fora de (0, 1).
    """
    scores = np.asarray(calibration_scores, dtype=float)
    if scores.ndim != 1 or scores.size == 0 or not np.isfinite(scores).all():
        raise ValueError("Calibration scores must be a non-empty finite vector")
    n = int(scores.size)
    k = _k(n, alpha)
    return float(np.sort(scores)[k - 1]) if k <= n else float("inf")


def prediction_set(candidate_scores: Mapping[str, Optional[float]], q: float) -> list[str]:
    """Classes amb ``s(x,d) ≤ q``, ordenades de més a menys compatibles (l'ordre no és la cobertura).

    Una hipòtesi sense puntuació (``None``, abstenció del Motor 2) **es manté** dins del conjunt:
    no es pot excloure el que no s'ha pogut mesurar [PROPOSTA]. Va al final.
    """
    if math.isnan(q):
        raise ValueError("q no pot ser NaN")
    scored = sorted(((s, d) for d, s in candidate_scores.items() if s is not None and s <= q), key=lambda t: (t[0], t[1]))
    unscored = sorted(d for d, s in candidate_scores.items() if s is None)
    return [d for _, d in scored] + unscored


def nonconformity_from_scores(scores: Iterable[DiseaseScore]) -> dict[str, Optional[float]]:
    """``s(x,d) = 1 − S/100`` per a cada hipòtesi (``None`` si s'ha abstingut)."""
    return {d.hipotesi: (None if d.S is None else 1.0 - d.S / 100.0) for d in scores}


@dataclass(frozen=True)
class CalibrationSet:
    """Puntuacions de calibratge, **una per pacient**.

    ``independent`` l'ha de declarar qui construeix el conjunt: pacients independents del
    desenvolupament i del test, diagnòstic de referència dins del catàleg, mateixa pipeline.
    """

    scores: tuple[float, ...]
    independent: bool
    descripcio: str = ""


class ConformalPredictor:
    """Envolcall que manté el mòdul **inactiu** fins que hi ha un calibratge vàlid."""

    def __init__(self, calibration: Optional[CalibrationSet] = None, alpha: float = 0.1) -> None:
        self.alpha = alpha
        _alpha(alpha)
        self.q: Optional[float] = None
        self.motiu_inactiu: Optional[str] = None
        if calibration is None:
            self.motiu_inactiu = "Sense conjunt de calibratge: no s'anuncia cap cobertura."
        elif not calibration.independent:
            self.motiu_inactiu = "El calibratge no està declarat com a independent."
        elif len(calibration.scores) < min_calibration_size(alpha):
            self.motiu_inactiu = (f"n = {len(calibration.scores)} < {min_calibration_size(alpha)} "
                                  f"(mínim teòric per α = {alpha}): el conjunt seria trivial.")
        else:
            self.q = conformal_threshold(calibration.scores, alpha)

    @property
    def active(self) -> bool:
        return self.q is not None and math.isfinite(self.q)

    def predict(self, scores: Iterable[DiseaseScore]) -> Optional[list[str]]:
        """Conjunt conformal, o ``None`` si el mòdul és inactiu."""
        if not self.active:
            return None
        return prediction_set(nonconformity_from_scores(scores), self.q)  # type: ignore[arg-type]
