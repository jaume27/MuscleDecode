"""JA-14 · Comparació bilateral a partir dels resultats reals de JA-12 i JA-13."""
import json
from dataclasses import replace

import numpy as np
import pytest

from muscledecode.model.types import Estat, MuscleId
from muscledecode.processing.quantification.asymmetry import asimetria_compartiment
from muscledecode.processing.quantification.compartment_fat import greix_t1_compartiments
from muscledecode.processing.quantification.compartments import morfometria_compartiment
from muscledecode.processing.segmentation import COMPARTIMENTS_CUIXA, CompartmentSegmenter, SegmentationResult
from tools.synthetic import make_phantom
from r3_quant_helpers import mascara, volum

D, E = "cuixa.compartiment_anterior.D", "cuixa.compartiment_anterior.E"
AI, DELTA = "index_asimetria_volum", "delta_greix_pp"


def cas(d=((1200, 30),) * 2, e=((800, 20),) * 2, *, unions=(), bloqueig=False, exclusions=None):
    """Cada tall i costat es defineix amb (àrea en mm², percentatge brillant). Pas de 5 mm."""
    data = np.full((len(d), 32, 80), 10.0, dtype=np.float32)
    data[:, 1] = 110
    refs = {nom: np.broadcast_to(np.arange(32)[None, :, None] == j, data.shape)
            for j, nom in enumerate(("fons", "greix_subcutani"))}
    masks = {}
    for costat, files, x in (("D", d, 0), ("E", e, 40)):
        m = np.zeros_like(data, dtype=bool)
        for k, (area, percentatge) in enumerate(files):
            m[k, 2:, x:x + 40] = np.arange(1200).reshape(30, 40) < area
            data[k][m[k]] = np.where(np.arange(area) < area * percentatge / 100, 110, 40)
        mid = MuscleId("cuixa", "compartiment_anterior", costat, "anterior")
        masks[mid.id_regio] = replace(mascara(m), muscle=mid, font="compartiments",
                                      revisio_requerida=True, confianca=None)
    morfo = {rid: morfometria_compartiment(m, 0, len(d) - 1, unions_estimades=unions,
                                           volum_permes=not bloqueig) for rid, m in masks.items()}
    greix = greix_t1_compartiments(volum(data), SegmentationResult(masks, refs),
                                  exclusions_qc={}, exclusions_per_regio=exclusions)
    return morfo, greix


def compara(morfo, greix):
    resultat = asimetria_compartiment("anterior", morfo, greix)
    for m in resultat.values():
        json.dumps(m.to_dict(), allow_nan=False)
        assert m.incertesa is None and "rellevant" not in m.parametres
        if m.estat is Estat.NO_AVALUABLE:
            assert m.valor is None and m.motiu and m.parametres["talls_emprats"] == []
    return resultat[AI], resultat[DELTA]


@pytest.mark.parametrize("signe", [1, -1])
def test_exemple_pla_i_inversio_de_costats(signe):
    d, e = ((1200, 30),) * 2, ((800, 20),) * 2
    if signe == -1:
        d, e = e, d
    ai, delta = compara(*cas(d, e))
    assert ai.valor == pytest.approx(signe * 40) and ai.unitat == "%"
    assert delta.valor == pytest.approx(signe * 10) and delta.unitat == "pp"
    assert ai.parametres["valor_d"] == (12 if signe == 1 else 8)
    for m in (ai, delta):
        assert m.parametres["parella"] == [D, E]
        assert m.parametres["talls_emprats"] == [0, 1]


def test_zero_mesurat_es_conserva():
    ai, delta = compara(*cas(((800, 0),) * 2, ((800, 0),) * 2))
    assert ai.valor == delta.valor == 0


def test_recalcula_interseccio_i_pondera_per_voxels_de_cada_costat():
    morfo, greix = cas(((100, 100), (100, 20), (300, 80), (0, 0)),
                       ((0, 0), (200, 30), (200, 50), (1000, 10)))
    ai, delta = compara(morfo, greix)
    assert ai.parametres["talls_valids_d"] == [0, 1, 2]
    assert ai.parametres["talls_valids_e"] == [1, 2, 3]
    assert ai.parametres["talls_emprats"] == delta.parametres["talls_emprats"] == [1, 2]
    assert ai.valor == 0 and ai.parametres["valor_d"] == 2
    assert delta.valor == pytest.approx(65 - 40)
    assert delta.parametres["n_voxels_d"] == delta.parametres["n_voxels_e"] == 400
    assert morfo[D].volum.valor is None and greix[D].fraccio_area_greix_t1.valor == pytest.approx(72)


