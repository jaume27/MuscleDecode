"""Contracte de l'informe (secció 9.4, [PS 4.3]) i comprovació en tancat.

Un informe compleix el contracte si:

1. Cada frase té ``camp``. Si porta una xifra o una qualificació, el ``camp`` és un camí que
   existeix al fingerprint (o, només a «patrons», una hipòtesi revisada del Motor 2 ``motor2[H]``).
   Les frases fixes de la plantilla (``camp = "plantilla"``) no poden portar cap xifra
   (una xifra enganxada a una lletra, com «T1», és un nom).
2. Les frases de regió porten ``id_regio`` i la seva evidència és d'aquesta regió.
3. Mai apareix «fracció de greix» (excepte «fracció de greix física», que és la PDFF).
4. Tots els elements de ``no_avaluable[]`` del fingerprint surten a «limitacions».

Si no es compleix, ``ReportContractError``: no surt cap informe.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal, Mapping, Optional

from muscledecode.model.types import EvidenciaVisual

from .phrasing import FORBIDDEN, parse_camp

__all__ = [
    "SECTIONS", "CAMP_PLANTILLA", "TipusFrase", "ReportSentence", "Report", "ReportContractError",
    "resolve_camp", "check_report", "MOTOR2_CAMP",
]

SECTIONS: tuple[str, ...] = ("tecnica", "troballes", "patrons", "limitacions", "referencies")
CAMP_PLANTILLA = "plantilla"
MOTOR2_CAMP = re.compile(r"^motor2\[[^\]]+\]$")
TipusFrase = Literal["tecnica", "observacio", "mesura", "context", "hipotesi", "limitacio", "referencia"]
_TIPUS = ("tecnica", "observacio", "mesura", "context", "hipotesi", "limitacio", "referencia")
_DIGIT = re.compile(r"(?<![A-Za-z])\d")  # xifres; «T1» o «COL6» són noms, no xifres
_LIST_KEYS = ("id_regio", "id", "signe")


class ReportContractError(ValueError):
    """L'informe no compleix el contracte. ``errors`` té un missatge per error."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


@dataclass(frozen=True)
class ReportSentence:
    """Frase de l'informe (secció 9.4) amb ``tipus`` [PROPOSTA] per separar observació, mesura,
    context i hipòtesi, i ``finding_id`` per enllaçar-la amb la troballa revisada."""

    text: str
    id_regio: Optional[str]
    camp: str
    evidencia: tuple[EvidenciaVisual, ...] = ()
    tipus: TipusFrase = "observacio"
    finding_id: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("ReportSentence.text no pot ser buit")
        if not isinstance(self.camp, str) or not self.camp.strip():
            raise ValueError("cada frase de l'informe necessita un camp")
        if self.tipus not in _TIPUS:
            raise ValueError(f"tipus={self.tipus!r} desconegut")
        object.__setattr__(self, "evidencia", tuple(self.evidencia))
        if not all(isinstance(e, EvidenciaVisual) for e in self.evidencia):
            raise TypeError("ReportSentence.evidencia ha de contenir EvidenciaVisual")

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "id_regio": self.id_regio, "camp": self.camp, "tipus": self.tipus,
                "finding_id": self.finding_id, "evidencia": [e.to_dict() for e in self.evidencia]}


@dataclass(frozen=True)
class Report:
    """Informe estructurat. ``seccions`` té sempre les 5 seccions de ``SECTIONS``, en ordre."""

    seccions: Mapping[str, tuple[ReportSentence, ...]]
    capcalera: Mapping[str, str] = field(default_factory=dict)
    plantilla: str = "informe.j2"

    def __post_init__(self) -> None:
        if tuple(self.seccions) != SECTIONS:
            raise ValueError(f"les seccions han de ser exactament {SECTIONS}, en ordre")

    def sentences(self) -> list[tuple[str, ReportSentence]]:
        return [(s, f) for s in SECTIONS for f in self.seccions[s]]

    def to_dict(self) -> dict[str, Any]:
        return {"capcalera": dict(self.capcalera),
                "seccions": {s: [f.to_dict() for f in self.seccions[s]] for s in SECTIONS}}


# ---------------------------------------------------------------------------------------------
# Resolució de camins
# ---------------------------------------------------------------------------------------------

_SENTINEL = object()


def _descend(obj: Any, token: str) -> Any:
    m = re.match(r"^([A-Za-z_0-9]+)(?:\[([^\]]+)\])?$", token)
    if not m or not isinstance(obj, Mapping) or m[1] not in obj:
        return _SENTINEL
    val = obj[m[1]]
    if m[2] is None:
        return val
    if not isinstance(val, list):
        return _SENTINEL
    key = m[2]
    if key.isdigit():
        i = int(key)
        return val[i] if i < len(val) else _SENTINEL
    for item in val:
        if isinstance(item, Mapping) and any(item.get(k) == key for k in _LIST_KEYS):
            return item
    return _SENTINEL


def resolve_camp(fp: Mapping[str, Any], camp: str) -> Any:
    """Valor del fingerprint en un camí (``regions[cuixa.sartori.D].mesures.pdff``, ``capacitats.pdff``,
    ``no_avaluable[3]``, ``signes[trefoil_single_fruit_d]``…).

    Raises:
        KeyError: si el camí no existeix.
    """
    p = parse_camp(camp)
    if p is not None:
        bloc, key, rest = p
        tokens = [f"{bloc}[{key}]"] + (rest.split(".") if rest else [])
    else:
        tokens = camp.split(".")
    obj: Any = fp
    for tok in tokens:
        obj = _descend(obj, tok)
        if obj is _SENTINEL:
            raise KeyError(camp)
    return obj


# ---------------------------------------------------------------------------------------------
# Comprovació
# ---------------------------------------------------------------------------------------------


def check_report(report: Report, fp: Mapping[str, Any]) -> None:
    """Comprova el contracte; llança ``ReportContractError`` amb tots els errors."""
    errors: list[str] = []
    for seccio, s in report.sentences():
        where = f"{seccio}: «{s.text[:60]}»"
        if FORBIDDEN.search(s.text):
            errors.append(f"{where}: expressió prohibida «fracció de greix»")
        if s.camp == CAMP_PLANTILLA:
            if _DIGIT.search(s.text):
                errors.append(f"{where}: una frase de plantilla no pot portar xifres")
        elif MOTOR2_CAMP.match(s.camp):
            if seccio != "patrons":
                errors.append(f"{where}: una hipòtesi del Motor 2 només pot anar a «patrons»")
        else:
            try:
                resolve_camp(fp, s.camp)
            except KeyError:
                errors.append(f"{where}: el camp {s.camp!r} no existeix al fingerprint")
        p = parse_camp(s.camp)
        if p is not None and p[0] == "regions" and s.id_regio != p[1]:
            errors.append(f"{where}: id_regio={s.id_regio!r} no coincideix amb el camp {s.camp!r}")
        if seccio == "troballes" and s.tipus in ("observacio", "mesura") and s.id_regio is None and s.camp.startswith("regions["):
            errors.append(f"{where}: una frase de regió necessita id_regio")
        for e in s.evidencia:
            if e.id_regio != s.id_regio:
                errors.append(f"{where}: evidència de {e.id_regio}, però la frase és de {s.id_regio}")
    lim = {s.camp for s in report.seccions["limitacions"]}
    for i, _ in enumerate(fp.get("no_avaluable", [])):
        if f"no_avaluable[{i}]" not in lim:
            errors.append(f"no_avaluable[{i}] no surt a les limitacions")
    if errors:
        raise ReportContractError(errors)
