"""Utilitats dels tests de quantificació (R3): volums i màscares construïts a mà i fantomes en Ĩ."""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from tools.synthetic import default_thigh_muscles, make_phantom
from tools.synthetic._model_stub import (Geometry, ImageVolume, MuscleId, MuscleMask, SequenceClass,
                                         SeriesInfo)
from tools.synthetic.relativa import relativa_des_de_veritat

try:  # mateixos tipus que fa servir la quantificació
    from muscledecode.model.types import (Geometry, ImageVolume, MuscleId, MuscleMask,  # type: ignore  # noqa: F811
                                          SequenceClass, SeriesInfo)
except ImportError:
    pass

SHAPE_FANTOMA = (4, 128, 224)
RECOMANADA = dict(metode="gmm2", abast="conjunt", ancorar_greix=True, variancia_comuna=True)


def geometria(spacing_xy=(1.0, 1.0), dz=5.0) -> Geometry:
    dx, dy = spacing_xy
    a = np.diag([-dx, -dy, -dz, 1.0])
    a.flags.writeable = False
    return Geometry(affine_ras=a, spacing_mm=(dx, dy, dz), orientacio_original="PROVA", patient_position="PROVA")


def volum(data: np.ndarray, geom: Geometry | None = None) -> ImageVolume:
    data = np.asarray(data, dtype=np.float32)
    data.flags.writeable = False
    geom = geom or geometria()
    serie = SeriesInfo(series_uid="prova", descripcio="prova", sequence=SequenceClass.T1, estacio_estimada="cuixa",
                       n_talls=data.shape[0], camp_T=None, fabricant=None, gruix_tall_mm=geom.spacing_mm[2],
                       separacio_talls_mm=geom.spacing_mm[2], rescale=(1.0, 0.0), z_reinicia=False)
    return ImageVolume(data=data, geometry=geom, series=serie, es_original=False, transformacions=["prova"])


def mascara(m: np.ndarray, geom: Geometry | None = None, muscul: str = "vast_lateral", costat: str = "D",
            estat: str = "ok") -> MuscleMask:
    m = np.asarray(m, dtype=bool)
    m.flags.writeable = False
    return MuscleMask(muscle=MuscleId("cuixa", muscul, costat), data=m, geometry=geom or geometria(),
                      font="expert", etiqueta_mascara=1, estat=estat, confianca=1.0, dice_plecs=None,
                      revisio_requerida=False, sequencia_base=SequenceClass.T1)


@lru_cache(maxsize=32)
def fantoma_rel(seed: int = 0, sigma: float = 0.05, biaix: tuple | None = None, intermuscular: float | None = None,
                talls: tuple | None = None, shape: tuple = SHAPE_FANTOMA):
    """(Ĩ, màscares, veritat) d'un fantoma; en memòria cau perquè els tests no el regenerin."""
    kw = {}
    if biaix is not None:
        kw["biaix"] = {"amplitud": biaix[0], "tipus": biaix[1]}
    if intermuscular is not None:
        kw["intensitat_intermuscular"] = intermuscular
    img, masks, ver = make_phantom(seed=seed, shape=shape, sigma_soroll=sigma,
                                   muscles=default_thigh_muscles(talls=talls), **kw)
    return relativa_des_de_veritat(img, ver), masks, ver


def errors_pp(resultats: dict, ver: dict) -> dict[str, float]:
    out = {}
    for rid, r in resultats.items():
        v = r.mesures["fraccio_area_greix_t1"].valor
        if v is not None:
            out[rid] = v - 100.0 * ver["fraccio_area_greix"][rid]
    return out
