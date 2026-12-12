"""Observacions per múscul i costat (R3 · JA-2): contracte H2 de `docs/tasques_equip.md`.

`observacions_regions(rel, masks, *, focus_min_mm2, **opcions_gmm)` retorna una
`RegionObservation` (tipus real de `muscledecode.model`) per `id_regio`, amb:

- `mesures`: les de `fat_t1_tots` (`fraccio_area_greix_t1`, `n_focus`, `focus_max_mm2`, tal com les
  dona, incloses les no avaluables) + `morphometry` (`volum` en cm3, `csa_max` en cm2);
- `localitzacio`: tall de l'àrea màxima, centroide RAS (mm) i, només si es passen landmarks, z
  normalitzat i nivell (secció 5.13);
- `evidencia_visual`: on es veu el múscul (vegeu sota), amb l'etiqueta de la seva màscara;
- `segmentacio`: la mateixa `MuscleMask` (el fingerprint només en serialitza el resum);
- `contralateral`: asimetria D/E del parell (`asymmetry.py`, JA-4); buit si falta l'altre costat;
- `distribucio`: índex radial amb EDT (`spatial.py`, JA-7), amb `banda_mm` = 0 per defecte;
- `escales`: **buides**. Les posa `domain.grading` (`processing` no pot importar `domain`).

El diccionari es retorna tal qual: convertir-lo en llista i aplicar-hi les escales abans de
`build_fingerprint` és feina de la integració (R1), com diu H3.

Evidència visual [PROPOSTA, el document no diu quin tall triar]
-------------------------------------------------------------
1. Tall amb l'àrea transversal màxima; coordenada = centroide de la màscara en aquell tall.
2. Si la fracció T1 és avaluable i el tall amb més fracció de greix és un altre, també aquest.
Coordenades: afí de la màscara aplicada a (x, y, z) (convenció C14).

Regions que **no** es poden construir
-------------------------------------
El model exigeix almenys una evidència visual per regió. Una màscara sense cap vòxel no té cap tall
on apuntar, i inventar-ne un seria fals. Aquestes regions no surten a `observacions` i es
retornen a `ResultatRegions.sense_evidencia` (id → motiu) perquè la integració les declari.
⚠ Pendent d'acordar amb el Jordi (R4) com entren al fingerprint (guia, C20).

Referències: `fat_t1` posa `criteri_ref=["lawal_2021"]`. `build_fingerprint` exigeix que tota
referència usada sigui a `referencies`: la integració hi ha de passar `REFERENCIES`.

Pendent (no s'inventa): quadrant (la referència no està definida), topografia (ve de JA-7),
normalització del volum per la longitud de l'os, efectes del QC (D5). Res s'escriu al disc.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Mapping, Optional

import numpy as np

from muscledecode.model.types import (
    Estat, EvidenciaVisual, ImageVolume, Mesura, MuscleMask, RegionObservation,
)

from .asymmetry import afegeix_contralateral
from .fat_t1 import MIN_VOXELS_DEFECTE, ResultatGreixT1, fat_t1_tots
from .morphometry import area_per_tall_mm2, morphometry
from .spatial import distribucio_radial

__all__ = ["REFERENCIES", "ResultatRegions", "LANDMARKS_PER_ESTACIO", "observa_regions",
           "observacions_regions", "localitzacio"]

#: Cites de les referències que fan servir les mesures d'aquest mòdul (document mestre, 17.1).
REFERENCIES: dict[str, str] = {
    "lawal_2021": "Lawal et al. 2021. J Neuromuscul Dis 8:657–668 · quantificació de greix en T1 (RYR1)",
}

#: Landmarks (z en mm RAS) que defineixen z = 0 i z = 1 per estació (secció 5.13, [PS 2.7]).
LANDMARKS_PER_ESTACIO: dict[str, tuple[str, str]] = {
    "cuixa": ("cap_femoral_z", "interlinia_genoll_z"),
    "cama": ("plati_tibial_z", "mortalla_turmell_z"),
}
_NIVELLS = ((0.33, "proximal"), (0.66, "mig"), (float("inf"), "distal"))
_MOTIU_BUIDA = ("màscara sense cap vòxel: el model exigeix una evidència visual (tall i coordenada) "
                "i no se'n pot donar cap sense inventar-la")


@dataclass(frozen=True)
class ResultatRegions:
    observacions: dict[str, RegionObservation]
    sense_evidencia: dict[str, str] = field(default_factory=dict)   # id_regio → motiu
    greix: dict[str, ResultatGreixT1] = field(default_factory=dict)  # mapes de probabilitat (memòria)


def _ras(affine: np.ndarray, x: float, y: float, z: float) -> tuple[float, float, float]:
    p = np.asarray(affine, dtype=np.float64) @ np.array([x, y, z, 1.0])
    return (float(p[0]), float(p[1]), float(p[2]))


def _centroide_tall(m: np.ndarray, k: int) -> tuple[float, float]:
    yy, xx = np.nonzero(m[k])
    return float(xx.mean()), float(yy.mean())


def _evidencia(mask: MuscleMask, greix: Optional[ResultatGreixT1]) -> list[EvidenciaVisual]:
    m = np.asarray(mask.data, dtype=bool)
    area = area_per_tall_mm2(mask)
    if not area.size or area.max() <= 0:
        return []
    a = mask.geometry.affine_ras
    rid, etiqueta = mask.muscle.id_regio, int(mask.etiqueta_mascara)
    talls = [int(np.argmax(area))]
    if greix is not None and greix.avaluable and greix.fraccio_per_tall is not None:
        fpt = np.where(area > 0, np.asarray(greix.fraccio_per_tall, dtype=np.float64), np.nan)
        if np.isfinite(fpt).any():
            k2 = int(np.nanargmax(fpt))
            if k2 != talls[0]:
                talls.append(k2)
    out = []
    for k in talls:
        x, y = _centroide_tall(m, k)
        out.append(EvidenciaVisual(rid, k, _ras(a, x, y, k), etiqueta))
    return out


def localitzacio(mask: MuscleMask, landmarks: Any = None) -> dict[str, Any]:
    """Localització JSON d'una màscara no buida (secció 5.13). `landmarks`: qualsevol objecte amb
    els camps de `processing.preproc.Landmarks` (o None)."""
    m = np.asarray(mask.data, dtype=bool)
    zz, yy, xx = np.nonzero(m)
    if zz.size == 0:
        raise ValueError(f"{mask.muscle.id_regio}: màscara buida, no té localització")
    area = area_per_tall_mm2(mask)
    c = _ras(mask.geometry.affine_ras, float(xx.mean()), float(yy.mean()), float(zz.mean()))
    out: dict[str, Any] = {
        "tall_index": int(np.argmax(area)),
        "criteri_tall": "tall amb l'àrea transversal màxima",
        "centroide_ras_mm": [c[0], c[1], c[2]],
    }
    claus = LANDMARKS_PER_ESTACIO.get(mask.muscle.estacio)
    if landmarks is not None and claus is not None:
        z0, z1 = (getattr(landmarks, k, None) for k in claus)
        if z0 is not None and z1 is not None and np.isfinite(z0) and np.isfinite(z1) and z1 != z0:
            u = (c[2] - float(z0)) / (float(z1) - float(z0))
            if 0.0 <= u <= 1.0:
                out["z_normalitzat"] = float(u)
                out["nivell"] = next(nom for lim, nom in _NIVELLS if u < lim)
                out["criteri_nivell"] = (f"z del centroide normalitzat entre {claus[0]} (0) i {claus[1]} (1); "
                                         "proximal < 0,33 ≤ mig < 0,66 ≤ distal [PROPOSTA: centroide]")
    return out


def observa_regions(rel: ImageVolume, masks: Mapping[str, MuscleMask], *, focus_min_mm2: float | Literal["pendent"],
                    landmarks: Any = None, min_voxels: int = MIN_VOXELS_DEFECTE, banda_mm: float = 0.0,
                    **opcions_gmm) -> ResultatRegions:
    """Com `observacions_regions`, però també retorna les regions sense evidència i els resultats
    complets del greix (mapes de probabilitat en memòria, per a les superposicions)."""
    greix = fat_t1_tots(rel, masks, focus_min_mm2=focus_min_mm2, min_voxels=min_voxels, **opcions_gmm)
    obs: dict[str, RegionObservation] = {}
    sense: dict[str, str] = {}
    for rid, mk in masks.items():
        ev = _evidencia(mk, greix.get(rid))
        if not ev:
            sense[rid] = _MOTIU_BUIDA
            continue
        mesures: dict[str, Mesura] = dict(greix[rid].mesures)
        for k, v in morphometry(mk, min_voxels=min_voxels).items():
            if k in mesures:                      # pragma: no cover (claus disjuntes per construcció)
                raise RuntimeError(f"{rid}: mesura duplicada {k!r}")
            mesures[k] = v
        obs[rid] = RegionObservation(
            muscle=mk.muscle, segmentacio=mk, mesures=mesures, escales={},
            distribucio=distribucio_radial(mk, greix[rid], banda_mm=banda_mm, min_voxels=min_voxels),
            contralateral={}, etiquetes_morfologiques=[], localitzacio=localitzacio(mk, landmarks),
            evidencia_visual=ev,
        )
    return ResultatRegions(observacions=afegeix_contralateral(obs), sense_evidencia=sense, greix=greix)


def observacions_regions(rel: ImageVolume, masks: Mapping[str, MuscleMask], *, focus_min_mm2: float | Literal["pendent"],
                         **opcions_gmm) -> dict[str, RegionObservation]:
    """Contracte H2: una `RegionObservation` per `id_regio` (vegeu el docstring del mòdul).

    `opcions_gmm` passa a `fat_t1_tots` (mètode, abast, ancoratge…); també accepta `landmarks`,
    `min_voxels` i `banda_mm` (distribució radial). Les regions amb la màscara buida no hi surten: fes servir `observa_regions` per
    saber quines són i per què."""
    return observa_regions(rel, masks, focus_min_mm2=focus_min_mm2, **opcions_gmm).observacions
