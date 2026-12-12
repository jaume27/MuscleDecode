"""JA-15 · Proves de C2 amb contorns, referències i correccions sintètiques."""
from dataclasses import replace

import numpy as np
import pytest

from muscledecode.model.compartments import COMPARTMENT_REGION_IDS, CompartmentResult
from muscledecode.model.types import MuscleId
from muscledecode.model.validate_compartments import validate_compartment_result
from muscledecode.processing.quantification.resultat_c2 import ConfiguracioC2, calcula_c2
from muscledecode.processing.segmentation import CompartmentSegmenter, SegmentationResult
from r3_quant_helpers import mascara, volum
from tools.synthetic import make_phantom

D, E = COMPARTMENT_REGION_IDS[:2]
CONFIG = ConfiguracioC2(volum_permes=True, unions_estimades=())


def cas():
    data = np.full((5, 12, 20), 10, np.float32)
    data[:, 1] = 110
    refs = {nom: np.broadcast_to(np.arange(12)[None, :, None] == j, data.shape).copy()
            for j, nom in enumerate(("fons", "greix_subcutani"))}
    masks = {}
    for costat, x, n in (("D", 0, 30), ("E", 10, 20)):
        m = np.zeros_like(data, bool)
        m[:, 2:, x:x + 10] = True
        data[m] = np.tile(np.where(np.arange(100) < n, 110, 40), 5)
        mid = MuscleId("cuixa", "compartiment_anterior", costat, "anterior")
        masks[mid.id_regio] = replace(mascara(m), muscle=mid, font="compartiments",
                                      confianca=None, revisio_requerida=True)
    return volum(data), SegmentationResult(masks, refs)


def calcula(img, seg, **kw):
    opcions = dict(interval=(1, 3), versio_contorns=1, config=CONFIG, exclusions_qc={})
    out = calcula_c2(img, seg, **{**opcions, **kw})
    validate_compartment_result(out.c2.to_dict())
    assert CompartmentResult.from_json(out.c2.to_json()).to_dict() == out.c2.to_dict()
    return out


def test_c2_sis_regions_i_sis_comparacions_amb_indexs_absoluts():
    r = calcula(*cas())
    assert len(r.c2.regions) == len(r.c2.comparacions) == 6
    d = r.c2.region(D)
    assert d.versio_contorns == 1 and d.talls_seleccionats == d.talls_valids == (1, 2, 3)
    assert [a.valor for a in d.arees_per_tall] == [100, 100, 100]
    assert d.mesures["area_mitjana"].valor == d.mesures["area_maxima"].valor == 100
    assert d.mesures["tall_area_maxima"].valor == 1
    assert d.mesures["volum_interval"].valor == 1.5
    assert d.mesures["greix_t1"].valor == pytest.approx(30)
    assert d.mesures["greix_t1"].cobertura.fora_interval == (0, 4)
    assert r.c2.comparison("anterior", "greix_t1").valor == pytest.approx(10)
    assert r.c2.comparison("anterior", "volum_interval").valor == 0
    assert r.greix[D].fraccio_area_greix_t1.parametres["gmm"]["n_voxels"] == 600
    assert r.c2.region(COMPARTMENT_REGION_IDS[-1]).mesures["greix_t1"].motiu == "SENSE_CONTORN"


def test_recalcul_nou_ajust_per_a_totes_les_regions_i_equivalencia_exacta():
    img, _, _ = make_phantom(seed=7, shape=(6, 128, 224))
    seg = CompartmentSegmenter().segment(img, {})
    original = calcula(img, seg)
    abans = original.c2.to_json()
    nou = seg.masks[D].data.copy()
    nou[2] = False
    nou.flags.writeable = False
    corregida = replace(seg, masks={**seg.masks, D: replace(seg.masks[D], data=nou)})
    corregida.versio = 2
    r = calcula(img, corregida, versio_contorns=2)
    independent = CompartmentSegmenter().segment(img, {})
    independent.masks[D] = replace(independent.masks[D], data=nou.copy())
    independent.versio = 2
    fresc = calcula(img, independent, versio_contorns=2)
    assert r.c2.to_json() == fresc.c2.to_json()
    assert original.c2.to_json() == abans and seg.masks[D].data[2].any()
    assert r.c2.region(D).mesures["volum_interval"].valor is None
    assert r.c2.comparison("anterior", "volum_interval").valor is None
    assert r.c2.comparison("anterior", "greix_t1").talls_valids == (1, 3)
    for rid in COMPARTMENT_REGION_IDS:
        assert r.c2.region(rid).versio_contorns == 2
        g = r.greix[rid]
        assert g.percentatge_per_tall == fresc.greix[rid].percentatge_per_tall
        assert g.fraccio_area_greix_t1.parametres["gmm"]["n_voxels"] < (
            original.greix[rid].fraccio_area_greix_t1.parametres["gmm"]["n_voxels"])


def test_costat_eliminat_no_reutilitza_resultats():
    img, seg = cas()
    assert calcula(img, seg).c2.comparison("anterior", "greix_t1").valor is not None
    del seg.masks[E]
    seg.versio = 2
    r = calcula(img, seg, versio_contorns=2)
    assert r.c2.region(D).mesures["volum_interval"].valor == 1.5
    assert all(m.valor is None and m.motiu for m in r.c2.region(E).mesures.values())
    assert all(c.valor is None and c.motiu for c in r.c2.comparacions)
    assert E not in r.greix and E not in r.morfometria


