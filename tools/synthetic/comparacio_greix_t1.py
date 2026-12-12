"""Comparació dels mètodes de greix en T1 sobre fantomes amb veritat coneguda (R3).

Ús (des de l'arrel del repo):
    python -m tools.synthetic.comparacio_greix_t1            # taula ràpida
    python -m tools.synthetic.comparacio_greix_t1 --llavors 5

Només imprimeix agregats per pantalla; no escriu cap fitxer. Només dades sintètiques.
Els paràmetres dels comparadors (T del llindar, radi i C de MidGrey) són VALORS DE PROVA per
veure el comportament, no valors validats: el document diu que s'han de verificar.
"""
from __future__ import annotations

import argparse
from typing import Iterable

import numpy as np

from muscledecode.processing.quantification import fat_t1_tots
from tools.synthetic import I_MUSCUL, default_thigh_muscles, make_phantom
from tools.synthetic.relativa import relativa_des_de_veritat

# Configuracions comparades: (nom, kwargs de fat_t1_tots)
CONFIGURACIONS: list[tuple[str, dict]] = [
    ("gmm2 · múscul", dict(metode="gmm2")),
    ("gmm2 · múscul · ancorat", dict(metode="gmm2", ancorar_greix=True)),
    ("gmm2 · múscul · ancorat · var. comuna", dict(metode="gmm2", ancorar_greix=True, variancia_comuna=True)),
    ("gmm2 · conjunt", dict(metode="gmm2", abast="conjunt")),
    ("gmm2 · conjunt · var. comuna", dict(metode="gmm2", abast="conjunt", variancia_comuna=True)),
    ("gmm2 · conjunt · ancorat", dict(metode="gmm2", abast="conjunt", ancorar_greix=True)),
    ("gmm2 · conjunt · ancorat · var. comuna", dict(metode="gmm2", abast="conjunt", ancorar_greix=True,
                                                    variancia_comuna=True)),
    ("gmm2_suau · conjunt · ancorat · var. comuna", dict(metode="gmm2_suau", abast="conjunt", ancorar_greix=True,
                                                         variancia_comuna=True)),
    ("lineal · μ de la GMM conjunta ancorada", dict(metode="lineal", abast="conjunt", ancorar_greix=True,
                                                    variancia_comuna=True)),
    ("llindar T = 0,65 (prova)", dict(metode="llindar", llindar=0.65)),
    ("otsu", dict(metode="otsu")),
    ("midgrey r = 15 mm, C = 0 (prova)", dict(metode="midgrey", radi_mm=15.0, constant_c=0.0, finestra="circular")),
]

ESCENARIS: list[tuple[str, dict]] = [
    ("soroll 2 %", dict(sigma_soroll=0.02)),
    ("soroll 5 %", dict(sigma_soroll=0.05)),
    ("soroll 10 %", dict(sigma_soroll=0.10)),
    ("soroll 5 % + biaix lineal 30 % (sense N4)", dict(sigma_soroll=0.05, biaix={"amplitud": 0.3, "tipus": "lineal"})),
    ("soroll 5 %, intermuscular = múscul", dict(sigma_soroll=0.05, intensitat_intermuscular=I_MUSCUL)),
]


def errors(config: dict, escenari: dict, llavors: Iterable[int], shape=(4, 128, 224)) -> dict:
    """Errors (punts percentuals) de fraccio_area_greix_t1 respecte de veritat["fraccio_area_greix"]."""
    errs, sans, na = [], [], 0
    for s in llavors:
        img, masks, ver = make_phantom(seed=s, shape=shape, muscles=default_thigh_muscles(), **escenari)
        rel = relativa_des_de_veritat(img, ver)
        res = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **config)
        for rid, r in res.items():
            m = r.mesures["fraccio_area_greix_t1"]
            if m.valor is None:
                na += 1
                continue
            e = m.valor - 100.0 * ver["fraccio_area_greix"][rid]
            errs.append(e)
            if ver["fraccio_area_greix"][rid] == 0.0:
                sans.append(m.valor)
    e = np.array(errs) if errs else np.array([np.nan])
    return {"mae": float(np.nanmean(np.abs(e))), "max": float(np.nanmax(np.abs(e))),
            "biaix": float(np.nanmean(e)), "na": na, "n": len(errs),
            "sans_max": float(max(sans)) if sans else float("nan")}


def taula(llavors: Iterable[int] = (0, 1)) -> str:
    llavors = list(llavors)
    files = ["| Mètode | " + " | ".join(n for n, _ in ESCENARIS) + " |",
             "|---|" + "---|" * len(ESCENARIS)]
    for nom, cfg in CONFIGURACIONS:
        cel = []
        for _, esc in ESCENARIS:
            r = errors(cfg, esc, llavors)
            txt = f"{r['mae']:.1f} / {r['max']:.1f}"
            if r["na"]:
                txt += f" ({r['na']} NA)"
            cel.append(txt)
        files.append(f"| {nom} | " + " | ".join(cel) + " |")
    return ("Error absolut mitjà / màxim (punts percentuals) de la fracció d'àrea de greix per múscul\n"
            f"({len(llavors)} fantomes × 16 músculs per escenari; NA = no_avaluable)\n\n" + "\n".join(files))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--llavors", type=int, default=2, help="nombre de fantomes per escenari")
    a = ap.parse_args(argv)
    print(taula(range(a.llavors)))


if __name__ == "__main__":
    main()
