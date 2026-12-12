"""Regles de signes publicats i condicions sobre el fingerprint (secció 9.4, format [PS 3.8]).

El format definitiu és ``regles_signes_i_escales.yaml`` de pol (6 escales, 17 regles).
TODO(pendent): no el tenim. Aquest mòdul llegeix un format **provisional** compatible amb el
``SignRule`` de la secció 9.4 i el valida en tancat: qualsevol clau o operador desconegut fa fallar
la càrrega.

Format d'una regla (YAML)::

    - signe: trefoil_single_fruit          # snake_case
      font: "Zheng 2015 (Eur J Radiol 84:1992)"
      nivell: cuixa_mitja                   # text lliure
      provisional: true
      lateralitat: cada_costat              # o "bilateral" si les condicions ja porten costat
      rendiment_publicat: {sensibilitat: 0.416, especificitat: 0.992}   # proporcions o null
      avis: "..."                           # opcional
      condicions:
        - {muscul: cuixa.sartori, metrica: escales.mercuri_intern_0_5, op: "<=", valor: null}
        - {muscul: cuixa.semitendinos, metrica: mesures.fraccio_area_greix_t1, op: ">",
           comparar_amb: cuixa.semimembranos}

Una condició compara una mètrica d'una regió (``<bloc>.<clau>`` dins de ``regions[]``) amb un
``valor`` fix o amb la mateixa mètrica d'un altre múscul (``comparar_amb``, preservació relativa).
``valor: null`` vol dir **llindar no calibrat**: el signe surt ``no_avaluable`` amb
``LLINDAR_NO_CALIBRAT`` sense avaluar res.

Aquest mòdul no escriu res: llegeix el YAML amb ``yaml.safe_load``.
"""

from __future__ import annotations

import math
import operator
import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any, Callable, Literal, Mapping, Optional, Union

import yaml

from muscledecode.model.compartments import is_compartment_sector

__all__ = [
    "RuleError", "Condition", "SignRule", "ConditionOutcome", "load_rules", "load_default_rules",
    "parse_rules", "evaluate_condition", "OPERATORS", "DEFAULT_RULES_RESOURCE",
]

DEFAULT_RULES_RESOURCE = ("data", "regles_signes_i_escales.yaml")

OPERATORS: Mapping[str, Callable[[Any, Any], bool]] = {
    "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
    "==": operator.eq, "!=": operator.ne,
}
_ORDERING_OPS = {"<", "<=", ">", ">="}
_MUSCLE = re.compile(r"^(pelvis|cuixa|cama|peu)\.[a-z][a-z0-9_]*(\.(D|E))?$")
_METRIC = re.compile(r"^(mesures|escales|escales_expert|distribucio|contralateral)\.[a-z][a-z0-9_]*$")
_SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")
_RULE_KEYS = {"signe", "font", "nivell", "condicions", "rendiment_publicat", "avis", "provisional", "lateralitat"}
_COND_KEYS = {"muscul", "metrica", "op", "valor", "comparar_amb"}


class RuleError(ValueError):
    """Regla o condició mal formada (falla en tancat en carregar)."""


@dataclass(frozen=True)
class Condition:
    """Condició ``<muscul>.<metrica> <op> <valor | comparar_amb>``.

    ``muscul`` pot portar costat (``cuixa.sartori.D``) o no (``cuixa.sartori``); sense costat,
    qui avalua decideix el costat (``SignRule.lateralitat``, o tots dos al Motor 2).
    """

    muscul: str
    metrica: str
    op: str
    valor: Optional[Union[float, int, str]] = None
    comparar_amb: Optional[str] = None

    @property
    def calibrated(self) -> bool:
        """``False`` si la condició necessita un llindar que encara no tenim (``valor: null``)."""
        return self.comparar_amb is not None or self.valor is not None

    @property
    def has_side(self) -> bool:
        return self.muscul.count(".") == 2

    def on_side(self, lat: str) -> "Condition":
        """La mateixa condició aplicada al costat ``lat`` (també a ``comparar_amb``)."""
        mus = self.muscul if self.has_side else f"{self.muscul}.{lat}"
        cmp_ = self.comparar_amb
        if cmp_ is not None and cmp_.count(".") == 1:
            cmp_ = f"{cmp_}.{lat}"
        return Condition(mus, self.metrica, self.op, self.valor, cmp_)

    def text(self) -> str:
        rhs = self.comparar_amb + "." + self.metrica if self.comparar_amb else repr(self.valor)
        return f"{self.muscul}.{self.metrica} {self.op} {rhs}"


@dataclass(frozen=True)
class SignRule:
    """Regla d'un signe publicat (``SignRule`` de la secció 9.4, amb ``provisional`` i ``lateralitat``)."""

    signe: str
    font: str
    nivell: str
    condicions: tuple[Condition, ...]
    rendiment_publicat: Optional[Mapping[str, float]] = None
    avis: Optional[str] = None
    provisional: bool = True
    lateralitat: Literal["cada_costat", "bilateral"] = "cada_costat"
    calibrated: bool = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "calibrated", all(c.calibrated for c in self.condicions))


