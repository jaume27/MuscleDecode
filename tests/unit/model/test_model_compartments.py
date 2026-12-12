"""Contracte C2 per compartiments (R4 · JR-10): tipus, validador i exemples sintètics.

Criteris d'acceptació de JR-10 (``docs/pla_treball_ronda_2.md`` §6): rebutjar duplicats,
lateralitat inconsistent, percentatges fora de rang, valors no finits, àrees negatives, talls fora de
cobertura i versió absent. A més: zero mesurat conservat, ``pendent`` ≠ ``no_avaluable``, motiu
visible, cap ``NaN`` al JSON i traçabilitat sense camins. Totes les dades són sintètiques.
"""

from __future__ import annotations

import copy
import json
import math
from importlib import resources
from pathlib import Path
from typing import Any, Callable

import pytest

from muscledecode.model import compartments as C
from muscledecode.model.compartment_examples import EXAMPLES, SELECTED_SLICES, example_one_side, example_six_regions
from muscledecode.model.compartments import (
    COMPARTMENT_REGION_IDS,
    COMPARTMENT_SCHEMA_VERSION,
    AbsenceReason,
    BilateralComparison,
    CompartmentMeasure,
    CompartmentProvenance,
    CompartmentRegionResult,
    CompartmentResult,
    CompartmentValidationError,
    MeasureCoverage,
    MeasureState,
    SliceArea,
)
from muscledecode.model.types import MotiuNoAvaluable
from muscledecode.model.validate_compartments import (
    EXAMPLE_NAMES,
    compartment_schema_version,
    load_compartment_schema,
    load_example,
    validate_compartment_result,
)
from tools.subproces_net import executa_python_net

ROOT = Path(__file__).resolve().parents[3]
INCOMPLETE = "cuixa.compartiment_medial.E"


def _six() -> dict[str, Any]:
    return example_six_regions().to_dict()


def _region(d: dict[str, Any], rid: str) -> dict[str, Any]:
    return next(r for r in d["regions"] if r["id_regio"] == rid)


def _rejects(d: dict[str, Any], pattern: str) -> list[str]:
    """El validador complet i les regles de Python rebutgen ``d`` amb un error que conté ``pattern``."""
    with pytest.raises(CompartmentValidationError) as ei:
        validate_compartment_result(d)
    assert any(pattern in e for e in ei.value.errors), ei.value.errors
    py = C.check_compartment_result(d)
    assert any(pattern in e for e in py), py  # també sense jsonschema (constructors i app)
    return ei.value.errors


# --------------------------------------------------------------------------------- identificadors


def test_sis_identificadors_canonics() -> None:
    assert COMPARTMENT_REGION_IDS == (
        "cuixa.compartiment_anterior.D", "cuixa.compartiment_anterior.E",
        "cuixa.compartiment_medial.D", "cuixa.compartiment_medial.E",
        "cuixa.compartiment_posterior.D", "cuixa.compartiment_posterior.E",
    )
    assert C.parse_compartment_id("cuixa.compartiment_medial.E") == ("medial", "E")
    assert C.contralateral_id("cuixa.compartiment_medial.E") == "cuixa.compartiment_medial.D"
    for bad in ("cuixa.compartiment_lateral.D", "cuixa.sartori.D", "cama.compartiment_anterior.D",
                "cuixa.compartiment_anterior.d", "cuixa.compartiment_anterior", None):
        assert not C.is_compartment_region_id(bad)
    assert C.is_compartment_sector("cuixa.compartiment_anterior")
    assert C.is_compartment_sector("cuixa.compartiment_anterior.E")
    assert not C.is_compartment_sector("cuixa.sartori.D")


def test_els_ids_del_segmentador_de_pol_son_del_contracte() -> None:
    # processing/segmentation/compartments.py construeix MuscleId("cuixa", f"compartiment_{c}", lat, c).
    from muscledecode.model.types import MuscleId
    for c in C.COMPARTMENTS_THIGH:
        for lat in C.SIDES:
            assert MuscleId("cuixa", f"compartiment_{c}", lat, c).id_regio in COMPARTMENT_REGION_IDS  # type: ignore[arg-type]


