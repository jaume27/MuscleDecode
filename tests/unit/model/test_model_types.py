"""Tests «falla en tancat» dels dataclasses de ``muscledecode.model.types`` (secció 8).

Què validen: que cap objecte invàlid es pugui construir (mesura avaluable sense valor o unitat,
no_avaluable sense codi o motiu o amb valor, regió sense evidència, graus derivats i experts
barrejats, Ruta C amb mesures del Motor 1…). Què **no** validen: la correcció clínica dels valors.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from muscledecode.model.types import (
    AuditEntry,
    DiseaseScore,
    Estat,
    EvidenciaVisual,
    Finding,
    Geometry,
    Mesura,
    MotiuNoAvaluable,
    MuscleId,
    RegionObservation,
    ReviewDecision,
    SignResult,
    Study,
    Suggestion,
    ValorEscala,
)

import r4_model_fixtures as fx

NA = Estat.NO_AVALUABLE
AV = Estat.AVALUABLE
CODI = MotiuNoAvaluable.SEQUENCIA_ABSENT


# --------------------------------------------------------------------------------------------- Mesura

class TestMesura:
    def test_avaluable_valida(self):
        m = Mesura(AV, 12.5, "%", origen="motor1")
        assert m.to_dict() == {"estat": "avaluable", "origen": "motor1", "valor": 12.5, "unitat": "%"}

    @pytest.mark.parametrize("valor,unitat", [(None, "%"), (1.0, None), (1.0, ""), (1.0, "  ")])
    def test_avaluable_sense_valor_o_unitat(self, valor, unitat):
        with pytest.raises(ValueError, match="sense valor o unitat"):
            Mesura(AV, valor, unitat, origen="motor1")

    @pytest.mark.parametrize("valor", [math.nan, math.inf, -math.inf, True, "3"])
    def test_avaluable_valor_no_finit_o_no_numeric(self, valor):
        with pytest.raises(ValueError):
            Mesura(AV, valor, "%", origen="motor1")

    def test_numpy_scalars_s_accepten_i_serialitzen_a_float(self):
        m = Mesura(AV, np.float32(2.5), "cm3", origen="motor1")
        assert type(m.to_dict()["valor"]) is float

    @pytest.mark.parametrize("codi,motiu", [(None, "motiu"), (CODI, None), (CODI, ""), (None, None)])
    def test_no_avaluable_sense_codi_o_motiu(self, codi, motiu):
        with pytest.raises(ValueError, match="sense codi o motiu"):
            Mesura(NA, motiu_codi=codi, motiu=motiu, origen="motor1")

    @pytest.mark.parametrize("valor", [0, 0.0, 12.0])
    def test_no_avaluable_amb_valor_es_rebutja_valor_absent_no_es_zero(self, valor):
        with pytest.raises(ValueError, match="valor absent"):
            Mesura(NA, valor, motiu_codi=CODI, motiu="sense Dixon", origen="motor1")

    def test_codi_desconegut_no_s_accepta_com_a_text(self):
        # Un codi inventat (p. ex. dels documents antics) ha de fallar.
        with pytest.raises(TypeError):
            Mesura(NA, motiu_codi="out_of_fov", motiu="fora del FOV", origen="motor1")  # type: ignore[arg-type]

    def test_avaluable_no_pot_portar_motiu(self):
        with pytest.raises(ValueError, match="no pot portar motiu"):
            Mesura(AV, 1.0, "%", motiu_codi=CODI, motiu="x", origen="motor1")

    def test_origen_obligatori_i_tancat(self):
        with pytest.raises(TypeError, match="origen"):
            Mesura(AV, 1.0, "%")  # type: ignore[call-arg]
        with pytest.raises(ValueError, match="origen"):
            Mesura(AV, 1.0, "%", origen="motor2")  # type: ignore[arg-type]

    def test_estat_ha_de_ser_enum(self):
        with pytest.raises(TypeError):
            Mesura("avaluable", 1.0, "%", origen="motor1")  # type: ignore[arg-type]

    def test_mesura_expert_ruta_c(self):
        m = Mesura(AV, 30.0, "%", origen="expert")
        assert m.to_dict()["origen"] == "expert"

    @pytest.mark.parametrize("incertesa", [-0.1, math.nan])
    def test_incertesa_negativa_o_nan(self, incertesa):
        with pytest.raises(ValueError):
            Mesura(AV, 1.0, "%", incertesa=incertesa, origen="motor1")

    def test_criteri_ref_ha_de_ser_llista_de_text(self):
        with pytest.raises(TypeError):
            Mesura(AV, 1.0, "%", criteri_ref="li_2015", origen="motor1")  # type: ignore[arg-type]


# --------------------------------------------------------------------------------------------- ValorEscala

class TestValorEscala:
    def test_grau_derivat_valid(self):
        v = ValorEscala("mercuri_intern_0_5", AV, 3, origen_llindars="calibrat_localment", origen="motor1",
                        referencia_adulta=True)
        d = v.to_dict()
        assert d["valor"] == 3 and d["referencia_adulta"] is True and d["origen_llindars"] == "calibrat_localment"

    def test_referencia_adulta_false_no_es_serialitza(self):
        assert "referencia_adulta" not in ValorEscala("fischer", AV, 2, origen="motor1").to_dict()

    def test_avaluable_sense_valor(self):
        with pytest.raises(ValueError, match="sense valor"):
            ValorEscala("fischer", AV, origen="motor1")

    @pytest.mark.parametrize("valor", [True, 2.5, ""])
    def test_valor_ha_de_ser_enter_o_text(self, valor):
        with pytest.raises(ValueError):
            ValorEscala("fischer", AV, valor, origen="motor1")

    def test_no_avaluable_sense_motiu(self):
        with pytest.raises(ValueError, match="sense codi o motiu"):
            ValorEscala("garches_atrofia", NA, motiu_codi=MotiuNoAvaluable.SENSE_NORMA_REFERENCIA, origen="motor1")

    def test_no_avaluable_amb_valor_zero(self):
        with pytest.raises(ValueError, match="valor absent"):
            ValorEscala("garches_atrofia", NA, 0, motiu_codi=MotiuNoAvaluable.SENSE_NORMA_REFERENCIA,
                        motiu="sense norma", origen="motor1")

    def test_grau_expert_no_pot_ser_derivat(self):
        with pytest.raises(ValueError, match="grau expert no és derivat"):
            ValorEscala("mercuri_intern_0_5", AV, 3, derivat_de=["fraccio_area_greix_t1"], origen="expert")
        with pytest.raises(ValueError, match="grau expert no és derivat"):
            ValorEscala("mercuri_intern_0_5", AV, 3, origen_llindars="publicat", origen="expert")

    def test_escala_snake_case(self):
        with pytest.raises(ValueError):
            ValorEscala("Mercuri 0-5", AV, 3, origen="motor1")


# --------------------------------------------------------------------------------------------- Identificadors i geometria

class TestMuscleIdGeometry:
    def test_id_regio_format_ps(self):
        assert MuscleId("cuixa", "adductor_major", "E").id_regio == "cuixa.adductor_major.E"

    @pytest.mark.parametrize("kw", [
        {"estacio": "braç", "muscul": "biceps", "lateralitat": "D"},
        {"estacio": "cuixa", "muscul": "Sartori", "lateralitat": "D"},
        {"estacio": "cuixa", "muscul": "sartori", "lateralitat": "right"},
        {"estacio": "cuixa", "muscul": "sartori", "lateralitat": "D", "compartiment": "superficial"},
    ])
    def test_muscle_id_invalid(self, kw):
        with pytest.raises(ValueError):
            MuscleId(**kw)

    def test_geometry_valida(self):
        g = fx.geometry()
        assert g.spacing_mm == (1.0, 1.0, 8.4)

    @pytest.mark.parametrize("aff,sp", [
        (np.eye(3), (1.0, 1.0, 1.0)),
        (np.full((4, 4), np.nan), (1.0, 1.0, 1.0)),
        (np.eye(4), (1.0, 1.0)),
        (np.eye(4), (1.0, 0.0, 1.0)),
        (np.eye(4), [1.0, 1.0, 1.0]),
    ])
    def test_geometry_invalida(self, aff, sp):
        with pytest.raises(ValueError):
            Geometry(affine_ras=aff, spacing_mm=sp, orientacio_original="RAS", patient_position="FFS")

    def test_mask_confianca_fora_de_rang(self):
        mid = MuscleId("cuixa", "sartori", "D")
        m = fx.mask(mid)
        with pytest.raises(ValueError):
            type(m)(**{**m.__dict__, "confianca": 1.2})

    def test_mask_font_tancada(self):
        m = fx.mask(MuscleId("cuixa", "sartori", "D"))
        with pytest.raises(ValueError):
            type(m)(**{**m.__dict__, "font": "sintetic"})

    def test_study_sense_pseudonim(self):
        with pytest.raises(ValueError):
            Study(id_pseudonim=" ", edat_anys=None, series=[])

    def test_evidencia_sense_fitxer_i_coordenades_finites(self):
        with pytest.raises(ValueError):
            EvidenciaVisual("cuixa.sartori.D", 1, (0.0, math.nan, 0.0), 3)
        with pytest.raises(ValueError):
            EvidenciaVisual("cuixa.sartori.D", -1, (0.0, 0.0, 0.0), 3)
        with pytest.raises(TypeError):
            EvidenciaVisual("cuixa.sartori.D", 1, (0.0, 0.0, 0.0), 3, "overlays/x.png")  # type: ignore[call-arg]


# --------------------------------------------------------------------------------------------- RegionObservation

def _region_kwargs(**over):
    base = fx.motor1_region()
    kw = dict(base.__dict__)
    kw.update(over)
    return kw


class TestRegionObservation:
    def test_regio_motor1_valida_i_serialitza(self):
        d = fx.motor1_region().to_dict()
        assert d["id_regio"] == "cuixa.adductor_major.E"
        assert d["segmentacio"]["confianca"] == 0.91
        assert d["evidencia_visual"][0]["etiqueta_mascara"] == 19
        assert "pdff" in d["mesures"] and "valor" not in d["mesures"]["pdff"]

    def test_regio_sense_evidencia(self):
        with pytest.raises(ValueError, match="sense evidencia_visual"):
            RegionObservation(**_region_kwargs(evidencia_visual=[]))

    def test_evidencia_d_una_altra_regio(self):
        with pytest.raises(ValueError, match="dins la regió"):
            RegionObservation(**_region_kwargs(evidencia_visual=[fx.evidence("cuixa.sartori.D")]))

    def test_evidencia_amb_etiqueta_diferent_de_la_mascara(self):
        with pytest.raises(ValueError, match="etiqueta"):
            RegionObservation(**_region_kwargs(evidencia_visual=[fx.evidence("cuixa.adductor_major.E", 7)]))

    def test_mascara_d_un_altre_muscul(self):
        with pytest.raises(ValueError, match="màscara és de"):
            RegionObservation(**_region_kwargs(segmentacio=fx.mask(MuscleId("cuixa", "sartori", "E"))))

    def test_grau_expert_dins_escales_derivades(self):
        exp = ValorEscala("mercuri_intern_0_5", AV, 3, origen="expert")
        with pytest.raises(ValueError, match="grau derivat mai substitueix"):
            RegionObservation(**_region_kwargs(escales={"mercuri_intern_0_5": exp}))

    def test_grau_derivat_dins_escales_expert(self):
        der = ValorEscala("mercuri_intern_0_5", AV, 3, origen="motor1")
        with pytest.raises(ValueError, match="només admet 'expert'"):
            RegionObservation(**_region_kwargs(escales_expert={"mercuri_intern_0_5": der}))

    def test_clau_d_escala_incoherent(self):
        v = ValorEscala("fischer", AV, 2, origen="motor1")
        with pytest.raises(ValueError, match="no coincideix"):
            RegionObservation(**_region_kwargs(escales={"mercuri_intern_0_5": v}))

    def test_grau_derivat_i_expert_conviuen_sense_substituir_se(self):
        exp = ValorEscala("mercuri_intern_0_5", AV, 4, origen="expert")
        r = RegionObservation(**_region_kwargs(escales_expert={"mercuri_intern_0_5": exp}))
        d = r.to_dict()
        assert d["escales"]["mercuri_intern_0_5"]["valor"] == 3
        assert d["escales_expert"]["mercuri_intern_0_5"]["valor"] == 4

    def test_ruta_c_valida_sense_mascara(self):
        d = fx.expert_region().to_dict()
        assert "segmentacio" not in d
        assert "etiqueta_mascara" not in d["evidencia_visual"][0]

    def test_ruta_c_amb_mesura_motor1_es_rebutja(self):
        r = fx.expert_region()
        kw = dict(r.__dict__)
        kw["mesures"] = {"volum": Mesura(AV, 10.0, "cm3", origen="motor1")}
        with pytest.raises(ValueError, match="no té màscara"):
            RegionObservation(**kw)

    def test_ruta_c_amb_escales_derivades_es_rebutja(self):
        r = fx.expert_region()
        kw = dict(r.__dict__)
        kw["escales"] = {"fischer": ValorEscala("fischer", AV, 1, origen="motor1")}
        with pytest.raises(ValueError, match="sense màscara"):
            RegionObservation(**kw)

    def test_valors_dels_mapes_han_de_ser_del_tipus_correcte(self):
        with pytest.raises(TypeError):
            RegionObservation(**_region_kwargs(mesures={"volum": {"estat": "avaluable"}}))

    def test_iter_no_avaluable_recull_mesures_i_graus(self):
        camins = [p for p, _ in fx.motor1_region().iter_no_avaluable()]
        assert camins == ["mesures.pdff", "escales.garches_atrofia"]


# --------------------------------------------------------------------------------------------- Troballes, revisió i Motor 2

class TestFindingsAndMotor2:
    def test_finding_sense_camps_suport(self):
        with pytest.raises(ValueError, match="ancorar"):
            Finding("f1", "cuixa.sartori.D", "afirmació", [], [], "motor1")

    def test_finding_estat_per_defecte_proposada(self):
        assert Finding("f1", None, "afirmació", ["regions[cuixa.sartori.D].mesures.volum"], [], "motor1").estat == "proposada"

    def test_review_decision_corregir_sense_correccio(self):
        with pytest.raises(ValueError):
            ReviewDecision("f1", "corregir")
        with pytest.raises(ValueError):
            ReviewDecision("f1", "no_avaluable")
        with pytest.raises(ValueError):
            ReviewDecision("f1", "esborrar")  # type: ignore[arg-type]

    def test_audit_entry_estats_tancats(self):
        with pytest.raises(ValueError):
            AuditEntry("2026-12-12T10:00:00+01:00", "metge1", "f1", "proposada", "tancada")  # type: ignore[arg-type]

    def test_sign_result_no_avaluable_necessita_codi(self):
        with pytest.raises(ValueError):
            SignResult("trefoil", "Font fictícia", [], [], ["c1"], None, None, NA)
        s = SignResult("trefoil", "Font fictícia", [], [], ["c1"], None, None, NA,
                       MotiuNoAvaluable.LLINDAR_NO_CALIBRAT, "Sense llindar calibrat")
        assert s.to_dict()["motiu_codi"] == "LLINDAR_NO_CALIBRAT"

    def test_sign_result_rendiment_fora_de_rang(self):
        with pytest.raises(ValueError):
            SignResult("trefoil", "Font", ["c1"], [], [], {"especificitat": 99.2}, None, AV)

    def test_disease_score_abstencio(self):
        with pytest.raises(ValueError):
            DiseaseScore("DMD", 50.0, 0.5, [], [], [], abstencio=True, motiu_abstencio="cobertura baixa")
        with pytest.raises(ValueError):
            DiseaseScore("DMD", None, 0.0, [], [], [], abstencio=True)
        with pytest.raises(ValueError):
            DiseaseScore("DMD", None, 0.5, [], [], [], abstencio=False)
        ok = DiseaseScore("DMD", None, 0.0, [], [], ["cuixa.sartori.D"], abstencio=True, motiu_abstencio="denominador 0")
        assert ok.S is None

    @pytest.mark.parametrize("S,cob", [(100.1, 0.5), (-1.0, 0.5), (50.0, 1.5)])
    def test_disease_score_rangs(self, S, cob):
        with pytest.raises(ValueError):
            DiseaseScore("DMD", S, cob, [], [], [], abstencio=False)

    def test_suggestion(self):
        s = Suggestion("text", ["li_2015"], [DiseaseScore("COL6", 50.0, 1.0, [], [], [], abstencio=False)])
        assert s.conjunt_conformal is None
