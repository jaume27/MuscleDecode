"""Troballes proposades a partir del fingerprint (``findings_from_fingerprint``, secció 9.4).

Cada troballa és una afirmació curta i determinista que el metge accepta, corregeix, rebutja o
marca com a no avaluable. Decisions [PROPOSTA]:

- Una troballa per **grau avaluable** (``escales`` del Motor 1 i ``escales_expert``) i per
  **mesura avaluable** de cada regió, en l'ordre del catàleg del fingerprint.
- Una per **signe avaluable** (concordança amb la font) i una per **troballa atípica**.
- Una per **hipòtesi puntuada** del Motor 2 (``origen="motor2"``), només si ``app`` passa
  ``suggestions`` (Motor 2 aprovat). Les hipòtesis abstingudes no són troballes.
- El que és ``no_avaluable`` **no** és una troballa: va directament a les limitacions.
- ``id`` = camí del camp (``regions[cuixa.sartori.D].mesures.volum``), únic i estable.
  Excepció: una troballa atípica no té clau pròpia al JSON (és una llista), així que el seu ``id``
  surt del contingut (``atypical_id``: tipus + ``camps_suport``) i no de la posició. Així, si un
  recàlcul afegeix o reordena asimetries, una decisió ja presa no passa a una altra troballa.

No modifica el fingerprint.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional

from muscledecode.model.types import EvidenciaVisual, Finding, Suggestion

from . import phrasing as ph

__all__ = ["findings_from_fingerprint", "evidence_of", "motor2_camp", "atypical_id"]


def evidence_of(region: Mapping[str, Any]) -> list[EvidenciaVisual]:
    """``evidencia_visual`` d'una regió del JSON com a objectes ``EvidenciaVisual``."""
    return [EvidenciaVisual(e.get("id_regio", region["id_regio"]), int(e["tall_index"]),
                            tuple(float(v) for v in e["coordenada_ras_mm"]), e.get("etiqueta_mascara"))  # type: ignore[arg-type]
            for e in region.get("evidencia_visual", [])]


def motor2_camp(hipotesi: str) -> str:
    return f"motor2[{hipotesi}]"


def atypical_id(t: Mapping[str, Any]) -> str:
    """Identificador estable d'una troballa atípica, independent de la seva posició a la llista."""
    return f"atipica:{t['tipus']}:" + ",".join(sorted(t.get("camps_suport", [])))


def _sign_origin(fp: Mapping[str, Any]) -> str:
    return "expert" if fp.get("proveniencia", {}).get("ruta") == "C" else "motor1"


def findings_from_fingerprint(fp: Mapping[str, Any], suggestions: Optional[Iterable[Suggestion]] = None) -> list[Finding]:
    """Troballes ``proposada`` del fingerprint (i del Motor 2, si n'hi ha), en ordre determinista."""
    out: list[Finding] = []
    for reg in fp.get("regions", []):
        rid = reg["id_regio"]
        ev = evidence_of(reg)
        for bloc in ("escales", "escales_expert"):
            for clau in sorted(reg.get(bloc) or {}):
                e = reg[bloc][clau]
                if e.get("estat") != "avaluable":
                    continue
                camp = f"regions[{rid}].{bloc}.{clau}"
                out.append(Finding(camp, rid, ph.scale_sentence(rid, bloc, clau, e), [camp], list(ev),
                                   "expert" if e.get("origen") == "expert" else "motor1"))
        for clau in sorted(reg.get("mesures") or {}):
            e = reg["mesures"][clau]
            if e.get("estat") != "avaluable":
                continue
            camp = f"regions[{rid}].mesures.{clau}"
            out.append(Finding(camp, rid, ph.measure_sentence(rid, clau, e), [camp], list(ev),
                               "expert" if e.get("origen") == "expert" else "motor1"))
    for s in fp.get("signes") or []:
        if s.get("estat") != "avaluable":
            continue
        camp = f"signes[{s['signe']}]"
        out.append(Finding(camp, None, ph.sign_sentence(s), [camp], [], _sign_origin(fp)))  # type: ignore[arg-type]
    regions = {r["id_regio"]: r for r in fp.get("regions", [])}
    for i, t in enumerate(fp.get("troballes_atipiques") or []):
        camp = f"troballes_atipiques[{i}]"
        rid = t.get("id_regio")
        ev = evidence_of(regions[rid]) if rid in regions else []
        out.append(Finding(atypical_id(t), rid, ph.atypical_sentence(t), [camp] + list(t.get("camps_suport", [])), ev,
                           _sign_origin(fp)))  # type: ignore[arg-type]
    seen: set[str] = set()
    for sug in suggestions or []:
        if not isinstance(sug, Suggestion):
            raise TypeError("suggestions ha de contenir Suggestion")
        for sc in sug.scores:
            if sc.abstencio or sc.S is None:
                continue
            camp = motor2_camp(sc.hipotesi)
            if camp in seen:
                raise ValueError(f"hipòtesi repetida a les suggeriments: {sc.hipotesi!r}")
            seen.add(camp)
            out.append(Finding(camp, None, ph.score_sentence(sc.hipotesi, sc.S, sc.cobertura), [camp], [], "motor2"))
    return out
