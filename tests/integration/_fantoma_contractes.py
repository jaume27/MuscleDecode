"""Cadena H1 → H2 → H3 sobre un fantoma, per als tests de contractes (R4 · JR-9).

Només dades sintètiques (``tools.synthetic.make_phantom``) i tot en memòria. Les peces reals que ja
són a ``main`` es criden tal qual:

- R2 (Pol): ``fuse_stations``, ``run_qc`` i ``ExpertImportSegmenter`` (referències ``greix_subcutani``
  i ``fons`` a ``SegmentationResult.referencies``, H1).
- R3 (Jaume): ``observacions_regions`` (JA-2, H2) i ``escales_t1`` (JA-3, H2).
- R4: ``build_fingerprint`` (H3).

L'única peça que falta és ``relative_intensity_t1`` (PO-3, H1). Mentre no existeixi
``muscledecode.processing.preproc.intensity``, ``relative_intensity_t1`` d'aquest mòdul és un **doble**
amb exactament la signatura de la §3 de ``docs/tasques_equip.md``. Quan el mòdul existeixi, s'usa la
funció real i els tests de H1 la comproven a ella (cap canvi als tests).

El fantoma es parteix en dues estacions amb un **buit** d'un tall entre elles: la fusió real hi deixa
``NaN`` (C12), i així el ``NaN`` viatja per tota la cadena sense haver-lo posat a mà.
"""

from __future__ import annotations

import dataclasses
import importlib
import importlib.util
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable, Mapping

import numpy as np

from muscledecode.domain.grading import REFERENCIES as REF_GRADING
from muscledecode.domain.grading import Thresholds, escales_t1
from muscledecode.model.types import ImageVolume, MuscleMask, RegionObservation, SeriesInfo, Study
from muscledecode.processing.preproc import FusedVolume, fuse_stations
from muscledecode.processing.qc import run_qc
from muscledecode.processing.qc.report import QCReport
from muscledecode.processing.quantification.regions import REFERENCIES as REF_QUANT
from muscledecode.processing.quantification.regions import observacions_regions
from muscledecode.processing.segmentation import ExpertImportSegmenter, SegmentationResult
from tools.synthetic import default_thigh_muscles, make_phantom

__all__ = [
    "Cadena", "ES_PO3_REAL", "GMM_RECOMANADA", "NZ", "REFERENCIES", "SHA", "TALL_BUIT", "VERSIONS",
    "cadena", "fingerprint_kwargs", "per_id_de", "referencies_sense_fons", "regions_amb_escales",
    "relative_intensity_t1", "relative_intensity_t1_doble",
]

NZ = 10
"""Talls del fantoma (z). Dues estacions: talls 0–4 i 6–9."""
TALL_BUIT = 5
"""Tall que cap estació cobreix: la fusió hi posa ``NaN``."""
_TALLS_MUSCULS = (1, 9)
"""Els músculs no toquen el primer ni el darrer tall (sense truncament en z al QC)."""

GMM_RECOMANADA: dict[str, Any] = dict(metode="gmm2", abast="conjunt", ancorar_greix=True, variancia_comuna=True)
"""Opcions de la GMM que fan servir els tests de R3 (``r3_quant_helpers.RECOMANADA``, JA-1)."""

SHA = "0" * 64
VERSIONS = {"muscledecode": "prova-jr9"}
REFERENCIES: dict[str, str] = {**REF_QUANT, **REF_GRADING}
"""Cites de totes les ``criteri_ref`` de R3 (``docs/r3_observacions_i_escales.md``, C21)."""


# ---------------------------------------------------------------------------------------------
# H1 · Ĩ (PO-3)
# ---------------------------------------------------------------------------------------------

_MODUL_PO3 = "muscledecode.processing.preproc.intensity"


def relative_intensity_t1_doble(vol: ImageVolume, referencies: Mapping[str, np.ndarray]) -> ImageVolume:
    """Doble fidel de H1: Ĩ per tall = (I − I_fons) / (I_greix_subcutani − I_fons) (secció 5.6).

    TODO(pendent): PO-3. Se substitueix sol per ``preproc.intensity.relative_intensity_t1`` quan hi sigui.

    - I_greix_subcutani = mediana (secció 5.6). I_fons = mediana, com ``tools/synthetic/relativa.py``:
      la decisió mitjana/mediana és del Pol (C5) i aquí **no** es pren.
    - Només compten els vòxels de referència amb valor finit. Un tall sense referència (o amb
      I_greix ≤ I_fons) queda sencer ``NaN``. El ``NaN`` de l'entrada es conserva (C12): mai 0.
    - Declara a ``transformacions`` que no porta N4 ni NLM (C6). El format del text no està fixat.
    - No modifica l'entrada. La sortida és ``float32`` de només lectura, amb la mateixa geometria.
    """
    d = np.asarray(vol.data, dtype=np.float64)
    fons = np.asarray(referencies["fons"], dtype=bool)
    greix = np.asarray(referencies["greix_subcutani"], dtype=bool)
    out = np.full(d.shape, np.nan)
    for k in range(d.shape[0]):
        vf = d[k][fons[k]]
        vg = d[k][greix[k]]
        vf, vg = vf[np.isfinite(vf)], vg[np.isfinite(vg)]
        if not vf.size or not vg.size:
            continue
        i_fons, i_greix = float(np.median(vf)), float(np.median(vg))
        if not i_greix - i_fons > 0:
            continue
        out[k] = (d[k] - i_fons) / (i_greix - i_fons)
    data = out.astype(np.float32)
    data.flags.writeable = False
    return dataclasses.replace(
        vol, data=data, es_original=False,
        transformacions=list(vol.transformacions) + ["t1_relatiu(fons=mediana, greix_subcutani=mediana; "
                                                     "n4=no; nlm=no) [doble JR-9, PO-3 pendent]"])