# --------------------------------------------------------------------------------- exemples


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_exemples_del_paquet_son_valids_i_coincideixen_amb_els_constructors(name: str) -> None:
    text = resources.files("muscledecode.model").joinpath("schema").joinpath(EXAMPLE_NAMES[name]).read_text(encoding="utf-8")
    d = json.loads(text)
    validate_compartment_result(d)
    assert d == EXAMPLES[name]().to_dict(), "regenera el JSON des de compartment_examples (no a l'execució)"
    assert load_example(name) == EXAMPLES[name]()
    assert CompartmentResult.from_json(text) == EXAMPLES[name]()
    assert "NaN" not in text and "Infinity" not in text


def test_exemple_sis_regions_amb_una_incompleta() -> None:
    res = example_six_regions()
    assert [r.id_regio for r in res.regions] == list(COMPARTMENT_REGION_IDS)
    complete = [r for r in res.regions if all(m.estat is MeasureState.AVALUABLE for m in r.mesures.values())]
    assert len(complete) == 5
    inc = res.region(INCOMPLETE)
    assert inc.talls_valids == (3, 4, 6, 7, 8) and inc.versio_contorns == 2
    assert inc.mesures["area_mitjana"].estat is MeasureState.AVALUABLE
    assert inc.mesures["area_mitjana"].cobertura.sense_contorn == (5,)
    vol = inc.mesures["volum_interval"]
    assert vol.estat is MeasureState.NO_AVALUABLE and vol.valor is None and vol.motiu == "SENSE_CONTORN"
    fat = inc.mesures["greix_t1"]
    assert fat.motiu == "SENSE_REFERENCIES" and fat.cobertura.sense_referencies == (3, 4, 6, 7, 8)
    area5 = next(a for a in inc.arees_per_tall if a.tall == 5)
    assert area5.valor is None and area5.motiu == "SENSE_CONTORN"
    # Comparació bloquejada amb causa; la resta, calculada.
    assert res.comparison("medial", "volum_interval").estat is MeasureState.NO_AVALUABLE  # type: ignore[union-attr]
    assert res.comparison("anterior", "volum_interval").estat is MeasureState.AVALUABLE  # type: ignore[union-attr]


def test_xifres_de_l_exemple_segueixen_les_formules_de_ja12_i_ja14() -> None:
    res = example_six_regions()
    ant_d = res.region("cuixa.compartiment_anterior.D")
    areas = [a.valor for a in ant_d.arees_per_tall]
    assert ant_d.mesures["area_mitjana"].valor == pytest.approx(sum(areas) / len(areas))  # type: ignore[arg-type]
    assert ant_d.mesures["area_maxima"].valor == 4300.0
    assert ant_d.mesures["tall_area_maxima"].valor == 5  # primer màxim (talls 5 i 6 empaten)
    assert ant_d.mesures["volum_interval"].valor == pytest.approx(sum(areas) * 5.0 / 1000)  # type: ignore[arg-type]
    d = ant_d.mesures["volum_interval"].valor
    e = res.region("cuixa.compartiment_anterior.E").mesures["volum_interval"].valor
    cmp_ = res.comparison("anterior", "volum_interval")
    assert cmp_ is not None and cmp_.valor == pytest.approx(100 * (d - e) / ((d + e) / 2), abs=1e-3)  # type: ignore[operator]
    assert res.comparison("anterior", "greix_t1").valor == pytest.approx(2.5)  # type: ignore[union-attr]


def test_exemple_un_sol_costat_avaluable() -> None:
    res = example_one_side()
    assert len(res.regions) == 6
    for r in res.regions:
        if r.lateralitat == "E":
            assert r.talls_valids == ()
            for m in r.mesures.values():
                assert m.estat is MeasureState.NO_AVALUABLE and m.valor is None and m.motiu == "SENSE_CONTORN"
                assert m.cobertura.sense_contorn == SELECTED_SLICES
        else:
            assert r.mesures["area_mitjana"].estat is MeasureState.AVALUABLE  # el costat D conserva les dades
    for c in res.comparacions:
        assert c.estat is not MeasureState.AVALUABLE and c.valor is None and c.motiu  # bloquejada amb causa
    # Pendent ≠ no avaluable.
    pend = res.region("cuixa.compartiment_posterior.D").mesures["greix_t1"]
    assert pend.estat is MeasureState.PENDENT and pend.motiu == "PENDENT"
    assert res.comparison("posterior", "greix_t1").estat is MeasureState.PENDENT  # type: ignore[union-attr]