@dataclass(frozen=True)
class ConditionOutcome:
    """Resultat d'una condició sobre un fingerprint.

    ``estat``: ``complerta``, ``no_complerta`` o ``no_avaluable``. ``motiu_codi`` és el codi del
    ``no_avaluable`` subjacent si n'hi ha (mai un codi nou); ``None`` si la regió o la mètrica no
    hi són (desconegut, **no** preservat).
    """

    condition: Condition
    estat: Literal["complerta", "no_complerta", "no_avaluable"]
    motiu: str = ""
    motiu_codi: Optional[str] = None


# ---------------------------------------------------------------------------------------------
# Càrrega
# ---------------------------------------------------------------------------------------------


def _parse_condition(raw: Any, where: str) -> Condition:
    if not isinstance(raw, Mapping):
        raise RuleError(f"{where}: una condició ha de ser un diccionari")
    extra = set(raw) - _COND_KEYS
    if extra:
        raise RuleError(f"{where}: claus desconegudes {sorted(extra)}")
    for k in ("muscul", "metrica", "op"):
        if k not in raw:
            raise RuleError(f"{where}: falta '{k}'")
    mus, met, op = raw["muscul"], raw["metrica"], raw["op"]
    if not isinstance(mus, str) or not _MUSCLE.match(mus):
        raise RuleError(f"{where}: muscul={mus!r} ha de ser 'estacio.muscul' o 'estacio.muscul.D|E'")
    if is_compartment_sector(mus) or is_compartment_sector(raw.get("comparar_amb")):
        # JR-10 (convenció 2 del pla): els sectors de compartiment no entren a les regles musculars.
        raise RuleError(f"{where}: els sectors de compartiment ({mus!r}) no poden ser a una regla muscular")
    if not isinstance(met, str) or not _METRIC.match(met):
        raise RuleError(f"{where}: metrica={met!r} ha de ser '<bloc>.<clau>' d'una regió")
    if op not in OPERATORS:
        raise RuleError(f"{where}: operador {op!r} desconegut; permesos: {sorted(OPERATORS)}")
    valor, cmp_ = raw.get("valor"), raw.get("comparar_amb")
    if valor is not None and cmp_ is not None:
        raise RuleError(f"{where}: 'valor' i 'comparar_amb' són excloents")
    if cmp_ is not None:
        if not isinstance(cmp_, str) or not _MUSCLE.match(cmp_):
            raise RuleError(f"{where}: comparar_amb={cmp_!r} no és un múscul vàlid")
        if (cmp_.count(".") == 2) != (mus.count(".") == 2):
            raise RuleError(f"{where}: muscul i comparar_amb han de portar costat tots dos o cap")
    if valor is not None:
        if isinstance(valor, bool) or not isinstance(valor, (int, float, str)):
            raise RuleError(f"{where}: valor={valor!r} ha de ser un nombre, un text o null")
        if isinstance(valor, float) and not math.isfinite(valor):
            raise RuleError(f"{where}: valor no finit")
        if isinstance(valor, str) and op in _ORDERING_OPS:
            raise RuleError(f"{where}: un valor de text només admet == o !=")
    return Condition(mus, met, op, valor, cmp_)


def _parse_rule(raw: Any, i: int) -> SignRule:
    where = f"regla[{i}]"
    if not isinstance(raw, Mapping):
        raise RuleError(f"{where}: ha de ser un diccionari")
    extra = set(raw) - _RULE_KEYS
    if extra:
        raise RuleError(f"{where}: claus desconegudes {sorted(extra)}")
    for k in ("signe", "font", "nivell", "condicions"):
        if k not in raw:
            raise RuleError(f"{where}: falta '{k}'")
    if not isinstance(raw["signe"], str) or not _SNAKE.match(raw["signe"]):
        raise RuleError(f"{where}: signe={raw['signe']!r} ha de ser snake_case")
    if not isinstance(raw["font"], str) or not raw["font"].strip():
        raise RuleError(f"{where}: cal la font (article) del signe")
    conds = raw["condicions"]
    if not isinstance(conds, list) or not conds:
        raise RuleError(f"{where}: cal almenys una condició")
    rend = raw.get("rendiment_publicat")
    if rend is not None:
        if not isinstance(rend, Mapping) or not all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in rend.values()
        ):
            raise RuleError(f"{where}: rendiment_publicat ha de ser {{nom: proporció de [0, 1]}} o null")
        rend = {str(k): float(v) for k, v in rend.items()}
    lat = raw.get("lateralitat", "cada_costat")
    if lat not in ("cada_costat", "bilateral"):
        raise RuleError(f"{where}: lateralitat={lat!r} ha de ser cada_costat o bilateral")
    parsed = tuple(_parse_condition(c, f"{where}.condicions[{j}]") for j, c in enumerate(conds))
    if lat == "bilateral" and not all(c.has_side for c in parsed):
        raise RuleError(f"{where}: lateralitat bilateral exigeix el costat a cada condició")
    if lat == "cada_costat" and any(c.has_side for c in parsed):
        raise RuleError(f"{where}: lateralitat cada_costat: les condicions no han de portar costat")
    prov = raw.get("provisional", True)
    if not isinstance(prov, bool):
        raise RuleError(f"{where}: provisional ha de ser true/false")
    return SignRule(signe=raw["signe"], font=raw["font"], nivell=str(raw["nivell"]), condicions=parsed,
                    rendiment_publicat=rend, avis=raw.get("avis"), provisional=prov, lateralitat=lat)


