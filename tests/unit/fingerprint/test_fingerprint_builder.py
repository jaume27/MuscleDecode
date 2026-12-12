"""Tests de ``muscledecode.processing.fingerprint`` (Fase 2 de R4).

Valida: que el builder omple tots els blocs de la secció 8.7, valida abans de retornar, no modifica
les entrades, recull tot el ``no_avaluable``, calcula agregats sense inventar criteris, marca
l'asimetria rellevant amb el criteri de [PS 3.7] i admet la Ruta C. **No** valida la correcció
clínica de cap mesura: totes les dades són fictícies.
"""

from __future__ import annotations

import copy
import json
import math

import numpy as np
import pytest

from muscledecode.model.types import Estat, MotiuNoAvaluable, SequenceClass, SignResult, ValorEscala, MuscleId
from muscledecode.model.validate import FingerprintValidationError
from muscledecode.processing.fingerprint import (
    CAPACITATS,
    FingerprintBuildError,
    attach_signs,
    build_fingerprint,
    build_fingerprint_expert,
)
from muscledecode.processing.fingerprint.aggregates import build_aggregates
from muscledecode.processing.fingerprint.atypical import asymmetry_findings

import r4_fp_fixtures as fx


def _camps(fp) -> dict[str, str]:
    return {n["camp"]: n["motiu_codi"] for n in fp["no_avaluable"]}


@pytest.fixture
def fp():
    return build_fingerprint(**fx.build_kwargs())


# --------------------------------------------------------------------------------------------- blocs

def test_omple_tots_els_blocs(fp):
    assert list(fp) == ["estudi", "proveniencia", "adquisicio", "qc", "capacitats", "regions", "agregats",
                        "signes", "troballes_atipiques", "no_avaluable", "referencies"]
    assert fp["estudi"] == {"id_pseudonim": "SINT-0001", "edat_anys": 9.5, "camp_T": 1.5}
    assert fp["proveniencia"]["ruta"] == "B" and fp["proveniencia"]["config_sha256"] == fx.SHA
    assert list(fp["proveniencia"]["versions"]) == sorted(fx.VERSIONS)
    assert fp["adquisicio"]["estacions"] == [{"estacio": "cuixa", "series_uid": "sint.t1.1"}]
    assert [s["sequencia"] for s in fp["adquisicio"]["series"]] == ["T1", "STIR"]
    assert fp["qc"]["no_avaluat"] == [{"comprovacio": "talls_oblics", "motiu": "pendent"}]
    assert list(fp["capacitats"]) == list(CAPACITATS)
    assert [r["id"] for r in fp["referencies"]] == ["lawal_2021", "li_2015"]


def test_serie_sense_gruix_de_tall_omet_la_clau():
    """C8 de R1: sense SliceThickness el gruix és None; no s'inventa ni es copia de la separació."""
    import dataclasses

    sense = [dataclasses.replace(s, gruix_tall_mm=None) for s in fx.series()]
    fp = build_fingerprint(**fx.build_kwargs(series=sense))
    entrades = fp["adquisicio"]["series"]
    assert entrades and all("gruix_tall_mm" not in e for e in entrades)
    assert all(e["separacio_talls_mm"] == s.separacio_talls_mm for e, s in zip(entrades, sense))


def test_regions_en_ordre_del_cataleg(fp):
    # Ordre de labels.py (cuixa: … sartori, gracil, … adductor_major), no el d'entrada.
    assert [r["id_regio"] for r in fp["regions"]] == ["cuixa.sartori.D", "cuixa.gracil.E", "cuixa.adductor_major.E"]


def test_determinista(fp):
    again = build_fingerprint(**fx.build_kwargs())
    assert json.dumps(fp, ensure_ascii=False) == json.dumps(again, ensure_ascii=False)


