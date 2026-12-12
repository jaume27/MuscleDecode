"""Validació «falla en tancat» del resultat per compartiments (contracte C2, JR-10).

``validate_compartment_result(d)`` fa dues passades i, si alguna troba un error, llança
``CompartmentValidationError`` amb **tots** els errors trobats:

1. **Esquema** JSON Schema draft 2020-12 (``schema/compartiments.schema.json``, provisional,
   separat de ``fingerprint.schema.json``, que no es toca). No es resol cap ``$ref`` remot.
2. **Regles** de ``compartments.check_compartment_result``: les mateixes que apliquen els
   constructors (duplicats, lateralitat, rangs, valors no finits, talls fora de la selecció,
   versió, cobertura, comparacions D/E i privacitat).

Dependència: ``jsonschema``, només en aquest mòdul (com ``validate.py``). Res s'escriu al disc:
l'esquema i els exemples es llegeixen amb ``importlib.resources`` i es guarden en memòria.
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from importlib.util import find_spec
from typing import Any

from jsonschema import Draft202012Validator

from .compartments import (
    CompartmentResult,
    CompartmentValidationError,
    check_compartment_result,
)

__all__ = [
    "CompartmentValidationError", "validate_compartment_result", "load_compartment_schema",
    "compartment_schema_version", "load_example", "EXAMPLE_NAMES",
]

_SCHEMA_FILE = "compartiments.schema.json"
EXAMPLE_NAMES: dict[str, str] = {
    "sis_regions": "exemple_compartiments_sis_regions.json",
    "un_costat": "exemple_compartiments_un_costat.json",
}
"""Exemples sintètics lliurats a Joan i Jaume (``schema/``), generats amb ``compartment_examples``."""


@lru_cache(maxsize=None)
def _resource_text(name: str) -> str:
    return resources.files(__package__).joinpath("schema").joinpath(name).read_text(encoding="utf-8")


def load_compartment_schema() -> dict[str, Any]:
    """Còpia nova de l'esquema provisional (lectura del paquet, en memòria)."""
    return json.loads(_resource_text(_SCHEMA_FILE))


def compartment_schema_version() -> str:
    """Versió declarada a l'esquema (``x-versio``); coincideix amb ``COMPARTMENT_SCHEMA_VERSION``."""
    return str(load_compartment_schema().get("x-versio", "desconeguda"))


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    schema = load_compartment_schema()
    Draft202012Validator.check_schema(schema)
    if find_spec("referencing") is None:  # jsonschema < 4.18 (vegeu validate._resolver_antic)
        from .validate import _resolver_antic
        return Draft202012Validator(schema, resolver=_resolver_antic(schema))
    return Draft202012Validator(schema)


def _fmt_path(path: Any) -> str:
    out = ""
    for p in path:
        out += f"[{p}]" if isinstance(p, int) else (f".{p}" if out else str(p))
    return out or "<arrel>"


def validate_compartment_result(d: Any) -> None:
    """Valida un resultat per compartiments serialitzat. No el modifica.

    Args:
        d: el JSON com a ``dict`` (claus en català).

    Raises:
        CompartmentValidationError: amb la llista completa d'errors (esquema i regles).
            Qui la rep no ha de mostrar cap xifra del resultat.
    """
    if not isinstance(d, dict):
        raise CompartmentValidationError([f"<arrel>: s'esperava un dict, no {type(d).__name__}"])
    errors = [f"esquema: {_fmt_path(e.absolute_path)}: {e.message}" for e in _validator().iter_errors(d)]
    errors += check_compartment_result(d)
    if errors:
        raise CompartmentValidationError(errors)


def load_example(name: str) -> CompartmentResult:
    """Carrega un exemple sintètic del paquet (``sis_regions`` o ``un_costat``), validat.

    Raises:
        KeyError: nom desconegut.
        CompartmentValidationError: si l'exemple no compleix el contracte.
    """
    d = json.loads(_resource_text(EXAMPLE_NAMES[name]))
    validate_compartment_result(d)
    return CompartmentResult.from_dict(d)