def _resol_po3() -> tuple[Callable[[ImageVolume, Mapping[str, np.ndarray]], ImageVolume], bool]:
    # Si el mòdul existeix s'importa sense capturar errors: un import trencat ha de fer fallar els tests.
    if importlib.util.find_spec(_MODUL_PO3) is None:
        return relative_intensity_t1_doble, False  # TODO(pendent): PO-3
    return importlib.import_module(_MODUL_PO3).relative_intensity_t1, True


relative_intensity_t1, ES_PO3_REAL = _resol_po3()
"""La funció de H1 que fan servir els tests: la real de PO-3 si existeix, si no el doble."""


# ---------------------------------------------------------------------------------------------
# Cadena
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Cadena:
    """Totes les etapes de la cadena, en memòria (no es modifiquen als tests)."""

    imatge: ImageVolume                 # fantoma original (una sola peça)
    veritat: dict[str, Any]
    estacions: tuple[ImageVolume, ...]  # el que llegiria `io` (R1)
    fused: FusedVolume                  # R2 · fuse_stations
    qc: QCReport                        # R2 · run_qc
    seg: SegmentationResult             # R2 · ExpertImportSegmenter
    rel: ImageVolume                    # H1 · Ĩ

    @property
    def series(self) -> list[SeriesInfo]:
        return [e.series for e in self.estacions]

    @property
    def masks(self) -> dict[str, MuscleMask]:
        return self.seg.masks


def _estacio(img: ImageVolume, k0: int, k1: int, uid: str) -> ImageVolume:
    a = np.array(img.geometry.affine_ras, dtype=np.float64, copy=True)
    a[:3, 3] = (a @ np.array([0.0, 0.0, float(k0), 1.0]))[:3]
    a.flags.writeable = False
    g = dataclasses.replace(img.geometry, affine_ras=a)
    s = dataclasses.replace(img.series, series_uid=uid, n_talls=k1 - k0)
    return dataclasses.replace(img, data=img.data[k0:k1], geometry=g, series=s)


def cadena(seed: int = 0) -> Cadena:
    """Fantoma → estacions amb un buit → fusió → QC → segmentació experta → Ĩ (en memòria cau)."""
    return _cadena(int(seed))


@lru_cache(maxsize=4)
def _cadena(seed: int) -> Cadena:
    img, mascares, ver = make_phantom(seed=seed, shape=(NZ, 128, 224), muscles=default_thigh_muscles(talls=_TALLS_MUSCULS))
    estacions = (_estacio(img, 0, TALL_BUIT, "sint.jr9.A"), _estacio(img, TALL_BUIT + 1, NZ, "sint.jr9.B"))
    fv = fuse_stations(list(estacions), weighted=True)
    qc = run_qc([e.series for e in estacions], {e.series.series_uid: e for e in estacions}, fv, None)
    seg = ExpertImportSegmenter().segment(fv.volume, {
        "anotacions": mascares, "referencies": ver["referencies"], "geometria_referencies": img.geometry,
    })
    rel = relative_intensity_t1(fv.volume, seg.referencies)
    return Cadena(imatge=img, veritat=ver, estacions=estacions, fused=fv, qc=qc, seg=seg, rel=rel)


@lru_cache(maxsize=4)
def _per_id(seed: int) -> dict[str, RegionObservation]:
    c = _cadena(seed)
    return observacions_regions(c.rel, c.masks, focus_min_mm2=0.0, **GMM_RECOMANADA)


def per_id_de(seed: int = 0) -> dict[str, RegionObservation]:
    """H2 · ``observacions_regions`` sobre la Ĩ de la cadena (còpia superficial a cada crida)."""
    return dict(_per_id(int(seed)))


def referencies_sense_fons(c: Cadena) -> dict[str, np.ndarray]:
    """Les referències de la segmentació amb ``fons`` buit a tots els talls: cap tall té referència."""
    refs = dict(c.seg.referencies)
    buit = np.zeros_like(refs["fons"], dtype=bool)
    buit.flags.writeable = False
    refs["fons"] = buit
    return refs


def regions_amb_escales(per_id: Mapping[str, RegionObservation], llindars: Thresholds) -> list[RegionObservation]:
    """La conversió de H3: diccionari → llista d'observacions amb les escales aplicades."""
    return [dataclasses.replace(obs, escales=escales_t1(obs.mesures, llindars)) for obs in per_id.values()]


def fingerprint_kwargs(c: Cadena, regions: Any, **over: Any) -> dict[str, Any]:
    """Arguments de ``build_fingerprint`` per a la cadena (com a l'exemple de H3)."""
    kw: dict[str, Any] = dict(study=Study(id_pseudonim="SINT-JR9", edat_anys=None, series=[]), series=c.series,
                              fused=c.fused, qc=c.qc, regions=regions, signes=None, config_sha256=SHA,
                              versions=dict(VERSIONS), referencies=REFERENCIES)
    kw.update(over)
    return kw
