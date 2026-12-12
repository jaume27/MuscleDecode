"""Base de coneixement del Motor 2 (secció 9.4, [GA §7.2]) [PROPOSTA D13].

TODO(pendent): **no hi ha cap base real al repositori.** La matriu de signatures s'ha de construir
i revisar amb experts (pendents del rol, secció 9.4). Aquí només hi ha l'estructura, que es prova
amb perfils **ficticis**.

Cada ``Feature`` és una característica bibliogràfica pertinent per a una hipòtesi: una condició
sobre el fingerprint (mateix format que les regles de signes) més els factors de pes de la secció
6.4 i la procedència. Regles que fa complir la base:

- **No s'inventen freqüències**: els factors ``D``, ``E`` i ``A`` i el pes ``ordinal`` són opcionals.
  Un mode de pes que en necessiti un d'absent fa abstenir la hipòtesi (``scoring.py``).
- **Duplicats**: la mateixa condició per a la mateixa hipòtesi i la mateixa cohort
  (``cohort``, p. ex. els dos fitxers idèntics de Hayes 2024) només es compta una vegada. Els
  duplicats descartats queden a ``KnowledgeBase.duplicats``.
- Un múscul que un article no menciona **no té cap Feature**: és desconegut, mai preservat.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Literal, Mapping, Optional

from .rules import Condition, RuleError, _parse_condition

__all__ = ["Feature", "KnowledgeBase", "EvidenceStatus", "EVIDENCE_STATUSES", "GA_COLUMNS"]

EvidenceStatus = Literal["verificat", "pendent", "contradictori", "no_documentat"]
EVIDENCE_STATUSES: tuple[str, ...] = ("verificat", "pendent", "contradictori", "no_documentat")

GA_COLUMNS: tuple[str, ...] = (
    "disease", "gene", "phenotype", "muscle", "region", "side", "feature", "expected_pattern", "n_positive",
    "n_assessed", "n_patients", "population", "sequence", "grading_scale", "comparators", "source",
    "evidence_status", "limitations",
)
"""Columnes descriptives de [GA §7.2]; es guarden a ``Feature.metadades`` sense interpretar-les."""

_SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")
_KEYS = {"id", "hipotesi", "condicio", "grup", "D", "E", "A", "ordinal", "font", "cohort",
         "evidence_status", "heuristic", "metadades"}


def _factor(v: Any, name: str, fid: str) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1:
        raise RuleError(f"{fid}: {name} ha de ser null o un valor de [0, 1]")
    return float(v)


@dataclass(frozen=True)
class Feature:
    """Característica bibliogràfica pertinent per a una hipòtesi (una fila de la base)."""

    id: str
    hipotesi: str
    condicio: Condition
    grup: str  # grup d'evidència correlacionada (afectació global, selectivitat, radial…)
    font: str
    cohort: str  # identificador de cohort o article per detectar duplicats
    evidence_status: EvidenceStatus = "pendent"
    D: Optional[float] = None
    E: Optional[float] = None
    A: Optional[float] = None
    ordinal: Optional[int] = None  # 1 poc, 2 moderat, 3 fort (revisió experta)
    heuristic: bool = True  # True si el pes no surt d'un article
    metadades: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for k in ("id", "grup", "cohort"):
            if not isinstance(getattr(self, k), str) or not _SNAKE.match(getattr(self, k)):
                raise RuleError(f"Feature.{k}={getattr(self, k)!r} ha de ser snake_case")
        if not isinstance(self.hipotesi, str) or not self.hipotesi.strip():
            raise RuleError(f"{self.id}: cal la hipòtesi")
        if not isinstance(self.font, str) or not self.font.strip():
            raise RuleError(f"{self.id}: cal la font")
        if self.evidence_status not in EVIDENCE_STATUSES:
            raise RuleError(f"{self.id}: evidence_status={self.evidence_status!r} no és a {EVIDENCE_STATUSES}")
        if not self.condicio.calibrated:
            raise RuleError(f"{self.id}: la condició necessita un valor o comparar_amb (cap llindar no calibrat)")
        for k in ("D", "E", "A"):
            object.__setattr__(self, k, _factor(getattr(self, k), k, self.id))
        if self.ordinal is not None and (isinstance(self.ordinal, bool) or self.ordinal not in (1, 2, 3)):
            raise RuleError(f"{self.id}: ordinal ha de ser 1, 2, 3 o null")
        unknown = set(self.metadades) - set(GA_COLUMNS)
        if unknown:
            raise RuleError(f"{self.id}: metadades desconegudes {sorted(unknown)}")

    @property
    def dedup_key(self) -> tuple:
        c = self.condicio
        return (self.hipotesi, self.cohort, c.muscul, c.metrica, c.op, c.valor, c.comparar_amb)


@dataclass(frozen=True)
class KnowledgeBase:
    """Conjunt versionat de característiques. Es congela abans del test (secció 6.4)."""

    versio: str
    features: tuple[Feature, ...]
    duplicats: tuple[str, ...] = ()

    @classmethod
    def from_features(cls, versio: str, features: Iterable[Feature]) -> "KnowledgeBase":
        """Crea la base descartant duplicats (mateixa hipòtesi, condició i cohort)."""
        seen_ids: set[str] = set()
        seen: set[tuple] = set()
        kept: list[Feature] = []
        dups: list[str] = []
        for f in features:
            if not isinstance(f, Feature):
                raise TypeError("features ha de contenir Feature")
            if f.id in seen_ids:
                raise RuleError(f"id de característica repetit: {f.id!r}")
            seen_ids.add(f.id)
            if f.dedup_key in seen:
                dups.append(f.id)
                continue
            seen.add(f.dedup_key)
            kept.append(f)
        return cls(versio=versio, features=tuple(kept), duplicats=tuple(dups))

    @classmethod
    def from_records(cls, versio: str, records: Iterable[Mapping[str, Any]]) -> "KnowledgeBase":
        """Crea la base a partir de diccionaris (p. ex. llegits d'un YAML revisat)."""
        feats = []
        for i, r in enumerate(records):
            extra = set(r) - _KEYS
            if extra:
                raise RuleError(f"característica[{i}]: claus desconegudes {sorted(extra)}")
            kw = dict(r)
            kw["condicio"] = _parse_condition(r.get("condicio"), f"característica[{i}].condicio")
            feats.append(Feature(**kw))
        return cls.from_features(versio, feats)

    def hipotesis(self) -> list[str]:
        return sorted({f.hipotesi for f in self.features})

    def for_hypothesis(self, hipotesi: str, estats: Iterable[str] = ("verificat",)) -> list[Feature]:
        ok = set(estats)
        return [f for f in self.features if f.hipotesi == hipotesi and f.evidence_status in ok]