def test_no_modifica_les_entrades():
    kw = fx.build_kwargs()
    abans_regions = [r.to_dict() for r in kw["regions"]]
    abans_qc = copy.deepcopy(kw["qc"].__dict__)
    build_fingerprint(**kw)
    assert [r.to_dict() for r in kw["regions"]] == abans_regions
    assert kw["qc"].__dict__ == abans_qc


def test_mai_una_ruta_de_fitxer_ni_cap_array_al_json(fp):
    text = json.dumps(fp)
    assert ".nii" not in text and ".png" not in text and "fitxer" not in text


# --------------------------------------------------------------------------------------------- no_avaluable i capacitats

def test_no_avaluable_recull_regions_capacitats_i_agregats(fp):
    camps = _camps(fp)
    for rid in ("cuixa.sartori.D", "cuixa.gracil.E", "cuixa.adductor_major.E"):
        assert camps[f"regions[{rid}].mesures.pdff"] == "SEQUENCIA_ABSENT"
    assert camps["capacitats.pdff"] == "SEQUENCIA_ABSENT"
    assert camps["capacitats.dti"] == "SEQUENCIA_ABSENT"
    assert camps["capacitats.grau_atrofia"] == "SENSE_NORMA_REFERENCIA"
    assert camps["agregats[cuixa_medial_e].mesures.pdff"] == "SEQUENCIA_ABSENT"


def test_capacitat_fallida_per_qc_no_rep_un_codi_inventat():
    qc = fx.FakeQC(capacitats={**fx.ALL_TRUE, "topografia": False})
    camps = _camps(build_fingerprint(**fx.build_kwargs(qc=qc)))
    assert "capacitats.topografia" not in camps  # cap dels 5 codis coneguts no hi correspon


def test_pdff_amb_dixon_pero_capacitat_falsa_no_es_sequencia_absent():
    qc = fx.FakeQC(capacitats={**fx.ALL_TRUE, "pdff": False})
    fp = build_fingerprint(**fx.build_kwargs(qc=qc, series=fx.series(SequenceClass.T1, SequenceClass.DIXON_FF)))
    assert "capacitats.pdff" not in _camps(fp)


def test_error_d_orientacio_atura_el_cas():
    with pytest.raises(FingerprintBuildError, match="orientació"):
        build_fingerprint(**fx.build_kwargs(qc=fx.FakeQC(error_orientacio=True)))


@pytest.mark.parametrize("caps", [
    {k: True for k in CAPACITATS if k != "dti"},
    {**{k: True for k in CAPACITATS}, "extra": True},
    {**{k: True for k in CAPACITATS}, "pdff": 1},
])
def test_capacitats_incompletes_o_no_booleanes(caps):
    with pytest.raises(FingerprintBuildError, match="capacitats"):
        build_fingerprint(**fx.build_kwargs(qc=fx.FakeQC(capacitats=caps)))


def test_capacitat_pdff_falsa_amb_pdff_avaluable_falla_en_tancat():
    regs = [fx.region("sartori", "D", 10, mesures={"pdff": fx.fat(12.0)})]
    with pytest.raises(FingerprintValidationError, match="capacitats.pdff"):
        build_fingerprint(**fx.build_kwargs(regions=regs))


# --------------------------------------------------------------------------------------------- qc

def test_detall_de_qc_es_converteix_a_json_sense_nan():
    inc = {"tipus": "moviment_entre_estacions", "abast": "cuixa", "efecte": "revisar contorns",
           "detall": {"desplacament_vox": np.float32(1.5), "parell": ("a", "b"), "residu": np.nan,
                      "vec": np.array([1.0, 2.0]), "flag": np.bool_(True)}}
    fp = build_fingerprint(**fx.build_kwargs(qc=fx.FakeQC(incidencies=[inc])))
    det = fp["qc"]["incidencies"][0]["detall"]
    assert det == {"desplacament_vox": 1.5, "parell": ["a", "b"], "residu": None, "vec": [1.0, 2.0], "flag": True}


