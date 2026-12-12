"""Motor 2: compatibilitat radiològica ponderada amb patrons publicats (secció 6.4, [GA §8]).

**Extensió exploratòria**: només s'ha de mostrar si els mentors l'aproven (ho decideix ``app``).
La sortida és un **rànquing de compatibilitat 0–100, mai una probabilitat diagnòstica**.

Fórmules (secció 6.4)::

    w(i,d,x) = D(i,d) · E(i,d) · A(i,d,x) · Q(i,x)
    s(x,d)   = Σ_{i∈A_d} w · l_i  /  Σ_{i∈A_d} w        (no-conformitat, 0 = concordança)
    S(x,d)   = 100 · (1 − s(x,d))                        (compatibilitat; 85 ≠ 85 % de probabilitat)
    cobertura = Σ_{i∈A_d} w  /  Σ_{i∈F_d} D·E·A          (denominador abans d'excloure per qualitat)

Modes de pes (``pesos``):

- ``"iguals"`` (baseline): ``D·E·A = 1`` per a tota característica pertinent.
- ``"ordinal"``: ``D·E·A = ordinal ∈ {1, 2, 3}`` [GA]. **Heurístic, pendent de revisió experta**:
  emet ``HeuristicWeightWarning``. Si a alguna característica li falta l'ordinal, la hipòtesi s'absté.
- ``"factors"``: ``D·E·A`` dels factors de la base (0–1). Si en falta algun, la hipòtesi s'absté.

Regles:

- ``l_i`` és **binari** per condició (0 complerta, 1 no complerta). Una condició sense costat
  s'avalua als dos costats i es fa la **mitjana**: els dos costats no són dues evidències independents.
- Una característica no avaluable (múscul absent, mesura ``no_avaluable``, ``Q = 0``) és
  **desconeguda**: no compta ni a favor ni en contra, i baixa la cobertura.
- No se sumen log-LR assumint independència. Les evidències correlacionades s'agrupen
  (``Feature.grup``) i el pes bibliogràfic de cada grup es limita a ``ScoringPolicy.limit_pes_grup``.
- **Abstenció** si no hi ha política configurada, si no hi ha característiques, si el pes
  bibliogràfic o el denominador són 0, o si la cobertura és inferior a ``cobertura_minima``.
- El Motor 2 consumeix només el fingerprint estructurat i **no el modifica**.

TODO(pendent): ``cobertura_minima`` i ``limit_pes_grup`` no tenen valor a cap font. No hi ha valor
per defecte: sense ``ScoringPolicy`` totes les hipòtesis s'abstenen.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Literal, Mapping, Optional

from muscledecode.model.types import DiseaseScore

from .kb import Feature, KnowledgeBase
from .rules import _region_index, evaluate_condition

__all__ = ["ScoringPolicy", "FeatureContribution", "HeuristicWeightWarning", "score_compatibility",
           "score_compatibility_detailed", "default_quality", "Pesos"]

Pesos = Literal["iguals", "ordinal", "factors"]
QualityFn = Callable[[Mapping[str, Any], str], float]


class HeuristicWeightWarning(UserWarning):
    """Els pesos no surten de la literatura: s'han de revisar amb experts abans d'usar-los."""


@dataclass(frozen=True)
class ScoringPolicy:
    """Política de cobertura i grups. S'ha de **congelar abans del test** (secció 6.4).

    Args:
        cobertura_minima: cobertura ∈ [0, 1] per sota de la qual la hipòtesi s'absté.
        limit_pes_grup: pes bibliogràfic màxim d'un grup d'evidència (en les unitats del mode de
            pes), o ``None`` per no limitar-lo (decisió explícita).
        estats_admesos: ``evidence_status`` que compten (per defecte, només ``verificat``).
    """

    cobertura_minima: float
    limit_pes_grup: Optional[float]
    estats_admesos: tuple[str, ...] = ("verificat",)

    def __post_init__(self) -> None:
        if not (isinstance(self.cobertura_minima, (int, float)) and 0 <= self.cobertura_minima <= 1):
            raise ValueError("cobertura_minima ha de ser a [0, 1]")
        if self.limit_pes_grup is not None and not (math.isfinite(self.limit_pes_grup) and self.limit_pes_grup > 0):
            raise ValueError("limit_pes_grup ha de ser None o un nombre > 0")


@dataclass(frozen=True)
class FeatureContribution:
    """Contribució d'una característica, per explicar el rànquing."""

    feature_id: str
    grup: str
    pes_bibliografic: float  # D·E·A després del límit de grup
    Q: Optional[float]
    w: float  # pes efectiu (0 si desconeguda)
    l: Optional[float]  # discrepància 0–1, None si desconeguda
    detall: tuple[str, ...]  # resultat per costat


