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
- La via muscular no comprova que els dos costats tinguin una cobertura equivalent (cap font en dona el criteri);
  a `parametres` hi ha el nombre de talls de cada costat perquè es pugui revisar.

Per als compartiments de cuixa, `asimetria_compartiment` (JA-14) compara només talls comuns
i retorna les dues mesures amb motiu explícit si falten dades.

Dades absents en la via muscular
--------------------------------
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

from muscledecode.model.types import Estat, Mesura, MotiuNoAvaluable, RegionObservation, SequenceClass
from muscledecode.processing.segmentation import COMPARTIMENTS_CUIXA

from .compartment_fat import GreixCompartiment
from .compartments import MorfometriaCompartiment

__all__ = ["CLAUS_ASIMETRIA", "afegeix_contralateral", "asymmetry", "parelles", "asimetria_compartiment"]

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
    if clau == "index_asimetria_volum" and (vd <= 0 or ve <= 0):
        raise ValueError(f"{d.id_regio}/{e.id_regio}: volum avaluable ha de ser > 0")
    return _diferencia(clau, vd, ve, params, md.sequencia)


def _diferencia(clau: str, vd: float, ve: float, params: dict, sequencia: Optional[SequenceClass]) -> Mesura:
    if clau == "index_asimetria_volum":
        valor, u = 100.0 * (vd - ve) / ((vd + ve) / 2.0), "%"
    else:
        valor, u = vd - ve, "pp"
    if not math.isfinite(valor):   # pragma: no cover (entrades finites per contracte)
        raise ValueError("asimetria no finita")
    return Mesura(estat=Estat.AVALUABLE, valor=valor, unitat=u, sequencia=sequencia, metode=_METODE[clau],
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


def asimetria_compartiment(
    compartiment: str,
    morfometria: Mapping[str, MorfometriaCompartiment],
    greix: Mapping[str, GreixCompartiment],
    *,
    qc_asimetria: Mapping[str, dict] | None = None,
) -> dict[str, Mesura]:
    """JA-14 · Bloc bilateral de C2 per a una mateixa revisió de la segmentació.

    Cada magnitud té la seva intersecció d'índexs absoluts. Es mantenen l'ajust
    conjunt T1 i les exclusions originals. No es modifica cap mesura unilateral.
    En integrar PO-12, cal passar la fila d'asimetria de cada regió del parell.
    Sense aquesta entrada només es comproven les restriccions de JA-12 i JA-13.
    """
    if compartiment not in COMPARTIMENTS_CUIXA:
        raise ValueError("cal un compartiment de cuixa anterior, medial o posterior")
    ids = [f"cuixa.compartiment_{compartiment}.{c}" for c in ("D", "E")]
    for dades in (morfometria, greix):
        for rid in ids:
            if rid in dades and dades[rid].id_regio != rid:
                raise ValueError(f"la clau {rid} no correspon al resultat")
    return {
        "index_asimetria_volum": _compara("index_asimetria_volum", ids, morfometria, qc_asimetria),
        "delta_greix_pp": _compara("delta_greix_pp", ids, greix, qc_asimetria),
    }


def _compara(clau: str, ids: list[str], dades: Mapping, qc: Mapping[str, dict] | None) -> Mesura:
    font, unitat = _FONT[clau]
    d, e = (dades.get(rid) for rid in ids)
    td, te = (list(r.talls_valids) if r is not None else [] for r in (d, e))
    comuns = sorted(set(td).intersection(te))
    params = {"definicio": "D − E", "parella": list(ids), "mesura_font": font,
              "talls_valids_d": td, "talls_valids_e": te, "talls_comuns": comuns, "talls_emprats": []}

    def absent(motiu: str, codi: MotiuNoAvaluable = MotiuNoAvaluable.MASCARA_INSUFICIENT) -> Mesura:
        return Mesura(estat=Estat.NO_AVALUABLE, motiu_codi=codi, motiu=motiu,
                      parametres=params, origen="motor1")

    absents = [rid[-1] for rid in ids if rid not in dades]
    if absents:
        return absent(f"Falten dades de {font} al costat {' i '.join(absents)}",
                      MotiuNoAvaluable.MASCARA_NO_IDENTIFICABLE)
    if qc is not None:
        params["qc_asimetria"] = {}
        for rid in ids:
            fila = qc.get(rid, {})
            efecte = fila.get("efecte")
            if efecte not in ("cap", "revisar", "parcial", "bloqueja"):
                return absent(f"Falta un efecte de QC vàlid al costat {rid[-1]}", MotiuNoAvaluable.QC_ARTEFACTE)
            tipus = list(fila.get("incidencies", []))
            params["qc_asimetria"][rid] = {"efecte": efecte, "incidencies": tipus,
                                           "sense_regla": fila.get("sense_regla", False)}
            if efecte == "bloqueja":
                causa = ", ".join(tipus) or "QC"
                return absent(f"Asimetria bloquejada al costat {rid[-1]} per {causa}", MotiuNoAvaluable.QC_ARTEFACTE)
    volum = clau == "index_asimetria_volum"
    md, me = (r.volum if volum else r.fraccio_area_greix_t1 for r in (d, e))
    for costat, m, talls in (("D", md, td), ("E", me, te)):
        # JA-12 pot bloquejar el total per un buit fora de la intersecció.
        if m.estat is Estat.NO_AVALUABLE and (not volum or not talls):
            return absent(f"{font} no avaluable al costat {costat}: {m.motiu}", m.motiu_codi)
        if m.origen != "motor1" or (m.estat is Estat.AVALUABLE and m.unitat != unitat):
            raise ValueError(f"calen mesures del motor 1 en {unitat}")
    if not comuns:
        return absent("Cap tall vàlid comú als dos costats")
    pd, pe = md.parametres, me.parametres
    if ("afi_ras" not in pd or "afi_ras" not in pe
            or not np.allclose(pd["afi_ras"], pe["afi_ras"], atol=1e-4, rtol=0)):
        return absent("Graelles diferents o sense geometria comparable", MotiuNoAvaluable.QC_ARTEFACTE)

    if volum:
        for costat, p in (("D", pd), ("E", pe)):
            if not p["volum_permes"]:
                return absent(f"El QC bloqueja el volum al costat {costat}", MotiuNoAvaluable.QC_ARTEFACTE)
        if comuns[-1] - comuns[0] + 1 != len(comuns):
            return absent("Els talls comuns no formen un interval continu")
        if any(comuns[0] < k <= comuns[-1] for p in (pd, pe) for k in p["unions_estimades"]):
            return absent("Unió estimada dins l'interval comú", MotiuNoAvaluable.QC_ARTEFACTE)
        valors = []
        for r, p in ((d, pd), (e, pe)):
            arees = [r.arees_mm2[k] for k in comuns]
            if any(a is None or not math.isfinite(a) or a <= 0 for a in arees):
                return absent("Àrea invàlida per al denominador de volum")
            valors.append(math.fsum(arees) * p["pas_mm"] / 1000)
        vd, ve = valors
        if min(vd, ve) <= 0 or not math.isfinite(vd + ve):
            return absent("Denominador de volum invàlid")
        params["pas_mm"] = pd["pas_mm"]
    else:
        if pd["gmm"] != pe["gmm"] or pd["gmm"]["abast"] != "conjunt":
            return absent("Els dos costats requereixen el mateix ajust T1", MotiuNoAvaluable.QC_ARTEFACTE)
        valors = []
        for costat, r, p in (("D", d, pd), ("E", e, pe)):
            pesos = [r.voxels_per_tall[k] for k in comuns]
            n = sum(pesos)
            if min(pesos) <= 0 or n < p["min_voxels"]:
                return absent(f"Vòxels insuficients al costat {costat} dins els talls comuns")
            params[f"n_voxels_{costat.lower()}"] = n
            valors.append(math.fsum(r.percentatge_per_tall[k] * w for k, w in zip(comuns, pesos)) / n)
        vd, ve = valors
        params["limitacio"] = pd["limitacio"]
    params["talls_emprats"] = comuns.copy()
    return _diferencia(clau, vd, ve, params, SequenceClass.T1)
