"""PO-14: adaptador local per a un model preentrenat (sense cap model real) i comparació per múscul
amb una referència. No es dedueixen músculs dels compartiments."""

from __future__ import annotations

import dataclasses
import socket
from functools import lru_cache

import numpy as np
import pytest

from muscledecode.processing.segmentation import (
    CompartmentSegmenter,
    ExpertImportSegmenter,
    LabelMapSegmenter,
    SegmentationError,
    compara_mascares,
)
from tools.synthetic import make_phantom

META = {"nom": "model_fals", "versio": "0.0", "llicencia": "cap (prova)", "hash_pesos": "sha256:0"}


@lru_cache(maxsize=1)
def _cas():
    img, masks, _ = make_phantom(seed=3, shape=(6, 128, 224))
    taula = {n + 1: rid for n, rid in enumerate(sorted(masks))}
    lab = np.zeros(img.data.shape, np.int16)
    for et, rid in taula.items():
        lab[np.asarray(masks[rid].data)] = et
    return img, masks, taula, lab


def _model(lab):
    def inferencia(data, geometry):
        return lab.copy()
    return inferencia


@pytest.fixture
def sense_xarxa(monkeypatch):
    def prohibit(*a, **k):
        raise AssertionError("intent de connexió de xarxa")
    monkeypatch.setattr(socket, "socket", prohibit)
    monkeypatch.setattr(socket, "create_connection", prohibit)


def test_inferencia_local_sense_xarxa_i_sortida_muscle_mask(sense_xarxa):
    img, masks, taula, lab = _cas()
    r = LabelMapSegmenter(_model(lab), taula, META).segment(img, {})
    assert set(r.masks) == set(masks)
    for rid, m in r.masks.items():
        assert m.font == "preentrenat" and m.revisio_requerida and m.confianca is None
        assert np.array_equal(m.data, np.asarray(masks[rid].data)) and not m.data.flags.writeable
    assert r.traca == ("preentrenat(nom=model_fals, versio=0.0, llicencia=cap (prova), hash_pesos=sha256:0)",)
    assert r.geometry is img.geometry and {"greix_subcutani", "fons", "cos"} <= set(r.referencies)
    c = compara_mascares(r.masks, masks)
    assert c["intercanvis_lateralitat"] == [] and c["nomes_predites"] == c["nomes_referencia"] == []
    assert all(v["dice"] == 1.0 and v["hd95_mm"] == 0.0 for v in c["regions"].values())


def test_taula_girada_es_detecta_per_l_afi():
    img, _, taula, lab = _cas()
    girada = {et: rid[:-1] + ("E" if rid.endswith("D") else "D") for et, rid in taula.items()}
    with pytest.raises(SegmentationError) as e:
        LabelMapSegmenter(_model(lab), girada, META).segment(img, {})
    assert e.value.codi == "LATERALITAT_INCONSISTENT"


@pytest.mark.parametrize("taula,meta,codi", [
    ({1: "cuixa.sartori.D"}, {**META, "hash_pesos": ""}, "METADADES_MODEL"),
    ({1: "cuixa.compartiment_anterior.D"}, META, "TAULA_ETIQUETES"),
    ({1: "cuixa.musc_inventat.D"}, META, "TAULA_ETIQUETES"),
    ({1: "cuixa.sartori.D", 2: "cuixa.sartori.D"}, META, "TAULA_ETIQUETES"),
    ({0: "cuixa.sartori.D"}, META, "TAULA_ETIQUETES"),
])
def test_contracte_del_model(taula, meta, codi):
    with pytest.raises(SegmentationError) as e:
        LabelMapSegmenter(lambda d, g: np.zeros(d.shape, int), taula, meta)
    assert e.value.codi == codi


def test_sortida_del_model_invalida():
    img, _, taula, lab = _cas()
    for dolenta in (lab.astype(float), lab[:-1], np.where(lab > 0, 99, 0).astype(np.int16)):
        with pytest.raises(SegmentationError) as e:
            LabelMapSegmenter(_model(dolenta), taula, META).segment(img, {})
        assert e.value.codi == "SORTIDA_MODEL"


def test_comparacio_amb_desplacament_i_intercanvi():
    img, masks, _, _ = _cas()
    rid = "cuixa.sartori.D"
    mogut = {rid: dataclasses.replace(masks[rid], data=np.roll(np.asarray(masks[rid].data), 3, axis=2))}
    c = compara_mascares(mogut, masks)
    v = c["regions"][rid]
    assert v["desplacament_centre_mm"] == pytest.approx(3.0, abs=0.05)
    assert 2.5 <= v["hd95_mm"] <= 3.5 and 0 < v["dice"] < 1 and not v["lateralitat_intercanviada"]
    assert c["nomes_referencia"] == sorted(set(masks) - {rid})
    girat = {rid: dataclasses.replace(masks[rid], data=np.asarray(masks["cuixa.sartori.E"].data))}
    assert compara_mascares(girat, masks)["intercanvis_lateralitat"] == [rid]


def test_no_es_dedueixen_musculs_dels_compartiments():
    img, _, _, _ = _cas()
    r = CompartmentSegmenter().segment(img, {})
    with pytest.raises(SegmentationError) as e:
        ExpertImportSegmenter().segment(img, {"anotacions": r.masks})
    assert e.value.codi == "FONT_NO_EXPERTA"
