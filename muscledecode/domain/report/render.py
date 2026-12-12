"""Renderització de l'informe amb Jinja2, **en memòria** (secció 9.4, D17).

TODO(pendent): el format del fitxer final no està definit (mentors). Formats provisionals:

- ``"text"``: la plantilla de l'informe (``Report.plantilla``, per defecte ``informe.j2``);
- ``"html"``: ``informe.html.j2``, amb escapament automàtic i atributs ``data-camp``,
  ``data-id-regio`` i ``data-evidencia`` perquè el visor enllaci cada frase amb la superposició.

Retorna ``bytes`` (UTF-8). **No escriu res**: desar l'informe final és ``SaveFinalReport`` (R1).
"""

from __future__ import annotations

from functools import lru_cache

from jinja2 import Environment, FunctionLoader, StrictUndefined
from muscledecode.model.validate import load_schema

from .contract import SECTIONS, Report
from .templates_io import read_template

__all__ = ["render_report", "FORMATS", "SECTION_TITLES", "HTML_TEMPLATE"]

FORMATS: tuple[str, ...] = ("text", "html")
HTML_TEMPLATE = "informe.html.j2"
SECTION_TITLES = {"tecnica": "Tècnica", "troballes": "Troballes", "patrons": "Patrons i context",
                  "limitacions": "Limitacions", "referencies": "Referències"}


@lru_cache(maxsize=1)
def _env() -> Environment:
    return Environment(
        loader=FunctionLoader(read_template), undefined=StrictUndefined, autoescape=lambda n: bool(n and n.endswith(".html.j2")),
        keep_trailing_newline=True, trim_blocks=True, lstrip_blocks=True, auto_reload=False, cache_size=16,
    )


def render_report(report: Report, format: str = "text") -> bytes:  # noqa: A002 - nom de la secció 9.4
    """Renderitza l'informe en memòria i en retorna els bytes UTF-8."""
    if not isinstance(report, Report):
        raise TypeError("report ha de ser un Report")
    if format not in FORMATS:
        raise ValueError(f"format={format!r} no admès; provisionals: {FORMATS}")
    name = report.plantilla if format == "text" else HTML_TEMPLATE
    tpl = _env().get_template(name)
    return tpl.render(informe=report.to_dict(), seccions=SECTIONS, titols=SECTION_TITLES,
                      provisional=load_schema().get("x-provisional", True)).encode("utf-8")
