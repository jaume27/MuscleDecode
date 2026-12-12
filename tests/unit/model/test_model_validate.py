"""Tests «falla en tancat» de ``validate_fingerprint`` (secció 8.8).

Cada test parteix d'un fingerprint sintètic vàlid (``r4_model_fixtures.fingerprint``) i hi
introdueix **un sol** defecte; el validador l'ha de rebutjar. Valida el contracte del JSON, no la
correcció clínica de cap valor.
"""

from __future__ import annotations

import copy
import json
import math

import pytest
from jsonschema import Draft202012Validator

from muscledecode.model.types import Estat, MotiuNoAvaluable, SignResult
from muscledecode.model.validate import (
    FingerprintValidationError,
    load_schema,
    region_field_path,
    schema_version,
    validate_fingerprint,
)

import r4_model_fixtures as fx

M1 = "cuixa.adductor_major.E"


def _errors(fp) -> list[str]:
    with pytest.raises(FingerprintValidationError) as exc:
        validate_fingerprint(fp)
    return exc.value.errors


# Llista buida amb minItems=1: jsonschema ≥ 4.18 diu «should be non-empty», les versions
# anteriors «is too short». Acceptem tots dos textos (guia C19).
BUIDA = ("should be non-empty", "is too short")


def _assert_rejected(fp, fragment) -> None:
    errs = _errors(fp)
    fragments = (fragment,) if isinstance(fragment, str) else tuple(fragment)
    assert any(f in e for e in errs for f in fragments), errs


@pytest.fixture
def fp():
    return fx.fingerprint()


# --------------------------------------------------------------------------------------------- casos vàlids

def test_esquema_es_draft_2020_12_valid_i_provisional():
    schema = load_schema()
    Draft202012Validator.check_schema(schema)
    assert schema["$schema"].endswith("2020-12/schema")
    assert schema["x-provisional"] is True
    assert schema_version() == "0.1.0"


def test_fingerprint_sintetic_valid(fp):
    validate_fingerprint(fp)


def test_ruta_c_nomes_expert_valida():
    validate_fingerprint(fx.fingerprint(regions=[fx.expert_region()]))


def test_el_validador_no_modifica_l_entrada(fp):
    abans = copy.deepcopy(fp)
    validate_fingerprint(fp)
    assert fp == abans


def test_el_fingerprint_es_serialitzable_a_json_de_forma_determinista(fp):
    assert json.dumps(fp, sort_keys=True) == json.dumps(fx.fingerprint(), sort_keys=True)


def test_signe_no_avaluable_llistat_es_valid():
    s = SignResult("trefoil_single_fruit", "Font fictícia", [], [], ["c1"], None, None, Estat.NO_AVALUABLE,
                   MotiuNoAvaluable.LLINDAR_NO_CALIBRAT, "Sense llindar calibrat")
    validate_fingerprint(fx.fingerprint(signes=[s]))


# --------------------------------------------------------------------------------------------- regles de 8.8

def test_mesura_avaluable_sense_unitat(fp):
    del fp["regions"][0]["mesures"]["fraccio_area_greix_t1"]["unitat"]
    _assert_rejected(fp, "'unitat' is a required property")


def test_mesura_avaluable_sense_valor(fp):
    del fp["regions"][0]["mesures"]["fraccio_area_greix_t1"]["valor"]
    _assert_rejected(fp, "'valor' is a required property")


def test_no_avaluable_sense_motiu(fp):
    del fp["regions"][0]["mesures"]["pdff"]["motiu"]
    _assert_rejected(fp, "'motiu' is a required property")


def test_no_avaluable_sense_codi(fp):
    del fp["regions"][0]["mesures"]["pdff"]["motiu_codi"]
    _assert_rejected(fp, "'motiu_codi' is a required property")


def test_no_avaluable_amb_valor_zero(fp):
    fp["regions"][0]["mesures"]["pdff"]["valor"] = 0
    _assert_rejected(fp, "should not be valid")


def test_regio_sense_evidencia_visual(fp):
    fp["regions"][0]["evidencia_visual"] = []
    _assert_rejected(fp, BUIDA)


def test_regio_sense_bloc_evidencia_visual(fp):
    del fp["regions"][0]["evidencia_visual"]
    _assert_rejected(fp, "'evidencia_visual' is a required property")


