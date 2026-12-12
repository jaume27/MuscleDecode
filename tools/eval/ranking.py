"""Mètriques del rànquing del Motor 2 i del Conformal (secció 12.2).

Convencions [PROPOSTA]:

- Cada cas dona ``{hipotesi: S}`` (``None`` si el Motor 2 s'ha abstingut) o una llista de
  ``DiseaseScore``. ``veritat`` és el diagnòstic de referència de cada cas.
- Rang de la classe correcta: posició (1 = primera) entre les hipòtesis puntuades, ordenades de més
  a menys ``S``. Amb **empats** es pren la posició **pessimista** (la darrera del grup empatat).
- Si la classe correcta s'ha abstingut o no és al catàleg, el cas no té rang: compta com a
  error a top-k i com a 0 al MRR, i surt a ``n_sense_rang``. **No** s'exclou en silenci.
- ``cobertura``: proporció de casos en què la classe correcta té puntuació. ``abstencio``:
  proporció mitjana d'hipòtesis abstingudes per cas.
- Comparar amb pesos iguals = cridar ``ranking_metrics`` amb els dos rànquings.
- Els casos han de ser pacients diferents; un mateix pacient no compta dues vegades.
"""

from __future__ import annotations

import math
from numbers import Real
from typing import Any, Iterable, Mapping, Optional, Sequence, Union

import numpy as np

from muscledecode.model.types import DiseaseScore

__all__ = ["rank_of", "ranking_metrics", "conformal_metrics"]

Scores = Union[Mapping[str, Optional[float]], Iterable[DiseaseScore]]


def _as_map(scores: Scores) -> dict[str, Optional[float]]:
    if isinstance(scores, Mapping):
        out = dict(scores)
    else:
        out = {}
        for d in scores:
            if not isinstance(d, DiseaseScore):
                raise TypeError("s'esperava un dict {hipotesi: S} o una llista de DiseaseScore")
            if d.hipotesi in out:
                raise ValueError(f"hipòtesi repetida: {d.hipotesi!r}")
            out[d.hipotesi] = None if d.abstencio else d.S
    for h, s in out.items():
        # Real de Python o de numpy (DiseaseScore admet tots dos), però mai booleà.
        if s is not None and (isinstance(s, (bool, np.bool_)) or not isinstance(s, Real) or not math.isfinite(s)):
            raise ValueError(f"S no vàlid per a {h!r}: {s!r}")
        out[h] = None if s is None else float(s)
    return out


def rank_of(scores: Scores, veritat: str) -> Optional[int]:
    """Rang pessimista de ``veritat`` (1 = primera); ``None`` si no té puntuació."""
    m = _as_map(scores)
    s = m.get(veritat)
    if s is None:
        return None
    return sum(1 for v in m.values() if v is not None and v >= s)


def ranking_metrics(scores: Sequence[Scores], veritat: Sequence[str], *, k: Sequence[int] = (1, 3)) -> dict[str, Any]:
    """Top-k, rang, MRR, cobertura i abstenció sobre ``n`` casos (un per pacient)."""
    if len(scores) != len(veritat) or not scores:
        raise ValueError("cal la mateixa quantitat (> 0) de rànquings i de veritats")
    if not all(isinstance(x, int) and not isinstance(x, bool) and x >= 1 for x in k):
        raise ValueError("k ha de contenir enters ≥ 1")
    maps = [_as_map(s) for s in scores]
    ranks = [rank_of(m, v) for m, v in zip(maps, veritat)]
    n = len(ranks)
    ranked = [r for r in ranks if r is not None]
    out: dict[str, Any] = {"n_casos": n, "n_sense_rang": n - len(ranked)}
    for kk in sorted(set(k)):
        out[f"top_{kk}"] = sum(1 for r in ranked if r <= kk) / n
    out["mrr"] = sum(1.0 / r for r in ranked) / n
    out["rang_mitja"] = float(np.mean(ranked)) if ranked else math.nan
    out["rang_mediana"] = float(np.median(ranked)) if ranked else math.nan
    out["cobertura"] = len(ranked) / n
    out["abstencio"] = float(np.mean([sum(v is None for v in m.values()) / len(m) if m else 1.0 for m in maps]))
    return out


def conformal_metrics(sets: Sequence[Optional[Sequence[str]]], veritat: Sequence[str]) -> dict[str, Any]:
    """Cobertura empírica i mida mitjana dels conjunts conformals (``None`` = mòdul inactiu)."""
    if len(sets) != len(veritat) or not sets:
        raise ValueError("cal la mateixa quantitat (> 0) de conjunts i de veritats")
    actius = [(list(c), v) for c, v in zip(sets, veritat) if c is not None]
    out: dict[str, Any] = {"n_casos": len(sets), "n_inactiu": len(sets) - len(actius)}
    if not actius:
        out.update(cobertura_empirica=math.nan, mida_mitjana=math.nan, cobertura_per_classe={})
        return out
    out["cobertura_empirica"] = sum(v in c for c, v in actius) / len(actius)
    out["mida_mitjana"] = float(np.mean([len(c) for c, _ in actius]))
    per: dict[str, list[bool]] = {}
    for c, v in actius:
        per.setdefault(v, []).append(v in c)
    out["cobertura_per_classe"] = {k: {"n": len(x), "cobertura": sum(x) / len(x)} for k, x in sorted(per.items())}
    return out
