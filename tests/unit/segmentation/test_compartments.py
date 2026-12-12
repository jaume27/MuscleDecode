"""PO-5: pla B per compartiments de cuixa i confiança de segmentació.

Mètriques sobre el fantoma (seed 7, 6 × 128 × 224, 1 mm al pla):
- Cada múscul queda ≥ 85 % al seu compartiment i costat. Valor mesurat: ≥ 92 %.
- El greix subcutani de veritat cau ≤ 1 % dins dels compartiments. Valor mesurat: 0 %.
- Els músculs molt greixosos (fracció 0,9) també queden ≥ 85 % al seu compartiment.
- Dice per compartiment ≥ 0,40. Valor mesurat: 0,47–0,59. És baix perquè l'envolupant inclou el greix
  intermuscular, que al fantoma separa els músculs (no és una màscara de múscul).
"""

from __future__ import annotations

import dataclasses
from functools import lru_cache

import numpy as np
import pytest

from muscledecode.model.types import SequenceClass
from muscledecode.processing.segmentation import (
    COMPARTIMENTS_CUIXA,
    LLINDAR_REVISIO,
    CompartmentSegmenter,
    SegmentationError,
    plausibilitat_mascara,
    requereix_revisio,
    segmentation_confidence,
)
from tools.synthetic import make_phantom
from tools.synthetic.phantom import default_thigh_muscles

SHAPE = (6, 128, 224)


@lru_cache(maxsize=None)
def _cas(greixosos: bool = False):
    kw = {"muscles": default_thigh_muscles(fraccions={"adductor_major": (0.9, "homogeni"),
                                                      "vast_lateral": (0.9, "homogeni")})} if greixosos else {}
    img, masks, ver = make_phantom(seed=7, shape=SHAPE, **kw)
    return img, masks, ver, CompartmentSegmenter().segment(img, {})


def _veritat(masks, comp, lat):
    out = np.zeros(SHAPE, bool)
    for m in masks.values():
        if m.muscle.compartiment == comp and m.muscle.lateralitat == lat:
            out |= m.data
    return out


@pytest.mark.parametrize("greixosos", [False, True])
def test_cada_muscul_cau_al_seu_compartiment(greixosos):
    _, masks, _, r = _cas(greixosos)
    for k, m in masks.items():
        seg = r.masks[f"cuixa.compartiment_{m.muscle.compartiment}.{m.muscle.lateralitat}"].data
        assert (m.data & seg).sum() / m.data.sum() >= 0.85, k


def test_dice_i_greix_subcutani_fora():
    _, masks, ver, r = _cas()
    tot = np.zeros(SHAPE, bool)
    for lat in "DE":
        for comp in COMPARTIMENTS_CUIXA:
            seg = r.masks[f"cuixa.compartiment_{comp}.{lat}"].data
            v = _veritat(masks, comp, lat)
            assert 2 * (seg & v).sum() / (seg.sum() + v.sum()) >= 0.40, (comp, lat)
            assert not (tot & seg).any(), "els compartiments s'encavalquen"
            tot |= seg
    sub = ver["referencies"]["greix_subcutani"]
    assert (tot & sub).sum() / sub.sum() <= 0.01
    f = ver["referencies"]["femur"]
    assert (tot & f).sum() / f.sum() <= 0.06  # vora de volum parcial de la cortical (mesurat: 4,4 %)


def test_mascares_i_referencies():
    img, _, ver, r = _cas()
    assert len(r.masks) == 6 and r.talls_sense_segmentacio == {}
    for m in r.masks.values():
        assert m.font == "compartiments" and m.revisio_requerida is True and m.confianca is None
        assert m.estat == "ok" and m.muscle.compartiment in COMPARTIMENTS_CUIXA
        assert m.data.dtype == bool and not m.data.flags.writeable and m.geometry is img.geometry
    assert len({m.etiqueta_mascara for m in r.masks.values()}) == 6
    assert set(r.referencies) >= {"femur", "greix_subcutani", "fons", "cos"}
    assert set(r.origen_referencies.values()) == {"automatica"}
    f, fv = r.referencies["femur"], ver["referencies"]["femur"]
    assert 2 * (f & fv).sum() / (f.sum() + fv.sum()) >= 0.9


def test_lateralitat_des_de_l_afi():
    """Amb les columnes invertides i l'afí corregit (mateixa anatomia RAS), el resultat és el mateix:
    D continua sent D. Hi pot haver algun vòxel de diferència per l'arrodoniment dels raigs."""
    img, _, _, r = _cas()
    a = np.array(img.geometry.affine_ras, dtype=float)
    nx = img.data.shape[2]
    a2 = a.copy()
    a2[:3, 3] = a[:3, 3] + a[:3, 0] * (nx - 1)
    a2[:3, 0] = -a[:3, 0]
    img2 = dataclasses.replace(img, data=np.ascontiguousarray(img.data[:, :, ::-1]),
                               geometry=dataclasses.replace(img.geometry, affine_ras=a2))
    r2 = CompartmentSegmenter().segment(img2, {})
    for k, m in r.masks.items():
        assert (r2.masks[k].data[:, :, ::-1] ^ m.data).sum() <= 1e-3 * m.data.sum(), k


