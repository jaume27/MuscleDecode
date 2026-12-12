"""Contracte C2 · resultat per compartiments de cuixa (JR-10, propietari R4).

És un resultat **paral·lel** a l'empremta muscular (``fingerprint``): l'esquema provisional de
l'empremta (``schema/fingerprint.schema.json``) i les etiquetes musculars (``labels.py``) no poden
representar els sectors de compartiment, i aquest mòdul **no els modifica**. Quan l'esquema oficial
(Q1) permeti representar-los, aquest contracte s'hi adaptarà o s'hi integrarà.

Abast i dependències: només biblioteca estàndard. Cap import del projecte fora de ``model``, cap Qt,
cap escriptura al disc. La validació amb JSON Schema és a ``validate_compartments.py``; aquest mòdul
fa totes les regles amb Python pur, de manera que els constructors i el validador apliquen
exactament les mateixes regles (una sola implementació).

Identitat [FONT pla ronda 2, convenció 2]: les sis regions són
``cuixa.compartiment_{anterior,medial,posterior}.{D,E}``. D/E és la lateralitat del pacient.
Aquests identificadors **no** entren a les regles musculars ni a l'empremta (vegeu
``is_compartment_sector``).

Mesura [FONT convenció 3]: ``estat``, ``valor``, ``unitat``, ``motiu``, ``metode``, ``talls_valids``
i, a la regió, ``id_regio``, ``versio_contorns`` i ``talls_seleccionats``. Si falta informació,
``valor`` nul amb motiu visible. Un zero mesurat es conserva. ``pendent`` es distingeix de
``no_avaluable``. Cap ``NaN`` ni infinit.

Cobertura [FONT convenció 4]: cada mesura separa els talls fora d'interval, sense contorn, exclosos
pel QC i sense referències.

Índexs de tall: base 0, a la graella del volum de treball complet (el visor numera des d'1)
[FONT convenció 1].

Tot el que no surt literalment del pla és **[PROPOSTA]** de R4 i es documenta a
``docs/DECISIONS_R4.md`` (secció JR-10). TODO(pendent): substituir els codis d'absència i el format
quan arribi l'esquema oficial (Q1).
"""

from __future__ import annotations

import json
import math
import numbers
import re
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Iterable, Mapping, Optional, Sequence, Union

from .types import MotiuNoAvaluable

__all__ = [
    "COMPARTMENT_SCHEMA_VERSION", "COMPARTMENT_RESULT_TYPE", "COMPARTMENTS_THIGH", "SIDES",
    "COMPARTMENT_REGION_IDS", "COMPARTMENT_ID_PATTERN", "COMPARTMENT_SECTOR_PREFIX",
    "MeasureState", "AbsenceReason", "ABSENCE_REASON_TEXT", "COVERAGE_KEYS", "MEASURE_UNITS",
    "COMPARISON_UNITS", "KNOWN_MEASURES", "allowed_reason_codes",
    "is_compartment_region_id", "is_compartment_sector", "parse_compartment_id", "compartment_id",
    "contralateral_id",
    "CompartmentValidationError", "MeasureCoverage", "CompartmentMeasure", "SliceArea",
    "CompartmentRegionResult", "BilateralComparison", "CompartmentProvenance", "CompartmentResult",
    "check_compartment_result",
]

# ---------------------------------------------------------------------------------------------
# Constants del contracte
# ---------------------------------------------------------------------------------------------

COMPARTMENT_SCHEMA_VERSION = "0.1.0"
"""Versió del contracte C2. Un resultat sense versió o amb una altra versió es rebutja. [PROPOSTA]"""

COMPARTMENT_RESULT_TYPE = "resultat_compartiments"
"""Valor de ``tipus``: evita confondre aquest JSON amb una empremta muscular. [PROPOSTA]"""

COMPARTMENTS_THIGH: tuple[str, ...] = ("anterior", "medial", "posterior")
SIDES: tuple[str, ...] = ("D", "E")

COMPARTMENT_SECTOR_PREFIX = "compartiment_"
"""Prefix del segment ``muscul`` d'un sector de compartiment (``processing/segmentation/compartments.py``)."""

COMPARTMENT_REGION_IDS: tuple[str, ...] = tuple(
    f"cuixa.{COMPARTMENT_SECTOR_PREFIX}{c}.{s}" for c in COMPARTMENTS_THIGH for s in SIDES
)
"""Les sis regions en ordre canònic (anterior → posterior, D abans d'E). [FONT convenció 2]"""

COMPARTMENT_ID_PATTERN = re.compile(r"^cuixa\.compartiment_(anterior|medial|posterior)\.(D|E)$")

_SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]*$")
# Privacitat [FONT convenció 5]: cap camí ni nom de fitxer d'imatge en cap text.
_PATH_LIKE = re.compile(
    r"\\|(^|\s)[A-Za-z]:[\\/]|(^|\s)/[^\s]|(^|\s)~[\\/]|\.dcm\b|\.nii(\.gz)?\b", re.IGNORECASE
)


class MeasureState(str, Enum):
    """Estat d'una mesura de compartiment. [FONT convenció 3: pendent ≠ no avaluable]"""

    AVALUABLE = "avaluable"
    NO_AVALUABLE = "no_avaluable"
    PENDENT = "pendent"


class AbsenceReason(str, Enum):
    """Motius d'absència propis del resultat per compartiments. **[PROPOSTA]**

    Les quatre categories de cobertura surten de la convenció 4 del pla (fora d'interval, absència
    de contorn, exclusió de QC i falta de referències) i ``PENDENT`` de la convenció 3. Els codis
    concrets són de R4 i **no** són ``MotiuNoAvaluable`` oficials: no s'afegeixen a l'empremta.
    TODO(pendent): substituir-los pels codis de l'esquema oficial (Q1) quan arribi.
    """

    FORA_INTERVAL = "FORA_INTERVAL"
    SENSE_CONTORN = "SENSE_CONTORN"
    EXCLUSIO_QC = "EXCLUSIO_QC"
    SENSE_REFERENCIES = "SENSE_REFERENCIES"
    PENDENT = "PENDENT"


