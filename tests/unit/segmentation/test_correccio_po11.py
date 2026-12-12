"""PO-11: correcció segura (solapaments, interval, polígons invàlids), versió i regeneració de
referències."""

from __future__ import annotations

import dataclasses
from functools import lru_cache

import numpy as np
import pytest
from scipy import ndimage

from muscledecode.processing.segmentation import (
    CompartmentSegmenter,
    ContourEditError,
    aplica_correccio,
    es_autointersecat,
    reinsereix_resultat,
    retalla_interval,
)
from tools.synthetic import make_phantom

SHAPE = (6, 128, 224)
ANT_D, MED_D = "cuixa.compartiment_anterior.D", "cuixa.compartiment_medial.D"


@lru_cache(maxsize=1)
def _cas():
    img, _, _ = make_phantom(seed=7, shape=SHAPE)
    return img, CompartmentSegmenter().segment(img, {})


def _quadrat_dins(mask2d: np.ndarray, r: int = 3) -> np.ndarray:
    """Quadrat de (2r+1)² vòxels completament dins de ``mask2d`` (fila, columna)."""
    nucli = ndimage.binary_erosion(mask2d, iterations=r + 1)
    f, c = np.argwhere(nucli)[len(np.argwhere(nucli)) // 2]
    return np.array([[f - r, c - r], [f - r, c + r], [f + r, c + r], [f + r, c - r]], dtype=float)


def test_correccio_acceptada_versio_i_dependencies():
    img, r = _cas()
    abans = {k: np.asarray(m.data).copy() for k, m in r.masks.items()}
    q = _quadrat_dins(np.asarray(r.masks[ANT_D].data[2]))
    c = aplica_correccio(r, img, ANT_D, {2: q})
    assert c.acceptada and c.motiu is None and c.versio == 2 and r.versio == 1
    nou = c.resultat
    assert nou is not r and nou.masks[ANT_D].font == "corregit_metge"
    assert nou.masks[ANT_D].data[2].sum() == 49
    assert np.array_equal(nou.masks[ANT_D].data[[0, 1, 3, 4, 5]], abans[ANT_D][[0, 1, 3, 4, 5]])
    for k, m in r.masks.items():   # l'original no es toca
        assert np.array_equal(np.asarray(m.data), abans[k])
    # Referències: només es recalcula greix_subcutani i només al tall corregit
    assert c.referencies_recalculades == ("greix_subcutani",)
    g0, g1 = r.referencies["greix_subcutani"], nou.referencies["greix_subcutani"]
    assert not np.array_equal(g0[2], g1[2]) and np.array_equal(g0[[0, 1, 3, 4, 5]], g1[[0, 1, 3, 4, 5]])
    assert not g1.flags.writeable
    for nom in ("cos", "fons", "femur"):
        assert nou.referencies[nom] is r.referencies[nom]
    assert c.dependencies["area"] == (ANT_D,)
    assert c.dependencies["asimetria"] == (ANT_D, "cuixa.compartiment_anterior.E")
    assert set(c.dependencies["greix_t1"]) == set(r.masks)  # totes tenen contorn al tall 2
    assert c.dependencies["talls_referencies"] == ("2",)


def test_solapament_rebutjat_sense_canvis():
    img, r = _cas()
    q = _quadrat_dins(np.asarray(r.masks[MED_D].data[2]))
    c = aplica_correccio(r, img, ANT_D, {2: q})
    assert not c.acceptada and c.motiu == "SOLAPAMENT"
    assert c.solapaments == {MED_D: 49}
    assert c.resultat is r and c.versio == 1 and c.referencies_recalculades == ()


def test_esborrar_l_ultim_contorn_dona_no_identificable():
    img, r = _cas()
    c = aplica_correccio(r, img, ANT_D, {k: np.zeros((0, 2)) for k in range(SHAPE[0])})
    assert c.acceptada and c.resultat.masks[ANT_D].estat == "no_identificable"
    assert not c.resultat.masks[ANT_D].data.any() and c.versio == 2
    assert r.masks[ANT_D].estat == "ok"


def test_dibuixar_en_un_tall_omes_treu_l_omissio_de_la_regio():
    img, r0 = _cas()
    d = np.array(img.data, copy=True)
    a = np.asarray(img.geometry.affine_ras)
    dreta = (a[0, 0] * np.arange(SHAPE[2]) + a[0, 3]) > 0
    d[1][:, dreta] = float(np.median(d[:, :4, :4]))
    vol = dataclasses.replace(img, data=d)
    r = CompartmentSegmenter().segment(vol, {})
    assert r.omissions[ANT_D] == {1: "COSTAT_ABSENT"}
    q = _quadrat_dins(np.asarray(r0.masks[ANT_D].data[1]))
    c = aplica_correccio(r, vol, ANT_D, {1: q})
    assert c.acceptada and c.resultat.omissions[ANT_D] == {}
    assert c.resultat.omissions[MED_D] == {1: "COSTAT_ABSENT"} and r.omissions[ANT_D] == {1: "COSTAT_ABSENT"}


def test_referencies_del_context_no_es_recalculen():
    img, r = _cas()
    rc = dataclasses.replace(r, origen_referencies={**r.origen_referencies, "greix_subcutani": "context"})
    c = aplica_correccio(rc, img, ANT_D, {2: _quadrat_dins(np.asarray(r.masks[ANT_D].data[2]))})
    assert c.acceptada and c.referencies_recalculades == ()
    assert c.resultat.referencies["greix_subcutani"] is r.referencies["greix_subcutani"]
    assert c.dependencies["greix_t1"] == (ANT_D,)


def test_interval_i_correccions_successives():
    img, r0 = _cas()
    rf = reinsereix_resultat(CompartmentSegmenter().segment(retalla_interval(img, 2, 4), {}), img, 2)
    with pytest.raises(ContourEditError) as e:
        aplica_correccio(rf, img, ANT_D, {0: _quadrat_dins(np.asarray(r0.masks[ANT_D].data[0]))})
    assert e.value.codi == "TALL_FORA_INTERVAL"
    c1 = aplica_correccio(rf, img, ANT_D, {3: _quadrat_dins(np.asarray(rf.masks[ANT_D].data[3]))})
    c2 = aplica_correccio(c1.resultat, img, ANT_D, {4: _quadrat_dins(np.asarray(rf.masks[ANT_D].data[4]))})
    assert (c1.versio, c2.versio) == (2, 3) and c2.resultat.interval == (2, 4)
    g = c2.resultat.referencies["greix_subcutani"]
    assert not g[[0, 1, 5]].any()  # fora de l'interval continua sense calcular


@pytest.mark.parametrize("pol,codi", [
    (np.array([[10, 10], [10, 20], [20, 10], [20, 20]]), "POLIGON_AUTOINTERSECAT"),
    (np.array([[1, 1], [1, 400], [5, 5]]), "POLIGON_FORA_DEL_TALL"),
    (np.array([[1, 1], [2, 2]]), "POLIGON_INVALID"),
])
def test_poligons_invalids_no_canvien_res(pol, codi):
    img, r = _cas()
    with pytest.raises(ContourEditError) as e:
        aplica_correccio(r, img, ANT_D, {2: pol})
    assert e.value.codi == codi and r.versio == 1


def test_errors_de_regio_i_geometria():
    img, r = _cas()
    q = _quadrat_dins(np.asarray(r.masks[ANT_D].data[2]))
    with pytest.raises(ContourEditError) as e:
        aplica_correccio(r, img, "cuixa.compartiment_lateral.D", {2: q})
    assert e.value.codi == "REGIO_DESCONEGUDA"
    a = np.array(img.geometry.affine_ras, copy=True)
    a[0, 3] += 5.0
    altre = dataclasses.replace(img, geometry=dataclasses.replace(img.geometry, affine_ras=a))
    with pytest.raises(ContourEditError) as e:
        aplica_correccio(r, altre, ANT_D, {2: q})
    assert e.value.codi == "GEOMETRIA_INCOMPATIBLE"
    with pytest.raises(ContourEditError) as e:
        aplica_correccio(r, img, ANT_D, {})
    assert e.value.codi == "CORRECCIO_BUIDA"


def test_es_autointersecat():
    assert es_autointersecat([[0, 0], [0, 10], [10, 0], [10, 10]])        # forma de 8
    assert not es_autointersecat([[0, 0], [0, 10], [10, 10], [10, 0]])    # quadrat
    assert not es_autointersecat([[0, 0], [0, 10], [5, 5]])               # triangle
    assert not es_autointersecat([[0, 0], [0, 10], [4, 5], [10, 10], [10, 0]])  # còncau
