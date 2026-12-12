"""PO-12: QC específic de compartiments. Incidències amb abast per talls, matriu d'efectes per
mesura i continuïtat de l'interval."""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import numpy as np
import pytest
from r2_helpers import SZ, Block, SequenceClass, make_stations

from muscledecode.processing.preproc import fuse_stations
from muscledecode.processing.qc import (
    MATRIU_EFECTES,
    MESURES,
    QCCompartiments,
    efectes_compartiments,
    interval_continu,
    qc_compartiments,
    run_qc,
)

RID = "cuixa.compartiment_anterior.D"


def _study(gap=False, gruix=SZ, sequence=SequenceClass.T1):
    blocks = [Block(0, 10), Block(13 if gap else 7, 10)]
    st, long = make_stations(blocks, sigma=0.02, gruix_tall_mm=gruix, sequence=sequence)
    fused = fuse_stations(st, weighted=sequence != SequenceClass.DIXON_FF)
    return [s.series for s in st], {s.series.series_uid: s for s in st}, fused, long


def _qcc(series, vols, fused, **kw):
    return qc_compartiments(run_qc(series, vols, fused), series, vols, fused, **kw)


def _tipus(q):
    return [i["tipus"] for i in q.incidencies]


def test_buit_localitzat_per_talls_i_interval_no_continu():
    series, vols, fused, _ = _study(gap=True)        # E0 a 0–9, buit a 10–12, E1 a 13–22
    r = run_qc(series, vols, fused)
    (buit,) = [i for i in r.incidencies if i["tipus"] == "buit_cobertura"]
    assert buit["detall"]["rang_talls"] == (10, 12)
    q = qc_compartiments(r, series, vols, fused)
    assert interval_continu(q, 5, 15) == (False, ["BUIT_COBERTURA(10–12)"])
    assert interval_continu(q, 0, 9) == (True, [])
    e = efectes_compartiments(q, RID, 5, 15)
    assert e["volum_interval"]["efecte"] == "bloqueja" and "buit_cobertura" in e["volum_interval"]["incidencies"]
    assert e["area_tall"]["efecte"] == "cap" and e["area_resum"]["efecte"] == "parcial"
    assert efectes_compartiments(q, RID, 14, 20)["volum_interval"]["efecte"] == "cap"


def test_sense_gruix_valid_es_bloqueja_la_topografia_pero_no_l_area_ni_el_volum():
    series, vols, fused, _ = _study(gruix=5.0)
    sense = [dataclasses.replace(s, gruix_tall_mm=float("nan") if n else None) for n, s in enumerate(series)]
    r = run_qc(sense, vols, fused)
    assert not r.capacitats["topografia"]
    q = qc_compartiments(r, sense, vols, fused)
    inc = [i for i in q.incidencies if i["tipus"] == "gruix_desconegut"]
    assert {i["abast"] for i in inc} == {"E0", "E1"} and inc[0]["detall"]["rang_talls"] == (0, 9)
    e = efectes_compartiments(q, RID, 0, 16)
    assert e["topografia"]["efecte"] == "bloqueja"
    assert all(e[m]["efecte"] == "cap" for m in ("area_tall", "area_resum", "volum_interval", "greix_t1"))
    # Amb gruix vàlid ≤ 6 mm i sense buits, la topografia no queda bloquejada
    q2 = _qcc(series, vols, fused)
    assert "gruix_desconegut" not in _tipus(q2)
    assert efectes_compartiments(q2, RID, 0, 16)["topografia"]["efecte"] == "cap"


def test_z_estimada_bloqueja_el_volum_nomes_si_l_interval_travessa_el_bloc():
    series, vols, fused, _ = _study()                # E0 0–9, E1 7–16 (solapats)
    e1 = vols["E1"]
    vols = {**vols, "E1": dataclasses.replace(e1, transformacions=[*e1.transformacions,
                                                                   "z_encadenada(posicio=2/2, desplacament_mm=+0.0)"])}
    q = _qcc(series, vols, fused)
    (inc,) = [i for i in q.incidencies if i["tipus"] == "posicio_z_estimada"]
    a, b = inc["detall"]["rang_talls"]
    assert inc["abast"] == "E1" and inc["abast_tipus"] == "estacio"
    assert interval_continu(q, 0, b)[0] is False and interval_continu(q, a, b) == (True, [])
    assert efectes_compartiments(q, RID, 0, b)["volum_interval"]["efecte"] == "bloqueja"
    assert efectes_compartiments(q, RID, a, b)["volum_interval"]["efecte"] == "cap"


def test_orientacio_invalida_bloqueja_tot():
    series, vols, fused, _ = _study()
    bad = np.asarray(vols["E1"].geometry.affine_ras).copy()
    bad[:3, 0] = 0
    vols["E1"] = dataclasses.replace(vols["E1"], geometry=dataclasses.replace(vols["E1"].geometry, affine_ras=bad))
    q = _qcc(series, vols, fused)
    assert q.error_orientacio
    e = efectes_compartiments(q, RID, 0, 3)
    assert all(e[m]["efecte"] == "bloqueja" and "orientacio" in e[m]["incidencies"] for m in MESURES)


