"""Configuració (secció 9.1): YAML amb llindars i paràmetres; el SHA-256 va a `proveniencia` [PS]."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

_PACKAGE = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = _PACKAGE / "_defaults" / "default.yaml"
if not DEFAULT_CONFIG_PATH.is_file():
    DEFAULT_CONFIG_PATH = _PACKAGE.parent / "config" / "default.yaml"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    data: Mapping[str, Any]
    sha256: str                                  # hash dels octets del fitxer

    def section(self, name: str) -> dict[str, Any]:
        """Còpia d'una secció, amb les llistes convertides a tuples (com els valors per defecte)."""
        raw = self.data.get(name) or {}
        if not isinstance(raw, Mapping):
            raise ConfigError(f"la secció «{name}» ha de ser un diccionari")
        return {k: tuple(v) if isinstance(v, list) else v for k, v in raw.items()}


def _freeze(obj: Any) -> Any:
    if isinstance(obj, dict):
        return MappingProxyType({k: _freeze(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_freeze(v) for v in obj)
    return obj


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> Config:
    """Llegeix el YAML (només lectura). Falla en tancat si no és un diccionari."""
    import yaml

    raw = Path(path).read_bytes()
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML invàlid: {exc}") from None
    if not isinstance(data, dict):
        raise ConfigError("la configuració ha de ser un diccionari YAML")
    return Config(data=_freeze(data), sha256=hashlib.sha256(raw).hexdigest())
