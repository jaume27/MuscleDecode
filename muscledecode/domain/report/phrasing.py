"""Redacció determinista de les frases de l'informe (contracte [PS 4.3], secció 9.4).

Totes les frases surten d'aquestes funcions: la mateixa entrada dona sempre el mateix text.

Terminologia [FONT §5.7, §9.4]:

- ``fraccio_area_greix_t1`` → «proporció de l'àrea muscular amb senyal de greix en T1». **Mai**
  «fracció de greix»: el senyal T1 no és PDFF.
- ``pdff`` → «PDFF (Dixon)», l'única mesura física de fracció de greix.
- Una clau sense terme conegut s'escriu tal com és, entre cometes baixes: no s'inventen noms.
"""

from __future__ import annotations

import math
import re
from typing import Any, Mapping, Optional

__all__ = [
    "TERMS", "SCALE_TERMS", "CAPABILITY_NAMES", "de", "FORBIDDEN", "term", "scale_term", "muscle_name", "region_name", "fmt_number",
    "fmt_value", "measure_sentence", "scale_sentence", "sign_sentence", "atypical_sentence",
    "not_evaluable_sentence", "describe_camp", "humanize_keys", "score_sentence", "parse_camp",
]

TERMS: Mapping[str, str] = {
    "fraccio_area_greix_t1": "proporció de l'àrea muscular amb senyal de greix en T1",
    "pdff": "PDFF (Dixon)",
    "volum": "volum",
}
SCALE_TERMS: Mapping[str, str] = {
    "mercuri_intern_0_5": "grau de Mercuri (escala interna 0–5)",
}
# Noms de múscul amb accents (només ortografia; la resta es mostra amb espais en lloc de «_»).
_MUSCLE_NAMES: Mapping[str, str] = {
    "gracil": "gràcil", "semitendinos": "semitendinós", "semimembranos": "semimembranós",
    "biceps_femoral_cap_llarg": "bíceps femoral (cap llarg)", "biceps_femoral_cap_curt": "bíceps femoral (cap curt)",
    "recte_femoral": "recte femoral", "vast_lateral": "vast lateral", "vast_medial": "vast medial",
    "vast_intermedi": "vast intermedi", "adductor_llarg": "adductor llarg", "adductor_curt": "adductor curt",
    "adductor_major": "adductor major",
}
_SIDE = {"D": "dret", "E": "esquerre"}
CAPABILITY_NAMES: Mapping[str, str] = {
    "grau_t1": "grau en T1", "pdff": "PDFF (Dixon)", "edema": "edema", "grau_atrofia": "grau d'atròfia",
    "volum": "volum", "topografia": "topografia", "dti": "DTI",
}
_UNITS = {"%": " %", "cm3": " cm³", "mm2": " mm²", "mm": " mm", "ms": " ms"}

FORBIDDEN = re.compile(r"fracci[oó] de greix(?! física)", re.IGNORECASE)
"""Expressió prohibida a l'informe (només s'admet «fracció de greix física», que és la PDFF)."""

_CAMP = re.compile(r"^(?P<bloc>regions|agregats|signes|troballes_atipiques|no_avaluable|referencies)\[(?P<key>[^\]]+)\](?:\.(?P<rest>.+))?$")


def term(clau: str) -> str:
    return TERMS.get(clau, f"«{clau}»")


def scale_term(clau: str) -> str:
    return SCALE_TERMS.get(clau, f"escala «{clau}»")


def muscle_name(muscul: str) -> str:
    return _MUSCLE_NAMES.get(muscul, muscul.replace("_", " "))


def de(nom: str) -> str:
    """Preposició contreta amb l'article masculí: «del sartori», «de l'adductor»."""
    return ("de l'" if nom[:1].lower() in "aeiouhàèéíòóú" else "del ") + nom


def region_name(id_regio: str) -> str:
    """``cuixa.sartori.D`` → «sartori dret»."""
    _, mus, lat = id_regio.split(".")
    return f"{muscle_name(mus)} {_SIDE[lat]}"


