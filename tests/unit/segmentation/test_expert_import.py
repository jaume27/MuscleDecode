"""Tests d'`ExpertImportSegmenter` amb el fantoma de R3 (només dades sintètiques, tot en memòria)."""

from __future__ import annotations

import dataclasses
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest

from muscledecode.model.types import ImageVolume, MuscleId
from muscledecode.processing.preproc import Landmarks
from muscledecode.processing.segmentation import (
    ExpertImportSegmenter, SegmentationError, SegmentationResult, Segmenter,
)
from tools.synthetic import make_phantom

ARREL = Path(__file__).resolve().parents[3]


@lru_cache(maxsize=1)
def _fantoma():
    return make_phantom(seed=3, shape=(6, 128, 224))


def _ctx(masks=None, refs=None, geom=None):
    img, m0, ver = _fantoma()
    ctx = {"anotacions": dict(m0) if masks is None else masks}
    if refs is not False:
        ctx["referencies"] = ver["referencies"] if refs is None else refs
        ctx["geometria_referencies"] = img.geometry if geom is None else geom
    return ctx


def _volum(data: np.ndarray, affine: np.ndarray) -> ImageVolume:
    img, _, _ = _fantoma()
    g = dataclasses.replace(img.geometry, affine_ras=affine)
    return dataclasses.replace(img, data=data, geometry=g, es_original=False)


def _segment(vol=None, **kw) -> SegmentationResult:
    img, _, _ = _fantoma()
    return ExpertImportSegmenter().segment(img if vol is None else vol, _ctx(**kw))


def _codi(exc_info) -> str:
    return exc_info.value.codi


# --- resultat i contracte --------------------------------------------------------------------

def test_compleix_el_protocol_i_conserva_les_mascares_a_la_mateixa_graella():
    img, m0, ver = _fantoma()
    r = _segment()
    assert isinstance(ExpertImportSegmenter(), Segmenter)
    assert list(r.masks) == sorted(m0)
    for rid, m in r.masks.items():
        assert m.geometry == img.geometry and m.data.shape == img.data.shape and m.data.dtype == bool
        assert np.array_equal(m.data, m0[rid].data)
        assert m.font == "expert" and m.etiqueta_mascara == m0[rid].etiqueta_mascara
    assert set(r.referencies) == set(ver["referencies"])
    assert np.array_equal(r.referencies["femur"], ver["referencies"]["femur"])
    assert r.landmarks == Landmarks() and r.landmarks.disponibles == ()


def test_les_mascares_viatgen_a_una_graella_retallada_en_z():
    img, m0, _ = _fantoma()
    t = np.eye(4)
    t[2, 3] = 2.0  # el tall 0 del volum nou és el tall 2 de l'original
    vol = _volum(np.asarray(img.data)[2:5], np.asarray(img.geometry.affine_ras) @ t)
    r = _segment(vol)
    for rid, m in r.masks.items():
        assert m.data.shape == (3, 128, 224)
        assert np.array_equal(m.data, np.asarray(m0[rid].data)[2:5])


def test_graella_mes_grollera_no_inventa_voxels_ni_solapaments():
    img, m0, _ = _fantoma()
    a = np.asarray(img.geometry.affine_ras, float).copy()
    a[:3, :2] *= 2.0  # píxel de 2 × 2 mm
    vol = _volum(np.zeros((6, 64, 112), np.float32), a)
    vol = dataclasses.replace(vol, geometry=dataclasses.replace(
        vol.geometry, spacing_mm=(2.0, 2.0, img.geometry.spacing_mm[2])))
    r = _segment(vol)
    assert sum(np.asarray(m.data, np.uint8) for m in m0.values()).max() == 1  # l'origen és disjunt
    assert sum(np.asarray(m.data, np.uint8) for m in r.masks.values()).max() == 1
    for rid, m in r.masks.items():
        ratio = m.data.sum() / np.asarray(m0[rid].data).sum()
        assert 0.2 < ratio < 0.3, (rid, ratio)  # ~1/4 dels vòxels


def test_mascara_fora_del_volum_queda_buida_i_no_es_descarta():
    img, m0, _ = _fantoma()
    t = np.eye(4)
    t[2, 3] = 100.0  # 100 talls més amunt: fora de tota anotació
    r = _segment(_volum(np.asarray(img.data), np.asarray(img.geometry.affine_ras) @ t))
    assert set(r.masks) == set(m0)
    assert not any(m.data.any() for m in r.masks.values())


# --- lateralitat (mirall D/E) ----------------------------------------------------------------

def test_imatge_invertida_en_x_conserva_la_lateralitat_des_de_l_afi():
    img, m0, _ = _fantoma()
    nx = img.data.shape[2]
    f = np.eye(4)
    f[0, 0], f[0, 3] = -1.0, nx - 1  # columna i del volum nou = columna nx-1-i de l'original
    vol = _volum(np.asarray(img.data)[..., ::-1], np.asarray(img.geometry.affine_ras) @ f)
    r = _segment(vol)
    for rid, m in r.masks.items():
        assert np.array_equal(m.data, np.asarray(m0[rid].data)[..., ::-1])
        k, j, i = np.argwhere(m.data).mean(axis=0)
        x = float(np.asarray(vol.geometry.affine_ras)[0] @ [i, j, k, 1.0])
        assert (x > 0) == rid.endswith(".D"), (rid, x)  # RAS+: la dreta del pacient és x > 0


