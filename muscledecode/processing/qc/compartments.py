"""QC específic de la via per compartiments de cuixa (PO-12; el consumeix JR-11).

La via muscular (empremta) llegeix `QCReport.incidencies` amb la taula de `fingerprint/qc_effects.py`
(R4). Els compartiments són una branca de dades a part (pla de la segona ronda, 2.2). Aquest mòdul
en dona una vista pròpia **sense tocar la via muscular**:

- ``qc_compartiments(report, series, vols, fused, masks, referencies)`` → ``QCCompartiments``:
  - les incidències de ``report`` que afecten mesures de compartiment;
  - tres incidències noves que el QC general no emet: ``gruix_desconegut``, ``posicio_z_estimada``
    (bloc amb la z encadenada per R1) i ``referencia_greix_absent`` (talls amb contorn sense
    ``greix_subcutani`` o ``fons``).

  Cada incidència porta ``abast_tipus`` (``estudi``, ``estacio``, ``regio``, ``costat`` o ``talls``)
  i, si en té, ``rang_talls`` inclusiu a la graella del volum fusionat.
- ``MATRIU_EFECTES``: per a cada tipus d'incidència, l'efecte sobre cada mesura (``MESURES``):
  ``bloqueja`` (no es dona cap valor), ``parcial`` (només amb els talls no afectats, amb la
  cobertura), ``revisar`` (es dona el valor amb l'avís) o ``cap``. Tota la matriu és PROPOSTA per
  acordar amb Jaume (mesures) i Jordi (JR-11).
- ``efectes_compartiments(qcc, id_regio, primer, ultim)``: l'efecte més greu per mesura per a una
  regió i un interval, amb les incidències que el causen. Una incidència sense regla queda com a
  ``revisar`` amb ``sense_regla=True`` (JR-11: «queda identificada per revisar»).
- ``interval_continu(qcc, primer, ultim)``: ``False`` si l'interval travessa un buit de cobertura o
  el límit d'un bloc amb la z estimada. No es presenta com a continu.

Criteris d'acceptació (PO-12):
- **Orientació invàlida** bloqueja totes les mesures.
- **Interval amb buits:** el volum de l'interval queda bloquejat i la topografia també.
- **Sense gruix vàlid:** la topografia queda bloquejada. Àrees i volum es calculen amb el **pas**,
  mai amb el gruix, i no se'n veuen afectats.
- **Referència de greix absent:** afecta **només** el greix T1 (i la seva asimetria) d'aquells
  talls. L'àrea continua sent mesurable.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional, Sequence

import numpy as np

from .report import QCReport

MESURES = ("area_tall", "area_resum", "volum_interval", "greix_t1", "asimetria", "topografia")
_ORDRE = {"cap": 0, "revisar": 1, "parcial": 2, "bloqueja": 3}

B, P, R, C = "bloqueja", "parcial", "revisar", "cap"

# tipus → (abast_tipus, {mesura: efecte}). PROPOSTA (vegeu el docstring).
MATRIU_EFECTES: dict[str, tuple[str, dict[str, str]]] = {
    "orientacio": ("estudi", dict.fromkeys(MESURES, B)),
    "buit_cobertura": ("talls", {"area_tall": C, "area_resum": P, "volum_interval": B, "greix_t1": P,
                                 "asimetria": P, "topografia": B}),
    "posicio_z_estimada": ("estacio", {"area_tall": C, "area_resum": C, "volum_interval": B, "greix_t1": C,
                                       "asimetria": C, "topografia": B}),
    "z_reinicia": ("estacio", {"area_tall": C, "area_resum": C, "volum_interval": B, "greix_t1": C,
                               "asimetria": C, "topografia": B}),
    "gruix_desconegut": ("estacio", {**dict.fromkeys(MESURES, C), "topografia": B}),
    "gruix_tall": ("estacio", {**dict.fromkeys(MESURES, C), "topografia": B}),
    "moviment_entre_estacions": ("estacio", dict.fromkeys(MESURES, R)),
    "biaix_n4": ("estacio", {**dict.fromkeys(MESURES, C), "greix_t1": R, "asimetria": R}),
    "talls_oblics": ("costat", {"area_tall": R, "area_resum": R, "volum_interval": C, "greix_t1": C,
                                "asimetria": R, "topografia": R}),
    "truncament": ("regio", {"area_tall": P, "area_resum": P, "volum_interval": B, "greix_t1": P,
                             "asimetria": B, "topografia": P}),
    "mascara_buida": ("regio", dict.fromkeys(MESURES, B)),
    "buits_material": ("talls", {"area_tall": R, "area_resum": R, "volum_interval": R, "greix_t1": P,
                                 "asimetria": R, "topografia": R}),
    "referencia_greix_absent": ("talls", {**dict.fromkeys(MESURES, C), "greix_t1": P, "asimetria": P}),
    # Mapes FF: afecten la PDFF, que no és una mesura de la via T1 per compartiments.
    "rang_fisic_ff": ("estudi", dict.fromkeys(MESURES, C)),
    "intercanvi_greix_aigua": ("estudi", dict.fromkeys(MESURES, C)),
}


@dataclass
class QCCompartiments:
    incidencies: list[dict]
    error_orientacio: bool
    no_avaluat: list[dict] = field(default_factory=list)


def _inc(tipus: str, abast: str, efecte: str, **detall: Any) -> dict:
    return {"tipus": tipus, "abast": abast, "efecte": efecte, "detall": detall}


def qc_compartiments(report: QCReport, series: Sequence[Any], vols: Mapping[str, Any], fused: Optional[Any],
                     masks: Optional[Mapping[str, Any]] = None,
                     referencies: Optional[Mapping[str, np.ndarray]] = None) -> QCCompartiments:
    """Vista de QC per a la via de compartiments. No modifica ``report``."""
    rangs: dict[str, tuple[int, int]] = {}
    if fused is not None:
        rangs = {str(u): (int(a), int(b)) for u, (a, b) in getattr(fused, "talls_per_estacio", {}).items()}
    incid = [copy.deepcopy(i) for i in report.incidencies]
    no_eval = [dict(x) for x in report.no_avaluat]

    for s in series:
        uid = str(getattr(s, "series_uid", ""))
        g = getattr(s, "gruix_tall_mm", None)
        if g is None or not np.isfinite(g) or g <= 0:
            incid.append(_inc("gruix_desconegut", uid,
                              "topografia → no_avaluable; àrees i volum amb el pas, mai amb el gruix",
                              **({"rang_talls": rangs[uid]} if uid in rangs else {})))
    for uid, vol in vols.items():
        if any(str(t).startswith("z_encadenada") for t in (getattr(vol, "transformacions", None) or [])):
            incid.append(_inc("posicio_z_estimada", str(uid),
                              "posició en z estimada: el bloc no s'uneix als veïns sense criteri",
                              **({"rang_talls": rangs[str(uid)]} if str(uid) in rangs else {})))

    if masks and fused is not None:
        shape = np.shape(fused.volume.data)
        amb = np.zeros(shape[0], dtype=bool)
        for m in masks.values():
            if getattr(m, "estat", "ok") == "ok" and np.shape(m.data) == shape:
                amb |= np.asarray(m.data, bool).any(axis=(1, 2))
        refs = dict(referencies or {})
        for nom in ("greix_subcutani", "fons"):
            r = refs.get(nom)
            sense = amb.copy() if r is None or np.shape(r) != shape else amb & ~np.asarray(r, bool).any(axis=(1, 2))
            if sense.any():
                talls = [int(k) for k in np.flatnonzero(sense)]
                incid.append(_inc("referencia_greix_absent", nom,
                                  "greix T1 no avaluable en aquests talls; l'àrea sí", talls=talls,
                                  rang_talls=(talls[0], talls[-1])))
    elif not masks:
        no_eval.append({"comprovacio": "referencia_greix_absent", "motiu": "sense contorns de compartiment"})

    for i in incid:
        i["abast_tipus"] = MATRIU_EFECTES.get(i["tipus"], ("desconegut",))[0]
    return QCCompartiments(incidencies=incid, error_orientacio=report.error_orientacio, no_avaluat=no_eval)


def _afecta(inc: dict, id_regio: str, primer: int, ultim: int) -> bool:
    tipus_abast = inc.get("abast_tipus")
    rang = inc["detall"].get("rang_talls")
    if tipus_abast == "regio":
        return inc["abast"] == id_regio
    if tipus_abast == "costat":
        return str(inc["abast"]).rsplit(".", 1)[-1] == id_regio.rsplit(".", 1)[-1]
    if rang is not None:
        return rang[0] <= ultim and primer <= rang[1]
    return True  # sense abast en talls: afecta tot l'estudi


def efectes_compartiments(qcc: QCCompartiments, id_regio: str, primer: int, ultim: int) -> dict[str, dict]:
    """``{mesura: {"efecte", "incidencies", "sense_regla"}}`` per a la regió i l'interval inclusiu."""
    out = {m: {"efecte": C, "incidencies": [], "sense_regla": False} for m in MESURES}
    for inc in qcc.incidencies:
        if not _afecta(inc, id_regio, primer, ultim):
            continue
        regla = MATRIU_EFECTES.get(inc["tipus"])
        if inc["tipus"] == "posicio_z_estimada" and regla is not None:
            r = inc["detall"].get("rang_talls")
            if r is not None and r[0] <= primer and ultim <= r[1]:
                continue  # l'interval és tot dins del bloc: la continuïtat interna no està en dubte
        for m in MESURES:
            ef = regla[1][m] if regla else R
            if ef == C:
                continue
            o = out[m]
            o["incidencies"].append(inc["tipus"])
            o["sense_regla"] |= regla is None
            if _ORDRE[ef] > _ORDRE[o["efecte"]]:
                o["efecte"] = ef
    if qcc.error_orientacio:
        for m in MESURES:
            out[m]["efecte"] = B
            if "orientacio" not in out[m]["incidencies"]:
                out[m]["incidencies"].append("orientacio")
    return out


def interval_continu(qcc: QCCompartiments, primer: int, ultim: int) -> tuple[bool, list[str]]:
    """``(continu, motius)``: l'interval no travessa cap buit ni cap límit d'un bloc amb z estimada."""
    motius = []
    for inc in qcc.incidencies:
        r = inc["detall"].get("rang_talls")
        if inc["tipus"] == "buit_cobertura":
            if r is None:
                motius.append("BUIT_SENSE_LOCALITZAR")
            elif r[0] <= ultim and primer <= r[1]:
                motius.append(f"BUIT_COBERTURA({r[0]}–{r[1]})")
        elif inc["tipus"] == "posicio_z_estimada" and r is not None:
            if r[0] <= ultim and primer <= r[1] and not (r[0] <= primer and ultim <= r[1]):
                motius.append(f"Z_ESTIMADA({inc['abast']})")
    return (not motius, motius)