def test_zero_mesurat_es_conserva() -> None:
    d = _six()
    zero = _region(d, "cuixa.compartiment_posterior.D")["mesures"]["greix_t1"]
    assert zero["estat"] == "avaluable" and zero["valor"] == 0.0 and zero["motiu"] is None
    validate_compartment_result(d)
    # I un zero no pot fer de «no avaluable».
    zero.update(estat="no_avaluable", motiu="SENSE_REFERENCIES")
    _rejects(d, "no porta valor")


def test_absent_sempre_porta_valor_null_i_motiu_visible() -> None:
    d = _six()
    m = _region(d, INCOMPLETE)["mesures"]["volum_interval"]
    assert "valor" in m and m["valor"] is None and m["motiu"]
    m["motiu"] = None
    _rejects(d, "necessita motiu visible")


def test_to_json_no_admet_nan() -> None:
    text = example_six_regions().to_json()
    json.loads(text)
    with pytest.raises(CompartmentValidationError, match="constant no vàlida"):
        CompartmentResult.from_json(text.replace('"valor": 0.0', '"valor": NaN', 1))


# --------------------------------------------------------------------------------- acceptació JR-10

# Duplicats


def test_rebutja_regio_duplicada() -> None:
    d = _six()
    d["regions"][1] = copy.deepcopy(d["regions"][0])
    errs = _rejects(d, "id_regio duplicat 'cuixa.compartiment_anterior.D'")
    assert any("falten ['cuixa.compartiment_anterior.E']" in e for e in errs)


def test_rebutja_comparacio_duplicada() -> None:
    d = _six()
    d["comparacions"].append(copy.deepcopy(d["comparacions"][0]))
    _rejects(d, "comparació duplicada")


def test_rebutja_talls_duplicats() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["talls_seleccionats"] = [3, 4, 4, 5, 6, 7, 8]
    _rejects(d, "talls duplicats [4]")


def test_rebutja_area_per_tall_duplicada() -> None:
    d = _six()
    r = _region(d, "cuixa.compartiment_anterior.D")
    r["arees_per_tall"].append(copy.deepcopy(r["arees_per_tall"][0]))
    _rejects(d, "duplicat")


def test_rebutja_regio_absent() -> None:
    d = _six()
    d["regions"] = [r for r in d["regions"] if r["id_regio"] != INCOMPLETE]
    _rejects(d, "falten ['cuixa.compartiment_medial.E']")


# Lateralitat


def test_rebutja_lateralitat_inconsistent_amb_el_sufix() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["lateralitat"] = "E"
    _rejects(d, "no coincideix amb el sufix de l'id")


def test_rebutja_compartiment_inconsistent_amb_l_id() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["compartiment"] = "medial"
    _rejects(d, "no coincideix amb l'id")


def test_rebutja_parella_amb_costats_inconsistents() -> None:
    d = _six()
    c = d["comparacions"][0]
    c["id_regio_d"], c["id_regio_e"] = c["id_regio_e"], c["id_regio_d"]
    _rejects(d, "parella inconsistent")


def test_rebutja_parella_de_compartiments_diferents() -> None:
    d = _six()
    d["comparacions"][0]["id_regio_e"] = "cuixa.compartiment_medial.E"
    _rejects(d, "no és del compartiment 'anterior'")


def test_rebutja_id_que_no_es_de_compartiment() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["id_regio"] = "cuixa.sartori.D"
    _rejects(d, "no és cuixa.compartiment_")


# Percentatges i rangs


@pytest.mark.parametrize("valor", [-0.1, 100.5, 250.0])
def test_rebutja_percentatge_fora_de_rang(valor: float) -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["mesures"]["greix_t1"]["valor"] = valor
    _rejects(d, "fora de [0, 100]")


def test_percentatge_als_extrems_s_admet() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["mesures"]["greix_t1"]["valor"] = 100.0
    validate_compartment_result(d)


@pytest.mark.parametrize("unitat,valor", [("pp", 100.5), ("pp", -101.0), ("%", 200.5)])
def test_rebutja_comparacio_fora_de_rang(unitat: str, valor: float) -> None:
    d = _six()
    c = next(c for c in d["comparacions"] if c["unitat"] == unitat and c["estat"] == "avaluable")
    c["valor"] = valor
    _rejects(d, "fora de [")