def test_etiquetes_de_costat_intercanviades_aturen_el_cas():
    _, m0, _ = _fantoma()
    canviades = {}
    for rid, m in m0.items():
        mu = m.muscle
        nou = MuscleId(mu.estacio, mu.muscul, "E" if mu.lateralitat == "D" else "D", mu.compartiment)
        canviades[nou.id_regio] = dataclasses.replace(m, muscle=nou)
    with pytest.raises(SegmentationError) as e:
        _segment(masks=canviades)
    assert _codi(e) == "LATERALITAT_INCOHERENT"


def test_un_sol_costat_no_es_pot_comprovar_i_s_accepta():
    _, m0, _ = _fantoma()
    nomes_d = {k: v for k, v in m0.items() if k.endswith(".D")}
    assert set(_segment(masks=nomes_d).masks) == set(nomes_d)


# --- estat i immutabilitat -------------------------------------------------------------------

def test_no_identificable_es_conserva():
    _, m0, _ = _fantoma()
    rid = sorted(m0)[0]
    buida = dataclasses.replace(m0[rid], data=np.zeros_like(m0[rid].data), estat="no_identificable")
    r = _segment(masks={**m0, rid: buida})
    assert r.masks[rid].estat == "no_identificable" and not r.masks[rid].data.any()


def test_resultat_de_nomes_lectura_i_origen_intacte():
    _, m0, ver = _fantoma()
    abans = {k: np.asarray(m.data).copy() for k, m in m0.items()}
    r = _segment()
    for m in r.masks.values():
        assert not m.data.flags.writeable
    for a in r.referencies.values():
        assert not a.flags.writeable
    for k, m in m0.items():
        assert np.array_equal(m.data, abans[k])
        assert r.masks[k] is not m0[k]


# --- errors (fallen en tancat) ---------------------------------------------------------------

@pytest.mark.parametrize("anotacions", [None, {}])
def test_sense_anotacions(anotacions):
    img, _, _ = _fantoma()
    with pytest.raises(SegmentationError) as e:
        ExpertImportSegmenter().segment(img, {"anotacions": anotacions})
    assert _codi(e) == "SENSE_ANOTACIONS"


def test_clau_que_no_correspon_a_la_mascara():
    _, m0, _ = _fantoma()
    a, b = sorted(m0)[:2]
    with pytest.raises(SegmentationError) as e:
        _segment(masks={a: m0[b]})
    assert _codi(e) == "CLAU_INCOHERENT"


@pytest.mark.parametrize("font", ["preentrenat", "assistit", "compartiments", "corregit_metge"])
def test_nomes_s_accepten_contorns_experts(font):
    _, m0, _ = _fantoma()
    rid = sorted(m0)[0]
    with pytest.raises(SegmentationError) as e:
        _segment(masks={**m0, rid: dataclasses.replace(m0[rid], font=font)})
    assert _codi(e) == "FONT_NO_EXPERTA"


def test_etiqueta_duplicada():
    _, m0, _ = _fantoma()
    a, b = sorted(m0)[:2]
    with pytest.raises(SegmentationError) as e:
        _segment(masks={**m0, b: dataclasses.replace(m0[b], etiqueta_mascara=m0[a].etiqueta_mascara)})
    assert _codi(e) == "ETIQUETA_DUPLICADA"


def test_mascara_que_no_es_muscle_mask_o_no_es_3d():
    _, m0, _ = _fantoma()
    rid = sorted(m0)[0]
    for dolenta in (np.asarray(m0[rid].data), dataclasses.replace(m0[rid], data=np.asarray(m0[rid].data)[0])):
        with pytest.raises(SegmentationError) as e:
            _segment(masks={**m0, rid: dolenta})
        assert _codi(e) == "MASCARA_INVALIDA"


def test_referencies_sense_geometria_o_no_3d():
    _, _, ver = _fantoma()
    img, _, _ = _fantoma()
    with pytest.raises(SegmentationError) as e:
        ExpertImportSegmenter().segment(img, {"anotacions": _fantoma()[1], "referencies": ver["referencies"]})
    assert _codi(e) == "REFERENCIA_INVALIDA"
    with pytest.raises(SegmentationError) as e:
        _segment(refs={"femur": np.asarray(ver["referencies"]["femur"])[0]})
    assert _codi(e) == "REFERENCIA_INVALIDA"


def test_volum_no_3d():
    img, _, _ = _fantoma()
    with pytest.raises(SegmentationError) as e:
        _segment(vol=dataclasses.replace(img, data=np.asarray(img.data)[0]))
    assert _codi(e) == "VOLUM_INVALID"


def test_sense_referencies_al_context_es_deriven_de_la_imatge():
    r = _segment(refs=False)
    assert set(r.referencies) == {"cos", "fons", "greix_subcutani"}
    assert set(r.origen_referencies.values()) == {"automatica"}


def test_referencies_lliurades_es_respecten_i_les_que_falten_es_deriven():
    _, _, ver = _fantoma()
    r = _segment(refs={"femur": ver["referencies"]["femur"]})
    assert r.origen_referencies == {"femur": "context", "cos": "automatica", "fons": "automatica",
                                    "greix_subcutani": "automatica"}
    r = _segment()
    assert set(r.origen_referencies.values()) == {"context"}
    assert np.array_equal(r.referencies["greix_subcutani"], ver["referencies"]["greix_subcutani"])


# --- capes (7.1) -----------------------------------------------------------------------------

def test_la_segmentacio_no_importa_io_app_ui_qt_ni_tools():
    prohibits = re.compile(r"^\s*(from|import)\s+(muscledecode\.(io|app|ui)|tools|PySide6|pyqtgraph)\b", re.M)
    for f in (ARREL / "muscledecode/processing/segmentation").glob("*.py"):
        assert not prohibits.search(f.read_text(encoding="utf-8")), f.name
