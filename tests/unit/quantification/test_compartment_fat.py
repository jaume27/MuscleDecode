"""JA-13 · Referències, omissions i ajust T1 conjunt sobre compartiments sintètics."""
import json
from dataclasses import replace
from importlib import import_module

import numpy as np
import pytest

from muscledecode.model.types import Estat, MotiuNoAvaluable, MuscleId, SequenceClass
from muscledecode.processing.preproc import relative_intensity_t1_detallat
from muscledecode.processing.quantification.compartment_fat import greix_t1_compartiments
from muscledecode.processing.segmentation import CompartmentSegmenter, SegmentationResult
from r3_quant_helpers import mascara, volum
from tools.synthetic import make_phantom

t1 = import_module("muscledecode.processing.quantification.fat_t1")
D, E = "cuixa.compartiment_anterior.D", "cuixa.compartiment_anterior.E"


def cas(nivells=(0, 20, 50, 80)):
    """Cent píxels per costat i tall. Fons 10, teixit fosc 40, brillant 110."""
    data = np.full((len(nivells), 12, 20), 10.0, dtype=np.float32)
    data[:, 1] = 110
    refs = {nom: np.broadcast_to(np.arange(12)[None, :, None] == j, data.shape).copy()
            for j, nom in enumerate(("fons", "greix_subcutani"))}
    masks = {}
    for costat, x in [("D", 0), ("E", 10)]:
        m = np.zeros_like(data, dtype=bool)
        m[:, 2:, x:x + 10] = True
        for k, n in enumerate(nivells):
            data[k][m[k]] = np.where(np.arange(100) < n, 110, 40)
        mid = MuscleId("cuixa", "compartiment_anterior", costat, "anterior")
        masks[mid.id_regio] = replace(mascara(m), muscle=mid, font="compartiments",
                                      revisio_requerida=True, confianca=None)
    return volum(data), SegmentationResult(masks, refs)


def calcula(img, seg, **kw):
    return greix_t1_compartiments(img, seg, **{"exclusions_qc": {}, **kw})


def test_nivells_coneguts_i_zero_mesurat():
    img, seg = cas()
    d, e = calcula(img, seg).values()
    for r in (d, e):
        m = r.fraccio_area_greix_t1
        assert m.estat is Estat.AVALUABLE and m.unitat == "%" and m.valor == pytest.approx(37.5)
        assert r.percentatge_per_tall == {0: 0, 1: 20, 2: 50, 3: 80}
        assert r.talls_valids == (0, 1, 2, 3) and r.cobertura == 1
        assert m.parametres["gmm"]["n_regions"] == 2 and m.parametres["gmm"]["ancorat"]
        assert m.parametres["n_voxels_aptes"] == 400
        assert "intermuscular" in m.parametres["limitacio"]
        json.dumps(m.to_dict(), allow_nan=False)


def test_control_sense_greix():
    img, seg = cas((0, 0, 0))
    for r in calcula(img, seg).values():
        assert r.fraccio_area_greix_t1.valor == 0.0


def test_focus_pendents_no_canvien_la_fraccio_ni_criden_el_recompte(monkeypatch):
    img, seg = cas()
    rel, _ = relative_intensity_t1_detallat(img, seg.referencies)
    original = t1.fat_t1_tots(rel, seg.masks, focus_min_mm2=2.0)
    monkeypatch.setattr(t1, "_focus", lambda *a: pytest.fail("no es poden calcular focus sense Q2"))
    sense = t1.fat_t1_tots(rel, seg.masks, focus_min_mm2="pendent")
    for rid, r in sense.items():
        assert r.mesures["fraccio_area_greix_t1"] == original[rid].mesures["fraccio_area_greix_t1"]
        for nom in ("n_focus", "focus_max_mm2"):
            assert r.mesures[nom].valor is None
            assert r.mesures[nom].motiu_codi is MotiuNoAvaluable.LLINDAR_NO_CALIBRAT


@pytest.mark.parametrize("ref,codi", [("fons", "SENSE_FONS"), ("greix_subcutani", "SENSE_GREIX_SUBCUTANI")])
def test_referencia_absent_no_es_zero(ref, codi):
    img, seg = cas()
    del seg.referencies[ref]
    r = calcula(img, seg)[D]
    assert r.cobertura == 0 and not r.talls_valids
    assert r.fraccio_area_greix_t1.valor is None
    assert set(r.omissions.values()) == {codi}
    assert r.fraccio_area_greix_t1.motiu == codi
    assert r.fraccio_area_greix_t1.motiu_codi is MotiuNoAvaluable.VALORS_NO_FINITS
    assert set(r.percentatge_per_tall.values()) == {None}


