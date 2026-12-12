"""Grau de Mercuri derivat (R3 · JA-3): límits publicats, decisió D4 i compatibilitat amb el fingerprint."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np
import pytest

from muscledecode.domain.grading import ESCALA_MERCURI, POLITIQUES, REFERENCIES, Thresholds, escales_t1, mercuri
from muscledecode.domain.grading.thresholds import CLAUS_CONFIG
from muscledecode.model.types import (
    Estat, EvidenciaVisual, Geometry, Mesura, MotiuNoAvaluable, MuscleId, MuscleMask, RegionObservation,
    SequenceClass, Study,
)
from muscledecode.model.validate import validate_fingerprint

NA = Thresholds(politica_no_calibrat="no_avaluable")
RANG = Thresholds(politica_no_calibrat="rang")


def fraccio(valor: float, origen: str = "motor1", unitat: str = "%") -> Mesura:
    return Mesura(Estat.AVALUABLE, valor, unitat, capa="semiquantitativa", sequencia=SequenceClass.T1,
                  criteri_ref=["lawal_2021"], origen=origen)


def na(codi=MotiuNoAvaluable.VALORS_NO_FINITS, motiu="sense Ĩ finita") -> Mesura:
    return Mesura(Estat.NO_AVALUABLE, motiu_codi=codi, motiu=motiu, origen="motor1")


# ---------------------------------------------------------------- límits (secció 9.3: 29, 30, 60, 61 %)
@pytest.mark.parametrize("llindars", [NA, RANG])
@pytest.mark.parametrize("f", [30.0, 45.0, 60.0])
def test_tram_publicat_es_grau_3_amb_qualsevol_politica(llindars, f):
    g = mercuri(fraccio(f), llindars)
    assert g.estat is Estat.AVALUABLE and g.valor == 3 and g.origen == "motor1"
    assert g.origen_llindars == "publicat" and g.derivat_de == ["fraccio_area_greix_t1"]
    assert g.criteri_ref == ["brogna_2020", "li_2015"]


@pytest.mark.parametrize("f, motiu", [(29.0, "0/1 i 1/2"), (0.0, "0/1 i 1/2"), (61.0, "4/5"), (100.0, "4/5")])
def test_fora_del_tram_publicat_amb_politica_no_avaluable(f, motiu):
    g = mercuri(fraccio(f), NA)
    assert g.estat is Estat.NO_AVALUABLE and g.valor is None
    assert g.motiu_codi is MotiuNoAvaluable.LLINDAR_NO_CALIBRAT and motiu in g.motiu


@pytest.mark.parametrize("f, rang, refs", [(29.0, "0–2", ["li_2015"]), (0.0, "0–2", ["li_2015"]),
                                           (61.0, "4–5", ["brogna_2020", "li_2015"]),
                                           (100.0, "4–5", ["brogna_2020", "li_2015"])])
def test_fora_del_tram_publicat_amb_politica_rang(f, rang, refs):
    g = mercuri(fraccio(f), RANG)
    assert g.estat is Estat.AVALUABLE and g.valor == rang and g.origen_llindars == "publicat"
    assert g.criteri_ref == refs


def test_limits_amb_decimals():
    assert mercuri(fraccio(29.999), NA).estat is Estat.NO_AVALUABLE
    assert mercuri(fraccio(60.001), RANG).valor == "4–5"


# ---------------------------------------------------------------- propagació i entrades
@pytest.mark.parametrize("codi", [MotiuNoAvaluable.VALORS_NO_FINITS, MotiuNoAvaluable.MASCARA_INSUFICIENT,
                                  MotiuNoAvaluable.DISTRIBUCIO_UNIMODAL, MotiuNoAvaluable.QC_ARTEFACTE])
def test_fraccio_no_avaluable_propaga_el_mateix_codi(codi):
    g = mercuri(na(codi, "motiu original"), RANG)
    assert g.estat is Estat.NO_AVALUABLE and g.motiu_codi is codi and "motiu original" in g.motiu


def test_sense_fraccio_no_hi_ha_grau():
    assert escales_t1({}, NA) == {}
    assert escales_t1({"volum": Mesura(Estat.AVALUABLE, 10.0, "cm3", origen="motor1")}, NA) == {}


def test_escales_t1_retorna_mercuri():
    e = escales_t1({"fraccio_area_greix_t1": fraccio(40.0)}, NA)
    assert list(e) == [ESCALA_MERCURI] and e[ESCALA_MERCURI].escala == ESCALA_MERCURI


def test_rebutja_mesures_expertes_unitats_i_rangs_dolents():
    with pytest.raises(ValueError, match="Motor 1"):
        mercuri(fraccio(40.0, origen="expert"), NA)
    with pytest.raises(ValueError, match="%"):
        mercuri(fraccio(0.4, unitat="fraccio"), NA)
    with pytest.raises(ValueError):
        mercuri(fraccio(140.0), NA)
    with pytest.raises(TypeError):
        mercuri(40.0, NA)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        mercuri(fraccio(40.0), {"politica_no_calibrat": "rang"})  # type: ignore[arg-type]


def test_no_modifica_la_mesura():
    m = fraccio(40.0)
    abans = m.to_dict()
    mercuri(m, RANG)
    assert m.to_dict() == abans


# ---------------------------------------------------------------- llindars (D4)
def test_la_politica_es_obligatoria():
    with pytest.raises(TypeError):
        Thresholds()  # type: ignore[call-arg]
    with pytest.raises(ValueError):
        Thresholds(politica_no_calibrat="0-1")  # type: ignore[arg-type]
    assert set(POLITIQUES) == {"no_avaluable", "rang"}


@pytest.mark.parametrize("kw", [dict(tall_2_3_pct=60.0, tall_3_4_pct=30.0), dict(tall_2_3_pct=0.0),
                                dict(tall_3_4_pct=100.0), dict(tall_2_3_pct=float("nan")),
                                dict(tall_2_3_pct=True), dict(ref_2_3=()), dict(ref_3_4=("",))])
def test_llindars_invalids(kw):
    with pytest.raises(ValueError):
        Thresholds(politica_no_calibrat="rang", **kw)


def test_valors_per_defecte_son_els_publicats():
    t = Thresholds(politica_no_calibrat="rang")
    assert (t.tall_2_3_pct, t.tall_3_4_pct, t.origen) == (30.0, 60.0, "publicat")
    assert set(t.ref_2_3 + t.ref_3_4) <= set(REFERENCIES)


def test_des_de_config():
    assert Thresholds.des_de_config({"politica_no_calibrat": "rang"}) == RANG
    t = Thresholds.des_de_config({"politica_no_calibrat": "no_avaluable", "tall_2_3_pct": 30, "tall_3_4_pct": 60})
    assert t.tall_2_3_pct == 30
    with pytest.raises(ValueError, match="D4"):
        Thresholds.des_de_config({"tall_2_3_pct": 30.0})
    with pytest.raises(ValueError, match="desconegudes"):
        Thresholds.des_de_config({"politica_no_calibrat": "rang", "tall_0_1_pct": 5.0})
    assert set(CLAUS_CONFIG) == {"politica_no_calibrat", "tall_2_3_pct", "tall_3_4_pct"}


# ---------------------------------------------------------------- compatibilitat amb el fingerprint i les regles (R4)
@dataclass
class _Fused:
    estacions: list = field(default_factory=lambda: [("cuixa", "sint.t1")])
    buits_mm: list = field(default_factory=list)
    moviment_entre_estacions: bool = False


@dataclass
class _QC:
    puntuacio_estacio: dict = field(default_factory=lambda: {"cuixa": 1.0})
    incidencies: list = field(default_factory=list)
    capacitats: dict = field(default_factory=lambda: {"grau_t1": True, "pdff": False, "edema": False,
                                                      "grau_atrofia": False, "volum": True,
                                                      "topografia": False, "dti": False})
    error_orientacio: bool = False


def _regio(muscul: str, lat: str, etiqueta: int, f: Mesura, llindars: Thresholds) -> RegionObservation:
    mid = MuscleId("cuixa", muscul, lat)  # type: ignore[arg-type]
    geom = Geometry(affine_ras=np.eye(4), spacing_mm=(1.0, 1.0, 1.0), orientacio_original="RAS", patient_position="FFS")
    data = np.zeros((1, 3, 3), bool)
    data[0, 1, 1] = True
    mk = MuscleMask(mid, data, geom, "expert", etiqueta, "ok", 1.0, None, False, SequenceClass.T1)
    mesures = {"fraccio_area_greix_t1": f}
    return RegionObservation(mid, mk, mesures, escales_t1(mesures, llindars), {}, {}, [], {},
                             evidencia_visual=[EvidenciaVisual(mid.id_regio, 0, (0.0, 0.0, 0.0), etiqueta)])


def _fp(regions):
    from muscledecode.processing.fingerprint import build_fingerprint
    serie = SeriesInfoSint()
    return build_fingerprint(Study("SINT-R3", 9.0, [serie]), [serie], _Fused(), _QC(), regions, None, "0" * 64,
                             {"muscledecode": "prova"},
                             referencies={**REFERENCIES, "lawal_2021": "Lawal et al. 2021 (prova)"})


def SeriesInfoSint():
    from muscledecode.model.types import SeriesInfo
    return SeriesInfo("sint.t1", "T1 sintètica", SequenceClass.T1, "cuixa", 1, None, None, 5.0, 5.0, (1.0, 0.0), False)


@pytest.mark.parametrize("llindars", [NA, RANG])
def test_graus_valids_al_fingerprint(llindars):
    regions = [_regio("sartori", "D", 1, fraccio(10.0), llindars), _regio("gracil", "D", 2, fraccio(45.0), llindars),
               _regio("adductor_major", "D", 3, fraccio(80.0), llindars),
               _regio("semitendinos", "D", 4, na(), llindars)]
    fp = _fp(regions)
    validate_fingerprint(fp)
    json.dumps(fp)
    graus = {r["muscul"]: r["escales"][ESCALA_MERCURI] for r in fp["regions"]}
    assert graus["gracil"]["valor"] == 3
    if llindars is RANG:
        assert graus["sartori"]["valor"] == "0–2" and graus["adductor_major"]["valor"] == "4–5"
    else:
        assert graus["sartori"]["motiu_codi"] == "LLINDAR_NO_CALIBRAT"
    # tot no_avaluable de les escales és a no_avaluable[] amb el mateix codi
    camps = {n["camp"]: n["motiu_codi"] for n in fp["no_avaluable"]}
    assert camps["regions[cuixa.semitendinos.D].escales.mercuri_intern_0_5"] == "VALORS_NO_FINITS"


def test_el_rang_no_trenca_les_regles_de_signes():
    from muscledecode.domain.knowledge import evaluate_signs
    from muscledecode.domain.knowledge.rules import load_default_rules
    regions = [_regio(m, "D", i + 1, fraccio(10.0), RANG)
               for i, m in enumerate(("sartori", "gracil", "adductor_llarg", "semitendinos"))]
    resultats = evaluate_signs(_fp(regions), load_default_rules())
    assert resultats and all(r.estat in (Estat.AVALUABLE, Estat.NO_AVALUABLE) for r in resultats)
