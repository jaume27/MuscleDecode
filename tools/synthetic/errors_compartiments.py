"""JA-16 · Error del càlcul i efecte del contorn als mateixos sectors sintètics de cuixa.

Des de l'arrel: python -m tools.synthetic.errors_compartiments
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from statistics import fmean, pstdev

import numpy as np

from muscledecode.model.types import MuscleId, MuscleMask
from muscledecode.processing.quantification.resultat_c2 import ConfiguracioC2, calcula_c2
from muscledecode.processing.segmentation import (
    DEFAULT_COMPARTMENT_PARAMS, CompartmentSegmenter, SegmentationError, SegmentationResult,
)
from .phantom import FEMUR_CENTRE_LOCAL, local_to_ras, make_phantom

LLAVORS = (0, 1, 2)
ESCENARIS = {
    "sense soroll": {"sigma_soroll": 0.0},
    "base": {"sigma_soroll": 0.02},
    "soroll alt": {"sigma_soroll": 0.10},
    "biaix lineal": {"biaix": {"amplitud": 0.4, "tipus": "lineal"}},
}
UNITATS = {"area_mitjana": "mm²", "volum_interval": "cm³", "greix_t1": "pp"}


def sectors_coneguts(img, veritat) -> dict[str, MuscleMask]:
    """Mateixos angles que el pla B, amb fèmur i envolupant exactes del fantoma centrat."""
    refs = veritat["referencies"]
    interior = refs["cos"] & ~refs["greix_subcutani"] & ~refs["femur"]
    j, i = np.indices(img.data.shape[1:])
    a = img.geometry.affine_ras
    x = a[0, 0] * i + a[0, 1] * j + a[0, 3]
    y = a[1, 0] * i + a[1, 1] * j + a[1, 3]
    p = DEFAULT_COMPARTMENT_PARAMS
    masks = {}
    for costat, signe in (("D", 1), ("E", -1)):
        cx, cy = local_to_ras(*FEMUR_CENTRE_LOCAL, costat)
        angle = np.degrees(np.arctan2(-signe * (x - cx), y - cy))
        ant = (angle >= p["frontera_posterior_anterior_graus"]) & (angle < p["frontera_anterior_medial_graus"])
        med = (angle >= p["frontera_anterior_medial_graus"]) & (angle < p["frontera_medial_posterior_graus"])
        for nom, sector in (("anterior", ant), ("medial", med), ("posterior", ~(ant | med))):
            mid = MuscleId("cuixa", f"compartiment_{nom}", costat, nom)
            data = interior & (signe * x > 0) & sector
            data.flags.writeable = False
            masks[mid.id_regio] = MuscleMask(mid, data, img.geometry, "compartiments", len(masks) + 1,
                                             "ok", None, None, True, img.series.sequence)
    return masks


@dataclass(frozen=True)
class ErrorRegio:
    llavor: int
    id_regio: str
    mesura: str
    calcul: float
    contorn: float

    @property
    def total(self) -> float:
        return self.calcul + self.contorn


def errors_cas(escenari: str, llavor: int) -> list[ErrorRegio]:
    """Compara només parelles amb tots els talls. Manté fixes el T1 i les referències."""
    img, _, ver = make_phantom(seed=llavor, shape=(6, 128, 224), volum_parcial=False,
                               **ESCENARIS[escenari])
    refs = ver["referencies"]
    coneguts = sectors_coneguts(img, ver)
    greix = refs["greix_intermuscular"].copy()
    for mapa in ver["mapa_greix"].values():
        greix |= mapa > 0.5
    try:
        estimats = CompartmentSegmenter().segment(img, {})
    except SegmentationError:
        return []
    talls = tuple(range(img.data.shape[0]))

    def mesura(seg):
        return calcula_c2(img, seg, interval=(0, talls[-1]), versio_contorns=seg.versio,
                          config=ConfiguracioC2(True, ()), exclusions_qc={}).c2

    conegut = mesura(SegmentationResult(coneguts, refs))
    estimat = mesura(replace(estimats, referencies=refs))
    dx, dy, pas = img.geometry.spacing_mm
    files = []
    for rid, mask in coneguts.items():
        m = mask.data
        area_total = int(m.sum()) * dx * dy
        exacte = {"area_mitjana": area_total / len(talls), "volum_interval": area_total * pas / 1000,
                  "greix_t1": 100 * int((m & greix).sum()) / int(m.sum())}
        for nom, valor in exacte.items():
            a = conegut.region(rid).mesures[nom]
            b = estimat.region(rid).mesures[nom]
            if a.valor is None or b.valor is None or a.talls_valids != talls or b.talls_valids != talls:
                continue
            files.append(ErrorRegio(llavor, rid, nom, a.valor - valor, b.valor - a.valor))
    return files


def resum(files: list[ErrorRegio], mesura: str, component: str) -> dict:
    seleccionats = [f for f in files if f.mesura == mesura]
    errors = [getattr(f, component) for f in seleccionats]
    return {"casos": len({f.llavor for f in seleccionats}), "regions": len(errors),
            "biaix": fmean(errors) if errors else None,
            "eam": fmean(map(abs, errors)) if errors else None,
            "desviacio": pstdev(errors) if errors else None}


def taula() -> str:
    files = ["| Escenari | Mesura | Error | Casos | Regions | Biaix | EAM | DE |",
             "|---|---|---|---:|---:|---:|---:|---:|"]
    for nom in ESCENARIS:
        valors = [f for seed in LLAVORS for f in errors_cas(nom, seed)]
        for mesura, unitat in UNITATS.items():
            for component in ("calcul", "contorn", "total"):
                r = resum(valors, mesura, component)
                stats = " | ".join(f"{r[k]:.3f}" if r[k] is not None else "—" for k in ("biaix", "eam", "desviacio"))
                files.append(f"| {nom} | {mesura} ({unitat}) | {component} | {r['casos']} | {r['regions']} | {stats} |")
    return "\n".join(files)


if __name__ == "__main__":
    print(taula())