ABSENCE_REASON_TEXT: Mapping[str, str] = MappingProxyType({
    "FORA_INTERVAL": "Fora de l'interval seleccionat",
    "SENSE_CONTORN": "Sense contorn vàlid",
    "EXCLUSIO_QC": "Exclòs pel control de qualitat",
    "SENSE_REFERENCIES": "Sense referències d'intensitat (greix o fons)",
    "PENDENT": "Pendent de càlcul",
})
"""Text visible per a la interfície (no clínic). Els codis de ``MotiuNoAvaluable`` tenen el seu."""

COVERAGE_KEYS: Mapping[str, str] = MappingProxyType({
    "fora_interval": AbsenceReason.FORA_INTERVAL.value,
    "sense_contorn": AbsenceReason.SENSE_CONTORN.value,
    "exclusio_qc": AbsenceReason.EXCLUSIO_QC.value,
    "sense_referencies": AbsenceReason.SENSE_REFERENCIES.value,
})
"""Categories de cobertura per mesura → codi d'absència equivalent. [FONT convenció 4]"""

MEASURE_UNITS: frozenset[str] = frozenset({"mm2", "cm3", "%", "tall"})
"""Unitats admeses en una mesura. ``tall`` = índex de tall en base 0. [PROPOSTA]"""

COMPARISON_UNITS: Mapping[str, tuple[float, float]] = MappingProxyType({
    "%": (-200.0, 200.0),   # diferència relativa 100·(D−E)/((D+E)/2), amb D, E ≥ 0 [FONT JA-14]
    "pp": (-100.0, 100.0),  # diferència en punts percentuals D − E [FONT JA-14]
})
"""Unitats de la comparació D/E i el seu rang matemàtic. [PROPOSTA a partir de JA-14]"""

KNOWN_MEASURES: Mapping[str, str] = MappingProxyType({
    "area_mitjana": "mm2",       # [FONT exemple C2 i JA-12]
    "area_maxima": "mm2",        # [FONT JA-12]
    "tall_area_maxima": "tall",  # índex del primer màxim [FONT JA-12]
    "volum_interval": "cm3",     # [FONT JA-12]
    "greix_t1": "%",             # [FONT exemple C2 i JA-13]; mai etiquetat com a PDFF
})
"""Noms de mesura coneguts i la unitat que han de portar. Un nom nou en ``snake_case`` s'admet si
porta una unitat de ``MEASURE_UNITS`` (s'hi apliquen les regles de la unitat). [PROPOSTA]"""


def allowed_reason_codes() -> frozenset[str]:
    """Codis admesos a ``motiu``: els d'absència (R4) i els de ``MotiuNoAvaluable`` (existents)."""
    return frozenset(r.value for r in AbsenceReason) | frozenset(m.value for m in MotiuNoAvaluable)


# ---------------------------------------------------------------------------------------------
# Identificadors
# ---------------------------------------------------------------------------------------------


def is_compartment_region_id(value: Any) -> bool:
    """``True`` si ``value`` és un dels sis identificadors de compartiment de cuixa."""
    return isinstance(value, str) and COMPARTMENT_ID_PATTERN.match(value) is not None


def is_compartment_sector(value: Any) -> bool:
    """``True`` si ``value`` designa un sector de compartiment, amb o sense costat.

    Accepta ``"cuixa.compartiment_anterior"``, ``"cuixa.compartiment_anterior.D"`` o qualsevol
    estació amb el segment ``compartiment_*``. Les regles musculars i l'empremta en fan servir
    aquesta funció per rebutjar-los (falla en tancat). [FONT convenció 2]
    """
    if not isinstance(value, str):
        return False
    parts = value.split(".")
    return len(parts) in (2, 3) and parts[1].startswith(COMPARTMENT_SECTOR_PREFIX)


def parse_compartment_id(id_regio: str) -> tuple[str, str]:
    """``"cuixa.compartiment_medial.E"`` → ``("medial", "E")``.

    Raises:
        ValueError: si no és un dels sis identificadors.
    """
    m = COMPARTMENT_ID_PATTERN.match(id_regio) if isinstance(id_regio, str) else None
    if m is None:
        raise ValueError(f"id_regio={id_regio!r} no és cuixa.compartiment_<anterior|medial|posterior>.<D|E>")
    return m.group(1), m.group(2)


def compartment_id(compartiment: str, lateralitat: str) -> str:
    """Identificador canònic d'un compartiment i costat (``ValueError`` si no és vàlid)."""
    rid = f"cuixa.{COMPARTMENT_SECTOR_PREFIX}{compartiment}.{lateralitat}"
    parse_compartment_id(rid)
    return rid


def contralateral_id(id_regio: str) -> str:
    """Parella D/E del mateix compartiment."""
    comp, lat = parse_compartment_id(id_regio)
    return compartment_id(comp, "E" if lat == "D" else "D")


# ---------------------------------------------------------------------------------------------
# Regles (sobre el JSON com a dict). Una sola implementació per a constructors i validador.
# ---------------------------------------------------------------------------------------------


class CompartmentValidationError(ValueError):
    """El resultat per compartiments no compleix el contracte. ``errors``: tots els errors, ordenats."""

    def __init__(self, errors: Sequence[str]) -> None:
        self.errors: list[str] = sorted(errors)
        resum = "\n  - ".join(self.errors[:20])
        mes = f"\n  … i {len(self.errors) - 20} més" if len(self.errors) > 20 else ""
        super().__init__(f"resultat per compartiments invàlid ({len(self.errors)} errors):\n  - {resum}{mes}")


def _is_number(x: Any) -> bool:
    return isinstance(x, numbers.Real) and not isinstance(x, bool) and type(x).__name__ != "bool_"


def _is_int(x: Any) -> bool:
    return isinstance(x, numbers.Integral) and not isinstance(x, bool) and type(x).__name__ != "bool_"


def _non_empty_str(x: Any) -> bool:
    return isinstance(x, str) and bool(x.strip())


def _check_keys(d: Mapping[str, Any], loc: str, required: Iterable[str], optional: Iterable[str],
                errors: list[str]) -> None:
    req, opt = set(required), set(optional)
    for k in sorted(req - set(d)):
        errors.append(f"{loc}: falta el camp obligatori {k!r}")
    for k in sorted(set(d) - req - opt, key=str):
        errors.append(f"{loc}: camp desconegut {k!r}")