def test_comparacio_pot_ser_negativa() -> None:
    d = _six()
    c = next(c for c in d["comparacions"] if c["unitat"] == "%" and c["estat"] == "avaluable")
    c["valor"] = -40.0
    validate_compartment_result(d)


# Valors no finits


@pytest.mark.parametrize("valor", [math.nan, math.inf, -math.inf])
def test_rebutja_valor_no_finit_a_una_mesura(valor: float) -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["mesures"]["area_mitjana"]["valor"] = valor
    _rejects(d, "valor no finit")


def test_rebutja_valor_no_finit_a_una_area_per_tall_i_a_una_comparacio() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["arees_per_tall"][0]["valor"] = math.nan
    d["comparacions"][0]["valor"] = math.inf
    errs = _rejects(d, "arees_per_tall[0].valor: valor no finit")
    assert any("comparacions[0].valor: valor no finit" in e for e in errs)


def test_rebutja_bool_i_text_com_a_valor() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["mesures"]["area_mitjana"]["valor"] = True
    _rejects(d, "no és un nombre")


# Àrees i volums negatius


@pytest.mark.parametrize("mesura", ["area_mitjana", "area_maxima", "volum_interval"])
def test_rebutja_area_o_volum_negatiu(mesura: str) -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["mesures"][mesura]["valor"] = -1.0
    _rejects(d, "negatiu")


def test_rebutja_area_per_tall_negativa() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["arees_per_tall"][2]["valor"] = -5.0
    _rejects(d, "àrea negativa")


# Talls fora de cobertura o de selecció


def test_rebutja_talls_valids_de_mesura_fora_de_la_seleccio() -> None:
    d = _six()
    m = _region(d, "cuixa.compartiment_anterior.D")["mesures"]["area_mitjana"]
    m["talls_valids"] = [3, 4, 5, 6, 7, 8, 9]
    _rejects(d, "talls [9] fora de talls_seleccionats")


def test_rebutja_talls_valids_de_regio_fora_de_la_seleccio() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["talls_valids"] = [2, 3, 4, 5, 6, 7, 8]
    _rejects(d, "talls [2] fora de talls_seleccionats")


def test_rebutja_tall_valid_de_mesura_sense_contorn_a_la_regio() -> None:
    d = _six()
    m = _region(d, INCOMPLETE)["mesures"]["area_mitjana"]
    m["talls_valids"] = [3, 4, 5, 6, 7, 8]
    m.pop("cobertura")
    _rejects(d, "sense contorn vàlid a la regió")


def test_rebutja_cobertura_fora_de_la_seleccio() -> None:
    d = _six()
    m = _region(d, INCOMPLETE)["mesures"]["area_mitjana"]
    m["cobertura"]["exclusio_qc"] = [12]
    _rejects(d, "cobertura.exclusio_qc: talls [12] fora de talls_seleccionats")


def test_rebutja_fora_interval_dins_de_la_seleccio() -> None:
    d = _six()
    _region(d, INCOMPLETE)["mesures"]["area_mitjana"]["cobertura"]["fora_interval"] = [4]
    _rejects(d, "fora_interval: talls [4] són dins de talls_seleccionats")


def test_fora_interval_fora_de_la_seleccio_s_admet() -> None:
    d = _six()
    _region(d, INCOMPLETE)["mesures"]["area_mitjana"]["cobertura"]["fora_interval"] = [1, 2, 9]
    validate_compartment_result(d)


def test_rebutja_categories_de_cobertura_solapades() -> None:
    d = _six()
    _region(d, INCOMPLETE)["mesures"]["area_mitjana"]["cobertura"]["exclusio_qc"] = [4]
    _rejects(d, "el tall 4 ja és a talls_valids")


def test_rebutja_tall_seleccionat_sense_classificar_en_una_mesura_avaluable() -> None:
    d = _six()
    _region(d, INCOMPLETE)["mesures"]["area_mitjana"].pop("cobertura")
    _rejects(d, "talls seleccionats [5] sense classificar")


def test_rebutja_sense_contorn_en_un_tall_amb_contorn() -> None:
    d = _six()
    m = _region(d, "cuixa.compartiment_anterior.D")["mesures"]["greix_t1"]
    m["talls_valids"] = [3, 4, 5, 6, 7]
    m["cobertura"] = {"sense_contorn": [8]}
    _rejects(d, "tenen contorn vàlid a la regió")