def fmt_number(v: float, decimals: int = 1) -> str:
    """Format català: coma decimal (``20,0``)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"valor no numèric o no finit: {v!r}")
    if isinstance(v, int):
        return str(v)
    return f"{v:.{decimals}f}".replace(".", ",")


def fmt_value(v: Any, unitat: Optional[str] = None) -> str:
    txt = fmt_number(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
    return txt + (_UNITS.get(unitat, f" {unitat}") if unitat else "")


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def measure_sentence(id_regio: str, clau: str, entry: Mapping[str, Any]) -> str:
    """Frase d'una mesura avaluable d'una regió."""
    txt = f"{_cap(region_name(id_regio))}: {term(clau)} de {fmt_value(entry['valor'], entry.get('unitat'))}"
    if entry.get("incertesa") is not None:
        txt += f" (± {fmt_value(entry['incertesa'], entry.get('unitat'))})"
    if entry.get("origen") == "expert":
        txt += ", anotació experta"
    return txt + "."


def scale_sentence(id_regio: str, bloc: str, clau: str, entry: Mapping[str, Any]) -> str:
    """Frase d'un grau avaluable (``escales`` del Motor 1 o ``escales_expert``)."""
    txt = f"{_cap(region_name(id_regio))}: {scale_term(clau)} {fmt_value(entry['valor'])}"
    if bloc == "escales_expert" or entry.get("origen") == "expert":
        txt += ", llegit per un expert"
    elif entry.get("derivat_de"):
        txt += ", derivat de " + ", ".join(term(d) for d in entry["derivat_de"])
    return txt + "."


def sign_sentence(sign: Mapping[str, Any]) -> str:
    """Concordança amb un signe publicat [FONT §9.4]: «es compleixen n de m condicions…», mai un diagnòstic."""
    n = len(sign["condicions_complertes"])
    m = n + len(sign["condicions_no_complertes"]) + len(sign["condicions_no_avaluables"])
    txt = f"Es compleixen {n} de {m} condicions del signe «{sign['signe']}» descrit per {sign['font']}"
    na = len(sign["condicions_no_avaluables"])
    if na:
        txt += f" ({na} no avaluables)"
    rend = sign.get("rendiment_publicat") or {}
    if rend:
        txt += " (" + ", ".join(f"{k} publicada {fmt_number(100 * v)} %" for k, v in sorted(rend.items())) + ")"
    return txt + ". És una concordança amb la font, no un diagnòstic."


def humanize_keys(text: str) -> str:
    """Substitueix les claus conegudes d'un text lliure pels seus termes (la més llarga primer)."""
    for k in sorted({**TERMS, **SCALE_TERMS}, key=len, reverse=True):
        text = re.sub(rf"(?<![a-z_]){re.escape(k)}(?![a-z_0-9])", {**TERMS, **SCALE_TERMS}[k], text)
    return text


def atypical_sentence(t: Mapping[str, Any]) -> str:
    tipus = str(t.get("tipus", "")).replace("_", " ")
    subj = f" ({region_name(t['id_regio'])})" if t.get("id_regio") else ""
    return f"Troballa atípica, {tipus}{subj}: {humanize_keys(str(t['descripcio']))}."


def parse_camp(camp: str) -> Optional[tuple[str, str, Optional[str]]]:
    """``regions[cuixa.sartori.D].mesures.pdff`` → ``("regions", "cuixa.sartori.D", "mesures.pdff")``."""
    m = _CAMP.match(camp)
    return (m["bloc"], m["key"], m["rest"]) if m else None


def describe_camp(camp: str) -> str:
    """Descripció llegible d'un camí del fingerprint, per a les limitacions."""
    p = parse_camp(camp)
    if p is not None:
        bloc, key, rest = p
        if bloc == "regions" and rest and "." in rest:
            sub, clau = rest.split(".", 1)
            nom = scale_term(clau) if sub.startswith("escales") else term(clau)
            return f"{nom} {de(region_name(key))}"
        if bloc == "agregats" and rest and rest.startswith("mesures."):
            return f"{term(rest.split('.', 1)[1])} de l'agregat «{key}»"
        if bloc == "signes":
            return f"signe «{key}»"
        return f"{bloc} «{key}»"
    if camp.startswith("capacitats."):
        cap = camp.split(".", 1)[1]
        return f"capacitat «{CAPABILITY_NAMES.get(cap, cap)}»"
    return f"«{camp}»"


def not_evaluable_sentence(item: Mapping[str, Any]) -> str:
    """Limitació d'un element de ``no_avaluable[]``: què, per què i amb quin codi."""
    motiu = humanize_keys(str(item["motiu"])).rstrip(".")
    return f"{_cap(describe_camp(item['camp']))}: no avaluable. {motiu} ({item['motiu_codi']})."


def score_sentence(hipotesi: str, S: float, cobertura: float) -> str:
    """Hipòtesi del Motor 2: compatibilitat 0–100, **mai** una probabilitat."""
    return (f"Compatibilitat radiològica exploratòria amb el patró descrit per a {hipotesi}: "
            f"{fmt_number(float(S))} sobre 100 (cobertura de l'evidència {fmt_number(100 * float(cobertura))} %). "
            "No és una probabilitat diagnòstica.")
