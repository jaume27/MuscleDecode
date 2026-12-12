"""Grau de Mercuri derivat de la fracció T1 (R3 · JA-3). Contracte H2: `escales_t1`.

Entrada: `fraccio_area_greix_t1` (%, Motor 1) de `RegionObservation.mesures`. Sortida: escala
``mercuri_intern_0_5`` (taula de la secció 3.8; nivell intern = Mercuri modificat 0–5).

| Fracció F | Grau | Estat |
|---|---|---|
| `tall_2_3 ≤ F ≤ tall_3_4` (30–60 %) | 3 | avaluable, talls publicats |
| `F < tall_2_3` | 0, 1 o 2 | segons D4: `no_avaluable` (LLINDAR_NO_CALIBRAT) o rang `"0–2"` |
| `F > tall_3_4` | 4 o 5 | segons D4: `no_avaluable` (LLINDAR_NO_CALIBRAT) o rang `"4–5"` |

- Els extrems (30 % i 60 %) són grau 3: la taula diu «30–60 %», «< 30 %» i «> 60 %».
- Si la fracció és `no_avaluable`, el grau també, amb el **mateix codi** i el motiu original.
- Si la fracció no hi és, no es retorna cap grau (no s'inventa un motiu).
- Mai es tradueix una escala en una altra (secció 3.8) i el grau sempre és `origen="motor1"`.
- No fa servir `n_focus` ni `focus_max_mm2`: per als límits 0/1 i 4/5 caldria calibrar-los (Q7).
"""
from __future__ import annotations

import math
from typing import Mapping

from muscledecode.model.types import Estat, Mesura, MotiuNoAvaluable, ValorEscala

from .thresholds import Thresholds

__all__ = ["ESCALA_MERCURI", "MESURA_FONT", "escales_t1", "mercuri"]

ESCALA_MERCURI = "mercuri_intern_0_5"
MESURA_FONT = "fraccio_area_greix_t1"
_RANG_BAIX = "0–2"
_RANG_ALT = "4–5"


def _grau(valor, refs: tuple[str, ...], *, origen_llindars: str = "publicat") -> ValorEscala:
    return ValorEscala(ESCALA_MERCURI, Estat.AVALUABLE, valor, origen_llindars=origen_llindars,
                       derivat_de=[MESURA_FONT], criteri_ref=sorted(set(refs)), origen="motor1")


def _no_avaluable(codi, motiu: str) -> ValorEscala:
    return ValorEscala(ESCALA_MERCURI, Estat.NO_AVALUABLE, motiu_codi=codi, motiu=motiu,
                       derivat_de=[MESURA_FONT], origen="motor1")


def mercuri(fraccio: Mesura, llindars: Thresholds) -> ValorEscala:
    """Grau de Mercuri intern 0–5 a partir de la `Mesura` de `fraccio_area_greix_t1`."""
    if not isinstance(fraccio, Mesura):
        raise TypeError("fraccio ha de ser una Mesura")
    if not isinstance(llindars, Thresholds):
        raise TypeError("llindars ha de ser un Thresholds")
    if fraccio.origen != "motor1":
        raise ValueError("escales derivades només a partir de mesures del Motor 1 (les expertes van a escales_expert)")
    if fraccio.parametres.get("ambit_regio") == "compartiment":
        return _no_avaluable(MotiuNoAvaluable.LLINDAR_NO_CALIBRAT,
                             "Mercuri no té criteris validats per compartiment de cuixa")
    if fraccio.estat is Estat.NO_AVALUABLE:
        return _no_avaluable(fraccio.motiu_codi, f"{MESURA_FONT} no avaluable: {fraccio.motiu}")
    if fraccio.unitat != "%":
        raise ValueError(f"{MESURA_FONT} ha de ser en %, no {fraccio.unitat!r}")
    f = float(fraccio.valor)  # type: ignore[arg-type]
    if not math.isfinite(f) or not 0.0 <= f <= 100.0:
        raise ValueError(f"{MESURA_FONT}={f!r} fora de [0, 100]")
    t23, t34 = llindars.tall_2_3_pct, llindars.tall_3_4_pct
    if t23 <= f <= t34:
        return _grau(3, llindars.ref_2_3 + llindars.ref_3_4)
    baix = f < t23
    if llindars.politica_no_calibrat == "rang":
        return _grau(_RANG_BAIX if baix else _RANG_ALT, llindars.ref_2_3 if baix else llindars.ref_3_4)
    tram = (f"{f:.1f} % < {t23:g} %: els límits 0/1 i 1/2 són calibrats localment i no estan calibrats"
            if baix else
            f"{f:.1f} % > {t34:g} %: el límit 4/5 és calibrat localment i no està calibrat")
    return _no_avaluable(MotiuNoAvaluable.LLINDAR_NO_CALIBRAT, tram + " (decisió D4: no_avaluable)")


def escales_t1(mesures: Mapping[str, Mesura], llindars: Thresholds) -> dict[str, ValorEscala]:
    """Contracte H2: escales derivades de les mesures T1 d'una regió (ara només Mercuri)."""
    if MESURA_FONT not in mesures or mesures[MESURA_FONT].parametres.get("ambit_regio") == "compartiment":
        return {}
    return {ESCALA_MERCURI: mercuri(mesures[MESURA_FONT], llindars)}