def parse_rules(data: Any) -> list[SignRule]:
    """Valida una estructura ja carregada (``{"regles": [...]}`` o una llista)."""
    if isinstance(data, Mapping):
        if set(data) - {"versio", "provisional", "regles"}:
            raise RuleError(f"claus de primer nivell desconegudes: {sorted(set(data) - {'versio', 'provisional', 'regles'})}")
        data = data.get("regles")
    if not isinstance(data, list):
        raise RuleError("s'esperava una llista de regles")
    rules = [_parse_rule(r, i) for i, r in enumerate(data)]
    noms = [r.signe for r in rules]
    if len(set(noms)) != len(noms):
        raise RuleError("hi ha signes duplicats")
    return rules


def load_rules(path: Union[str, Path]) -> list[SignRule]:
    """Llegeix i valida un fitxer YAML de regles (només lectura)."""
    with open(path, "r", encoding="utf-8") as fh:
        return parse_rules(yaml.safe_load(fh))


def load_default_rules() -> list[SignRule]:
    """Regles provisionals del paquet (``data/regles_signes_i_escales.yaml``)."""
    res = resources.files(__package__)
    for part in DEFAULT_RULES_RESOURCE:
        res = res.joinpath(part)
    return parse_rules(yaml.safe_load(res.read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------------------------
# Avaluació d'una condició sobre el fingerprint (dict validat)
# ---------------------------------------------------------------------------------------------


def _region_index(fp: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """``id_regio`` → regió. Els sectors de compartiment s'ignoren sempre (JR-10): mai són músculs."""
    return {r["id_regio"]: r for r in fp.get("regions", [])
            if isinstance(r, Mapping) and "id_regio" in r and not is_compartment_sector(r["id_regio"])}


def _lookup(regions: Mapping[str, Mapping[str, Any]], id_regio: str, metrica: str) -> tuple[Optional[Any], Optional[ConditionOutcome]]:
    """Retorna ``(valor, None)`` o ``(None, motiu_no_avaluable)``."""
    reg = regions.get(id_regio)
    if reg is None:
        return None, ConditionOutcome(Condition(id_regio, metrica, "=="), "no_avaluable",
                                      f"{id_regio} no és al fingerprint (desconegut, no preservat)")
    bloc, clau = metrica.split(".", 1)
    entry = (reg.get(bloc) or {}).get(clau)
    if entry is None:
        return None, ConditionOutcome(Condition(id_regio, metrica, "=="), "no_avaluable",
                                      f"{id_regio}: {metrica} no és al fingerprint (desconegut)")
    if entry.get("estat") != "avaluable":
        return None, ConditionOutcome(Condition(id_regio, metrica, "=="), "no_avaluable",
                                      f"{id_regio}: {metrica} no avaluable ({entry.get('motiu')})",
                                      entry.get("motiu_codi"))
    return entry.get("valor"), None


def _comparable(a: Any, b: Any, op: str) -> bool:
    nums = all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (a, b))
    if op in _ORDERING_OPS:
        return nums
    return nums or (isinstance(a, str) and isinstance(b, str))


def evaluate_condition(fp: Mapping[str, Any], cond: Condition, *, _index: Optional[dict] = None) -> ConditionOutcome:
    """Avalua una condició **amb costat** sobre el fingerprint. No modifica ``fp``.

    Raises:
        RuleError: si la condició no té costat o no té llindar (``valor: null``).
    """
    if not cond.has_side:
        raise RuleError(f"{cond.text()}: cal fixar el costat abans d'avaluar")
    if not cond.calibrated:
        raise RuleError(f"{cond.text()}: llindar no calibrat")
    regions = _index if _index is not None else _region_index(fp)
    lhs, bad = _lookup(regions, cond.muscul, cond.metrica)
    if bad is not None:
        return ConditionOutcome(cond, "no_avaluable", bad.motiu, bad.motiu_codi)
    if cond.comparar_amb is not None:
        rhs, bad = _lookup(regions, cond.comparar_amb, cond.metrica)
        if bad is not None:
            return ConditionOutcome(cond, "no_avaluable", bad.motiu, bad.motiu_codi)
    else:
        rhs = cond.valor
    if not _comparable(lhs, rhs, cond.op):
        return ConditionOutcome(cond, "no_avaluable", f"valors no comparables amb {cond.op}: {lhs!r} i {rhs!r}")
    ok = OPERATORS[cond.op](lhs, rhs)
    return ConditionOutcome(cond, "complerta" if ok else "no_complerta")
