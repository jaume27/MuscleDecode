"""PO-6: `edit_contour` retorna una `MuscleMask` nova amb el contorn corregit pel metge."""

from __future__ import annotations

import dataclasses
from functools import lru_cache

import numpy as np
import pytest

from muscledecode.model.types import MuscleMask
from muscledecode.processing.segmentation import ContourEditError, apply_contour_correction, edit_contour
from tools.synthetic import make_phantom


@lru_cache(maxsize=1)
def _mask() -> MuscleMask:
    _, masks, _ = make_phantom(seed=4, shape=(6, 128, 224))
    return masks[sorted(masks)[0]]


QUADRAT = np.array([[10, 20], [10, 29], [19, 29], [19, 20]])  # (fila, columna): 10 × 10 vòxels


def test_substitueix_el_tall_i_deixa_la_resta():
    m = _mask()
    nou = edit_contour(m, 2, QUADRAT)
    esperat = np.zeros(m.data.shape[1:], bool)
    esperat[10:20, 20:30] = True
    assert np.array_equal(nou.data[2], esperat)
    altres = [k for k in range(m.data.shape[0]) if k != 2]
    assert np.array_equal(nou.data[altres], np.asarray(m.data)[altres])


def test_mascara_nova_marcada_com_a_corregida_pel_metge():
    m = _mask()
    abans = np.asarray(m.data).copy()
    nou = edit_contour(m, 2, QUADRAT)
    assert isinstance(nou, MuscleMask) and nou is not m
    assert nou.font == "corregit_metge" and nou.confianca is None and nou.dice_plecs is None
    assert nou.revisio_requerida is False and nou.estat == "ok"
    assert (nou.muscle, nou.etiqueta_mascara, nou.geometry, nou.sequencia_base) == \
        (m.muscle, m.etiqueta_mascara, m.geometry, m.sequencia_base)
    assert not nou.data.flags.writeable and nou.data.dtype == bool
    assert np.array_equal(np.asarray(m.data), abans) and m.font == "expert"


def test_vertexs_fraccionaris_i_triangle():
    nou = edit_contour(_mask(), 0, np.array([[5.5, 5.5], [5.5, 45.2], [45.2, 5.5]]))
    assert 700 < nou.data[0].sum() < 900  # àrea del triangle ≈ 39,7² / 2 ≈ 788 vòxels


def test_poligon_buit_esborra_el_tall_i_si_queda_buida_no_es_identificable():
    m = _mask()
    k = int(np.flatnonzero(np.asarray(m.data).any(axis=(1, 2)))[0])
    assert not edit_contour(m, k, np.zeros((0, 2))).data[k].any()
    tots = {i: np.zeros((0, 2)) for i in range(m.data.shape[0])}
    buida = apply_contour_correction(m, tots)
    assert not buida.data.any() and buida.estat == "no_identificable"


def test_correccio_de_diversos_talls_es_tot_o_res():
    m = _mask()
    nou = apply_contour_correction(m, {1: QUADRAT, 3: QUADRAT + 30})
    assert nou.data[1, 15, 25] and nou.data[3, 45, 55] and not nou.data[3, 15, 25]
    with pytest.raises(ContourEditError):
        apply_contour_correction(m, {1: QUADRAT, 99: QUADRAT})
    assert np.array_equal(np.asarray(_mask().data), np.asarray(m.data))
    with pytest.raises(ContourEditError) as e:
        apply_contour_correction(m, {})
    assert e.value.codi == "CORRECCIO_BUIDA"


@pytest.mark.parametrize("tall,poligon,codi", [
    (2, np.empty((3, 0)), "POLIGON_INVALID"),
    (2, np.empty((0, 3)), "POLIGON_INVALID"),
    (2, [], "POLIGON_INVALID"),
    (2, [[1, 2], [3]], "POLIGON_INVALID"),
    (2, np.array([[1, 1], [2, 2]]), "POLIGON_INVALID"),
    (2, np.array([[1, 1, 1], [2, 2, 2], [3, 3, 3]]), "POLIGON_INVALID"),
    (2, np.array([[1, 1], [np.nan, 2], [3, 3]]), "POLIGON_INVALID"),
    (2, np.array([[1, 1], [1, 400], [5, 5]]), "POLIGON_FORA_DEL_TALL"),
    (2, np.array([[-3, 1], [1, 4], [5, 5]]), "POLIGON_FORA_DEL_TALL"),
    (2, np.array([[1.2, 1.2], [1.3, 1.3], [1.4, 1.4]]), "POLIGON_BUIT"),
    (6, QUADRAT, "TALL_FORA_DE_RANG"),
    (-1, QUADRAT, "TALL_FORA_DE_RANG"),
    (True, QUADRAT, "TALL_FORA_DE_RANG"),
])
def test_entrades_invalides(tall, poligon, codi):
    with pytest.raises(ContourEditError) as e:
        edit_contour(_mask(), tall, poligon)
    assert e.value.codi == codi


def test_no_muscle_mask():
    with pytest.raises(ContourEditError) as e:
        edit_contour(np.zeros((2, 4, 4), bool), 0, QUADRAT)
    assert e.value.codi == "MASCARA_INVALIDA"
    m = _mask()
    with pytest.raises(ContourEditError):
        edit_contour(dataclasses.replace(m, data=np.asarray(m.data)[0]), 0, QUADRAT)


def test_una_mascara_corregida_es_pot_tornar_a_corregir():
    nou = edit_contour(edit_contour(_mask(), 2, QUADRAT), 2, QUADRAT + 5)
    assert nou.data[2, 24, 34] and not nou.data[2, 10, 20] and nou.font == "corregit_metge"
