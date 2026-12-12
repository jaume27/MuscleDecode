"""Versió calculada d'una troballa del fingerprint muscular (JR-12, contracte C3).

``finding_version(fp, finding)`` lliga una troballa al resultat calculat que la sustenta: és la
``content_version`` de ``domain.review`` amb

- ``suport``: el valor actual de cada camp de ``camps_suport`` al fingerprint (la mesura, el grau,
  el signe o la troballa atípica sencera, amb estat, valor, unitat, incertesa…). Un camp que ja no
  existeix es marca com a absent; una hipòtesi del Motor 2 no té camp al fingerprint (només hi
  compta la troballa);
- ``context``: la procedència del càlcul (``config_sha256``, ``versions``, ``esquema``, ``ruta``) i,
  si la troballa és d'una regió, la ``segmentacio`` (font, etiqueta…) i l'``evidencia_visual``
  actual d'aquesta regió; més ``extra`` si ``app`` el dona (p. ex. ``versio_contorns`` per regió,
  proposada a C2, que el fingerprint encara no porta).

Així, un recàlcul que canvia la xifra, la unitat, l'estat, l'evidència, els contorns o la
configuració d'una troballa en canvia la versió, encara que l'``id`` sigui el mateix.

No modifica el fingerprint ni escriu res al disc.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from muscledecode.domain.review.versioning import VersionFn, content_version
from muscledecode.model.types import Finding

from .contract import MOTOR2_CAMP, resolve_camp
from .findings import atypical_id

__all__ = ["finding_version", "version_fn", "ABSENT"]

ABSENT: Mapping[str, bool] = {"__absent__": True}
"""Marca d'un camp de suport que no existeix al fingerprint actual."""

_PROVENIENCIA = ("config_sha256", "versions", "esquema", "ruta")


def _support(fp: Mapping[str, Any], finding: Finding, atypical: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for camp in finding.camps_suport:
        if MOTOR2_CAMP.match(camp):
            out[camp] = None
        elif camp.startswith("troballes_atipiques[") and finding.id in atypical:
            out[camp] = atypical[finding.id]  # la posició pot canviar; el contingut no
        else:
            try:
                out[camp] = resolve_camp(fp, camp)
            except KeyError:
                out[camp] = dict(ABSENT)
    return out


def finding_version(fp: Mapping[str, Any], finding: Finding,
                    extra: Optional[Mapping[str, Any]] = None) -> str:
    """Versió calculada d'una troballa sobre el fingerprint ``fp``.

    Args:
        fp: fingerprint (dict JSON) vigent; no cal que estigui validat, però ``build_report`` sí que
            el valida.
        finding: troballa (de ``findings_from_fingerprint`` o la revisada de la sessió).
        extra: context addicional per ``id_regio`` (p. ex. ``{"cuixa.sartori.D": {"versio_contorns": 2}}``)
            i/o global (clau ``"*"``). Ha de ser JSON.

    Returns:
        SHA-256 hexadecimal; no depèn de ``finding.estat``.
    """
    atypical = {atypical_id(t): t for t in fp.get("troballes_atipiques") or []}
    prov = fp.get("proveniencia") or {}
    context: dict[str, Any] = {"proveniencia": {k: prov.get(k) for k in _PROVENIENCIA}}
    regions = {r.get("id_regio"): r for r in fp.get("regions") or []}
    rid = finding.id_regio
    if rid is not None and rid in regions:
        reg = regions[rid]
        context["regio"] = {"segmentacio": reg.get("segmentacio"), "evidencia_visual": reg.get("evidencia_visual")}
    sel = {k: extra[k] for k in ("*", rid) if k is not None and k in extra} if extra else {}
    if sel:
        context["extra"] = sel
    return content_version(finding, _support(fp, finding, atypical), context)


def version_fn(fp: Mapping[str, Any], extra: Optional[Mapping[str, Any]] = None) -> VersionFn:
    """``VersionFn`` lligada a ``fp`` (per a ``ReviewStateMachine(version_of=...)`` i ``reconcile``)."""
    def _v(finding: Finding) -> str:
        return finding_version(fp, finding, extra)
    return _v