def _slices(value: Any, loc: str, errors: list[str], *, non_empty: bool = False) -> Optional[list[int]]:
    """Llista d'índexs de tall: enters ≥ 0, ordenats i sense repeticions. ``None`` si és invàlida."""
    if not isinstance(value, (list, tuple)):
        errors.append(f"{loc}: ha de ser una llista d'índexs de tall")
        return None
    out: list[int] = []
    ok = True
    for i, t in enumerate(value):
        if not _is_int(t) or int(t) < 0:
            errors.append(f"{loc}[{i}]: {t!r} no és un índex de tall (enter ≥ 0, base 0)")
            ok = False
        else:
            out.append(int(t))
    if not ok:
        return None
    if len(set(out)) != len(out):
        dup = sorted({t for t in out if out.count(t) > 1})
        errors.append(f"{loc}: talls duplicats {dup}")
        return None
    if out != sorted(out):
        errors.append(f"{loc}: els talls han d'anar en ordre creixent")
        return None
    if non_empty and not out:
        errors.append(f"{loc}: no pot ser buida")
        return None
    return out


def _check_reason(motiu: Any, loc: str, errors: list[str]) -> None:
    if motiu not in allowed_reason_codes():
        errors.append(f"{loc}: motiu {motiu!r} desconegut; admesos: {sorted(allowed_reason_codes())}")


def _check_value_for_unit(valor: Any, unitat: Any, loc: str, errors: list[str],
                          talls_valids: Optional[list[int]]) -> None:
    if unitat == "%" and not 0 <= float(valor) <= 100:
        errors.append(f"{loc}: percentatge {valor!r} fora de [0, 100]")
    elif unitat in ("mm2", "cm3") and float(valor) < 0:
        errors.append(f"{loc}: {'àrea' if unitat == 'mm2' else 'volum'} negatiu ({valor!r} {unitat})")
    elif unitat == "tall":
        if not _is_int(valor):
            errors.append(f"{loc}: un índex de tall ha de ser enter, no {valor!r}")
        elif talls_valids is not None and int(valor) not in talls_valids:
            errors.append(f"{loc}: el tall {valor!r} no és a talls_valids {talls_valids}")


def _check_measure(name: str, m: Any, loc: str, errors: list[str], *,
                   selected: Optional[list[int]] = None, region_valid: Optional[list[int]] = None) -> None:
    """Regles d'una mesura. ``selected``/``region_valid`` (de la regió) activen les regles de tall."""
    if not isinstance(name, str) or not _SNAKE.match(name):
        errors.append(f"{loc}: el nom de mesura {name!r} ha de ser snake_case")
    if not isinstance(m, Mapping):
        errors.append(f"{loc}: ha de ser un objecte")
        return
    _check_keys(m, loc, ("estat", "valor", "unitat", "metode", "talls_valids", "motiu"),
                ("cobertura", "detall"), errors)
    estat, valor, unitat, motiu = m.get("estat"), m.get("valor"), m.get("unitat"), m.get("motiu")
    states = {s.value for s in MeasureState}
    if estat not in states:
        errors.append(f"{loc}.estat: {estat!r} no és a {sorted(states)}")
    if unitat not in MEASURE_UNITS:
        errors.append(f"{loc}.unitat: {unitat!r} no és a {sorted(MEASURE_UNITS)}")
    elif isinstance(name, str) and name in KNOWN_MEASURES and unitat != KNOWN_MEASURES[name]:
        errors.append(f"{loc}.unitat: {name} es mesura en {KNOWN_MEASURES[name]!r}, no {unitat!r}")
    if "metode" in m and (not isinstance(m.get("metode"), str) or not _SNAKE.match(m["metode"])):
        errors.append(f"{loc}.metode: {m.get('metode')!r} ha de ser un identificador snake_case")
    if "detall" in m and not _non_empty_str(m.get("detall")):
        errors.append(f"{loc}.detall: si hi és, ha de ser un text no buit")
    valid = _slices(m.get("talls_valids"), f"{loc}.talls_valids", errors) if "talls_valids" in m else None

    # Estat, valor i motiu [FONT convenció 3].
    if valor is not None and not _is_number(valor):
        errors.append(f"{loc}.valor: {valor!r} no és un nombre (ni bool ni text)")
    elif valor is not None and not math.isfinite(float(valor)):
        errors.append(f"{loc}.valor: valor no finit ({valor!r}); un valor absent és null amb motiu")
    if estat == MeasureState.AVALUABLE.value:
        if valor is None:
            errors.append(f"{loc}: una mesura avaluable necessita valor (un zero mesurat és 0, no null)")
        elif _is_number(valor) and math.isfinite(float(valor)) and unitat in MEASURE_UNITS:
            _check_value_for_unit(valor, unitat, f"{loc}.valor", errors, valid)
        if motiu is not None:
            errors.append(f"{loc}: una mesura avaluable no porta motiu")
        if valid is not None and not valid:
            errors.append(f"{loc}: una mesura avaluable necessita almenys un tall vàlid")
    elif estat == MeasureState.NO_AVALUABLE.value:
        if valor is not None:
            errors.append(f"{loc}: una mesura no_avaluable no porta valor (valor absent ≠ 0)")
        if motiu is None:
            errors.append(f"{loc}: una mesura no_avaluable necessita motiu visible")
        else:
            _check_reason(motiu, f"{loc}.motiu", errors)
            if motiu == AbsenceReason.PENDENT.value:
                errors.append(f"{loc}: PENDENT només és per a l'estat pendent")
    elif estat == MeasureState.PENDENT.value:
        if valor is not None:
            errors.append(f"{loc}: una mesura pendent no porta valor")
        if motiu != AbsenceReason.PENDENT.value:
            errors.append(f"{loc}: una mesura pendent porta motiu 'PENDENT', no {motiu!r}")
        if valid:
            errors.append(f"{loc}: una mesura pendent no té talls vàlids")

    # Cobertura [FONT convenció 4].
    cov_raw = m.get("cobertura", {})
    cov: dict[str, list[int]] = {}
    if not isinstance(cov_raw, Mapping):
        errors.append(f"{loc}.cobertura: ha de ser un objecte")
    else:
        for k in sorted(set(cov_raw) - set(COVERAGE_KEYS), key=str):
            errors.append(f"{loc}.cobertura: categoria desconeguda {k!r}; admeses: {sorted(COVERAGE_KEYS)}")
        for k in COVERAGE_KEYS:
            if k in cov_raw:
                s = _slices(cov_raw[k], f"{loc}.cobertura.{k}", errors)
                if s is not None:
                    cov[k] = s
    if estat == MeasureState.PENDENT.value and any(cov.values()):
        errors.append(f"{loc}: una mesura pendent no té cobertura calculada")
    seen: dict[int, str] = {t: "talls_valids" for t in (valid or [])}
    for k in ("sense_contorn", "exclusio_qc", "sense_referencies"):
        for t in cov.get(k, []):
            if t in seen:
                errors.append(f"{loc}.cobertura.{k}: el tall {t} ja és a {seen[t]} (categories excloents)")
            else:
                seen[t] = k

    if selected is None:
        return
    sel = set(selected)
    if valid is not None:
        fora = [t for t in valid if t not in sel]
        if fora:
            errors.append(f"{loc}.talls_valids: talls {fora} fora de talls_seleccionats")
        if region_valid is not None:
            sense = [t for t in valid if t in sel and t not in region_valid]
            if sense:
                errors.append(f"{loc}.talls_valids: talls {sense} sense contorn vàlid a la regió")
    for k in ("sense_contorn", "exclusio_qc", "sense_referencies"):
        fora = [t for t in cov.get(k, []) if t not in sel]
        if fora:
            errors.append(f"{loc}.cobertura.{k}: talls {fora} fora de talls_seleccionats")
    dins = [t for t in cov.get("fora_interval", []) if t in sel]
    if dins:
        errors.append(f"{loc}.cobertura.fora_interval: talls {dins} són dins de talls_seleccionats")
    if region_valid is not None:
        amb = [t for t in cov.get("sense_contorn", []) if t in region_valid]
        if amb:
            errors.append(f"{loc}.cobertura.sense_contorn: talls {amb} tenen contorn vàlid a la regió")
    if estat == MeasureState.AVALUABLE.value and valid is not None:
        # Mesura avaluable: cada tall seleccionat és vàlid o té una categoria visible. [PROPOSTA]
        sense_motiu = sorted(sel - set(seen))
        if sense_motiu:
            errors.append(f"{loc}: talls seleccionats {sense_motiu} sense classificar a la cobertura")


