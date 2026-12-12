"""Morfometria per múscul (R3 · JA-2): volum i àrea transversal màxima. Secció 5.10 del document mestre.

- `volum` (cm3): vòxels de la màscara × volum de vòxel. El volum de vòxel és dx · dy · dz de
  `Geometry.spacing_mm` (convenció C14), on dz és la **separació entre talls** de la graella, no el
  gruix de tall: amb talls separats (8,4 mm a les dades de desenvolupament) és l'estimació de
  Cavalieri, la mateixa que fa servir el fingerprint per sumar volums (agregats en cm3).
- `csa_max` (cm2): àrea en pla més gran d'un tall axial (píxels × dx · dy). Es guarda el tall.

No implementat (pendent, secció 5.10): la normalització per la longitud del fèmur o de la tíbia
(no hi ha landmarks calculats) i el grau d'atròfia (no hi ha volums esperats pediàtrics:
`SENSE_NORMA_REFERENCIA`, ho decideix `domain.grading`).

No es comprova aquí si el múscul està truncat (toca la vora del FOV o el primer/darrer tall): és
una incidència del QC (R2) i qui n'aplica l'efecte a les mesures és la decisió D5 (JR-2).

Mateixes regles de no avaluabilitat que el greix en T1 (`fat_t1`): màscara no identificable o amb
menys de `min_voxels` vòxels → `no_avaluable` amb codi i motiu, mai 0. Res s'escriu al disc.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from muscledecode.model.types import Estat, Mesura, MotiuNoAvaluable, MuscleMask

from .fat_t1 import MIN_VOXELS_DEFECTE

__all__ = ["CLAUS_MORFOMETRIA", "area_per_tall_mm2", "morphometry", "tall_csa_max"]

CLAUS_MORFOMETRIA = ("volum", "csa_max")
_METODE_VOLUM = ("Recompte de vòxels de la màscara × volum de vòxel (dx·dy·dz de la graella; "
                 "dz = separació entre talls, estimació de Cavalieri)")
_METODE_CSA = "Àrea en pla més gran d'un tall axial de la màscara (píxels × dx·dy)"


def _valida_min_voxels(min_voxels) -> int:
    if isinstance(min_voxels, bool) or int(min_voxels) != min_voxels or min_voxels < 1:
        raise ValueError("min_voxels ha de ser un enter ≥ 1")
    return int(min_voxels)


def _spacing(mask: MuscleMask) -> tuple[float, float, float]:
    dx, dy, dz = (float(v) for v in mask.geometry.spacing_mm)
    if not all(np.isfinite(v) and v > 0 for v in (dx, dy, dz)):
        raise ValueError(f"{mask.muscle.id_regio}: spacing_mm ha de ser positiu i finit, no {mask.geometry.spacing_mm}")
    return dx, dy, dz


def area_per_tall_mm2(mask: MuscleMask) -> np.ndarray:
    """Àrea de la màscara a cada tall axial, en mm² (vector de longitud nz)."""
    dx, dy, _ = _spacing(mask)
    m = np.asarray(mask.data, dtype=bool)
    if m.ndim != 3:
        raise ValueError(f"{mask.muscle.id_regio}: la màscara ha de ser 3D (z, y, x)")
    return m.reshape(m.shape[0], -1).sum(axis=1) * (dx * dy)


def tall_csa_max(mask: MuscleMask) -> Optional[int]:
    """Índex del tall amb més àrea (el primer si n'hi ha diversos), o None si la màscara és buida."""
    a = area_per_tall_mm2(mask)
    return int(np.argmax(a)) if a.size and a.max() > 0 else None


def _no_avaluable(codi: MotiuNoAvaluable, motiu: str, parametres: dict) -> dict[str, Mesura]:
    return {k: Mesura(estat=Estat.NO_AVALUABLE, motiu_codi=codi, motiu=motiu, parametres=dict(parametres),
                      origen="motor1") for k in CLAUS_MORFOMETRIA}


def morphometry(mask: MuscleMask, *, min_voxels: int = MIN_VOXELS_DEFECTE) -> dict[str, Mesura]:
    """`volum` (cm3) i `csa_max` (cm2) d'una màscara. Vegeu el docstring del mòdul."""
    min_voxels = _valida_min_voxels(min_voxels)
    dx, dy, dz = _spacing(mask)
    m = np.asarray(mask.data, dtype=bool)
    n = int(m.sum())
    base = {"n_voxels_mascara": n, "min_voxels": min_voxels, "spacing_mm": [dx, dy, dz]}
    if mask.estat != "ok":
        return _no_avaluable(MotiuNoAvaluable.MASCARA_NO_IDENTIFICABLE,
                             "la segmentació marca el múscul com a no identificable", base)
    if n < min_voxels:
        return _no_avaluable(MotiuNoAvaluable.MASCARA_INSUFICIENT,
                             f"màscara amb {n} vòxels (< {min_voxels})", base)
    area = area_per_tall_mm2(mask)
    k = int(np.argmax(area))
    seq = mask.sequencia_base
    volum = Mesura(estat=Estat.AVALUABLE, valor=n * dx * dy * dz / 1000.0, unitat="cm3", sequencia=seq,
                   metode=_METODE_VOLUM,
                   parametres={**base, "volum_voxel_mm3": dx * dy * dz,
                               "n_talls_amb_mascara": int(np.count_nonzero(area))},
                   origen="motor1")
    csa = Mesura(estat=Estat.AVALUABLE, valor=float(area[k]) / 100.0, unitat="cm2", sequencia=seq,
                 metode=_METODE_CSA, parametres={**base, "tall_index": k, "area_pixel_mm2": dx * dy},
                 origen="motor1")
    return {"volum": volum, "csa_max": csa}