def _mascara(fused, k0, k1):
    from muscledecode.model.types import MuscleId, MuscleMask
    shape = fused.volume.data.shape
    d = np.zeros(shape, bool)
    d[k0:k1 + 1, 50:60, 150:170] = True
    return {RID: MuscleMask(muscle=MuscleId("cuixa", "compartiment_anterior", "D", "anterior"), data=d,
                            geometry=fused.volume.geometry, font="compartiments", etiqueta_mascara=900, estat="ok",
                            confianca=None, dice_plecs=None, revisio_requerida=True, sequencia_base=SequenceClass.T1)}


def test_referencia_de_greix_absent_no_anul_la_l_area():
    series, vols, fused, _ = _study()
    shape = fused.volume.data.shape
    masks = _mascara(fused, 2, 8)
    sub = np.zeros(shape, bool)
    sub[:, 10:12, 10:12] = True
    sub[5] = False                                       # tall 5 sense greix subcutani
    fons = np.ones(shape, bool)
    q = _qcc(series, vols, fused, masks=masks, referencies={"greix_subcutani": sub, "fons": fons})
    (inc,) = [i for i in q.incidencies if i["tipus"] == "referencia_greix_absent"]
    assert inc["abast"] == "greix_subcutani" and inc["detall"]["talls"] == [5]
    e = efectes_compartiments(q, RID, 2, 8)
    assert e["greix_t1"]["efecte"] == "parcial" and e["area_tall"]["efecte"] == "cap"
    assert e["area_resum"]["efecte"] == "cap" and e["volum_interval"]["efecte"] == "cap"
    assert efectes_compartiments(q, RID, 6, 8)["greix_t1"]["efecte"] == "cap"
    # Sense la referència de fons, tots els talls amb contorn queden sense greix T1
    q2 = _qcc(series, vols, fused, masks=masks, referencies={"greix_subcutani": sub})
    (f,) = [i for i in q2.incidencies if i["abast"] == "fons"]
    assert f["detall"]["talls"] == list(range(2, 9))
    q3 = _qcc(series, vols, fused)
    assert any(x["comprovacio"] == "referencia_greix_absent" for x in q3.no_avaluat)


def test_abast_per_regio_i_per_costat():
    q = QCCompartiments(incidencies=[
        {"tipus": "truncament", "abast": "cuixa.compartiment_medial.E", "efecte": "", "detall": {},
         "abast_tipus": "regio"},
        {"tipus": "talls_oblics", "abast": "femur.D", "efecte": "", "detall": {}, "abast_tipus": "costat"},
    ], error_orientacio=False)
    d = efectes_compartiments(q, "cuixa.compartiment_medial.D", 0, 5)
    assert d["volum_interval"]["efecte"] == "cap" and d["area_tall"]["efecte"] == "revisar"
    e = efectes_compartiments(q, "cuixa.compartiment_medial.E", 0, 5)
    assert e["volum_interval"]["efecte"] == "bloqueja" and e["asimetria"]["efecte"] == "bloqueja"
    assert e["area_tall"]["efecte"] == "parcial"


def test_incidencia_sense_regla_queda_per_revisar():
    q = QCCompartiments(incidencies=[{"tipus": "nova_incidencia", "abast": "x", "efecte": "", "detall": {}}],
                        error_orientacio=False)
    e = efectes_compartiments(q, RID, 0, 1)
    assert all(e[m]["efecte"] == "revisar" and e[m]["sense_regla"] for m in MESURES)


def test_c13_nomes_dixon_ff():
    series, vols, fused, _ = _study(gruix=5.0, sequence=SequenceClass.DIXON_FF)
    r = run_qc(series, vols, None, fused_ff=fused)
    assert not r.capacitats["volum"] and not r.capacitats["grau_t1"] and not r.capacitats["grau_atrofia"]
    assert r.capacitats["topografia"]                  # FF amb gruix ≤ 6 mm i sense buits
    no = {x["comprovacio"] for x in r.no_avaluat}
    assert {"truncament", "talls_oblics", "ff_greix_subcutani", "buits_material", "regio_per_bloc"} <= no


def test_la_matriu_cobreix_totes_les_incidencies():
    text = (Path(__file__).resolve().parents[3] / "muscledecode/processing/qc/report.py").read_text(encoding="utf-8")
    tipus = set(re.findall(r"_inc\(\s*\"([a-z0-9_]+)\"", text))
    tipus |= {"gruix_desconegut", "posicio_z_estimada", "referencia_greix_absent"}
    assert tipus <= set(MATRIU_EFECTES), tipus - set(MATRIU_EFECTES)
    for abast, efectes in MATRIU_EFECTES.values():
        assert abast in ("estudi", "estacio", "regio", "costat", "talls")
        assert set(efectes) == set(MESURES) and set(efectes.values()) <= {"bloqueja", "parcial", "revisar", "cap"}


def test_no_modifica_l_informe():
    series, vols, fused, _ = _study(gap=True)
    r = run_qc(series, vols, fused)
    abans = [dict(i, detall=dict(i["detall"])) for i in r.incidencies]
    qc_compartiments(r, series, vols, fused)
    assert [dict(i, detall=dict(i["detall"])) for i in r.incidencies] == abans
    assert all("abast_tipus" not in i for i in r.incidencies)


@pytest.mark.parametrize("primer,ultim", [(0, 22), (11, 11)])
def test_interval_dins_del_buit(primer, ultim):
    series, vols, fused, _ = _study(gap=True)
    assert interval_continu(_qcc(series, vols, fused), primer, ultim)[0] is False