@pytest.mark.parametrize("camp,valor", [("fitxer", "overlays/cuixa.adductor_major.E.png"), ("tipus", "overlay_png")])
def test_evidencia_amb_ruta_a_fitxer_es_rebutja(fp, camp, valor):
    fp["regions"][0]["evidencia_visual"][0][camp] = valor
    _assert_rejected(fp, "Additional properties are not allowed")


@pytest.mark.parametrize("valor", [math.nan, math.inf])
def test_valors_no_finits(fp, valor):
    fp["regions"][0]["mesures"]["fraccio_area_greix_t1"]["valor"] = valor
    _assert_rejected(fp, "valor no finit")


def test_codi_no_avaluable_inventat(fp):
    fp["regions"][0]["mesures"]["pdff"]["motiu_codi"] = "out_of_fov"
    fp["no_avaluable"][0]["motiu_codi"] = "out_of_fov"
    _assert_rejected(fp, "'out_of_fov' is not one of")


# --------------------------------------------------------------------------------------------- estructura

@pytest.mark.parametrize("bloc", ["estudi", "proveniencia", "adquisicio", "qc", "capacitats", "regions",
                                  "agregats", "signes", "troballes_atipiques", "no_avaluable", "referencies"])
def test_falta_un_bloc_obligatori(fp, bloc):
    del fp[bloc]
    _assert_rejected(fp, f"'{bloc}' is a required property")


def test_entrada_que_no_es_dict():
    with pytest.raises(FingerprintValidationError):
        validate_fingerprint([])  # type: ignore[arg-type]


def test_estudi_no_admet_camps_identificatius(fp):
    fp["estudi"]["nom_pacient"] = "X"
    _assert_rejected(fp, "Additional properties are not allowed")


def test_config_sha256_mal_format(fp):
    fp["proveniencia"]["config_sha256"] = "abc"
    _assert_rejected(fp, "does not match")


def test_capacitats_completes_i_tancades(fp):
    del fp["capacitats"]["dti"]
    _assert_rejected(fp, "'dti' is a required property")


def test_sense_regions(fp):
    fp["regions"] = []
    _assert_rejected(fp, BUIDA)


def test_tots_els_errors_es_retornen_junts(fp):
    del fp["regions"][0]["mesures"]["pdff"]["motiu"]
    fp["proveniencia"]["config_sha256"] = "abc"
    assert len(_errors(fp)) >= 2


# --------------------------------------------------------------------------------------------- regles creuades

def test_id_regio_incoherent(fp):
    fp["regions"][0]["lateralitat"] = "D"
    _assert_rejected(fp, "no coincideix amb estacio.muscul.lateralitat")


def test_id_regio_duplicat(fp):
    fp["regions"].append(copy.deepcopy(fp["regions"][0]))
    _assert_rejected(fp, "id_regio duplicat")


def test_muscul_desconegut():
    fp = fx.fingerprint()
    r = fp["regions"][1]
    r["muscul"], r["id_regio"] = "inventat", "cuixa.inventat.D"
    r["evidencia_visual"][0]["id_regio"] = "cuixa.inventat.D"
    _assert_rejected(fp, "múscul desconegut")


def test_evidencia_d_una_altra_regio(fp):
    fp["regions"][0]["evidencia_visual"][0]["id_regio"] = "cuixa.sartori.D"
    _assert_rejected(fp, "apunta a")


def test_evidencia_amb_etiqueta_diferent_de_la_mascara(fp):
    fp["regions"][0]["evidencia_visual"][0]["etiqueta_mascara"] = 5
    _assert_rejected(fp, "≠ màscara")


def test_evidencia_sense_etiqueta_quan_hi_ha_mascara(fp):
    del fp["regions"][0]["evidencia_visual"][0]["etiqueta_mascara"]
    _assert_rejected(fp, "no porta etiqueta_mascara")


def test_grau_expert_dins_escales(fp):
    fp["regions"][0]["escales"]["mercuri_intern_0_5"]["origen"] = "expert"
    del fp["regions"][0]["escales"]["mercuri_intern_0_5"]["derivat_de"]
    del fp["regions"][0]["escales"]["mercuri_intern_0_5"]["origen_llindars"]
    _assert_rejected(fp, "escales només admet graus derivats")


def test_grau_derivat_dins_escales_expert(fp):
    fp["regions"][1]["escales_expert"]["mercuri_intern_0_5"]["origen"] = "motor1"
    _assert_rejected(fp, "escales_expert només admet graus experts")