def test_rebutja_area_per_tall_fora_de_la_seleccio() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["arees_per_tall"][0]["tall"] = 20
    _rejects(d, "el tall 20 és fora de talls_seleccionats")


def test_rebutja_tall_de_l_area_maxima_fora_dels_talls_valids() -> None:
    d = _six()
    _region(d, INCOMPLETE)["mesures"]["tall_area_maxima"]["valor"] = 5
    _rejects(d, "no és a talls_valids")


def test_rebutja_comparacio_amb_talls_no_comuns() -> None:
    d = _six()
    c = next(c for c in d["comparacions"] if c["compartiment"] == "medial" and c["mesura"] == "greix_t1")
    c.update(estat="avaluable", valor=1.0, motiu=None, talls_valids=[5])
    c.pop("detall")
    _rejects(d, "no són vàlids per a greix_t1")


def test_rebutja_index_de_tall_negatiu_o_no_enter() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["talls_seleccionats"] = [-1, 3]
    _rejects(d, "no és un índex de tall")
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["talls_seleccionats"] = [3.0, 4.0]
    _rejects(d, "no és un índex de tall")


# Versió absent


def test_rebutja_versio_d_esquema_absent() -> None:
    d = _six()
    del d["versio_esquema"]
    _rejects(d, "falta el camp obligatori 'versio_esquema'")


def test_rebutja_versio_d_esquema_no_suportada() -> None:
    d = _six()
    d["versio_esquema"] = "9.9.9"
    _rejects(d, "no suportada")


def test_rebutja_versio_de_contorns_absent() -> None:
    d = _six()
    del _region(d, INCOMPLETE)["versio_contorns"]
    _rejects(d, "falta el camp obligatori 'versio_contorns'")


@pytest.mark.parametrize("v", [-1, True, "2", 1.5])
def test_rebutja_versio_de_contorns_invalida(v: Any) -> None:
    d = _six()
    _region(d, INCOMPLETE)["versio_contorns"] = v
    _rejects(d, "versio_contorns")


def test_versio_de_l_esquema_coherent() -> None:
    assert compartment_schema_version() == COMPARTMENT_SCHEMA_VERSION
    assert load_compartment_schema()["properties"]["versio_esquema"]["const"] == COMPARTMENT_SCHEMA_VERSION


# --------------------------------------------------------------------------------- estats i motius


def test_pendent_es_distingeix_de_no_avaluable() -> None:
    d = example_one_side().to_dict()
    m = _region(d, "cuixa.compartiment_posterior.D")["mesures"]["greix_t1"]
    assert m["estat"] == "pendent" and m["motiu"] == "PENDENT" and m["valor"] is None
    m["motiu"] = "SENSE_REFERENCIES"
    _rejects(d, "una mesura pendent porta motiu 'PENDENT'")
    d2 = _six()
    m2 = _region(d2, INCOMPLETE)["mesures"]["greix_t1"]
    m2["motiu"] = "PENDENT"
    _rejects(d2, "PENDENT només és per a l'estat pendent")


def test_codi_inventat_es_rebutja() -> None:
    # L'exemple C2 del pla feia servir «SENSE_FONS»: no és cap codi del model, es mapeja a SENSE_REFERENCIES.
    d = _six()
    _region(d, INCOMPLETE)["mesures"]["greix_t1"]["motiu"] = "SENSE_FONS"
    _rejects(d, "motiu 'SENSE_FONS' desconegut")


def test_els_codis_de_motiu_no_avaluable_existents_s_admeten() -> None:
    d = _six()
    _region(d, INCOMPLETE)["mesures"]["greix_t1"]["motiu"] = MotiuNoAvaluable.DISTRIBUCIO_UNIMODAL.value
    validate_compartment_result(d)


def test_els_motius_d_absencia_no_son_codis_de_l_empremta() -> None:
    oficials = {m.value for m in MotiuNoAvaluable}
    assert not {r.value for r in AbsenceReason} & oficials
    assert set(C.ABSENCE_REASON_TEXT) == {r.value for r in AbsenceReason}


