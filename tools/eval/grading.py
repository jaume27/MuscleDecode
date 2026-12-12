"""Acord de graus ordinals (Mercuri) amb el radiòleg: kappa ponderada, MAE i matriu de confusió
(secció 12.2: «només si la mostra ho permet»).

Convencions [PROPOSTA D19]:

- Kappa de Cohen ponderada, **quadràtica** per defecte (``"linear"`` opcional). Els pesos usen
  el valor del grau, així que afegir categories sense observacions no canvia la kappa.
  ``categories`` (p. ex. ``range(6)`` per a Mercuri 0–5) valida que cap grau en surti; si no es
  passa, s'usa la unió ordenada dels graus observats.
- ``nan`` (amb avís) si només hi ha una categoria o si l'acord esperat per atzar és total.
- ``weighted_kappa`` i ``mae_ordinal`` no accepten graus absents (``None``): un grau no avaluable
  no és un 0. ``grade_agreement`` els separa i en dona el recompte.
- Amb un sol pacient, els músculs no són observacions independents (secció 12.3).
"""

from __future__ import annotations

import math
import warnings
from typing import Any, Iterable, Literal, Optional, Sequence

import numpy as np

__all__ = ["weighted_kappa", "mae_ordinal", "confusion_matrix", "grade_agreement"]


def _pairs(auto: Sequence[Any], expert: Sequence[Any]) -> tuple[list[int], list[int]]:
    auto, expert = list(auto), list(expert)
    if len(auto) != len(expert):
        raise ValueError("auto i expert han de tenir la mateixa longitud")
    if not auto:
        raise ValueError("cal almenys una parella de graus")
    for v in auto + expert:
        if v is None:
            raise ValueError("hi ha graus absents (None): filtra'ls abans o fes servir grade_agreement")
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)):
            raise ValueError(f"els graus han de ser enters ordinals: {v!r}")
    return [int(v) for v in auto], [int(v) for v in expert]


def _categories(a: list[int], e: list[int], categories: Optional[Iterable[int]]) -> list[int]:
    if categories is None:
        return sorted(set(a) | set(e))
    cats = [int(c) for c in categories]
    if len(set(cats)) != len(cats) or cats != sorted(cats):
        raise ValueError("categories ha de ser una seqüència creixent sense repeticions")
    missing = (set(a) | set(e)) - set(cats)
    if missing:
        raise ValueError(f"graus fora de les categories: {sorted(missing)}")
    return cats


def confusion_matrix(auto: Sequence[int], expert: Sequence[int], categories: Optional[Iterable[int]] = None) -> tuple[list[int], np.ndarray]:
    """Matriu de confusió (files: automàtic, columnes: expert) i les categories en ordre."""
    a, e = _pairs(auto, expert)
    cats = _categories(a, e, categories)
    idx = {c: i for i, c in enumerate(cats)}
    m = np.zeros((len(cats), len(cats)), dtype=int)
    for x, y in zip(a, e):
        m[idx[x], idx[y]] += 1
    return cats, m


def weighted_kappa(auto: Sequence[int], expert: Sequence[int], *, weights: Literal["quadratic", "linear"] = "quadratic",
                   categories: Optional[Iterable[int]] = None) -> float:
    """Kappa de Cohen ponderada entre graus automàtics i de l'expert."""
    if weights not in ("quadratic", "linear"):
        raise ValueError("weights ha de ser quadratic o linear")
    cats, obs = confusion_matrix(auto, expert, categories)
    k = len(cats)
    if k < 2:
        warnings.warn("kappa amb una sola categoria: nan", RuntimeWarning, stacklevel=2)
        return float("nan")
    pos = np.asarray(cats, dtype=float)
    diff = np.abs(pos[:, None] - pos[None, :]) / (pos[-1] - pos[0])
    w = diff ** 2 if weights == "quadratic" else diff
    n = obs.sum()
    exp = np.outer(obs.sum(axis=1), obs.sum(axis=0)) / n
    den = float((w * exp).sum())
    if den == 0:
        warnings.warn("kappa amb desacord esperat zero: nan", RuntimeWarning, stacklevel=2)
        return float("nan")
    return 1.0 - float((w * obs).sum()) / den


def mae_ordinal(auto: Sequence[int], expert: Sequence[int]) -> float:
    """Error absolut mitjà entre graus (en graus)."""
    a, e = _pairs(auto, expert)
    return float(np.mean(np.abs(np.asarray(a) - np.asarray(e))))


def grade_agreement(auto: Sequence[Optional[int]], expert: Sequence[Optional[int]], *,
                    categories: Optional[Iterable[int]] = None) -> dict[str, Any]:
    """Resum d'acord que separa les parelles amb algun grau absent (no avaluable)."""
    auto, expert = list(auto), list(expert)
    if len(auto) != len(expert):
        raise ValueError("auto i expert han de tenir la mateixa longitud")
    keep = [(x, y) for x, y in zip(auto, expert) if x is not None and y is not None]
    out: dict[str, Any] = {"n": len(keep), "n_auto_absent": sum(x is None for x in auto),
                           "n_expert_absent": sum(y is None for y in expert)}
    if not keep:
        out.update(kappa_quadratica=math.nan, mae=math.nan, categories=[], confusio=None)
        return out
    a, e = [p[0] for p in keep], [p[1] for p in keep]
    cats, m = confusion_matrix(a, e, categories)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        kappa = weighted_kappa(a, e, categories=cats)
    out.update(kappa_quadratica=kappa, mae=mae_ordinal(a, e), categories=cats, confusio=m.tolist())
    return out