def test_separa_absencies_qc_i_referencies():
    img, seg = cas()
    seg.referencies["fons"][2] = False
    r = calcula(img, seg, exclusions_per_regio={D: {1: "truncament"}})
    d, e = (r.c2.region(rid) for rid in (D, E))
    assert d.arees_per_tall[0].motiu == "EXCLUSIO_QC"
    assert d.mesures["area_mitjana"].talls_valids == (2, 3)
    assert d.mesures["greix_t1"].talls_valids == (3,)
    assert d.mesures["greix_t1"].cobertura.exclusio_qc == (1,)
    assert d.mesures["greix_t1"].cobertura.sense_referencies == (2,)
    assert e.mesures["volum_interval"].valor == 1.5
    assert r.c2.comparison("anterior", "volum_interval").talls_valids == (2, 3)
    assert r.c2.comparison("anterior", "greix_t1").talls_valids == (3,)
    del seg.referencies["fons"]
    sense = calcula(img, seg).c2
    assert sense.region(E).mesures["greix_t1"].motiu == "SENSE_REFERENCIES"
    assert sense.comparison("anterior", "greix_t1").valor is None
    assert sense.comparison("anterior", "volum_interval").valor == 0


def test_omissions_po9_i_interval_fora_de_c1():
    img, seg = cas()
    seg.interval = (1, 3)
    seg.omissions = {D: {2: "COSTAT_ABSENT"}}
    r = calcula(img, seg)
    assert r.c2.region(D).talls_valids == (1, 3)
    assert r.c2.region(D).mesures["greix_t1"].cobertura.sense_contorn == (2,)
    with pytest.raises(ValueError, match="interval"):
        calcula(img, seg, interval=(0, 2))


def test_matriu_po12_i_qc_incomplet():
    img, seg = cas()
    qc = {rid: {nom: {"efecte": "cap"} for nom in
                ("area_tall", "area_resum", "volum_interval", "greix_t1", "asimetria")} for rid in (D, E)}
    for nom in ("volum_interval", "greix_t1", "asimetria"):
        qc[D][nom] = {"efecte": "bloqueja", "incidencies": ["truncament"]}
    r = calcula(img, seg, efectes_qc=qc)
    assert r.c2.region(D).mesures["volum_interval"].valor is None
    assert r.c2.region(D).mesures["greix_t1"].motiu == "EXCLUSIO_QC"
    assert r.c2.region(D).mesures["area_mitjana"].valor == 100
    assert r.greix[E].fraccio_area_greix_t1.parametres["gmm"]["n_regions"] == 1
    assert r.c2.comparison("anterior", "greix_t1").valor is None
    del qc[E]
    with pytest.raises(ValueError, match="QC incomplet"):
        calcula(img, seg, efectes_qc=qc)


def test_canvi_configuracio_i_versio_erronia():
    img, seg = cas()
    original = calcula(img, seg)
    altre = calcula(img, seg, config=replace(CONFIG, unions_estimades=(2,)))
    assert altre.c2.proveniencia.hash_configuracio != original.c2.proveniencia.hash_configuracio
    assert altre.c2.comparison("anterior", "volum_interval").valor is None
    assert altre.c2.comparison("anterior", "greix_t1").valor == pytest.approx(10)
    seg.versio = 3
    with pytest.raises(ValueError, match="versió"):
        calcula(img, seg, versio_contorns=2)


def test_truncament_parcial_sense_talls_identificats_i_amb_exclusio():
    img, seg = cas()
    qc = {rid: {nom: {"efecte": "cap"} for nom in
                ("area_tall", "area_resum", "volum_interval", "greix_t1", "asimetria")} for rid in (D, E)}
    for nom in ("area_tall", "area_resum", "greix_t1"):
        qc[D][nom] = {"efecte": "parcial", "incidencies": ["truncament"]}
    r = calcula(img, seg, efectes_qc=qc)
    assert r.c2.region(D).mesures["area_mitjana"].valor is None
    assert r.c2.region(D).mesures["greix_t1"].valor is None
    assert r.c2.region(E).mesures["area_mitjana"].valor == 100
    r = calcula(img, seg, efectes_qc=qc, exclusions_per_regio={D: {1: "truncament"}})
    assert r.c2.region(D).mesures["area_mitjana"].talls_valids == (2, 3)


def test_mask_qc_senyal_no_modifica_area_i_zero_real():
    img, seg = cas()
    excl = (img.data == 110) & seg.masks[D].data
    r = calcula(img, seg, exclusions_qc={"buits_material": excl})
    assert r.c2.region(D).mesures["greix_t1"].valor == 0
    assert r.c2.region(D).mesures["area_mitjana"].valor == 100
    assert r.greix[D].voxels_per_tall == {1: 70, 2: 70, 3: 70}
    assert r.c2.comparison("anterior", "greix_t1").valor == pytest.approx(-20)
    assert "prova" not in r.c2.to_json()


def test_caps_contorns_i_estat_no_identificable():
    img, seg = cas()
    seg.masks[D] = replace(seg.masks[D], estat="no_identificable")
    r = calcula(img, seg)
    assert not r.c2.region(D).talls_valids
    assert r.c2.region(D).mesures["greix_t1"].motiu == "SENSE_CONTORN"
    seg.masks.clear()
    r = calcula(img, seg)
    assert len(r.c2.regions) == 6 and all(not reg.talls_valids for reg in r.c2.regions)
    assert all(c.valor is None for c in r.c2.comparacions)
