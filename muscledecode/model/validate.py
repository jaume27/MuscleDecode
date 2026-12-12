"""Validació «falla en tancat» del Muscle Fingerprint (secció 8.8 del document mestre).

``validate_fingerprint(fp)`` fa dues passades i, si alguna troba un error, llança
``FingerprintValidationError`` amb **tots** els errors trobats. Si falla, no surt cap informe.

1. **Esquema** JSON Schema draft 2020-12 (``schema/fingerprint.schema.json``, provisional) amb
   ``jsonschema.Draft202012Validator``. No es resol cap ``$ref`` remot.
2. **Regles creuades** que un esquema no pot expressar:

   - cap nombre ``NaN`` ni ``inf`` (un valor absent mai és 0 ni NaN);
   - ``id_regio`` coherent amb ``estacio``, ``muscul`` i ``lateralitat``, únic i d'un múscul conegut
     (``labels.py``, llista provisional);
   - l'evidència visual apunta a la seva regió i, si hi ha màscara, a la seva etiqueta;
   - Ruta C: una regió sense ``segmentacio`` només té mesures i graus d'``origen="expert"``;
   - ``escales`` només conté graus del Motor 1 i ``escales_expert`` només graus experts;
   - tot ``no_avaluable`` de regions, agregats i signes és a ``no_avaluable[]`` amb el mateix codi
     (l'informe hi llegeix les limitacions);
   - tot ``criteri_ref`` és a ``referencies[]`` (cap cita inventada);
   - ``capacitats.pdff = false`` prohibeix una ``pdff`` avaluable del Motor 1 [PROPOSTA].

Dependència: ``jsonschema`` (≥ 4.18 recomanat; amb 4.0–4.17 funciona amb ``_resolver_antic``). És l'única excepció a la regla «``model`` només depèn de la
biblioteca estàndard i ``numpy``» (secció 7.1), i només en aquest mòdul: ``import
muscledecode.model.types`` no necessita ``jsonschema``.

Res s'escriu al disc: l'esquema es llegeix amb ``importlib.resources`` i es guarda en memòria.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from importlib import resources
from importlib.util import find_spec
from typing import Any, Iterator, Mapping

from jsonschema import Draft202012Validator

from . import labels

__all__ = [
    "FingerprintValidationError", "validate_fingerprint", "load_schema", "schema_version",
    "region_field_path", "aggregate_field_path", "sign_path",
]

_SCHEMA_RESOURCE = ("schema", "fingerprint.schema.json")
_REGION_BLOCKS = ("mesures", "escales", "escales_expert", "distribucio", "contralateral")
_MEASURE_BLOCKS = ("mesures", "distribucio", "contralateral")


class FingerprintValidationError(ValueError):
    """El fingerprint no compleix el contracte. ``errors`` té un missatge per error, ordenat."""

    def __init__(self, errors: list[str]) -> None:
        self.errors: list[str] = list(errors)
        resum = "\n  - ".join(self.errors[:20])
        mes = f"\n  … i {len(self.errors) - 20} més" if len(self.errors) > 20 else ""
        super().__init__(f"fingerprint invàlid ({len(self.errors)} errors):\n  - {resum}{mes}")


# ---------------------------------------------------------------------------------------------
# Camins dins del JSON (els fan servir també el builder i l'informe)
# ---------------------------------------------------------------------------------------------


def region_field_path(id_regio: str, bloc: str, clau: str) -> str:
    """Camí d'un camp d'una regió: ``regions[cuixa.sartori.D].mesures.pdff``."""
    return f"regions[{id_regio}].{bloc}.{clau}"


def aggregate_field_path(id_agregat: str, clau: str) -> str:
    """Camí d'una mesura d'un agregat: ``agregats[cuixa_anterior_D].mesures.<clau>``."""
    return f"agregats[{id_agregat}].mesures.{clau}"


def sign_path(signe: str) -> str:
    """Camí d'un signe: ``signes[trefoil_single_fruit]``."""
    return f"signes[{signe}]"


# ---------------------------------------------------------------------------------------------
# Esquema
# ---------------------------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _schema_text() -> str:
    res = resources.files(__package__)
    for part in _SCHEMA_RESOURCE:
        res = res.joinpath(part)
    return res.read_text(encoding="utf-8")


def load_schema() -> dict[str, Any]:
    """Retorna una còpia nova de l'esquema provisional (només lectura del paquet, en memòria)."""
    return json.loads(_schema_text())


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    schema = load_schema()
    Draft202012Validator.check_schema(schema)
    # jsonschema ≥ 4.18 porta la llibreria ``referencing`` i resol sol els ``$ref`` locals
    # (``#/$defs/...``). Les versions anteriors fan servir ``RefResolver``: vegeu _resolver_antic.
    if find_spec("referencing") is None:
        return Draft202012Validator(schema, resolver=_resolver_antic(schema))
    return Draft202012Validator(schema)