def _check_slice_areas(value: Any, loc: str, errors: list[str], selected: Optional[list[int]],
                       region_valid: Optional[list[int]]) -> None:
    if not isinstance(value, (list, tuple)):
        errors.append(f"{loc}: ha de ser una llista")
        return
    talls: list[int] = []
    for i, a in enumerate(value):
        al = f"{loc}[{i}]"
        if not isinstance(a, Mapping):
            errors.append(f"{al}: ha de ser un objecte")
            continue
        _check_keys(a, al, ("tall", "valor", "motiu"), (), errors)
        t, v, mo = a.get("tall"), a.get("valor"), a.get("motiu")
        if not _is_int(t) or int(t) < 0:
            errors.append(f"{al}.tall: {t!r} no és un índex de tall")
            continue
        t = int(t)
        if t in talls:
            errors.append(f"{al}.tall: tall {t} duplicat")
        talls.append(t)
        if selected is not None and t not in selected:
            errors.append(f"{al}.tall: el tall {t} és fora de talls_seleccionats")
        if v is None:
            if mo is None:
                errors.append(f"{al}: àrea absent sense motiu")
            else:
                _check_reason(mo, f"{al}.motiu", errors)
        else:
            if not _is_number(v):
                errors.append(f"{al}.valor: {v!r} no és un nombre")
            elif not math.isfinite(float(v)):
                errors.append(f"{al}.valor: valor no finit ({v!r})")
            elif float(v) < 0:
                errors.append(f"{al}.valor: àrea negativa ({v!r} mm2)")
            if mo is not None:
                errors.append(f"{al}: una àrea mesurada no porta motiu")
            if region_valid is not None and t not in region_valid:
                errors.append(f"{al}: àrea mesurada al tall {t}, que no té contorn vàlid a la regió")


def _check_region(r: Any, loc: str, errors: list[str]) -> Optional[str]:
    """Regles d'una regió. Retorna l'``id_regio`` si és vàlid."""
    if not isinstance(r, Mapping):
        errors.append(f"{loc}: ha de ser un objecte")
        return None
    _check_keys(r, loc, ("id_regio", "compartiment", "lateralitat", "versio_contorns",
                         "talls_seleccionats", "talls_valids", "mesures"), ("arees_per_tall",), errors)
    rid = r.get("id_regio")
    parsed: Optional[tuple[str, str]] = None
    if not is_compartment_region_id(rid):
        errors.append(f"{loc}.id_regio: {rid!r} no és cuixa.compartiment_<anterior|medial|posterior>.<D|E>")
    else:
        parsed = parse_compartment_id(rid)
        loc = f"regions[{rid}]"
        if "compartiment" in r and r.get("compartiment") != parsed[0]:
            errors.append(f"{loc}.compartiment: {r.get('compartiment')!r} no coincideix amb l'id ({parsed[0]!r})")
        if "lateralitat" in r and r.get("lateralitat") != parsed[1]:
            errors.append(f"{loc}.lateralitat: {r.get('lateralitat')!r} no coincideix amb el sufix de l'id ({parsed[1]!r})")
    if "versio_contorns" in r:
        v = r.get("versio_contorns")
        if not _is_int(v) or int(v) < 0:
            errors.append(f"{loc}.versio_contorns: {v!r} ha de ser un enter ≥ 0")
    sel = _slices(r.get("talls_seleccionats"), f"{loc}.talls_seleccionats", errors, non_empty=True) \
        if "talls_seleccionats" in r else None
    rv = _slices(r.get("talls_valids"), f"{loc}.talls_valids", errors) if "talls_valids" in r else None
    if sel is not None and rv is not None:
        fora = [t for t in rv if t not in sel]
        if fora:
            errors.append(f"{loc}.talls_valids: talls {fora} fora de talls_seleccionats")
            rv = None
    mesures = r.get("mesures")
    if "mesures" in r:
        if not isinstance(mesures, Mapping) or not mesures:
            errors.append(f"{loc}.mesures: ha de ser un objecte amb almenys una mesura")
        else:
            for name, m in mesures.items():
                _check_measure(name, m, f"{loc}.mesures.{name}", errors, selected=sel, region_valid=rv)
    if "arees_per_tall" in r:
        _check_slice_areas(r.get("arees_per_tall"), f"{loc}.arees_per_tall", errors, sel, rv)
    return rid if parsed is not None else None