def test_tall_sense_cuixes_queda_anotat():
    img, _, _, _ = _cas()
    d = np.array(img.data, copy=True)
    d[0] = 0.0
    r = CompartmentSegmenter().segment(dataclasses.replace(img, data=d), {})
    assert r.talls_sense_segmentacio == {0: "SENSE_COS"}
    assert not any(m.data[0].any() for m in r.masks.values())


@pytest.mark.parametrize("seq", [SequenceClass.STIR, SequenceClass.DIXON_FF])
def test_compartiments_nomes_t1(seq):
    img, _, _, _ = _cas()
    altre = dataclasses.replace(img, series=dataclasses.replace(img.series, sequence=seq))
    with pytest.raises(SegmentationError) as e:
        CompartmentSegmenter().segment(altre, {})
    assert e.value.codi == "SEQUENCIA_NO_T1"


def test_errors():
    img, _, _, _ = _cas()
    with pytest.raises(SegmentationError) as e:
        CompartmentSegmenter().segment(dataclasses.replace(
            img, series=dataclasses.replace(img.series, estacio_estimada="cama")), {})
    assert e.value.codi == "ESTACIO_NO_SUPORTADA"
    with pytest.raises(SegmentationError) as e:
        CompartmentSegmenter().segment(dataclasses.replace(img, data=np.zeros(SHAPE, np.float32)), {})
    assert e.value.codi == "SENSE_COMPARTIMENTS"


# ---- segmentation_confidence --------------------------------------------------------------

def _plecs(mask, n=5, soroll=0.0, seed=0):
    rng = np.random.default_rng(seed)
    base = np.where(mask, 0.95, 0.02)
    return [np.clip(base + rng.normal(0, soroll, mask.shape), 0, 1) for _ in range(n)]


def test_confianca_alta_amb_plecs_coincidents():
    _, masks, _, _ = _cas()
    m = next(iter(masks.values())).data
    conf, dice = segmentation_confidence(_plecs(m), m, plausibilitat_mascara(m))
    assert dice == pytest.approx(1.0) and conf >= 0.9 and not requereix_revisio(conf)


def test_confianca_baixa_si_els_plecs_discrepen():
    _, masks, _, _ = _cas()
    m = next(iter(masks.values())).data
    plecs = _plecs(m)
    plecs[1:] = [np.roll(p, 6 * (k + 1), axis=2) for k, p in enumerate(plecs[1:])]
    conf, dice = segmentation_confidence(plecs, m, {})
    assert dice < 0.7 and conf == pytest.approx(min(dice, conf)) and requereix_revisio(conf)


def test_la_plausibilitat_pot_baixar_la_confianca_i_els_none_no_compten():
    _, masks, _, _ = _cas()
    m = next(iter(masks.values())).data
    conf, _ = segmentation_confidence(_plecs(m), m, {"ratio_DE": 0.5, "volum_relatiu_os": None})
    assert conf == pytest.approx(0.5) and conf < LLINDAR_REVISIO


def test_plausibilitat_mascara():
    m = np.zeros((4, 20, 20), bool)
    m[1:3, 2:8, 2:8] = True
    p = plausibilitat_mascara(m, contralateral=m[:, :, ::-1])
    assert p == {"connectivitat": 1.0, "ratio_DE": 1.0, "volum_relatiu_os": None}
    m2 = m.copy()
    m2[1:3, 14:17, 14:17] = True  # segon bloc separat
    p2 = plausibilitat_mascara(m2, contralateral=m)
    assert p2["connectivitat"] == pytest.approx(72 / 90) and p2["ratio_DE"] == pytest.approx(72 / 90)
    assert plausibilitat_mascara(np.zeros_like(m))["connectivitat"] is None


@pytest.mark.parametrize("plecs,mask,plaus", [
    ([np.zeros((2, 3, 3))], np.zeros((2, 3, 3), bool), {}),
    ([np.zeros((2, 3, 3)), np.zeros((2, 3, 4))], np.zeros((2, 3, 3), bool), {}),
    ([np.full((2, 3, 3), 1.2)] * 2, np.zeros((2, 3, 3), bool), {}),
    ([np.zeros((2, 3, 3))] * 2, np.zeros((2, 3, 3), int), {}),
    ([np.zeros((2, 3, 3))] * 2, np.ones((2, 3, 3), bool), {"x": 1.5}),
])
def test_confianca_entrades_invalides(plecs, mask, plaus):
    with pytest.raises(ValueError):
        segmentation_confidence(plecs, mask, plaus)


def test_mascara_buida_te_confianca_zero():
    m = np.zeros((2, 3, 3), bool)
    assert segmentation_confidence([np.zeros(m.shape)] * 2, m, {}) == (0.0, 1.0)
    assert requereix_revisio(None)
