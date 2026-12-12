"""Mètriques de validació del pla B per compartiments contra una referència sintètica (PO-10).

Funcions pures: reben el ``SegmentationResult`` i la veritat (màscares de múscul amb
``MuscleId.compartiment`` i referències) a la mateixa graella. No importen ``tools`` ni escriuen res.

**Definició de les referències** (cal citar-la amb cada taula):

- *Compartiment de referència* = unió de les màscares de veritat dels músculs amb aquell
  ``compartiment`` i costat. **No** inclou el greix intermuscular: el Dice queda per sota de 1 encara
  que la frontera sigui perfecta, perquè l'envolupant sí que l'inclou (limitació declarada).
- *Cobertura* = fracció dels vòxels de múscul de referència del compartiment que cauen al
  compartiment segmentat del mateix costat.
- *Mal assignat* = fracció dels vòxels de múscul d'un costat que cauen a un **altre** compartiment del
  mateix costat (error de frontera).
- *Envolupant de referència* = ``cos ∖ greix_subcutani ∖ femur`` de referència, per costat. El
  ``dice_envolupant`` mesura la delimitació del greix subcutani sense el problema del greix
  intermuscular.
- *Contaminació subcutània* = fracció dels vòxels segmentats que són greix subcutani de referència.
- *Fèmur*: Dice per costat i error del centre (mm, al pla) per tall, als talls on hi ha totes dues
  coses. Separa l'error de detecció del fèmur de l'error de frontera (vegeu ``femur`` al context
  de ``CompartmentSegmenter``: amb el fèmur de referència, l'error que queda és de frontera).
"""

from __future__ import annotations

from typing import Any, Mapping

import numpy as np

from muscledecode.model.types import MuscleMask

from .base import SegmentationResult

COMPARTIMENTS = ("anterior", "medial", "posterior")


def _dice(a: np.ndarray, b: np.ndarray) -> float:
    s = int(a.sum()) + int(b.sum())
    return float("nan") if s == 0 else 2.0 * float((a & b).sum()) / s


def _costat_x(geometry: Any, shape: tuple[int, ...]) -> dict[str, np.ndarray]:
    """Meitat de la imatge de cada costat segons el signe de x RAS (només per a fantomes centrats)."""
    a = np.asarray(geometry.affine_ras, dtype=float)
    jj, ii = np.mgrid[0:shape[1], 0:shape[2]]
    x = a[0, 0] * ii + a[0, 1] * jj + a[0, 3]
    return {"D": x > 0, "E": x <= 0}


def metriques_compartiments(res: SegmentationResult, veritat: Mapping[str, MuscleMask],
                            refs_veritat: Mapping[str, np.ndarray]) -> dict[str, Any]:
    """``{"regions": {id_regio: {...}}, "costats": {"D"|"E": {...}}}``. Vegeu el docstring."""
    shape = next(iter(res.masks.values())).data.shape
    sub = np.asarray(refs_veritat.get("greix_subcutani", np.zeros(shape, bool)), dtype=bool)
    regions: dict[str, Any] = {}
    costats: dict[str, Any] = {}
    for lat in ("D", "E"):
        musc_costat = np.zeros(shape, bool)
        for m in veritat.values():
            if m.muscle.lateralitat == lat and m.muscle.compartiment in COMPARTIMENTS:
                musc_costat |= np.asarray(m.data, bool)
        mal = 0
        for comp in COMPARTIMENTS:
            rid = f"cuixa.compartiment_{comp}.{lat}"
            seg = np.asarray(res.masks[rid].data, bool)
            ref = np.zeros(shape, bool)
            for m in veritat.values():
                if m.muscle.lateralitat == lat and m.muscle.compartiment == comp:
                    ref |= np.asarray(m.data, bool)
            mal += int((seg & musc_costat & ~ref).sum())
            regions[rid] = {
                "dice": _dice(seg, ref),
                "cobertura": float((seg & ref).sum() / ref.sum()) if ref.any() else float("nan"),
                "contaminacio_subcutani": float((seg & sub).sum() / seg.sum()) if seg.any() else float("nan"),
                "talls_omesos": len(res.omissions.get(rid, {})),
            }
        om = res.omissions_costat(lat)
        env_ref = np.zeros(shape, bool)
        if "cos" in refs_veritat:
            env_ref = np.asarray(refs_veritat["cos"], bool) & ~sub
            if "femur" in refs_veritat:
                env_ref &= ~np.asarray(refs_veritat["femur"], bool)
            g = next(iter(res.masks.values())).geometry
            env_ref &= _costat_x(g, shape)[lat][None]
        env_seg = np.zeros(shape, bool)
        for comp in COMPARTIMENTS:
            env_seg |= np.asarray(res.masks[f"cuixa.compartiment_{comp}.{lat}"].data, bool)
        costats[lat] = {
            "dice_envolupant": _dice(env_seg, env_ref) if env_ref.any() else float("nan"),
            "mal_assignat": mal / musc_costat.sum() if musc_costat.any() else float("nan"),
            "talls_sense_femur": sum(1 for v in om.values() if v == "SENSE_FEMUR"),
            "talls_omesos": len(om),
        }
    # Fèmur per costat
    fs, fv = res.referencies.get("femur"), refs_veritat.get("femur")
    if fs is not None and fv is not None:
        g = next(iter(res.masks.values())).geometry
        meitats = _costat_x(g, shape)
        a = np.asarray(g.affine_ras, dtype=float)[:2, :2]
        for lat, half in meitats.items():
            s3, v3 = np.asarray(fs, bool) & half, np.asarray(fv, bool) & half
            errs = []
            for k in range(shape[0]):
                if s3[k].any() and v3[k].any():
                    cs = np.argwhere(s3[k]).mean(axis=0)[::-1]
                    cv = np.argwhere(v3[k]).mean(axis=0)[::-1]
                    errs.append(float(np.linalg.norm(a @ (cs - cv))))
            costats[lat]["femur_dice"] = _dice(s3, v3)
            costats[lat]["femur_error_centre_mm"] = max(errs) if errs else float("nan")
    return {"regions": regions, "costats": costats}


def resum(metriques: Mapping[str, Any]) -> dict[str, float]:
    """Pitjor cas de cada mètrica entre regions i costats (per a les taules)."""
    r, c = metriques["regions"].values(), metriques["costats"].values()

    def _min(vals):
        v = [x for x in vals if np.isfinite(x)]
        return min(v) if v else float("nan")

    def _max(vals):
        v = [x for x in vals if np.isfinite(x)]
        return max(v) if v else float("nan")

    return {
        "dice_min": _min(x["dice"] for x in r),
        "dice_envolupant_min": _min(x["dice_envolupant"] for x in c),
        "cobertura_min": _min(x["cobertura"] for x in r),
        "contaminacio_max": _max(x["contaminacio_subcutani"] for x in r),
        "mal_assignat_max": _max(x["mal_assignat"] for x in c),
        "talls_sense_femur": float(sum(x["talls_sense_femur"] for x in c)),
        "talls_omesos": float(sum(x["talls_omesos"] for x in c)),
        "femur_dice_min": _min(x.get("femur_dice", float("nan")) for x in c),
        "femur_error_mm_max": _max(x.get("femur_error_centre_mm", float("nan")) for x in c),
    }