def test_cap_array_d_imatge_al_detall():
    inc = {"tipus": "truncament", "abast": "cuixa.sartori.D", "efecte": "cobertura parcial",
           "detall": {"mascara": np.zeros((4, 8, 8))}}
    with pytest.raises(FingerprintBuildError, match="dada d'imatge"):
        build_fingerprint(**fx.build_kwargs(qc=fx.FakeQC(incidencies=[inc])))


def test_objectes_sense_els_camps_de_r2_es_rebutgen():
    with pytest.raises(FingerprintBuildError, match="QCReport"):
        build_fingerprint(**fx.build_kwargs(qc=object()))
    with pytest.raises(FingerprintBuildError, match="FusedVolume"):
        build_fingerprint(**fx.build_kwargs(fused=object()))


def test_sense_fusio():
    fp = build_fingerprint(**fx.build_kwargs(fused=None))
    assert "estacions" not in fp["adquisicio"]


# --------------------------------------------------------------------------------------------- validació en tancat

def test_criteri_ref_sense_referencia_no_surt_cap_fingerprint():
    with pytest.raises(FingerprintValidationError, match="li_2015"):
        build_fingerprint(**fx.build_kwargs(referencies=None))


def test_config_sha256_invalid():
    with pytest.raises(FingerprintValidationError, match="config_sha256"):
        build_fingerprint(**fx.build_kwargs(config_sha256="ABC"))


def test_muscul_desconegut():
    regs = [fx.region("inventat", "D", 3)]
    with pytest.raises(FingerprintValidationError, match="múscul desconegut"):
        build_fingerprint(**fx.build_kwargs(regions=regs))


@pytest.mark.parametrize("kw,match", [
    ({"regions": []}, "almenys una regió"),
    ({"versions": {}}, "versions"),
    ({"study": "SINT"}, "Study"),
])
def test_precondicions(kw, match):
    with pytest.raises(FingerprintBuildError, match=match):
        build_fingerprint(**fx.build_kwargs(**kw))


# --------------------------------------------------------------------------------------------- agregats

def test_agregats_suma_i_mitjana_ponderada(fp):
    ag = {a["id"]: a for a in fp["agregats"]}
    med = ag["cuixa_medial_e"]
    assert med["nivell"] == "compartiment" and med["membres"] == ["cuixa.adductor_major.E", "cuixa.gracil.E"]
    assert med["mesures"]["volum"]["valor"] == pytest.approx(400.0)
    # (20·100 + 40·300) / 400 = 35
    assert med["mesures"]["fraccio_area_greix_t1"]["valor"] == pytest.approx(35.0)
    assert med["mesures"]["pdff"]["estat"] == "no_avaluable"
    assert "incertesa" not in med["mesures"]["fraccio_area_greix_t1"]  # no es propaga cap incertesa


def test_agregats_mai_barregen_costats(fp):
    for a in fp["agregats"]:
        assert len({m[-1] for m in a["membres"]}) == 1


def test_agregat_sense_volum_d_un_membre_no_s_escriu():
    regs = [fx.region("gracil", "E", 12, compartiment="medial", mesures={"fraccio_area_greix_t1": fx.fat(20.0)}),
            fx.region("adductor_major", "E", 11, compartiment="medial",
                      mesures={"fraccio_area_greix_t1": fx.fat(40.0), "volum": fx.vol(300.0)})]
    ag = {a["id"]: a for a in build_aggregates(regs)}
    # Ni la mitjana (falta un pes) ni la suma (falta un volum): el grup no apareix.
    assert "cuixa_medial_e" not in ag and "cuixa_e" not in ag


def test_agregat_amb_origens_barrejats_no_s_escriu():
    regs = [fx.region("gracil", "E", 12, compartiment="medial", mesures={"volum": fx.vol(100.0)}),
            fx.region("adductor_major", "E", 11, compartiment="medial", mesures={"volum": fx.vol(300.0, origen="expert")})]
    assert build_aggregates(regs) == []


