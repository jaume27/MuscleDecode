"""Asimetria dreta/esquerra (R3 · JA-4). Secció 5.12 del document mestre ([PS 3.7]).

Per a cada parell del mateix múscul (`estacio.muscul.D` i `estacio.muscul.E`), bloc `contralateral`:

- `index_asimetria_volum` (%): AI = 100 × (D − E) / ((D + E) / 2), amb signe (+ → dreta més gran).
- `delta_greix_pp` (pp): D − E de `fraccio_area_greix_t1`, en punts percentuals, amb signe.

Les dues mesures són iguals a les dues regions del parell (sempre definides com a D − E); a
`parametres` hi ha la parella i la definició.

Què **no** fa (i per què)
-------------------------
- No marca l'asimetria com a «rellevant». El criteri |Δ| > 2·√(σD² + σE²) necessita σ, la
  variabilitat entre plecs de la segmentació (R2), que avui no existeix. El fingerprint (R4) ja
  aplica el criteri quan les mesures porten `incertesa` (`troballes_atipiques[]`).
- No calcula `delta_grau`: els graus són a `domain.grading`, que `processing` no pot importar.
  L'asimetria de grau també la detecta el fingerprint a partir de les `escales`.
- No comprova que els dos costats tinguin una cobertura equivalent (cap font en dona el criteri);
  a `parametres` hi ha el nombre de talls de cada costat perquè es pugui revisar.

Dades absents
-------------
- Sense l'altre costat (no segmentat o màscara buida), la regió no té `contralateral`: no hi ha
  res a comparar i no s'inventa cap codi.
- Si la mesura no és avaluable en algun costat, l'asimetria és `no_avaluable` amb el **mateix
  codi** del primer costat que la bloqueja (D abans que E) i el seu motiu.
- Només es comparen mesures del Motor 1 amb la mateixa unitat. Res s'escriu al disc.
"""
from __future__ import annotations

import dataclasses
import math
from typing import Mapping, Optional

import numpy as np

from muscledecode.model.types import Estat, Mesura, RegionObservation

__all__ = ["CLAUS_ASIMETRIA", "afegeix_contralateral", "asymmetry", "parelles"]

CLAUS_ASIMETRIA = ("index_asimetria_volum", "delta_greix_pp")
_FONT = {"index_asimetria_volum": ("volum", "cm3"), "delta_greix_pp": ("fraccio_area_greix_t1", "%")}
_METODE = {
    "index_asimetria_volum": "AI = 100 × (D − E) / ((D + E) / 2) sobre el volum (secció 5.12)",
    "delta_greix_pp": "D − E de fraccio_area_greix_t1, en punts percentuals (secció 5.12)",
}


def parelles(regions: Mapping[str, RegionObservation]) -> list[tuple[str, str]]:
    """(id dreta, id esquerra) de cada múscul que té els dos costats."""
    out = []
    for rid in sorted(regions):
        if rid.endswith(".D") and rid[:-1] + "E" in regions:
            out.append((rid, rid[:-1] + "E"))
    return out


def _n_talls(r: RegionObservation) -> Optional[int]:
    if r.segmentacio is None:
        return None
    m = np.asarray(r.segmentacio.data, dtype=bool)
    return int(m.reshape(m.shape[0], -1).any(axis=1).sum())


def _una(clau: str, d: RegionObservation, e: RegionObservation) -> Optional[Mesura]:
    font, unitat = _FONT[clau]
    md, me = d.mesures.get(font), e.mesures.get(font)
    if md is None or me is None:
        return None
    params = {"definicio": "D − E", "parella": [d.id_regio, e.id_regio], "mesura_font": font,
              "n_talls_d": _n_talls(d), "n_talls_e": _n_talls(e)}
    for costat, m in (("D", md), ("E", me)):
        if m.estat is Estat.NO_AVALUABLE:
            return Mesura(estat=Estat.NO_AVALUABLE, motiu_codi=m.motiu_codi,
                          motiu=f"{font} no avaluable al costat {costat}: {m.motiu}", parametres=params,
                          origen="motor1")
    if md.origen != "motor1" or me.origen != "motor1":
        return None
    if md.unitat != unitat or me.unitat != unitat:
        raise ValueError(f"{d.id_regio}/{e.id_regio}: {font} ha de ser en {unitat} als dos costats")
    vd, ve = float(md.valor), float(me.valor)  # type: ignore[arg-type]
    if clau == "index_asimetria_volum":
        if vd <= 0 or ve <= 0:
            raise ValueError(f"{d.id_regio}/{e.id_regio}: volum avaluable ha de ser > 0")
        valor, u = 100.0 * (vd - ve) / ((vd + ve) / 2.0), "%"
    else:
        valor, u = vd - ve, "pp"
    if not math.isfinite(valor):   # pragma: no cover (entrades finites per contracte)
        raise ValueError("asimetria no finita")
    return Mesura(estat=Estat.AVALUABLE, valor=valor, unitat=u, sequencia=md.sequencia, metode=_METODE[clau],
                  parametres={**params, "valor_d": vd, "valor_e": ve}, origen="motor1")


def asymmetry(d: RegionObservation, e: RegionObservation) -> dict[str, Mesura]:
    """Bloc `contralateral` d'un parell (vegeu el docstring del mòdul)."""
    if not (d.id_regio.endswith(".D") and e.id_regio.endswith(".E") and d.id_regio[:-2] == e.id_regio[:-2]):
        raise ValueError(f"no són el mateix múscul dret i esquerre: {d.id_regio}, {e.id_regio}")
    out = {}
    for clau in CLAUS_ASIMETRIA:
        m = _una(clau, d, e)
        if m is not None:
            out[clau] = m
    return out


def afegeix_contralateral(regions: Mapping[str, RegionObservation]) -> dict[str, RegionObservation]:
    """Còpia del diccionari amb el bloc `contralateral` omplert a cada parell (les regions sense
    l'altre costat queden igual). No modifica les observacions d'entrada."""
    out = dict(regions)
    for rd, re_ in parelles(regions):
        c = asymmetry(regions[rd], regions[re_])
        if c:
            out[rd] = dataclasses.replace(regions[rd], contralateral={**regions[rd].contralateral, **c})
            out[re_] = dataclasses.replace(regions[re_], contralateral={**regions[re_].contralateral, **c})
    return out
