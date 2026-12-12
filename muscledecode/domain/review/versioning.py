"""Versió calculada d'una troballa i registre de cada decisió (JR-12, contracte C3).

Una decisió del metge val per al **contingut** que ha vist, no només per a l'``id`` de la troballa.
Aquest mòdul defineix:

- ``content_version(finding, suport=None, context=None)``: empremta SHA-256 estable del contingut
  d'una troballa (identificador, regió, origen, frase, camps de suport, evidència) més, si se'n
  donen, els valors dels camps de suport (``suport``) i el context del càlcul (``context``: p. ex.
  la versió dels contorns, l'evidència de la regió o el hash de configuració). **No** hi entra
  l'estat de revisió: acceptar una troballa no en canvia la versió.
- ``DecisionRecord``: decisió + revisor + moment + evidència + versió calculada en el moment de
  decidir. Es guarda per ``finding_id``.

El domini de revisió és genèric: no coneix l'estructura del fingerprint ni la dels compartiments.
Qui té el resultat calculat (``domain.report.finding_version`` per al fingerprint muscular, o una
funció equivalent per als compartiments de JR-10) dona a la màquina d'estats una
``VersionFn = Callable[[Finding], str]``.

Supòsits: els valors de ``suport`` i ``context`` són JSON (dict, list, str, int, float, bool,
None) o escalars/arrays de numpy; un ``NaN`` o un infinit no té representació estable i dona
``ValueError`` (falla en tancat). Res s'escriu al disc.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional

from muscledecode.model.types import EstatTroballa, EvidenciaVisual, Finding, ReviewDecision

__all__ = ["VersionFn", "DecisionRecord", "content_version", "canonical_json", "evidence_key"]

VersionFn = Callable[[Finding], str]
"""Funció que dona la versió calculada **actual** d'una troballa (p. ex. lligada al fingerprint vigent)."""


def _plain(value: Any) -> Any:
    """Converteix ``value`` a tipus JSON deterministes (claus de dict com a text, tuples com a llistes)."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("un valor no finit no té versió estable")
        return float(value)
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, EvidenciaVisual):
        return evidence_key(value)
    if hasattr(value, "tolist"):  # escalar o array de numpy
        return _plain(value.tolist())
    if hasattr(value, "value") and isinstance(getattr(value, "value"), (str, int)):  # Enum
        return _plain(value.value)
    raise TypeError(f"tipus sense representació estable per a la versió: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """JSON canònic (claus ordenades, sense espais, ``NaN`` prohibit) de ``value``.

    Raises:
        ValueError: hi ha algun valor no finit.
        TypeError: hi ha algun tipus que no es pot representar de manera estable.
    """
    return json.dumps(_plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def evidence_key(e: EvidenciaVisual) -> dict[str, Any]:
    """Representació estable d'una ``EvidenciaVisual`` (regió, tall, coordenada RAS i etiqueta)."""
    return {"id_regio": e.id_regio, "tall_index": int(e.tall_index),
            "coordenada_ras_mm": [float(c) for c in e.coordenada_ras_mm], "etiqueta_mascara": e.etiqueta_mascara}


def content_version(finding: Finding, suport: Optional[Mapping[str, Any]] = None,
                    context: Optional[Mapping[str, Any]] = None) -> str:
    """Versió calculada (SHA-256 hexadecimal) del contingut d'una troballa.

    Args:
        finding: troballa; se'n fan servir ``id``, ``id_regio``, ``origen``, ``afirmacio``,
            ``camps_suport`` i ``evidencia`` (no ``estat``).
        suport: valors actuals dels camps de suport (camí → valor), p. ex. la mesura del fingerprint.
        context: altres dades de què depèn el càlcul (versió dels contorns, configuració, evidència
            de la regió…). Les claus són lliures; el mateix context dona la mateixa versió.

    Returns:
        64 caràcters hexadecimals. Dues troballes amb el mateix contingut, suport i context tenen la
        mateixa versió, sigui quin sigui el seu estat de revisió.
    """
    if not isinstance(finding, Finding):
        raise TypeError("finding ha de ser una Finding")
    doc = {
        "id": finding.id, "id_regio": finding.id_regio, "origen": finding.origen, "afirmacio": finding.afirmacio,
        "camps_suport": list(finding.camps_suport), "evidencia": [evidence_key(e) for e in finding.evidencia],
        "suport": dict(suport) if suport is not None else None,
        "context": dict(context) if context is not None else None,
    }
    return hashlib.sha256(canonical_json(doc).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class DecisionRecord:
    """Una decisió del metge lligada a la versió calculada que ha revisat (contracte C3).

    Attributes:
        finding_id: troballa decidida.
        decision: ``ReviewDecision`` original (amb la correcció, si n'hi ha).
        estat: estat resultant (``acceptada``, ``corregida``, ``rebutjada`` o ``no_avaluable``).
        usuari: revisor.
        moment: ISO 8601 del rellotge de l'auditoria.
        versio: ``VersionFn(finding)`` en el moment de decidir.
        evidencia: evidència visual que tenia la troballa quan es va decidir.
    """

    finding_id: str
    decision: ReviewDecision
    estat: EstatTroballa
    usuari: str
    moment: str
    versio: str
    evidencia: tuple[EvidenciaVisual, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.decision, ReviewDecision) or self.decision.finding_id != self.finding_id:
            raise ValueError("DecisionRecord.decision ha de ser la ReviewDecision de la mateixa troballa")
        if not isinstance(self.versio, str) or not self.versio:
            raise ValueError("DecisionRecord necessita la versió calculada")