def test_avaluable_sense_valor_o_sense_talls_es_rebutja() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["mesures"]["area_mitjana"]["valor"] = None
    _rejects(d, "necessita valor")
    d = _six()
    m = _region(d, "cuixa.compartiment_anterior.D")["mesures"]["area_mitjana"]
    m["talls_valids"] = []
    m["cobertura"] = {"exclusio_qc": list(SELECTED_SLICES)}
    _rejects(d, "almenys un tall vàlid")


def test_unitat_incorrecta_es_rebutja() -> None:
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["mesures"]["area_mitjana"]["unitat"] = "cm2"
    _rejects(d, "no és a")
    d = _six()
    _region(d, "cuixa.compartiment_anterior.D")["mesures"]["volum_interval"]["unitat"] = "mm2"
    _rejects(d, "volum_interval es mesura en 'cm3'")


def test_mesura_nova_s_admet_amb_una_unitat_coneguda() -> None:
    d = _six()
    r = _region(d, "cuixa.compartiment_anterior.D")
    r["mesures"]["fraccio_nova"] = dict(r["mesures"]["greix_t1"], metode="metode_nou", valor=150.0)
    _rejects(d, "fora de [0, 100]")  # les regles de la unitat s'hi apliquen


def test_camps_desconeguts_es_rebutgen() -> None:
    d = _six()
    d["pseudonim"] = "X"
    _rejects(d, "camp desconegut 'pseudonim'")


# --------------------------------------------------------------------------------- traçabilitat


@pytest.mark.parametrize("text", ["C:\\estudis\\cas\\serie", "/home/usuari/dades", "volum.nii.gz", "img001.dcm",
                                  "~/dades"])
def test_cap_cami_ni_fitxer_d_imatge_als_textos(text: str) -> None:
    d = _six()
    d["proveniencia"]["avisos"] = [f"Avís de prova {text}"]
    _rejects(d, "sembla un camí")


def test_font_volum_es_una_etiqueta_no_un_cami() -> None:
    d = _six()
    d["proveniencia"]["font_volum"] = "dades/n4_T1"
    _rejects(d, "font_volum")


def test_hash_i_versions_obligatoris() -> None:
    d = _six()
    d["proveniencia"]["hash_configuracio"] = "abc"
    _rejects(d, "SHA-256")
    d = _six()
    del d["proveniencia"]["versions"]
    _rejects(d, "falta el camp obligatori 'versions'")


# --------------------------------------------------------------------------------- API


def test_tots_els_errors_junts_i_l_entrada_no_canvia() -> None:
    d = _six()
    d["versio_esquema"] = "0.0.0"
    _region(d, "cuixa.compartiment_anterior.D")["lateralitat"] = "E"
    _region(d, "cuixa.compartiment_anterior.E")["mesures"]["greix_t1"]["valor"] = 120.0
    before = copy.deepcopy(d)
    with pytest.raises(CompartmentValidationError) as ei:
        validate_compartment_result(d)
    assert len(ei.value.errors) >= 3 and isinstance(ei.value, ValueError)
    assert d == before


def test_no_es_un_dict() -> None:
    with pytest.raises(CompartmentValidationError):
        validate_compartment_result([])  # type: ignore[arg-type]


def _measure(**over: Any) -> CompartmentMeasure:
    kw: dict[str, Any] = dict(estat=MeasureState.AVALUABLE, valor=10.0, unitat="mm2", metode="m", talls_valids=(3,))
    kw.update(over)
    return CompartmentMeasure(**kw)


@pytest.mark.parametrize("build,pattern", [
    (lambda: _measure(valor=-1.0), "negatiu"),
    (lambda: _measure(valor=math.nan), "no finit"),
    (lambda: _measure(unitat="%", valor=101.0), "fora de [0, 100]"),
    (lambda: _measure(estat=MeasureState.NO_AVALUABLE, valor=0.0, motiu="SENSE_CONTORN"), "no porta valor"),
    (lambda: _measure(estat=MeasureState.PENDENT, valor=None, motiu=None, talls_valids=()), "PENDENT"),
    (lambda: _measure(talls_valids=(4, 3)), "ordre creixent"),
    (lambda: SliceArea(3, -2.0), "negativa"),
    (lambda: SliceArea(3, None), "sense motiu"),
    (lambda: BilateralComparison("lateral", "greix_t1", MeasureState.AVALUABLE, 1.0, "pp", "d", (3,)), "compartiment"),
    (lambda: CompartmentProvenance("x" * 64, {"m": "1"}), "SHA-256"),
    (lambda: CompartmentRegionResult("cuixa.compartiment_anterior.D", 1, (3, 4), (3, 4, 5), {"a": _measure()}), "fora de talls_seleccionats"),
])
def test_constructors_fallen_en_tancat(build: Callable[[], Any], pattern: str) -> None:
    with pytest.raises(CompartmentValidationError) as ei:
        build()
    assert any(pattern in e for e in ei.value.errors), ei.value.errors


