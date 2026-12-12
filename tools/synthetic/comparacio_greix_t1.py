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
    ("gmm2 · múscul · var. comuna", dict(metode="gmm2", variancia_comuna=True)),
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


def _resum(errs, sans, na, no_convergents):
    """Només les mesures avaluables entren als errors. La cobertura compta tots els intents."""
    e = np.asarray(errs, dtype=float)
    total = e.size + na
    if not total:
        raise ValueError("cal almenys una observació")
    return {"mae": float(np.abs(e).mean()) if e.size else np.nan,
            "rmse": float(np.sqrt(np.mean(e ** 2))) if e.size else np.nan,
            "max": float(np.abs(e).max()) if e.size else np.nan,
            "biaix": float(e.mean()) if e.size else np.nan,
            "na": na, "n": int(e.size), "pct_na": 100 * na / total,
            "no_convergents": no_convergents,
            "sans_max": float(max(sans)) if sans else np.nan}


def errors(config: dict, escenari: dict, llavors: Iterable[int], shape=(4, 128, 224)) -> dict:
    """Errors en punts percentuals respecte de la fracció d'àrea de cada múscul."""
    errs, sans, na, nc = [], [], 0, 0
    for s in llavors:
        img, masks, ver = make_phantom(seed=s, shape=shape, muscles=default_thigh_muscles(), **escenari)
        rel = relativa_des_de_veritat(img, ver)
        res = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **config)
        for rid, f in ver["fraccio_area_greix"].items():
            m = res[rid].mesures["fraccio_area_greix_t1"]
            if m.valor is None:
                na += 1
                nc += int(m.parametres.get("incidencia_calcul") == "GMM_NO_CONVERGENT")
                continue
            errs.append(m.valor - 100 * f)
            if f == 0:
                sans.append(m.valor)
    return _resum(errs, sans, na, nc)


def _format(v):
    return f"{v:.2f}" if np.isfinite(v) else "—"


def taula(llavors: Iterable[int] = (0, 1)) -> str:
    llavors = list(llavors)
    files = [f"Llavors {llavors}. Errors en punts percentuals sobre regions avaluables.",
             "NA inclou les regions sense convergència (NC). Biaix = estimació menys veritat.",
             "El màxim a 0 % correspon a regions sense greix simulat."]
    for escenari, esc in ESCENARIS:
        files.extend(["", f"### {escenari}", "",
                      "| Mètode | MAE | RMSE | Biaix | Màx. abs. | Màx. a 0 % | Avaluables | NA (%) | NC |",
                      "|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
        for nom, cfg in CONFIGURACIONS:
            r = errors(cfg, esc, llavors)
            valors = " | ".join(_format(r[k]) for k in ("mae", "rmse", "biaix", "max", "sans_max"))
            files.append(f"| {nom} | {valors} | {r['n']}/{r['n'] + r['na']} | "
                         f"{r['pct_na']:.2f} | {r['no_convergents']} |")
    return "\n".join(files)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--llavors", type=int, default=2, help="nombre de fantomes per escenari")
    a = ap.parse_args(argv)
    if a.llavors < 1:
        ap.error("cal almenys una llavor")
    print(taula(range(a.llavors)))


if __name__ == "__main__":
    main()