def _check_comparison(c: Any, loc: str, errors: list[str], regions: Mapping[str, Mapping[str, Any]]) -> Optional[tuple[str, str]]:
    if not isinstance(c, Mapping):
        errors.append(f"{loc}: ha de ser un objecte")
        return None
    _check_keys(c, loc, ("compartiment", "id_regio_d", "id_regio_e", "mesura", "estat", "valor", "unitat",
                         "metode", "talls_valids", "motiu"), ("detall",), errors)
    comp, rd, re_ = c.get("compartiment"), c.get("id_regio_d"), c.get("id_regio_e")
    if comp not in COMPARTMENTS_THIGH:
        errors.append(f"{loc}.compartiment: {comp!r} no és a {COMPARTMENTS_THIGH}")
    for key, side in (("id_regio_d", "D"), ("id_regio_e", "E")):
        rid = c.get(key)
        if not is_compartment_region_id(rid):
            errors.append(f"{loc}.{key}: {rid!r} no és un identificador de compartiment")
            continue
        pc, pl = parse_compartment_id(rid)
        if pl != side:
            errors.append(f"{loc}.{key}: {rid!r} no és del costat {side} (parella inconsistent)")
        if pc != comp:
            errors.append(f"{loc}.{key}: {rid!r} no és del compartiment {comp!r} (parella inconsistent)")
        if regions and rid not in regions:
            errors.append(f"{loc}.{key}: {rid!r} no és a regions[]")
    mesura = c.get("mesura")
    if not isinstance(mesura, str) or not _SNAKE.match(mesura):
        errors.append(f"{loc}.mesura: {mesura!r} ha de ser snake_case")
    estat, valor, unitat, motiu = c.get("estat"), c.get("valor"), c.get("unitat"), c.get("motiu")
    states = {s.value for s in MeasureState}
    if estat not in states:
        errors.append(f"{loc}.estat: {estat!r} no és a {sorted(states)}")
    if unitat not in COMPARISON_UNITS:
        errors.append(f"{loc}.unitat: {unitat!r} no és a {sorted(COMPARISON_UNITS)}")
    if "metode" in c and (not isinstance(c.get("metode"), str) or not _SNAKE.match(c["metode"])):
        errors.append(f"{loc}.metode: {c.get('metode')!r} ha de ser snake_case")
    if "detall" in c and not _non_empty_str(c.get("detall")):
        errors.append(f"{loc}.detall: si hi és, ha de ser un text no buit")
    valid = _slices(c.get("talls_valids"), f"{loc}.talls_valids", errors) if "talls_valids" in c else None
    if valor is not None and not _is_number(valor):
        errors.append(f"{loc}.valor: {valor!r} no és un nombre")
    elif valor is not None and not math.isfinite(float(valor)):
        errors.append(f"{loc}.valor: valor no finit ({valor!r})")
    elif valor is not None and unitat in COMPARISON_UNITS:
        lo, hi = COMPARISON_UNITS[unitat]
        if not lo <= float(valor) <= hi:
            errors.append(f"{loc}.valor: {valor!r} {unitat} fora de [{lo:g}, {hi:g}]")
    if estat == MeasureState.AVALUABLE.value:
        if valor is None:
            errors.append(f"{loc}: una comparació avaluable necessita valor")
        if motiu is not None:
            errors.append(f"{loc}: una comparació avaluable no porta motiu")
        if valid is not None and not valid:
            errors.append(f"{loc}: una comparació avaluable necessita talls comuns")
    elif estat == MeasureState.NO_AVALUABLE.value:
        if valor is not None:
            errors.append(f"{loc}: una comparació no_avaluable no porta valor")
        if motiu is None:
            errors.append(f"{loc}: una comparació no_avaluable necessita motiu visible")
        else:
            _check_reason(motiu, f"{loc}.motiu", errors)
            if motiu == AbsenceReason.PENDENT.value:
                errors.append(f"{loc}: PENDENT només és per a l'estat pendent")
    elif estat == MeasureState.PENDENT.value:
        if valor is not None or motiu != AbsenceReason.PENDENT.value:
            errors.append(f"{loc}: una comparació pendent té valor null i motiu 'PENDENT'")
    # Talls comuns: dins dels talls vàlids de la mesura a cada costat [FONT JA-14: intersecció].
    if valid and isinstance(mesura, str):
        for rid in (rd, re_):
            reg = regions.get(rid) if isinstance(rid, str) else None
            if reg is None:
                continue
            m = (reg.get("mesures") or {}).get(mesura) if isinstance(reg.get("mesures"), Mapping) else None
            side_valid = m.get("talls_valids") if isinstance(m, Mapping) else None
            if not isinstance(side_valid, (list, tuple)):
                sel = reg.get("talls_seleccionats")
                side_valid = sel if isinstance(sel, (list, tuple)) else []
            fora = [t for t in valid if t not in side_valid]
            if fora:
                errors.append(f"{loc}.talls_valids: talls {fora} no són vàlids per a {mesura} a {rid}")
    return (comp, mesura) if isinstance(comp, str) and isinstance(mesura, str) else None


def _check_provenance(p: Any, loc: str, errors: list[str]) -> None:
    if not isinstance(p, Mapping):
        errors.append(f"{loc}: ha de ser un objecte")
        return
    _check_keys(p, loc, ("hash_configuracio", "versions"), ("font_volum", "transformacions", "avisos"), errors)
    h = p.get("hash_configuracio")
    if "hash_configuracio" in p and (not isinstance(h, str) or not _SHA256.match(h)):
        errors.append(f"{loc}.hash_configuracio: ha de ser un SHA-256 en hexadecimal (64 caràcters en minúscula)")
    v = p.get("versions")
    if "versions" in p:
        if not isinstance(v, Mapping) or not v:
            errors.append(f"{loc}.versions: ha de ser un objecte no buit {{component: versió}}")
        else:
            for k, x in v.items():
                if not isinstance(k, str) or not _SNAKE.match(k):
                    errors.append(f"{loc}.versions: component {k!r} ha de ser snake_case")
                if not isinstance(x, str) or not _TOKEN.match(x):
                    errors.append(f"{loc}.versions.{k}: {x!r} ha de ser una versió sense espais")
    if "font_volum" in p and (not isinstance(p.get("font_volum"), str) or not _TOKEN.match(p["font_volum"])):
        errors.append(f"{loc}.font_volum: {p.get('font_volum')!r} ha de ser una etiqueta (p. ex. n4_T1), no un camí")
    for k in ("transformacions", "avisos"):
        if k in p and (not isinstance(p[k], (list, tuple)) or not all(_non_empty_str(x) for x in p[k])):
            errors.append(f"{loc}.{k}: ha de ser una llista de textos no buits")