def test_grau_expert_amb_derivat_de_es_rebutja_a_l_esquema(fp):
    fp["regions"][1]["escales_expert"]["mercuri_intern_0_5"]["derivat_de"] = ["fraccio_area_greix_t1"]
    _assert_rejected(fp, "should not be valid")


def test_ruta_c_amb_mesura_motor1(fp):
    fp["regions"][1]["mesures"]["volum"] = {"estat": "avaluable", "origen": "motor1", "valor": 10.0, "unitat": "cm3"}
    _assert_rejected(fp, "sense segmentacio")


def test_no_avaluable_no_llistat_a_limitacions(fp):
    fp["no_avaluable"] = [n for n in fp["no_avaluable"] if not n["camp"].endswith("mesures.pdff")]
    _assert_rejected(fp, "no és a no_avaluable[]")


def test_no_avaluable_llistat_amb_codi_diferent(fp):
    fp["no_avaluable"][0]["motiu_codi"] = "QC_ARTEFACTE"
    _assert_rejected(fp, "motiu_codi")


def test_no_avaluable_fantasma(fp):
    fp["no_avaluable"].append({"camp": region_field_path(M1, "mesures", "volum"), "motiu_codi": "QC_ARTEFACTE",
                               "motiu": "inexistent"})
    _assert_rejected(fp, "no correspon a cap element")


def test_no_avaluable_d_estudi_sense_cami_de_regio_es_permet(fp):
    fp["no_avaluable"].append({"camp": "capacitats.pdff", "motiu_codi": "SEQUENCIA_ABSENT", "motiu": "Sense Dixon"})
    validate_fingerprint(fp)


def test_signe_no_avaluable_no_llistat():
    s = SignResult("trefoil_single_fruit", "Font fictícia", [], [], ["c1"], None, None, Estat.NO_AVALUABLE,
                   MotiuNoAvaluable.LLINDAR_NO_CALIBRAT, "Sense llindar calibrat")
    fp = fx.fingerprint(signes=[s])
    fp["no_avaluable"] = [n for n in fp["no_avaluable"] if not n["camp"].startswith("signes[")]
    _assert_rejected(fp, "signes[trefoil_single_fruit]")


def test_criteri_ref_sense_referencia(fp):
    fp["referencies"] = [r for r in fp["referencies"] if r["id"] != "li_2015"]
    _assert_rejected(fp, "criteri_ref 'li_2015'")


def test_referencia_duplicada(fp):
    fp["referencies"].append(dict(fp["referencies"][0]))
    _assert_rejected(fp, "id duplicat")


def test_pdff_avaluable_amb_capacitat_falsa(fp):
    fp["regions"][0]["mesures"]["pdff"] = {"estat": "avaluable", "origen": "motor1", "valor": 20.0, "unitat": "%"}
    fp["no_avaluable"] = [n for n in fp["no_avaluable"] if not n["camp"].endswith("mesures.pdff")]
    _assert_rejected(fp, "capacitats.pdff = false")


def test_agregat_amb_membre_inexistent(fp):
    fp["agregats"].append({"id": "cuixa_medial_e", "nivell": "compartiment", "membres": ["cuixa.gracil.E"], "mesures": {}})
    _assert_rejected(fp, "no és a regions[]")


def test_agregat_no_avaluable_ha_de_ser_a_limitacions(fp):
    fp["agregats"].append({"id": "cuixa_medial_e", "nivell": "compartiment", "membres": [M1],
                           "mesures": {"ff_sum": {"estat": "no_avaluable", "origen": "motor1",
                                                  "motiu_codi": "LLINDAR_NO_CALIBRAT", "motiu": "Definició pendent"}}})
    _assert_rejected(fp, "agregats[cuixa_medial_e].mesures.ff_sum")


def test_troballa_atipica_sense_ancoratge(fp):
    fp["troballes_atipiques"].append({"tipus": "asimetria", "descripcio": "x", "camps_suport": []})
    _assert_rejected(fp, BUIDA)


def test_troballa_atipica_d_una_regio_inexistent(fp):
    fp["troballes_atipiques"].append({"tipus": "asimetria", "id_regio": "cuixa.gracil.E", "descripcio": "x",
                                      "camps_suport": ["regions[cuixa.gracil.E].contralateral.delta_greix_pp"]})
    _assert_rejected(fp, "no és a regions[]")