def default_quality(fp: Mapping[str, Any], id_regio: str) -> float:
    """Q per defecte [PROPOSTA, heurística]: la ``confianca`` de la segmentació de la regió.

    - Regió sense ``segmentacio`` (Ruta C, anotació experta): ``Q = 1``.
    - ``segmentacio.estat = no_identificable``: ``Q = 0`` (s'exclou).
    - Sense ``confianca``: ``Q = 1``.
    """
    reg = _region_index(fp).get(id_regio)
    if reg is None:
        return 0.0
    seg = reg.get("segmentacio")
    if seg is None:
        return 1.0
    if seg.get("estat") != "ok":
        return 0.0
    c = seg.get("confianca")
    return 1.0 if c is None else float(c)


def _base_weight(f: Feature, pesos: Pesos) -> Optional[float]:
    if pesos == "iguals":
        return 1.0
    if pesos == "ordinal":
        return None if f.ordinal is None else float(f.ordinal)
    if None in (f.D, f.E, f.A):
        return None
    return float(f.D) * float(f.E) * float(f.A)  # type: ignore[arg-type]


def _cap_groups(feats: list[Feature], base: dict[str, float], cap: Optional[float]) -> dict[str, float]:
    if cap is None:
        return dict(base)
    out = dict(base)
    for g in sorted({f.grup for f in feats}):
        ids = [f.id for f in feats if f.grup == g]
        tot = sum(base[i] for i in ids)
        if tot > cap:
            for i in ids:
                out[i] = base[i] * cap / tot
    return out


def _check_q(q: Any, muscul: str) -> float:
    q = float(q)
    if not 0 <= q <= 1 or not math.isfinite(q):
        raise ValueError(f"Q={q!r} fora de [0, 1] per a {muscul}")
    return q


def _evaluate_feature(fp, index, f: Feature, quality: QualityFn) -> tuple[Optional[float], Optional[float], tuple[str, ...]]:
    c = f.condicio
    conds = [c] if c.has_side else [c.on_side("D"), c.on_side("E")]
    ls, qs, det = [], [], []
    for cs in conds:
        o = evaluate_condition(fp, cs, _index=index)
        # Preservació relativa: la comparació només és tan fiable com el pitjor dels dos músculs.
        q = min(_check_q(quality(fp, m), m) for m in (cs.muscul, cs.comparar_amb) if m is not None)
        if o.estat == "no_avaluable":
            det.append(f"{cs.muscul}: desconegut ({o.motiu})")
        elif q == 0:
            det.append(f"{cs.muscul}: exclòs per qualitat (Q = 0)")
        else:
            ls.append(0.0 if o.estat == "complerta" else 1.0)
            qs.append(q)
            det.append(f"{cs.muscul}: {o.estat}")
    if not ls:
        return None, None, tuple(det)
    return sum(ls) / len(ls), sum(qs) / len(qs), tuple(det)


def _abstain(h: str, motiu: str, cobertura: float = 0.0, desconeguts: Iterable[str] = ()) -> DiseaseScore:
    return DiseaseScore(h, None, min(max(cobertura, 0.0), 1.0), [], [], sorted(desconeguts), abstencio=True,
                        motiu_abstencio=motiu)