def _walk(obj: Any, path: str) -> Iterable[tuple[str, Any]]:
    yield path, obj
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from _walk(v, f"{path}[{i}]")


def _check_global(d: Mapping[str, Any], errors: list[str]) -> None:
    for path, x in _walk(d, ""):
        if isinstance(x, float) and not math.isfinite(x):
            errors.append(f"{path or '<arrel>'}: valor no finit ({x!r}); cap NaN ni infinit al JSON")
        elif isinstance(x, str) and _PATH_LIKE.search(x):
            errors.append(f"{path or '<arrel>'}: el text sembla un camí o un nom de fitxer d'imatge")


def check_compartment_result(d: Any) -> list[str]:
    """Totes les regles del contracte sobre un resultat serialitzat. No el modifica.

    Args:
        d: el JSON del resultat per compartiments com a ``dict`` (claus en català).

    Returns:
        La llista d'errors (buida si és vàlid), ordenada. ``validate_compartments`` hi afegeix
        l'esquema JSON.
    """
    errors: list[str] = []
    if not isinstance(d, Mapping):
        return [f"<arrel>: s'esperava un objecte, no {type(d).__name__}"]
    _check_global(d, errors)
    _check_keys(d, "<arrel>", ("tipus", "versio_esquema", "proveniencia", "regions"),
                ("provisional", "comparacions"), errors)
    if "tipus" in d and d.get("tipus") != COMPARTMENT_RESULT_TYPE:
        errors.append(f"tipus: {d.get('tipus')!r} ≠ {COMPARTMENT_RESULT_TYPE!r}")
    if "versio_esquema" in d and d.get("versio_esquema") != COMPARTMENT_SCHEMA_VERSION:
        errors.append(f"versio_esquema: {d.get('versio_esquema')!r} no suportada (s'espera {COMPARTMENT_SCHEMA_VERSION!r})")
    if "provisional" in d and not isinstance(d.get("provisional"), bool):
        errors.append("provisional: ha de ser true o false")
    if "proveniencia" in d:
        _check_provenance(d.get("proveniencia"), "proveniencia", errors)

    by_id: dict[str, Mapping[str, Any]] = {}
    regs = d.get("regions")
    if "regions" in d:
        if not isinstance(regs, (list, tuple)):
            errors.append("regions: ha de ser una llista")
        else:
            for i, r in enumerate(regs):
                rid = _check_region(r, f"regions[{i}]", errors)
                if rid is None:
                    continue
                if rid in by_id:
                    errors.append(f"regions[{i}]: id_regio duplicat {rid!r}")
                else:
                    by_id[rid] = r
            missing = [rid for rid in COMPARTMENT_REGION_IDS if rid not in by_id]
            if missing:
                errors.append(f"regions: falten {missing}; una regió absent s'inclou amb el seu motiu")
    comps = d.get("comparacions", [])
    if not isinstance(comps, (list, tuple)):
        errors.append("comparacions: ha de ser una llista")
    else:
        seen: set[tuple[str, str]] = set()
        for i, c in enumerate(comps):
            key = _check_comparison(c, f"comparacions[{i}]", errors, by_id)
            if key is not None:
                if key in seen:
                    errors.append(f"comparacions[{i}]: comparació duplicada {key}")
                seen.add(key)
    return sorted(set(errors))


def _raise_if(errors: list[str]) -> None:
    if errors:
        raise CompartmentValidationError(errors)


# ---------------------------------------------------------------------------------------------
# Tipus (constructors que fallen en tancat, mateixes regles que el validador)
# ---------------------------------------------------------------------------------------------

Number = Union[int, float]


def _num_out(x: Any, unitat: Optional[str]) -> Any:
    if x is None or not _is_number(x):
        return x
    return int(x) if unitat == "tall" and _is_int(x) else float(x)


def _slices_out(v: Iterable[Any]) -> list[Any]:
    return [int(t) if _is_int(t) else t for t in v]


@dataclass(frozen=True)
class MeasureCoverage:
    """Cobertura d'una mesura (índexs de tall en base 0). [FONT convenció 4]

    - ``fora_interval``: talls amb dades fora de ``talls_seleccionats`` que no s'han fet servir.
    - ``sense_contorn``, ``exclusio_qc``, ``sense_referencies``: talls seleccionats exclosos.
      Són excloents entre si i amb ``talls_valids``.
    """

    fora_interval: tuple[int, ...] = ()
    sense_contorn: tuple[int, ...] = ()
    exclusio_qc: tuple[int, ...] = ()
    sense_referencies: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        for k in COVERAGE_KEYS:
            object.__setattr__(self, k, tuple(getattr(self, k)))

    def to_dict(self) -> dict[str, list[int]]:
        """Només les categories no buides."""
        return {k: _slices_out(getattr(self, k)) for k in COVERAGE_KEYS if getattr(self, k)}