def test_exclusio_de_greix_independent_del_volum():
    ai, delta = compara(*cas(exclusions={E: {0: "SENSE_FONS"}}))
    assert ai.parametres["talls_emprats"] == [0, 1]
    assert delta.parametres["talls_emprats"] == [1]
    assert delta.valor == pytest.approx(10)
    ai, delta = compara(*cas(exclusions={D: {0: "SENSE_FONS", 1: "SENSE_FONS"}}))
    assert ai.valor == 40 and delta.valor is None and "SENSE_FONS" in delta.motiu


@pytest.mark.parametrize("opcions", [{"unions": (1,)}, {"bloqueig": True}])
def test_respecta_bloqueig_de_volum(opcions):
    ai, delta = compara(*cas(**opcions))
    assert ai.valor is None and delta.valor == pytest.approx(10)


def test_buit_central_impedeix_sumar_fragments():
    ai, delta = compara(*cas(((1200, 30), (0, 0), (1200, 30)), ((800, 20),) * 3))
    assert ai.valor is None and "continu" in ai.motiu
    assert delta.parametres["talls_emprats"] == [0, 2] and delta.valor == pytest.approx(10)


def test_sense_talls_comuns_tot_i_tenir_la_mateixa_cobertura():
    for m in compara(*cas(((1200, 30), (0, 0)), ((0, 0), (800, 20)))):
        assert m.valor is None and "comú" in m.motiu


def test_sense_esquerra_i_clau_incorrecta():
    morfo, greix = cas()
    for m in compara({D: morfo[D]}, {D: greix[D]}):
        assert m.valor is None and "costat E" in m.motiu
    with pytest.raises(ValueError, match="clau"):
        compara({D: morfo[E]}, greix)
    with pytest.raises(ValueError, match="compartiment"):
        asimetria_compartiment("vast_lateral", morfo, greix)


def test_pocs_voxels_a_la_interseccio_i_denominador_invalid():
    morfo, greix = cas(((1200, 30), (5, 20)), ((0, 0), (800, 20)))
    ai, delta = compara(morfo, greix)
    assert ai.valor is not None and delta.valor is None and "insuficients" in delta.motiu
    morfo[D].arees_mm2[1] = 0
    assert "denominador" in compara(morfo, greix)[0].motiu


def test_graelles_i_ajustos_incompatibles():
    morfo, greix = cas()
    morfo[D].volum.parametres["afi_ras"][2][3] += 5
    _, diferent = cas(((1200, 70),) * 2)
    ai, delta = compara(morfo, {D: greix[D], E: diferent[E]})
    assert ai.valor is None and "Graelles" in ai.motiu
    assert delta.valor is None and "ajust" in delta.motiu


def test_tres_parelles_del_segmentador_sense_barrejar_compartiments():
    img, _, _ = make_phantom(seed=7, shape=(6, 128, 224))
    seg = CompartmentSegmenter().segment(img, {})
    morfo = {rid: morfometria_compartiment(m, 0, 5, unions_estimades=(), volum_permes=True)
             for rid, m in seg.masks.items()}
    greix = greix_t1_compartiments(img, seg, exclusions_qc={})
    for nom in COMPARTIMENTS_CUIXA:
        d, e = (f"cuixa.compartiment_{nom}.{c}" for c in ("D", "E"))
        res = asimetria_compartiment(nom, morfo, greix)
        for m in res.values():
            assert m.parametres["parella"] == [d, e]
            assert m.parametres["talls_emprats"] == list(range(6))
        assert res[AI].parametres["valor_d"] == pytest.approx(morfo[d].volum.valor)
        assert res[DELTA].parametres["valor_e"] == pytest.approx(greix[e].fraccio_area_greix_t1.valor)


def test_qc_bilateral_de_po12_bloqueig_revisio_i_costat_sense_qc():
    morfo, greix = cas()
    qc = {D: {"efecte": "cap", "incidencies": [], "sense_regla": False},
          E: {"efecte": "bloqueja", "incidencies": ["truncament"], "sense_regla": False}}
    resultat = asimetria_compartiment("anterior", morfo, greix, qc_asimetria=qc)
    for m in resultat.values():
        assert m.valor is None and "truncament" in m.motiu and "costat E" in m.motiu
        assert m.parametres["talls_emprats"] == []
    qc[E] = {"efecte": "revisar", "incidencies": ["moviment_entre_estacions"], "sense_regla": False}
    resultat = asimetria_compartiment("anterior", morfo, greix, qc_asimetria=qc)
    assert resultat[AI].valor == 40 and resultat[DELTA].valor == pytest.approx(10)
    assert resultat[AI].parametres["qc_asimetria"] == qc
    del qc[E]
    assert asimetria_compartiment("anterior", morfo, greix, qc_asimetria=qc)[AI].valor is None