def test_constructor_del_resultat_amb_regio_duplicada() -> None:
    res = example_six_regions()
    regs = list(res.regions)
    regs[1] = regs[0]
    with pytest.raises(CompartmentValidationError, match="duplicat"):
        CompartmentResult(res.proveniencia, tuple(regs), res.comparacions)


def test_motiu_com_a_enum_es_normalitza() -> None:
    m = _measure(estat=MeasureState.NO_AVALUABLE, valor=None, motiu=AbsenceReason.EXCLUSIO_QC,
                 cobertura=MeasureCoverage(exclusio_qc=(4,)))
    assert m.motiu == "EXCLUSIO_QC" and m.to_dict()["cobertura"] == {"exclusio_qc": [4]}


def test_resultat_es_immutable_i_determinista() -> None:
    a, b = example_six_regions(), example_six_regions()
    assert a.to_json() == b.to_json()
    with pytest.raises(TypeError):
        a.region(INCOMPLETE).mesures["x"] = _measure()  # type: ignore[index]
    shuffled = CompartmentResult(a.proveniencia, tuple(reversed(a.regions)), tuple(reversed(a.comparacions)))
    assert shuffled.to_json() == a.to_json()


# --------------------------------------------------------------------------------- esquema ↔ Python


def test_esquema_i_regles_de_python_usen_els_mateixos_codis_i_unitats() -> None:
    s = load_compartment_schema()
    assert set(s["$defs"]["motiu"]["enum"]) - {None} == C.allowed_reason_codes()
    assert set(s["$defs"]["mesura"]["properties"]["unitat"]["enum"]) == set(C.MEASURE_UNITS)
    assert set(s["$defs"]["comparacio"]["properties"]["unitat"]["enum"]) == set(C.COMPARISON_UNITS)
    assert set(s["$defs"]["estat"]["enum"]) == {m.value for m in MeasureState}
    assert set(s["$defs"]["cobertura"]["properties"]) == set(C.COVERAGE_KEYS)
    assert s["properties"]["tipus"]["const"] == C.COMPARTMENT_RESULT_TYPE


def test_l_esquema_de_l_empremta_no_canvia() -> None:
    # JR-10 no toca el contracte comú: els sectors no hi tenen lloc.
    from muscledecode.model.validate import schema_version
    assert schema_version() == "0.1.0"


# --------------------------------------------------------------------------------- capes i disc


def test_compartments_no_necessita_jsonschema() -> None:
    r = executa_python_net(f"""
import sys
sys.path.insert(0, {str(ROOT)!r})
sys.modules['jsonschema'] = None
from muscledecode.model import compartments, compartment_examples
compartment_examples.example_six_regions(); compartment_examples.example_one_side()
print('ok')
""", cwd=ROOT, timeout=120)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr


def test_validar_i_carregar_exemples_no_escriu_al_disc() -> None:
    r = executa_python_net(f"""
import sys
events = []
def hook(event, args):
    if event == 'open':
        mode = args[1] if len(args) > 1 else 'r'
        flags = args[2] if len(args) > 2 else 0
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & 0o3):
            events.append((event, str(args[0])))
    elif event in ('os.mkdir', 'os.rename', 'os.replace', 'os.remove', 'os.rmdir', 'os.unlink', 'shutil.rmtree'):
        events.append((event, str(args[0]) if args else ''))
sys.addaudithook(hook)
sys.path.insert(0, {str(ROOT)!r})
from muscledecode.model.validate_compartments import load_example, validate_compartment_result, CompartmentValidationError
for n in ('sis_regions', 'un_costat'):
    res = load_example(n)
    d = res.to_dict(); res.to_json()
    d['versio_esquema'] = 'x'
    try:
        validate_compartment_result(d)
    except CompartmentValidationError:
        pass
print('EVENTS', events)
""", cwd=ROOT, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "EVENTS []" in r.stdout, r.stdout