@dataclass(frozen=True)
class CompartmentMeasure:
    """Una mesura d'un compartiment (``mesures.<nom>``). [FONT convenció 3]

    Args:
        estat: ``avaluable`` (valor finit, pot ser 0), ``no_avaluable`` (valor ``None`` i ``motiu``)
            o ``pendent`` (valor ``None``, motiu ``PENDENT``, sense talls).
        valor: nombre finit en ``unitat`` o ``None``. ``%`` ∈ [0, 100]; ``mm2`` i ``cm3`` ≥ 0;
            ``tall`` és un índex de ``talls_valids``.
        unitat: ``mm2``, ``cm3``, ``%`` o ``tall``.
        metode: identificador ``snake_case`` del mètode (p. ex. ``mitjana_talls_valids``).
        talls_valids: talls (base 0) que han entrat al càlcul.
        motiu: codi d'``AbsenceReason`` o de ``MotiuNoAvaluable``; ``None`` si és avaluable.
        cobertura: talls exclosos per categoria.
        detall: text visible opcional (sense camins ni identificadors).

    Raises:
        CompartmentValidationError: si no compleix les regles (sense context de regió).
    """

    estat: MeasureState
    valor: Optional[Number]
    unitat: str
    metode: str
    talls_valids: tuple[int, ...] = ()
    motiu: Optional[str] = None
    cobertura: MeasureCoverage = field(default_factory=MeasureCoverage)
    detall: Optional[str] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "talls_valids", tuple(self.talls_valids))
        if isinstance(self.motiu, Enum):
            object.__setattr__(self, "motiu", self.motiu.value)
        if not isinstance(self.estat, MeasureState):
            raise CompartmentValidationError([f"estat ha de ser MeasureState, no {self.estat!r}"])
        if not isinstance(self.cobertura, MeasureCoverage):
            raise CompartmentValidationError(["cobertura ha de ser MeasureCoverage"])
        errors: list[str] = []
        _check_measure("mesura", self.to_dict(), "mesura", errors)
        _raise_if(errors)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "estat": self.estat.value, "valor": _num_out(self.valor, self.unitat), "unitat": self.unitat,
            "metode": self.metode, "talls_valids": _slices_out(self.talls_valids), "motiu": self.motiu,
        }
        cov = self.cobertura.to_dict()
        if cov:
            out["cobertura"] = cov
        if self.detall is not None:
            out["detall"] = self.detall
        return out

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CompartmentMeasure":
        cov = d.get("cobertura") or {}
        return cls(estat=MeasureState(d["estat"]), valor=d.get("valor"), unitat=d["unitat"], metode=d["metode"],
                   talls_valids=tuple(d.get("talls_valids", ())), motiu=d.get("motiu"),
                   cobertura=MeasureCoverage(**{k: tuple(cov.get(k, ())) for k in COVERAGE_KEYS}),
                   detall=d.get("detall"))


@dataclass(frozen=True)
class SliceArea:
    """Àrea d'una regió en un tall (mm²). ``valor`` ``None`` ⇒ ``motiu``; un 0 mesurat es conserva."""

    tall: int
    valor: Optional[Number]
    motiu: Optional[str] = None

    def __post_init__(self) -> None:
        if isinstance(self.motiu, Enum):
            object.__setattr__(self, "motiu", self.motiu.value)
        errors: list[str] = []
        _check_slice_areas([self.to_dict()], "arees_per_tall", errors, None, None)
        _raise_if(errors)

    def to_dict(self) -> dict[str, Any]:
        return {"tall": int(self.tall) if _is_int(self.tall) else self.tall,
                "valor": _num_out(self.valor, "mm2"), "motiu": self.motiu}


@dataclass(frozen=True)
class CompartmentRegionResult:
    """Resultat d'una de les sis regions de compartiment.

    Args:
        id_regio: ``cuixa.compartiment_<c>.<D|E>`` (``compartiment`` i ``lateralitat`` en surten).
        versio_contorns: versió (enter ≥ 0) dels contorns amb què s'ha calculat; obligatòria.
        talls_seleccionats: interval seleccionat (base 0), ordenat i no buit.
        talls_valids: talls seleccionats amb contorn vàlid d'aquesta regió.
        mesures: ``{nom: CompartmentMeasure}``, almenys una.
        arees_per_tall: àrea per tall opcional (sèrie de JA-12/JA-16).

    Raises:
        CompartmentValidationError: amb tots els errors de la regió.
    """

    id_regio: str
    versio_contorns: int
    talls_seleccionats: tuple[int, ...]
    talls_valids: tuple[int, ...]
    mesures: Mapping[str, CompartmentMeasure]
    arees_per_tall: tuple[SliceArea, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "talls_seleccionats", tuple(self.talls_seleccionats))
        object.__setattr__(self, "talls_valids", tuple(self.talls_valids))
        object.__setattr__(self, "arees_per_tall", tuple(self.arees_per_tall))
        if not isinstance(self.mesures, Mapping) or not all(isinstance(m, CompartmentMeasure) for m in self.mesures.values()):
            raise CompartmentValidationError([f"{self.id_regio}: mesures ha de ser {{nom: CompartmentMeasure}}"])
        if not all(isinstance(a, SliceArea) for a in self.arees_per_tall):
            raise CompartmentValidationError([f"{self.id_regio}: arees_per_tall ha de contenir SliceArea"])
        object.__setattr__(self, "mesures", MappingProxyType(dict(sorted(self.mesures.items()))))
        errors: list[str] = []
        _check_region(self.to_dict(), "regio", errors)
        _raise_if(errors)

    @property
    def compartiment(self) -> str:
        return parse_compartment_id(self.id_regio)[0]

    @property
    def lateralitat(self) -> str:
        return parse_compartment_id(self.id_regio)[1]

    def to_dict(self) -> dict[str, Any]:
        comp, lat = parse_compartment_id(self.id_regio) if is_compartment_region_id(self.id_regio) else (None, None)
        out: dict[str, Any] = {
            "id_regio": self.id_regio, "compartiment": comp, "lateralitat": lat,
            "versio_contorns": int(self.versio_contorns) if _is_int(self.versio_contorns) else self.versio_contorns,
            "talls_seleccionats": _slices_out(self.talls_seleccionats),
            "talls_valids": _slices_out(self.talls_valids),
            "mesures": {k: m.to_dict() for k, m in self.mesures.items()},
        }
        if self.arees_per_tall:
            out["arees_per_tall"] = [a.to_dict() for a in sorted(self.arees_per_tall, key=lambda a: a.tall)]
        return out

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CompartmentRegionResult":
        return cls(id_regio=d["id_regio"], versio_contorns=d["versio_contorns"],
                   talls_seleccionats=tuple(d["talls_seleccionats"]), talls_valids=tuple(d["talls_valids"]),
                   mesures={k: CompartmentMeasure.from_dict(m) for k, m in d["mesures"].items()},
                   arees_per_tall=tuple(SliceArea(a["tall"], a.get("valor"), a.get("motiu"))
                                        for a in d.get("arees_per_tall", ())))