def _resolver_antic(schema: dict[str, Any]) -> Any:
    """Compatibilitat amb jsonschema < 4.18 (fix Windows, guia C19).

    Amb un ``$id`` ``urn:...`` el ``RefResolver`` antic no sap unir ``#/$defs/x`` a l'``$id``
    (``urljoin`` no tracta ``urn:``), busca l'URL buida ``''`` i intenta descarregar-la:
    ``RefResolutionError: unknown url type: ''``. Posem l'esquema al magatzem amb les dues
    claus: tota referència es resol en memòria i **mai** es fa cap accés a la xarxa.
    """
    from jsonschema import RefResolver  # només existeix (sense avís) a les versions antigues

    store = {"": schema}
    if isinstance(schema.get("$id"), str):
        store[schema["$id"]] = schema
    return RefResolver(base_uri=schema.get("$id", ""), referrer=schema, store=store)


def schema_version() -> str:
    """Versió declarada de l'esquema (``x-versio``)."""
    return str(load_schema().get("x-versio", "desconeguda"))


def _fmt_path(path: Any) -> str:
    out = ""
    for p in path:
        out += f"[{p}]" if isinstance(p, int) else (f".{p}" if out else str(p))
    return out or "<arrel>"


# ---------------------------------------------------------------------------------------------
# Regles creuades
# ---------------------------------------------------------------------------------------------