def test_agregat_propaga_el_codi_del_membre_no_avaluable():
    regs = [fx.region("gracil", "E", 12, compartiment="medial",
                      mesures={"volum": fx.na(MotiuNoAvaluable.QC_ARTEFACTE, "moviment")}),
            fx.region("adductor_major", "E", 11, compartiment="medial", mesures={"volum": fx.vol(300.0)})]
    v = {a["id"]: a for a in build_aggregates(regs)}["cuixa_medial_e"]["mesures"]["volum"]
    assert v["estat"] == "no_avaluable" and v["motiu_codi"] == "QC_ARTEFACTE" and "valor" not in v


def test_agregar_false():
    fp =build_fingerprint(**{**fx.build_kwargs(), "agregar": False})
    assert fp["agregats"] == []
    assert not any(n["camp"].startswith("agregats[") for n in fp["no_avaluable"])


# --------------------------------------------------------------------------------------------- troballes atípiques (asimetria)

def _pair(vd: float, ve: float, sd=1.0, se=1.0, gd=1, ge=1):
    return [fx.region("sartori", "D", 10, mesures={"fraccio_area_greix_t1": fx.fat(vd, sd)}, escales={"mercuri_intern_0_5": fx.mercuri(gd)}),
            fx.region("sartori", "E", 20, mesures={"fraccio_area_greix_t1": fx.fat(ve, se)}, escales={"mercuri_intern_0_5": fx.mercuri(ge)})]


def test_asimetria_rellevant_per_greix():
    # |20 − 30| = 10 > 2·√2 ≈ 2,83
    t = asymmetry_findings(_pair(20.0, 30.0))
    assert len(t) == 1 and t[0]["tipus"] == "asimetria_rellevant"
    assert t[0]["camps_suport"] == ["regions[cuixa.sartori.D].mesures.fraccio_area_greix_t1",
                                    "regions[cuixa.sartori.E].mesures.fraccio_area_greix_t1"]


def test_asimetria_dins_de_la_incertesa_no_es_marca():
    assert asymmetry_findings(_pair(20.0, 22.0)) == []  # 2 < 2,83


def test_sense_incertesa_no_s_inventa_cap_sigma():
    assert asymmetry_findings(_pair(20.0, 60.0, sd=None)) == []


def test_asimetria_de_grau():
    t = asymmetry_findings(_pair(20.0, 20.0, gd=1, ge=2))
    assert [x["camps_suport"][0] for x in t] == ["regions[cuixa.sartori.D].escales.mercuri_intern_0_5"]


def test_asimetria_de_grau_amb_enters_de_numpy():
    """R3 pot derivar els graus amb numpy (np.digitize): np.int64 també és un grau numèric."""
    t = asymmetry_findings(_pair(20.0, 20.0, gd=np.int64(3), ge=np.int64(1)))
    assert len(t) == 1 and "−2" not in t[0]["descripcio"] and "+2" in t[0]["descripcio"]


def test_grau_derivat_i_expert_no_es_comparen():
    d = fx.region("sartori", "D", 10, mesures={}, escales={"mercuri_intern_0_5": fx.mercuri(1)})
    e = fx.region("sartori", "E", 20, mesures={}, escales={})
    e.escales_expert["mercuri_intern_0_5"] = ValorEscala("mercuri_intern_0_5", Estat.AVALUABLE, 4, origen="expert")
    assert asymmetry_findings([d, e]) == []


def test_asimetria_al_fingerprint():
    fp = build_fingerprint(**fx.build_kwargs(regions=_pair(20.0, 30.0)))
    assert len(fp["troballes_atipiques"]) == 1


# --------------------------------------------------------------------------------------------- Ruta C

