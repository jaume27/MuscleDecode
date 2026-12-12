"""Avaluació de l'informe (secció 12.2): omissions, afirmacions no sustentades, errors de
lateralitat i traçabilitat.

``referencia`` és la llista de troballes que l'informe hauria de contenir segons l'expert:
``[{"id_regio": "cuixa.sartori.D", "clau": "fraccio_area_greix_t1"}, …]`` [PROPOSTA]. Es compara
amb les frases de la secció «troballes» que apunten a ``regions[<id_regio>].<bloc>.<clau>``.

- **Omissió**: troballa de la referència sense cap frase per a aquell múscul, costat i clau.
- **Error de lateralitat**: una omissió que sí que surt al costat contrari.
- **Afirmació no sustentada**: frase de troballa de regió que no és a la referència, o frase
  amb camp que no existeix al fingerprint (si es passa ``fp``).
- **Traçabilitat**: proporció de frases amb camp resoluble i, si són de regió, amb evidència.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional

from muscledecode.domain.report import Report, resolve_camp
from muscledecode.domain.report.contract import CAMP_PLANTILLA, MOTOR2_CAMP
from muscledecode.domain.report.phrasing import parse_camp

__all__ = ["report_metrics"]


def _key(id_regio: str, clau: str) -> tuple[str, str, str, str]:
    est, mus, lat = id_regio.split(".")
    return est, mus, lat, clau


def _opposite(lat: str) -> str:
    return {"D": "E", "E": "D"}[lat]


def report_metrics(report: Report, referencia: Iterable[Mapping[str, str]], *, fp: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    """Compara un informe amb la referència experta. Retorna recomptes i proporcions."""
    if not isinstance(report, Report):
        raise TypeError("report ha de ser un Report")
    ref = set()
    for r in referencia:
        if set(r) != {"id_regio", "clau"}:
            raise ValueError("cada element de la referència ha de tenir exactament id_regio i clau")
        ref.add(_key(r["id_regio"], r["clau"]))
    reported = set()
    for s in report.seccions["troballes"]:
        p = parse_camp(s.camp)
        if p and p[0] == "regions" and p[2] and "." in p[2]:
            reported.add(_key(p[1], p[2].split(".", 1)[1]))
    omesos = ref - reported
    lateralitat = {(e, m, l, c) for e, m, l, c in omesos if (e, m, _opposite(l), c) in reported}
    extra = reported - ref
    frases = [s for _, s in report.sentences() if s.camp != CAMP_PLANTILLA]
    no_resolubles = 0
    traçables = 0
    for s in frases:
        ok = True
        if fp is not None and not MOTOR2_CAMP.match(s.camp):
            try:
                resolve_camp(fp, s.camp)
            except KeyError:
                ok = False
                no_resolubles += 1
        if s.camp.startswith("regions[") and not s.evidencia:
            ok = False
        traçables += ok
    return {
        "n_referencia": len(ref), "n_reportades": len(reported),
        "omissions": len(omesos), "errors_lateralitat": len(lateralitat),
        "afirmacions_no_sustentades": len(extra) + no_resolubles,
        "sensibilitat": (len(ref & reported) / len(ref)) if ref else float("nan"),
        "tracabilitat": (traçables / len(frases)) if frases else float("nan"),
    }
