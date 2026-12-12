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
from collections import defaultdict
from typing import Iterable

import numpy as np

from muscledecode.processing.quantification import fat_t1_tots
from tools.synthetic import I_MUSCUL, LAYOUT_CUIXA, default_thigh_muscles, make_phantom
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


def _dispersio(per_regio, n_llavors):
    """Desviació mostral de l'error entre rèpliques, a regió i escenari fixos.

    Només regions avaluables en totes les rèpliques. El denominador permet
    detectar la selecció causada per resultats absents.
    """
    sd = [float(np.std(v, ddof=1)) for v in per_regio.values()
          if n_llavors >= 2 and len(v) == n_llavors]
    return {"sd_mitjana": float(np.mean(sd)) if sd else np.nan,
            "sd_max": max(sd, default=np.nan),
            "n_repetides": len(sd), "n_regions": len(per_regio)}


def errors(config: dict, escenari: dict, llavors: Iterable[int], shape=(4, 128, 224), *, sense_greix=False) -> dict:
    """Errors en punts percentuals respecte de la fracció d'àrea de cada múscul."""
    llavors = tuple(llavors)
    if len(set(llavors)) != len(llavors):
        raise ValueError("calen llavors diferents")
    fraccions = {m: (0.0, "homogeni") for m in LAYOUT_CUIXA} if sense_greix else None
    per_regio = defaultdict(list)
    errs, sans, na, nc = [], [], 0, 0
    for s in llavors:
        img, masks, ver = make_phantom(seed=s, shape=shape, muscles=default_thigh_muscles(fraccions=fraccions),
                                      **escenari)
        rel = relativa_des_de_veritat(img, ver)
        res = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **config)
        for rid, f in ver["fraccio_area_greix"].items():
            m = res[rid].mesures["fraccio_area_greix_t1"]
            repeticions = per_regio[rid]
            if m.valor is None:
                na += 1
                nc += int(m.parametres.get("incidencia_calcul") == "GMM_NO_CONVERGENT")
                continue
            error = m.valor - 100 * f
            errs.append(error)
            repeticions.append(error)
            if f == 0:
                sans.append(m.valor)
    return _resum(errs, sans, na, nc) | _dispersio(per_regio, len(llavors))


def _format(v):
    return f"{v:.2f}" if np.isfinite(v) else "—"


def taula(llavors: Iterable[int] = (0, 1), *, nomes_conjunt_comuna=False, sense_greix=False) -> str:
    llavors = list(llavors)
    files = [f"Llavors {llavors}. Errors en punts percentuals sobre regions avaluables.",
             "NA inclou les regions sense convergència (NC). Biaix = estimació menys veritat.",
             "El màxim a 0 % correspon a regions sense greix simulat.",
             "DE experimental de l'error entre llavors per regió (mínim dues).",
             "DE mitjana i màxima només entre regions amb totes les rèpliques avaluables."]
    if sense_greix:
        files.append("Control amb 0 % de greix simulat a tots els músculs.")
    for escenari, esc in ESCENARIS:
        if sense_greix and set(esc) != {"sigma_soroll"}:
            continue
        files.extend(["", f"### {escenari}", "",
                      "| Mètode | MAE | RMSE | Biaix | Màx. abs. | Màx. a 0 % | Avaluables | NA (%) | NC | DE mitjana | DE màx. | Regions amb DE |",
                      "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"])
        for nom, cfg in CONFIGURACIONS:
            if nomes_conjunt_comuna and not (cfg["metode"] == "gmm2" and cfg.get("abast") == "conjunt"
                                            and cfg.get("variancia_comuna")):
                continue
            r = errors(cfg, esc, llavors, sense_greix=sense_greix)
            valors = " | ".join(_format(r[k]) for k in ("mae", "rmse", "biaix", "max", "sans_max"))
            files.append(f"| {nom} | {valors} | {r['n']}/{r['n'] + r['na']} | "
                         f"{r['pct_na']:.2f} | {r['no_convergents']} | {_format(r['sd_mitjana'])} | "
                         f"{_format(r['sd_max'])} | {r['n_repetides']}/{r['n_regions']} |")
    return "\n".join(files)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--llavors", type=int, default=2, help="nombre de fantomes per escenari")
    ap.add_argument("--inici", type=int, default=0, help="primera llavor")
    ap.add_argument("--conjunt-comuna", action="store_true", help="només GMM conjunta amb variància comuna")
    ap.add_argument("--sense-greix", action="store_true", help="control a 0 % per als tres nivells de soroll")
    a = ap.parse_args(argv)
    if a.llavors < 1:
        ap.error("cal almenys una llavor")
    if a.inici < 0:
        ap.error("la primera llavor ha de ser positiva o zero")
    print(taula(range(a.inici, a.inici + a.llavors), nomes_conjunt_comuna=a.conjunt_comuna,
                sense_greix=a.sense_greix))


if __name__ == "__main__":
    main()
