"""Avaluació de signes publicats sobre el fingerprint (``signes[]``, secció 9.4).

``evaluate_signs(fp, rules)`` retorna, per cada regla, les condicions complertes, no complertes i
no avaluables, la font i el rendiment publicat. Mai és un diagnòstic: la frase de l'informe serà
«es compleixen *n* de *m* condicions del signe descrit per X».

Decisions:

- **Costat** [PROPOSTA D8]: una regla ``cada_costat`` s'avalua a cada costat per separat i dona
  dos resultats (``<signe>_d`` i ``<signe>_e``). Els dos costats mai se sumen com si fossin
  evidències independents (secció 5.12).
- **Llindar no calibrat** [FONT §9.4]: si alguna condició té ``valor: null``, el signe surt
  ``no_avaluable`` amb ``LLINDAR_NO_CALIBRAT`` i no s'avalua cap condició.
- **Condicions no avaluables** [PROPOSTA D10]: el signe és ``avaluable`` i la condició va a
  ``condicions_no_avaluables`` amb el motiu. Si **cap** condició és avaluable i totes ho són per
  un ``no_avaluable`` amb codi, el signe és ``no_avaluable`` amb el codi més freqüent dels
  subjacents (mai un codi nou). Si alguna falta perquè el múscul o la mètrica no hi són
  (desconegut), el signe queda ``avaluable`` amb 0 condicions avaluades i un avís.

Consumeix només el fingerprint estructurat (mai el heatmap) i **no el modifica**.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping, Optional

from muscledecode.model.types import Estat, MotiuNoAvaluable, SignResult

from .rules import ConditionOutcome, SignRule, _region_index, evaluate_condition

__all__ = ["evaluate_signs", "evaluate_rule"]


def _avis(rule: SignRule, extra: Optional[str] = None) -> Optional[str]:
    parts = [p for p in (rule.avis, "Regla provisional pendent del fitxer de pol." if rule.provisional else None, extra) if p]
    return " ".join(parts) if parts else None


def _uncalibrated(rule: SignRule, name: str, conds_text: list[str]) -> SignResult:
    return SignResult(
        signe=name, font=rule.font, condicions_complertes=[], condicions_no_complertes=[],
        condicions_no_avaluables=[f"{t} (llindar no calibrat)" for t in conds_text],
        rendiment_publicat=dict(rule.rendiment_publicat) if rule.rendiment_publicat else None,
        avis=_avis(rule), estat=Estat.NO_AVALUABLE, motiu_codi=MotiuNoAvaluable.LLINDAR_NO_CALIBRAT,
        motiu="Alguna condició del signe no té un llindar calibrat; no s'avalua.",
    )


def _result(rule: SignRule, name: str, outcomes: list[ConditionOutcome]) -> SignResult:
    comp = [o.condition.text() for o in outcomes if o.estat == "complerta"]
    nocomp = [o.condition.text() for o in outcomes if o.estat == "no_complerta"]
    noav = [f"{o.condition.text()} ({o.motiu})" for o in outcomes if o.estat == "no_avaluable"]
    rend = dict(rule.rendiment_publicat) if rule.rendiment_publicat else None
    if comp or nocomp:
        return SignResult(name, rule.font, comp, nocomp, noav, rend, _avis(rule), Estat.AVALUABLE)
    codes = [o.motiu_codi for o in outcomes]
    if all(c is not None for c in codes):
        # El més freqüent; en cas d'empat, el primer en ordre de les condicions.
        counts = Counter(codes)
        best = max(codes, key=lambda c: (counts[c], -codes.index(c)))
        return SignResult(name, rule.font, [], [], noav, rend, _avis(rule), Estat.NO_AVALUABLE,
                          MotiuNoAvaluable(best), "Cap condició del signe és avaluable.")
    return SignResult(name, rule.font, [], [], noav, rend,
                      _avis(rule, "Cap condició avaluable: hi falten músculs o mètriques (desconegut, no preservat)."),
                      Estat.AVALUABLE)


def evaluate_rule(fp: Mapping[str, Any], rule: SignRule, *, _index: Optional[dict] = None) -> list[SignResult]:
    """Avalua una regla. ``cada_costat`` → dos resultats (``_d``, ``_e``); ``bilateral`` → un."""
    index = _index if _index is not None else _region_index(fp)
    if rule.lateralitat == "bilateral":
        variants = [(rule.signe, list(rule.condicions))]
    else:
        variants = [(f"{rule.signe}_{lat.lower()}", [c.on_side(lat) for c in rule.condicions]) for lat in ("D", "E")]
    out = []
    for name, conds in variants:
        if not rule.calibrated:
            out.append(_uncalibrated(rule, name, [c.text() for c in conds]))
        else:
            out.append(_result(rule, name, [evaluate_condition(fp, c, _index=index) for c in conds]))
    return out


def evaluate_signs(fp: Mapping[str, Any], rules: Iterable[SignRule]) -> list[SignResult]:
    """Avalua totes les regles sobre ``fp`` (fingerprint validat). Ordre: el de les regles."""
    index = _region_index(fp)
    out: list[SignResult] = []
    for rule in rules:
        if not isinstance(rule, SignRule):
            raise TypeError("rules ha de contenir SignRule")
        out.extend(evaluate_rule(fp, rule, _index=index))
    return out