def _walk_numbers(obj: Any, path: str) -> Iterator[tuple[str, float]]:
    if isinstance(obj, bool):
        return
    if isinstance(obj, float):
        yield path, obj
    elif isinstance(obj, Mapping):
        for k, v in obj.items():
            yield from _walk_numbers(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from _walk_numbers(v, f"{path}[{i}]")


def _refs_in(entry: Mapping[str, Any]) -> list[str]:
    refs = entry.get("criteri_ref", [])
    return [r for r in refs if isinstance(r, str)] if isinstance(refs, list) else []


def _check_regions(fp: Mapping[str, Any], errors: list[str], expected_na: dict[str, str],
                   used_refs: list[tuple[str, str]]) -> set[str]:
    ids: set[str] = set()
    pdff_capable = fp.get("capacitats", {}).get("pdff") if isinstance(fp.get("capacitats"), Mapping) else None
    for i, reg in enumerate(fp.get("regions", [])):
        if not isinstance(reg, Mapping):
            continue
        rid = reg.get("id_regio")
        loc = f"regions[{i}]"
        est, mus, lat = reg.get("estacio"), reg.get("muscul"), reg.get("lateralitat")
        if rid != f"{est}.{mus}.{lat}":
            errors.append(f"{loc}: id_regio={rid!r} no coincideix amb estacio.muscul.lateralitat={est}.{mus}.{lat}")
        if rid in ids:
            errors.append(f"{loc}: id_regio duplicat {rid!r}")
        ids.add(rid)
        if isinstance(est, str) and isinstance(mus, str) and not labels.is_known_muscle(est, mus):
            errors.append(f"{loc}: múscul desconegut {mus!r} a {est!r} (llista provisional de labels.py)")

        seg = reg.get("segmentacio")
        seg_label = seg.get("etiqueta_mascara") if isinstance(seg, Mapping) else None
        for j, ev in enumerate(reg.get("evidencia_visual", []) or []):
            if not isinstance(ev, Mapping):
                continue
            if "id_regio" in ev and ev["id_regio"] != rid:
                errors.append(f"{loc}.evidencia_visual[{j}]: apunta a {ev['id_regio']!r}, no a {rid!r}")
            if seg is not None:
                if ev.get("etiqueta_mascara") is None:
                    errors.append(f"{loc}.evidencia_visual[{j}]: la regió té màscara però l'evidència no porta etiqueta_mascara")
                elif seg_label is not None and ev.get("etiqueta_mascara") != seg_label:
                    errors.append(f"{loc}.evidencia_visual[{j}]: etiqueta {ev.get('etiqueta_mascara')} ≠ màscara {seg_label}")

        for bloc in _REGION_BLOCKS:
            entries = reg.get(bloc, {})
            if not isinstance(entries, Mapping):
                continue
            for clau, e in entries.items():
                if not isinstance(e, Mapping):
                    continue
                camp = region_field_path(str(rid), bloc, clau)
                origen = e.get("origen")
                if bloc == "escales" and origen != "motor1":
                    errors.append(f"{camp}: escales només admet graus derivats (origen motor1), no {origen!r}")
                if bloc == "escales_expert" and origen != "expert":
                    errors.append(f"{camp}: escales_expert només admet graus experts, no {origen!r}")
                if bloc in ("escales", "escales_expert") and e.get("escala") != clau:
                    errors.append(f"{camp}: la clau no coincideix amb escala={e.get('escala')!r}")
                if seg is None and bloc != "escales_expert" and origen != "expert":
                    errors.append(f"{camp}: origen {origen!r} sense segmentacio (Ruta C només admet origen expert)")
                if e.get("estat") == "no_avaluable":
                    expected_na[camp] = str(e.get("motiu_codi"))
                if (bloc == "mesures" and clau == "pdff" and pdff_capable is False
                        and e.get("estat") == "avaluable" and origen == "motor1"):
                    errors.append(f"{camp}: pdff avaluable del motor1 amb capacitats.pdff = false")
                used_refs.extend((camp, r) for r in _refs_in(e))
    return ids


def _check_cross(fp: Mapping[str, Any], errors: list[str]) -> None:
    for path, x in _walk_numbers(fp, ""):
        if not math.isfinite(x):
            errors.append(f"{path}: valor no finit ({x!r}); un valor absent s'omet, no és NaN ni 0")

    expected_na: dict[str, str] = {}
    used_refs: list[tuple[str, str]] = []
    region_ids = _check_regions(fp, errors, expected_na, used_refs)

    ag_ids: set[str] = set()
    for i, ag in enumerate(fp.get("agregats", [])):
        if not isinstance(ag, Mapping):
            continue
        aid = ag.get("id")
        if aid in ag_ids:
            errors.append(f"agregats[{i}]: id duplicat {aid!r}")
        ag_ids.add(aid)
        for m in ag.get("membres", []) or []:
            if m not in region_ids:
                errors.append(f"agregats[{i}]: membre {m!r} no és a regions[]")
        for clau, e in (ag.get("mesures") or {}).items():
            if isinstance(e, Mapping):
                camp = aggregate_field_path(str(aid), clau)
                if e.get("estat") == "no_avaluable":
                    expected_na[camp] = str(e.get("motiu_codi"))
                used_refs.extend((camp, r) for r in _refs_in(e))

    for i, s in enumerate(fp.get("signes", [])):
        if isinstance(s, Mapping) and s.get("estat") == "no_avaluable":
            expected_na[sign_path(str(s.get("signe")))] = str(s.get("motiu_codi"))

    for i, t in enumerate(fp.get("troballes_atipiques", [])):
        if isinstance(t, Mapping) and "id_regio" in t and t["id_regio"] not in region_ids:
            errors.append(f"troballes_atipiques[{i}]: id_regio {t['id_regio']!r} no és a regions[]")

    listed: dict[str, str] = {}
    for i, na in enumerate(fp.get("no_avaluable", [])):
        if not isinstance(na, Mapping):
            continue
        camp = na.get("camp")
        if camp in listed:
            errors.append(f"no_avaluable[{i}]: camp duplicat {camp!r}")
        listed[str(camp)] = str(na.get("motiu_codi"))
        is_item_path = isinstance(camp, str) and camp.startswith(("regions[", "agregats[", "signes["))
        if is_item_path and camp not in expected_na:
            errors.append(f"no_avaluable[{i}]: {camp!r} no correspon a cap element no_avaluable")
    for camp, codi in sorted(expected_na.items()):
        if camp not in listed:
            errors.append(f"{camp}: és no_avaluable però no és a no_avaluable[] (limitacions de l'informe)")
        elif listed[camp] != codi:
            errors.append(f"{camp}: motiu_codi {codi} ≠ {listed[camp]} a no_avaluable[]")

    ref_ids: set[str] = set()
    for i, r in enumerate(fp.get("referencies", [])):
        if isinstance(r, Mapping):
            if r.get("id") in ref_ids:
                errors.append(f"referencies[{i}]: id duplicat {r.get('id')!r}")
            ref_ids.add(r.get("id"))
    for camp, ref in used_refs:
        if ref not in ref_ids:
            errors.append(f"{camp}: criteri_ref {ref!r} no és a referencies[]")


# ---------------------------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------------------------


def validate_fingerprint(fp: dict) -> None:
    """Valida un fingerprint serialitzat. No el modifica.

    Args:
        fp: el JSON del Muscle Fingerprint com a ``dict`` (claus en català).

    Raises:
        FingerprintValidationError: amb la llista completa d'errors (esquema i regles creuades).
            Qui la rep **no** ha de generar cap informe.
    """
    if not isinstance(fp, dict):
        raise FingerprintValidationError([f"<arrel>: s'esperava un dict, no {type(fp).__name__}"])
    errors = sorted(
        f"{_fmt_path(e.absolute_path)}: {e.message}" for e in _validator().iter_errors(fp)
    )
    _check_cross(fp, errors)
    if errors:
        raise FingerprintValidationError(errors)
