"""PO-15: cada estació admet les seves regions o diu que no té suport; el pla B de cuixa no segmenta
talls de cama ni de pelvis."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from r2_estacions_sintetiques import volum

from muscledecode.model.types import MuscleId, MuscleMask, SequenceClass
from muscledecode.processing.segmentation import (
    CompartmentSegmenter,
    ExpertImportSegmenter,
    SegmentationError,
    suport_estacio,
)


def test_suport_per_estacio():
    c = suport_estacio("cuixa")
    assert c.contorns_experts and c.automatic == "CompartmentSegmenter" and len(c.regions_automatiques) == 6
    for est in ("cama", "pelvis", "peu"):
        s = suport_estacio(est)
        assert s.contorns_experts and s.automatic is None and s.regions_automatiques == ()
        assert s.motiu.startswith("SENSE_SUPORT_AUTOMATIC")
    for est in (None, "coll"):
        s = suport_estacio(est)
        assert not s.contorns_experts and s.motiu.startswith("ESTACIO_DESCONEGUDA")


@pytest.mark.parametrize("estacio", [None, "cuixa"])
def test_el_pla_b_ometi_els_talls_de_cama_i_pelvis(estacio):
    v, etiq = volum(["pelvis"] * 2 + ["cuixa"] * 4 + ["cama"] * 3)
    v = dataclasses.replace(v, series=dataclasses.replace(v.series, estacio_estimada=estacio))
    r = CompartmentSegmenter().segment(v, {})
    incompat = {k for k, e in enumerate(etiq) if e != "cuixa"}
    for lat in "DE":
        om = r.omissions_costat(lat)
        assert {k for k, m in om.items() if m == "ESTACIO_INCOMPATIBLE"} == incompat
    for k in range(len(etiq)):
        segmentat = any(m.data[k].any() for m in r.masks.values())
        assert segmentat == (k not in incompat), k
    assert {r.talls_sense_segmentacio[k] for k in incompat} == {"ESTACIO_INCOMPATIBLE"}


def test_estacio_declarada_no_suportada_es_rebutja():
    v, _ = volum(["cama"] * 3)
    v = dataclasses.replace(v, series=dataclasses.replace(v.series, estacio_estimada="cama"))
    with pytest.raises(SegmentationError) as e:
        CompartmentSegmenter().segment(v, {})
    assert e.value.codi == "ESTACIO_NO_SUPORTADA"


def test_la_cama_admet_contorns_experts():
    v, _ = volum(["cama"] * 3)
    a = np.asarray(v.geometry.affine_ras)
    x = a[0, 0] * np.arange(v.data.shape[2]) + a[0, 3]
    anot = {}
    for lat, costat in (("D", x > 0), ("E", x < 0)):
        d = np.zeros(v.data.shape, bool)
        d[:, 50:60] = costat[None, :]
        d &= np.asarray(v.data) > 200
        anot[f"cama.tibial_anterior.{lat}"] = MuscleMask(
            muscle=MuscleId("cama", "tibial_anterior", lat, None), data=d, geometry=v.geometry, font="expert",
            etiqueta_mascara=1 if lat == "D" else 2, estat="ok", confianca=None, dice_plecs=None,
            revisio_requerida=False, sequencia_base=SequenceClass.T1)
    r = ExpertImportSegmenter().segment(v, {"anotacions": anot})
    assert set(r.masks) == {"cama.tibial_anterior.D", "cama.tibial_anterior.E"}
