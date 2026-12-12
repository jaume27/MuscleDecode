"""Estudi **sintètic** en memòria a partir del fantoma de R3 (secció 7.2, `io/sources/synthetic.py`).

Serveix per a la demo i per provar `app` i `ui` sense cap fitxer: el fantoma es talla en
estacions que se solapen (com un estudi real per blocs), cada una amb el seu guany, i es lliura
igual que `read_study`: volums RAS+ canònics, `float32`, de només lectura, amb pseudònims.
Les màscares de veritat del fantoma es lliuren com a anotacions (`font="expert"`, P8 de la guia
de provisionals): no són segmentació automàtica. Les referències de veritat (greix subcutani, fons,
fèmur, cos) es lliuren com a `referencies`, amb la seva geometria.

El generador es carrega només si es demana un estudi sintètic.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np

from muscledecode.model.types import ImageVolume, SequenceClass, Study
from muscledecode.io.dicom.orientation import axcodes, to_closest_canonical
from muscledecode.io.study import StudyReadResult, StudyRef

SYNTHETIC_PATH = Path("<sintetic>")


@dataclass(frozen=True)
class SyntheticStudyRef(StudyRef):
    """Referència a un estudi sintètic (no hi ha cap carpeta: `path` és simbòlic)."""

    seed: int = 0
    nz: int = 14
    estacions: tuple[tuple[int, int, float], ...] = ((0, 8, 1.0), (6, 8, 1.15))   # (k0, talls, guany)
    sense_contorns: bool = False


def synthetic_ref(seed: int = 0, **kw) -> SyntheticStudyRef:
    return SyntheticStudyRef(id_pseudonim=f"sintetic_{seed:02d}", path=SYNTHETIC_PATH, seed=seed, **kw)


def _check(estacions: Sequence[tuple[int, int, float]], nz: int) -> None:
    for k0, n, gain in estacions:
        if k0 < 0 or n < 1 or k0 + n > nz or not gain > 0:
            raise ValueError(f"estació ({k0}, {n}, {gain}) fora del fantoma de {nz} talls")


def read_synthetic(ref: SyntheticStudyRef) -> StudyReadResult:
    from .phantom import default_thigh_muscles, make_phantom

    _check(ref.estacions, ref.nz)
    img, masks, truth = make_phantom(
        seed=ref.seed, shape=(ref.nz, 128, 224), sigma_soroll=0.02,
        muscles=default_thigh_muscles(talls=(1, ref.nz - 1)),   # C10: músculs que no toquen les vores en z
    )
    A = np.asarray(img.geometry.affine_ras, dtype=float)
    full = np.asarray(img.data, dtype=np.float32)
    volumes: dict[str, ImageVolume] = {}
    series = []
    # pelvis → peu: el fantoma té el tall 0 a dalt, així que l'ordre de k0 ja és el correcte
    for n, (k0, nz, gain) in enumerate(sorted(ref.estacions), start=1):
        uid = f"serie_{n:02d}"
        a = A.copy()
        a[:3, 3] = (A @ np.array([0.0, 0.0, float(k0), 1.0]))[:3]
        data, a_c = to_closest_canonical(full[k0:k0 + nz] * np.float32(gain), a)
        data = np.ascontiguousarray(data, dtype=np.float32)
        data.flags.writeable = False
        info = dataclasses.replace(img.series, series_uid=uid, n_talls=nz,
                                   descripcio=f"fantoma_t1_estacio_{n}", sequence=SequenceClass.T1,
                                   z_reinicia=False)
        geom = dataclasses.replace(img.geometry, affine_ras=a_c, orientacio_original=axcodes(a),
                                   spacing_mm=tuple(float(np.linalg.norm(a_c[:3, c])) for c in range(3)))
        volumes[uid] = ImageVolume(data=data, geometry=geom, series=info, es_original=True)
        series.append(info)
    study = Study(id_pseudonim=ref.id_pseudonim, edat_anys=None, series=series)
    if ref.sense_contorns:
        return StudyReadResult(study=study, volumes=volumes)
    # Les referències de veritat del fantoma (greix subcutani, fons, fèmur…) fan de referències
    # expertes: la segmentació les porta a la graella del volum (PO-2) i les fa servir Ĩ (H1).
    return StudyReadResult(study=study, volumes=volumes, anotacions=dict(masks),
                           referencies=dict(truth["referencies"]), geometria_referencies=img.geometry)