def _score_one(fp, index, h: str, feats: list[Feature], pesos: Pesos, policy: ScoringPolicy,
               quality: QualityFn) -> tuple[DiseaseScore, list[FeatureContribution]]:
    if not feats:
        return _abstain(h, "Cap característica bibliogràfica verificada per a aquesta hipòtesi."), []
    base: dict[str, float] = {}
    for f in feats:
        b = _base_weight(f, pesos)
        if b is None:
            return _abstain(h, f"Mode de pes '{pesos}': falta el pes de {f.id} (no s'inventa)."), []
        base[f.id] = b
    base = _cap_groups(feats, base, policy.limit_pes_grup)
    total_bib = sum(base.values())
    contribs: list[FeatureContribution] = []
    num = den = 0.0
    a_favor, en_contra, descon = [], [], []
    for f in feats:
        l, q, det = _evaluate_feature(fp, index, f, quality)
        b = base[f.id]
        if l is None or b == 0:
            descon.append(f.id)
            contribs.append(FeatureContribution(f.id, f.grup, b, q, 0.0, None, det))
            continue
        w = b * float(q)  # type: ignore[arg-type]
        num += w * l
        den += w
        if l < 1:
            a_favor.append(f.id)
        if l > 0:
            en_contra.append(f.id)
        contribs.append(FeatureContribution(f.id, f.grup, b, q, w, l, det))
    if total_bib <= 0:
        return _abstain(h, "Pes bibliogràfic total zero.", 0.0, descon), contribs
    cobertura = den / total_bib
    if den <= 0:
        return _abstain(h, "Denominador zero: cap característica avaluable amb pes (evidència insuficient).",
                        cobertura, descon), contribs
    if cobertura < policy.cobertura_minima:
        return _abstain(h, f"Cobertura {cobertura:.2f} inferior a la mínima {policy.cobertura_minima:.2f}.",
                        cobertura, descon), contribs
    s = num / den
    S = 100.0 * (1.0 - s)
    return DiseaseScore(h, S, min(cobertura, 1.0), sorted(a_favor), sorted(en_contra), sorted(descon),
                        abstencio=False), contribs


def score_compatibility_detailed(
    fp: Mapping[str, Any], kb: KnowledgeBase, pesos: Pesos = "iguals", *,
    policy: Optional[ScoringPolicy] = None, quality: QualityFn = default_quality,
) -> tuple[list[DiseaseScore], dict[str, list[FeatureContribution]]]:
    """Com ``score_compatibility``, però també retorna la contribució de cada característica."""
    if pesos not in ("iguals", "ordinal", "factors"):
        raise ValueError(f"pesos={pesos!r} ha de ser iguals, ordinal o factors")
    if not isinstance(kb, KnowledgeBase):
        raise TypeError("kb ha de ser una KnowledgeBase")
    if pesos == "ordinal":
        warnings.warn("Pesos ordinals 1–3: heurístics, pendents de revisió experta.", HeuristicWeightWarning, stacklevel=3)
    hyps = kb.hipotesis()
    if policy is None:
        return [_abstain(h, "Política de cobertura no configurada (pendent dels mentors).") for h in hyps], {}
    index = _region_index(fp)
    scores, details = [], {}
    for h in hyps:
        sc, det = _score_one(fp, index, h, kb.for_hypothesis(h, policy.estats_admesos), pesos, policy, quality)
        if pesos == "factors" and any(f.heuristic for f in kb.for_hypothesis(h, policy.estats_admesos)):
            warnings.warn(f"{h}: alguns factors són heurístics.", HeuristicWeightWarning, stacklevel=3)
        scores.append(sc)
        details[h] = det
    # Rànquing: puntuades de més a menys compatibles; abstencions al final. Empats per nom.
    scores.sort(key=lambda d: (d.abstencio, -(d.S or 0.0), d.hipotesi))
    return scores, details


def score_compatibility(
    fp: Mapping[str, Any], kb: KnowledgeBase, pesos: Pesos = "iguals", *,
    policy: Optional[ScoringPolicy] = None, quality: QualityFn = default_quality,
) -> list[DiseaseScore]:
    """Puntua la compatibilitat de ``fp`` amb cada hipòtesi de ``kb`` (secció 9.4).

    Returns:
        ``DiseaseScore`` ordenats: primer els puntuats (``S`` de més gran a més petit), després
        les abstencions. Sense ``policy``, totes s'abstenen.
    """
    return score_compatibility_detailed(fp, kb, pesos, policy=policy, quality=quality)[0]