@dataclass(frozen=True)
class BilateralComparison:
    """Comparació D/E d'una mesura del mateix compartiment. [FONT C2 «parella D/E», JA-14]

    ``unitat``: ``%`` (diferència relativa, [−200, 200]) o ``pp`` (punts percentuals,
    [−100, 100]). ``talls_valids`` són els talls comuns emprats. Invertir costats canvia el signe:
    sempre D − E.
    """

    compartiment: str
    mesura: str
    estat: MeasureState
    valor: Optional[Number]
    unitat: str
    metode: str
    talls_valids: tuple[int, ...] = ()
    motiu: Optional[str] = None
    detall: Optional[str] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "talls_valids", tuple(self.talls_valids))
        if isinstance(self.motiu, Enum):
            object.__setattr__(self, "motiu", self.motiu.value)
        if not isinstance(self.estat, MeasureState):
            raise CompartmentValidationError([f"estat ha de ser MeasureState, no {self.estat!r}"])
        errors: list[str] = []
        _check_comparison(self.to_dict(), "comparacio", errors, {})
        _raise_if(errors)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "compartiment": self.compartiment,
            "id_regio_d": f"cuixa.{COMPARTMENT_SECTOR_PREFIX}{self.compartiment}.D",
            "id_regio_e": f"cuixa.{COMPARTMENT_SECTOR_PREFIX}{self.compartiment}.E",
            "mesura": self.mesura, "estat": self.estat.value, "valor": _num_out(self.valor, None),
            "unitat": self.unitat, "metode": self.metode, "talls_valids": _slices_out(self.talls_valids),
            "motiu": self.motiu,
        }
        if self.detall is not None:
            out["detall"] = self.detall
        return out

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "BilateralComparison":
        return cls(compartiment=d["compartiment"], mesura=d["mesura"], estat=MeasureState(d["estat"]),
                   valor=d.get("valor"), unitat=d["unitat"], metode=d["metode"],
                   talls_valids=tuple(d.get("talls_valids", ())), motiu=d.get("motiu"), detall=d.get("detall"))


@dataclass(frozen=True)
class CompartmentProvenance:
    """Traçabilitat sense camins ni identificadors. [FONT convenció 5]

    Args:
        hash_configuracio: SHA-256 hexadecimal de la configuració.
        versions: ``{component: versió}`` (p. ex. ``muscledecode``, ``segmentacio``).
        font_volum: etiqueta del volum (p. ex. ``n4_T1``), mai un camí.
        transformacions: passos aplicats, en text.
        avisos: avisos visibles.
    """

    hash_configuracio: str
    versions: Mapping[str, str]
    font_volum: Optional[str] = None
    transformacions: tuple[str, ...] = ()
    avisos: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "versions", MappingProxyType(dict(sorted(dict(self.versions).items()))))
        object.__setattr__(self, "transformacions", tuple(self.transformacions))
        object.__setattr__(self, "avisos", tuple(self.avisos))
        errors: list[str] = []
        d = self.to_dict()
        _check_provenance(d, "proveniencia", errors)
        _check_global(d, errors)
        _raise_if(errors)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"hash_configuracio": self.hash_configuracio, "versions": dict(self.versions)}
        if self.font_volum is not None:
            out["font_volum"] = self.font_volum
        if self.transformacions:
            out["transformacions"] = list(self.transformacions)
        if self.avisos:
            out["avisos"] = list(self.avisos)
        return out

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CompartmentProvenance":
        return cls(hash_configuracio=d["hash_configuracio"], versions=dict(d["versions"]),
                   font_volum=d.get("font_volum"), transformacions=tuple(d.get("transformacions", ())),
                   avisos=tuple(d.get("avisos", ())))


def _canonical_region_key(r: CompartmentRegionResult) -> tuple[int, str]:
    order = {rid: i for i, rid in enumerate(COMPARTMENT_REGION_IDS)}
    return order.get(r.id_regio, len(order)), r.id_regio


@dataclass(frozen=True)
class CompartmentResult:
    """Resultat C2 complet d'un estudi: les sis regions, comparacions D/E i traçabilitat.

    No porta cap pseudònim ni identificador de l'estudi: la sessió ja sap a quin estudi pertany.
    ``to_dict`` és determinista (regions en ordre canònic, claus ordenades a ``to_json``).

    Raises:
        CompartmentValidationError: amb tots els errors (mateixes regles que el validador).
    """

    proveniencia: CompartmentProvenance
    regions: tuple[CompartmentRegionResult, ...]
    comparacions: tuple[BilateralComparison, ...] = ()
    versio_esquema: str = COMPARTMENT_SCHEMA_VERSION
    provisional: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "regions", tuple(sorted(self.regions, key=_canonical_region_key)))
        order = {c: i for i, c in enumerate(COMPARTMENTS_THIGH)}
        object.__setattr__(self, "comparacions", tuple(sorted(
            self.comparacions, key=lambda c: (order.get(c.compartiment, len(order)), c.mesura))))
        _raise_if(check_compartment_result(self.to_dict()))

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "tipus": COMPARTMENT_RESULT_TYPE, "versio_esquema": self.versio_esquema,
            "provisional": self.provisional, "proveniencia": self.proveniencia.to_dict(),
            "regions": [r.to_dict() for r in self.regions],
        }
        if self.comparacions:
            out["comparacions"] = [c.to_dict() for c in self.comparacions]
        return out

    def to_json(self, *, indent: Optional[int] = 2) -> str:
        """JSON determinista; ``allow_nan=False`` garanteix que no hi surt cap NaN ni infinit."""
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, indent=indent, allow_nan=False)

    def region(self, id_regio: str) -> CompartmentRegionResult:
        """Regió per identificador (``KeyError`` si no hi és)."""
        for r in self.regions:
            if r.id_regio == id_regio:
                return r
        raise KeyError(id_regio)

    def comparison(self, compartiment: str, mesura: str) -> Optional[BilateralComparison]:
        for c in self.comparacions:
            if c.compartiment == compartiment and c.mesura == mesura:
                return c
        return None

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CompartmentResult":
        """Valida ``d`` (regles de Python) i construeix el resultat. No modifica ``d``."""
        _raise_if(check_compartment_result(d))
        return cls(proveniencia=CompartmentProvenance.from_dict(d["proveniencia"]),
                   regions=tuple(CompartmentRegionResult.from_dict(r) for r in d["regions"]),
                   comparacions=tuple(BilateralComparison.from_dict(c) for c in d.get("comparacions", ())),
                   versio_esquema=d["versio_esquema"], provisional=d.get("provisional", True))

    @classmethod
    def from_json(cls, text: str) -> "CompartmentResult":
        """Llegeix un JSON. ``NaN``/``Infinity`` al text es rebutgen."""
        def _no_const(c: str) -> Any:
            raise CompartmentValidationError([f"<json>: constant no vàlida {c!r} (cap NaN ni infinit)"])
        return cls.from_dict(json.loads(text, parse_constant=_no_const))