def test_ruta_c_valida():
    fp = build_fingerprint_expert(fx.study(), [fx.expert_region(), fx.expert_region("gracil", "E", 3)], fx.SHA, fx.VERSIONS)
    assert fp["proveniencia"]["ruta"] == "C"
    assert fp["capacitats"] == {k: False for k in CAPACITATS}
    assert fp["qc"]["incidencies"][0]["tipus"] == "sense_motor1"
    assert fp["agregats"] == []
    assert all("segmentacio" not in r for r in fp["regions"])


def test_ruta_c_amb_mesura_motor1_es_rebutja():
    r = fx.expert_region()
    r.mesures["volum"] = fx.vol(10.0, origen="expert")
    build_fingerprint_expert(fx.study(), [r], fx.SHA, fx.VERSIONS)  # expert: OK
    r2 = fx.region("sartori", "D", 10)
    with pytest.raises(FingerprintBuildError, match="Ruta C"):
        build_fingerprint_expert(fx.study(), [r2], fx.SHA, fx.VERSIONS)


# --------------------------------------------------------------------------------------------- signes

def _sign(nom="signe_ficticti", estat=Estat.AVALUABLE):
    if estat is Estat.NO_AVALUABLE:
        return SignResult(nom, "Font fictícia", [], [], ["c1", "c2"], None, None, estat,
                          MotiuNoAvaluable.LLINDAR_NO_CALIBRAT, "Sense llindar calibrat")
    return SignResult(nom, "Font fictícia", ["c1"], ["c2"], [], {"especificitat": 0.9}, None, estat)


def test_signes_al_builder_i_limitacions():
    fp = build_fingerprint(**fx.build_kwargs(signes=[_sign("b_signe", Estat.NO_AVALUABLE), _sign("a_signe")]))
    assert [s["signe"] for s in fp["signes"]] == ["a_signe", "b_signe"]
    assert _camps(fp)["signes[b_signe]"] == "LLINDAR_NO_CALIBRAT"


def test_attach_signs_no_modifica_l_original_i_substitueix(fp):
    abans = copy.deepcopy(fp)
    fp2 = attach_signs(fp, [_sign("x_signe", Estat.NO_AVALUABLE)])
    assert fp == abans
    assert _camps(fp2)["signes[x_signe]"] == "LLINDAR_NO_CALIBRAT"
    fp3 = attach_signs(fp2, [_sign("y_signe")])
    assert "signes[x_signe]" not in _camps(fp3)
    assert [s["signe"] for s in fp3["signes"]] == ["y_signe"]


def test_signe_duplicat(fp):
    with pytest.raises(FingerprintBuildError, match="duplicat"):
        attach_signs(fp, [_sign("a"), _sign("a")])


# --------------------------------------------------------------------------------------------- integració amb R3

def test_fantoma_de_r3_si_esta_disponible():
    synth = pytest.importorskip("tools.synthetic")
    from muscledecode.model.types import EvidenciaVisual, Mesura, RegionObservation

    img, mascares, veritat = synth.make_phantom(seed=0)
    regs = []
    for rid in sorted(mascares):
        mm = mascares[rid]
        k = int(np.argmax(mm.data.sum(axis=(1, 2))))  # tall amb més àrea
        j, i = (float(v.mean()) for v in np.nonzero(mm.data[k]))
        ras = mm.geometry.affine_ras @ np.array([i, j, k, 1.0])  # vòxel (x, y, z) → mm RAS
        regs.append(RegionObservation(
            muscle=mm.muscle, segmentacio=mm,
            mesures={"fraccio_area_greix_t1": Mesura(Estat.AVALUABLE, 100.0 * veritat["fraccio_area_greix"][rid], "%",
                                                     metode="veritat del fantoma (test)", origen="motor1")},
            escales={}, distribucio={}, contralateral={}, etiquetes_morfologiques=[], localitzacio={},
            evidencia_visual=[EvidenciaVisual(rid, k, tuple(float(v) for v in ras[:3]), mm.etiqueta_mascara)],
        ))
    fp = build_fingerprint(**fx.build_kwargs(regions=regs, referencies={}))
    assert len(fp["regions"]) == len(mascares) == 16
