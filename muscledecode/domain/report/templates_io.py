"""Lectura de les plantilles Jinja2 del paquet (només lectura, en memòria, sense cache al disc)."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from typing import Optional

__all__ = ["read_template", "template_exists", "TEMPLATE_DIR"]

TEMPLATE_DIR = "templates"


@lru_cache(maxsize=16)
def read_template(name: str) -> Optional[str]:
    """Text d'una plantilla de ``templates/`` o ``None`` si no existeix (no admet camins)."""
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    res = resources.files(__package__).joinpath(TEMPLATE_DIR).joinpath(name)
    if not res.is_file():
        return None
    return res.read_text(encoding="utf-8")


def template_exists(name: str) -> bool:
    return read_template(name) is not None
