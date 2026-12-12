"""Fantoma i sessió per al test d'integració de la cua H3 (R4 · JR-3). Només dades sintètiques.

`sessio_analitzada` deixa una `Session` real d'`app` en el mateix estat en què la deixa avui
`RunAnalysis` a `main`, fins al QC: fantoma de R3 → fusió d'estacions (R2) → màscares a la graella
fusionada (R2) → QC (R2). A partir d'aquí comença el que ha d'afegir JO-1 (vegeu `test_h3_cua.py`).

Hi ha dos dobles, marcats amb `TODO(pendent)`, perquè les peces reals encara no són a `main`:

- **PO-2:** les referències `greix_subcutani` i `fons` surten de la veritat del fantoma i entren a
  `ExpertImportSegmenter` pel `context` (que ja ho admet). Cap lector les lliura encara.
- **PO-3:** `relative_intensity_t1` té la signatura de H1 i delega en `tools.synthetic.relativa`
  (la referència amb què el Pol ha de coincidir).

Tot és en memòria: res no llegeix cap estudi ni escriu al disc. Mateixa llavor → mateix fantoma.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Mapping

import numpy as np

from muscledecode.app.config import Config
from muscledecode.app.session import Session
from muscledecode.app.usecases.run_analysis import validated_sections
from muscledecode.model.types import Geometry, ImageVolume, Study
from muscledecode.processing.preproc import fuse_stations, mask_to_geometry
from muscledecode.processing.qc import run_qc
from tools.synthetic import default_thigh_muscles, make_phantom
from tools.synthetic.relativa import relativa_des_de_veritat

__all__ = [
    "FOCUS_MIN_MM2", "FORMA", "ID_PSEUDONIM", "LLAVOR", "POLITICA_D4", "REFERENCIES_H1", "TALLS_MUSCUL",
    "USUARI", "VERSIONS", "fantoma", "referencies_fantoma", "relative_intensity_t1", "rellotge_fix",
    "sessio_analitzada",
]

#: Llavor del fantoma (determinisme).
LLAVOR = 7
#: (nz, ny, nx). Sis talls: prou per a volum, CSA i evidència, i ràpid.
FORMA = (6, 128, 224)
#: Els músculs només ocupen els talls 1–4: no toquen les vores en z (C10, sense truncament).
TALLS_MUSCUL = (1, 5)
ID_PSEUDONIM = "SINT-JR3"
#: Claus que H1 exigeix a `SegmentationResult.referencies`.
REFERENCIES_H1 = ("greix_subcutani", "fons")

# TODO(pendent): D1 (R3). `focus_min_mm2` és obligatori i no té valor per defecte ni secció al YAML.
# 0,0 vol dir «cap mínim»: és el valor que fan servir els tests de R3, no un llindar clínic.
FOCUS_MIN_MM2 = 0.0

# TODO(pendent): D4 (EQ-1). `config/default.yaml` encara no té la secció `grading`. El test fa
# servir la política més conservadora; l'altra (`"rang"`) també es prova.
POLITICA_D4 = "no_avaluable"

# TODO(pendent): JR-1. No hi ha versió del paquet fins que hi hagi `pyproject.toml`.
VERSIONS: dict[str, str] = {"muscledecode": "dev"}

# TODO(pendent): RV5 (R1). Com s'identifica el metge.
USUARI = "metge_prova"


def rellotge_fix() -> str:
    """Rellotge de l'auditoria fix perquè la sortida sigui idèntica entre execucions."""
    return "2026-01-01T00:00:00+00:00"


@lru_cache(maxsize=4)
def fantoma(llavor: int = LLAVOR) -> tuple[ImageVolume, dict, dict]:
    """(imatge T1, màscares de veritat amb `font="expert"`, veritat). Arrays de només lectura."""
    return make_phantom(seed=llavor, shape=FORMA, muscles=default_thigh_muscles(talls=TALLS_MUSCUL))


def sessio_analitzada(config: Config, llavor: int = LLAVOR) -> Session:
    """`Session` amb estudi, volums, màscares, fusió i QC, tal com la deixa `RunAnalysis` avui.

    Els passos (i els paràmetres de la configuració) són els de `app/usecases/run_analysis.py`:
    `fuse_stations` per seqüència → `mask_to_geometry` a la graella de T1 → `run_qc`.
    """
    img, anotacions, _ = fantoma(llavor)
    s = Session()
    s.study = Study(id_pseudonim=ID_PSEUDONIM, edat_anys=None, series=[img.series])
    s.volumes[img.series.series_uid] = img
    s.masks.update(anotacions)                     # com `OpenStudy` amb una font sintètica
    qc_params, fus_params = validated_sections(config)
    fv = fuse_stations([img], weighted=True, **fus_params)
    s.fused["T1"] = fv                             # seqüència → FusedVolume (no l'ImageVolume)
    s.derived["fusio_T1"] = fv.volume
    g, shape = fv.volume.geometry, fv.volume.data.shape
    for k in list(s.masks):
        s.masks[k] = mask_to_geometry(s.masks[k], g, shape)
    s.qc = run_qc(s.study.series, s.volumes, fv, s.masks, params=qc_params)
    return s


def referencies_fantoma(llavor: int = LLAVOR) -> tuple[dict[str, np.ndarray], Geometry]:
    """Referències de H1 i la geometria on són, per al `context` d'`ExpertImportSegmenter`.

    TODO(pendent): PO-2. Quan el segmentador (o el lector sintètic) les lliuri, aquesta funció
    desapareix: surten de `SegmentationResult.referencies`.
    """
    img, _, veritat = fantoma(llavor)
    return {k: veritat["referencies"][k] for k in REFERENCIES_H1}, img.geometry


def relative_intensity_t1(vol: ImageVolume, referencies: Mapping[str, Any]) -> ImageVolume:
    """Doble fidel de H1: Ĩ per tall = (I − I_fons) / (I_greix_subcutani − I_fons). Conserva els NaN.

    TODO(pendent): PO-3. Substituir per
    `muscledecode.processing.preproc.intensity.relative_intensity_t1` quan sigui a `main`.
    Falla en tancat si falta alguna referència (H1 les exigeix totes dues).
    """
    falten = [k for k in REFERENCIES_H1 if k not in referencies]
    if falten:
        raise ValueError(f"falten referències de H1: {falten}")
    return relativa_des_de_veritat(vol, {"referencies": dict(referencies)})