def test_qc_abans_de_referencies_i_gmm_i_mitjana_ponderada():
    img, seg = cas()
    excl = np.zeros_like(img.data, bool)
    excl[0, 0] = True  # deixa el tall sense fons
    excl[1, 7:, :10] = True  # només queden 50 píxels drets, 20 de brillants
    excl[2, 2:, :10] = True  # sense dreta al tall 2
    r = calcula(img, seg, exclusions_qc={"material": excl}, exclusions_per_regio={E: {3: "truncament"}})
    assert r[D].omissions == {0: "SENSE_FONS", 2: "EXCLUSIO_QC"}
    assert r[E].omissions == {0: "SENSE_FONS", 3: "truncament"}
    assert r[D].voxels_per_tall == {0: 0, 1: 50, 2: 0, 3: 100}
    assert r[D].percentatge_per_tall == {0: None, 1: 40, 2: None, 3: 80}
    assert r[D].fraccio_area_greix_t1.valor == pytest.approx(100 * 100 / 150)
    assert r[E].fraccio_area_greix_t1.valor == pytest.approx(35)
    assert r[D].cobertura == r[E].cobertura == 0.5


def test_contrast_invalid_i_senyal_no_finit():
    img, seg = cas()
    data = img.data.copy()
    data[0, 1] = 10
    data[1, 2:, :10] = np.nan
    data[2, 2, 0] = np.inf
    r = calcula(replace(img, data=data), seg)[D]
    assert r.omissions == {0: "CONTRAST_INVALID", 1: "VALORS_NO_FINITS"}
    assert r.voxels_per_tall[2] == 99 and r.cobertura == 0.5
    assert r.fraccio_area_greix_t1.valor == pytest.approx(100 * 129 / 199)


def test_qc_exclou_tot_un_costat_sense_contaminar_l_altre():
    img, seg = cas()
    r = calcula(img, seg, exclusions_qc={"material": seg.masks[D].data})
    assert r[D].fraccio_area_greix_t1.motiu_codi is MotiuNoAvaluable.QC_ARTEFACTE
    assert r[D].fraccio_area_greix_t1.motiu == "EXCLUSIO_QC"
    assert r[E].fraccio_area_greix_t1.valor == pytest.approx(37.5)


def test_pocs_voxels_no_participen_en_ajust_conjunt():
    img, seg = cas()
    excl = seg.masks[D].data.copy()
    excl[0, 2, :3] = False
    r = calcula(img, seg, exclusions_qc={"material": excl})
    assert r[D].fraccio_area_greix_t1.motiu_codi is MotiuNoAvaluable.MASCARA_INSUFICIENT
    assert r[D].fraccio_area_greix_t1.valor is None and not r[D].talls_valids
    assert r[E].fraccio_area_greix_t1.parametres["gmm"]["n_regions"] == 1


def test_sense_convergencia_no_es_publica_cap_percentatge(monkeypatch):
    original = t1.ajusta_gmm1d

    def limita(x, k, **kw):
        if k == 2:
            kw["max_iter"] = 1
        return original(x, k, **kw)

    monkeypatch.setattr(t1, "ajusta_gmm1d", limita)
    for r in calcula(*cas()).values():
        assert set(r.omissions.values()) == {"GMM_NO_CONVERGENT"}
        assert r.fraccio_area_greix_t1.valor is None and r.cobertura == 0


def test_contracte_po9_interval_omissions_i_geometria():
    img, seg = cas()
    seg.interval = (1, 2)
    seg.omissions = {D: {1: "COSTAT_ABSENT"}}
    seg.geometry = img.geometry
    r = calcula(img, seg)
    assert r[D].percentatge_per_tall == {1: None, 2: 50}
    assert r[D].omissions == {1: "COSTAT_ABSENT"} and r[D].cobertura == 0.5
    assert r[E].percentatge_per_tall == {1: 20, 2: 50}
    aff = img.geometry.affine_ras.copy()
    aff[2, 3] += 5
    seg.geometry = replace(img.geometry, affine_ras=aff)
    with pytest.raises(ValueError, match="geometries"):
        calcula(img, seg)


def test_rebutja_musculs_solapaments_i_entrades_incompatibles():
    img, seg = cas()
    with pytest.raises(ValueError, match="T1"):
        calcula(replace(img, series=replace(img.series, sequence=SequenceClass.STIR)), seg)
    with pytest.raises(ValueError, match="booleana"):
        calcula(img, seg, exclusions_qc={"malament": np.zeros((2, 2), bool)})
    with pytest.raises(ValueError, match="desconeguda"):
        calcula(img, seg, exclusions_per_regio={"altre": {0: "truncament"}})
    seg.masks[D] = replace(seg.masks[D], data=seg.masks[E].data)
    with pytest.raises(ValueError, match="solapen"):
        calcula(img, seg)
    seg.masks[D] = mascara(seg.masks[E].data)
    with pytest.raises(ValueError, match="identificador"):
        calcula(img, seg)


def test_sis_compartiments_r2_sense_mutacions():
    img, _, _ = make_phantom(seed=7, shape=(6, 128, 224))
    seg = CompartmentSegmenter().segment(img, {})
    abans = img.data.copy()
    masks = {rid: m.data.copy() for rid, m in seg.masks.items()}
    resultats = calcula(img, seg)
    assert len(resultats) == 6
    for rid, r in resultats.items():
        assert r.id_regio == rid and 0 <= r.fraccio_area_greix_t1.valor <= 100
        assert r.cobertura == 1
        np.testing.assert_array_equal(masks[rid], seg.masks[rid].data)
    np.testing.assert_array_equal(abans, img.data)
