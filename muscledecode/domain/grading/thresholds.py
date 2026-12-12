"""Llindars de les escales derivades (R3 · JA-3). Secció 3.8 i 9.3 del document mestre.

Cada llindar declara d'on surt. Per a Mercuri amb la fracció d'àrea amb senyal de greix en T1:

| Tall | Valor | Origen | Font |
|---|---|---|---|
| 2 \\| 3 | 30 % | publicat | Li 2015 |
| 3 \\| 4 | 60 % | publicat | Li 2015, Brogna 2020 |
| 0 \\| 1, 1 \\| 2, 4 \\| 5 | — | calibrat localment ([PS]): **no el tenim** | — |

**Decisió D4 (pendent de l'equip, EQ-1).** Com es marca un grau que cau en un tram sense calibrar
(< 30 % o > 60 %). `politica_no_calibrat` és **obligatòria i sense valor per defecte**:

- ``"no_avaluable"``: el grau surt ``no_avaluable`` amb ``LLINDAR_NO_CALIBRAT``; la fracció contínua
  continua a ``mesures``.
- ``"rang"``: el grau surt com a text, ``"0–2"`` o ``"4–5"`` (el que permeten els talls publicats).
  Les regles de signes que comparen enters (p. ex. el trefoil) no el podran avaluar.

No s'inventa cap llindar: per calibrar 0/1, 1/2 i 4/5 calen les lectures del radiòleg (Q7).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal, Mapping, get_args

__all__ = ["CLAUS_CONFIG", "POLITIQUES", "PoliticaNoCalibrat", "REFERENCIES", "TALL_2_3_PCT", "TALL_3_4_PCT",
           "Thresholds"]

PoliticaNoCalibrat = Literal["no_avaluable", "rang"]
POLITIQUES: tuple[str, ...] = get_args(PoliticaNoCalibrat)

#: Talls publicats (taula de la secció 3.8, [PS 3.3]).
TALL_2_3_PCT = 30.0
TALL_3_4_PCT = 60.0

#: Cites (document mestre, 17.1) de les referències que posen les escales a `criteri_ref`.
REFERENCIES: dict[str, str] = {
    "li_2015": "Li et al. 2015. Neuromuscul Disord 25:375–380 · progressió de la infiltració grassa de cuixa per edat",
    "brogna_2020": "Brogna et al. 2020. J Neurol 267:898–912 · AME 2 i 3, greix i atròfia",
}

#: Claus acceptades per `Thresholds.des_de_config` (secció de `config/default.yaml`).
CLAUS_CONFIG: tuple[str, ...] = ("politica_no_calibrat", "tall_2_3_pct", "tall_3_4_pct")


@dataclass(frozen=True)
class Thresholds:
    """Llindars de Mercuri sobre `fraccio_area_greix_t1` (%). Vegeu el docstring del mòdul."""

    politica_no_calibrat: PoliticaNoCalibrat
    tall_2_3_pct: float = TALL_2_3_PCT
    tall_3_4_pct: float = TALL_3_4_PCT
    ref_2_3: tuple[str, ...] = ("li_2015",)
    ref_3_4: tuple[str, ...] = ("li_2015", "brogna_2020")

    def __post_init__(self) -> None:
        if self.politica_no_calibrat not in POLITIQUES:
            raise ValueError(f"politica_no_calibrat={self.politica_no_calibrat!r}; vàlides: {POLITIQUES} "
                             "(decisió D4, sense valor per defecte)")
        for nom in ("tall_2_3_pct", "tall_3_4_pct"):
            v = getattr(self, nom)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 < v < 100:
                raise ValueError(f"{nom} ha de ser un percentatge finit entre 0 i 100, no {v!r}")
        if not self.tall_2_3_pct < self.tall_3_4_pct:
            raise ValueError("tall_2_3_pct ha de ser més petit que tall_3_4_pct")
        for nom in ("ref_2_3", "ref_3_4"):
            refs = getattr(self, nom)
            if not isinstance(refs, tuple) or not refs or not all(isinstance(r, str) and r for r in refs):
                raise ValueError(f"{nom} ha de ser una tupla no buida d'identificadors de referència")

    @property
    def origen(self) -> str:
        """Els dos talls que fa servir aquest mòdul són publicats."""
        return "publicat"

    @classmethod
    def des_de_config(cls, seccio: Mapping[str, Any]) -> "Thresholds":
        """Des d'una secció de configuració. Falla en tancat: clau desconeguda o política absent."""
        desconegudes = set(seccio) - set(CLAUS_CONFIG)
        if desconegudes:
            raise ValueError(f"claus de configuració desconegudes per a grading: {sorted(desconegudes)}")
        if "politica_no_calibrat" not in seccio:
            raise ValueError("falta politica_no_calibrat (decisió D4): no té valor per defecte")
        return cls(**{k: seccio[k] for k in CLAUS_CONFIG if k in seccio})
