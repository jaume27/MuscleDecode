"""Taula reproduïble de validació del pla B per compartiments (PO-10).

Ús, des de l'arrel del repositori:

    python tests/unit/segmentation/validacio_compartiments.py            # fèmur detectat
    python tests/unit/segmentation/validacio_compartiments.py --oracle   # fèmur de referència

Fantomes de `tools.synthetic` (cap dada real), llavors 0–2 per escenari, 6 × 128 × 224 a 1 mm al pla i
8,4 mm entre talls. Per cada escenari es dona el **pitjor** valor entre llavors, regions i costats.
Definició de cada referència: docstring de `muscledecode.processing.segmentation.validation`.
Amb `--oracle`, el fèmur ve de la referència: l'error que queda és de frontera i d'envolupant, no
de detecció del fèmur.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from muscledecode.processing.segmentation import CompartmentSegmenter, SegmentationError  # noqa: E402
from muscledecode.processing.segmentation.validation import metriques_compartiments, resum  # noqa: E402
from tools.synthetic import LAYOUT_CUIXA, default_thigh_muscles, make_phantom  # noqa: E402

LLAVORS = (0, 1, 2)
SHAPE = (6, 128, 224)


def _infiltrat(f: float) -> dict:
    return {"muscles": default_thigh_muscles(fraccions={m: (f, "homogeni") for m in LAYOUT_CUIXA})}


ESCENARIS: dict[str, dict] = {
    "base": {},
    "soroll σ=0,05": {"sigma_soroll": 0.05},
    "soroll σ=0,10": {"sigma_soroll": 0.10},
    "biaix lineal 40 %": {"biaix": {"amplitud": 0.4, "tipus": "lineal"}},
    "biaix radial 40 %": {"biaix": {"amplitud": 0.4, "tipus": "radial"}},
    "FOV truncat (180 × 96 mm)": {"shape": (6, 96, 180), "permetre_truncament": True},
    "infiltració 60 %": _infiltrat(0.6),
    "infiltració 90 %": _infiltrat(0.9),
    "infiltració 60 % + σ=0,05": {**_infiltrat(0.6), "sigma_soroll": 0.05},
}

COLUMNES = ("dice_min", "dice_envolupant_min", "cobertura_min", "mal_assignat_max", "contaminacio_max",
            "femur_dice_min", "femur_error_mm_max", "talls_sense_femur", "talls_omesos")


def avalua(nom: str, oracle: bool = False, llavors=LLAVORS) -> dict[str, float]:
    files = []
    for seed in llavors:
        kw = dict(ESCENARIS[nom])
        shape = kw.pop("shape", SHAPE)
        img, masks, ver = make_phantom(seed=seed, shape=shape, **kw)
        ctx = {"referencies": {"femur": ver["referencies"]["femur"]}} if oracle else {}
        try:
            r = CompartmentSegmenter().segment(img, ctx)
        except SegmentationError as e:
            files.append({"error": e.codi})
            continue
        files.append(resum(metriques_compartiments(r, masks, ver["referencies"])))
    ok = [f for f in files if "error" not in f]
    out = {c: (min if c.endswith("_min") else max)(f[c] for f in ok) for c in COLUMNES} if ok else {}
    out["errors"] = float(len(files) - len(ok))
    return out


def taula(oracle: bool = False) -> str:
    cap = "| Escenari | " + " | ".join(COLUMNES) + " | errors |"
    linies = [cap, "|" + "---|" * (len(COLUMNES) + 2)]
    for nom in ESCENARIS:
        v = avalua(nom, oracle)
        linies.append(f"| {nom} | " + " | ".join(f"{v.get(c, float('nan')):.3f}" for c in COLUMNES)
                      + f" | {int(v['errors'])} |")
    return "\n".join(linies)


if __name__ == "__main__":
    print(taula(oracle="--oracle" in sys.argv))
