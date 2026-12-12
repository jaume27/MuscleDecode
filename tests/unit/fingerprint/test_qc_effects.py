"""Tests dels efectes del QC sobre les mesures (JR-2, D5/C9): ``processing/fingerprint/qc_effects.py``.

Comproven la taula «incidència → mesures afectades → codi», l'abast, la propagació als valors
derivats i a ``no_avaluable[]``, que mai surt un 0, la idempotència i la validesa del fingerprint.
Totes les dades són fictícies; **no** es valida cap criteri clínic.
"""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

import pytest

from muscledecode.model.types import (
    Estat,
    EvidenciaVisual,
    Mesura,
    MotiuNoAvaluable,
    MuscleId,
    RegionObservation,
    SequenceClass,
)
from muscledecode.model.validate import validate_fingerprint
from muscledecode.processing.fingerprint import FingerprintBuildError, build_fingerprint
from muscledecode.processing.fingerprint.qc_effects import (
    EFECTES_CAPACITATS,
    EFECTES_INCIDENCIES,
    SENSE_EFECTE,
    QCEffectsError,
    apply_qc_effects,
)

import r4_fp_fixtures as fx

ROOT = Path(__file__).resolve().parents[3]
CAPS_PDFF = {**fx.ALL_TRUE, "pdff": True}


# --------------------------------------------------------------------------------------------- dades

def _m(valor: float, unitat: str, **kw) -> Mesura:
    return Mesura(Estat.AVALUABLE, valor, unitat, origen="motor1", **kw)


def _mesures(volum: float = 100.0) -> dict[str, Mesura]:
    return {
        "fraccio_area_greix_t1": fx.fat(20.0),
        "n_focus": _m(2.0, "focus"),
        "focus_max_mm2": _m(14.0, "mm2"),
        "volum": fx.vol(volum),
        "csa_max": _m(9.5, "cm2"),
        "pdff": _m(12.0, "%", sequencia=SequenceClass.DIXON_FF),
    }


def _region(estacio: str, muscul: str, lat: str, etiqueta: int, *, compartiment=None, mesures=None,
            distribucio=None, contralateral=None) -> RegionObservation:
    base = fx.region(muscul, lat, etiqueta, compartiment=compartiment,
                     mesures=mesures if mesures is not None else _mesures())
    mid = MuscleId(estacio, muscul, lat, compartiment)  # type: ignore[arg-type]
    return dataclasses.replace(
        base, muscle=mid, segmentacio=dataclasses.replace(base.segmentacio, muscle=mid),
        distribucio=distribucio or {}, contralateral=contralateral or {},
        evidencia_visual=[EvidenciaVisual(mid.id_regio, 1, (0.0, 0.0, 0.0), etiqueta)],
    )


def _regions() -> list[RegionObservation]:
    return [
        _region("cuixa", "sartori", "D", 10, compartiment="anterior"),
        _region("cuixa", "gracil", "E", 12, compartiment="medial"),
        _region("cuixa", "adductor_major", "E", 11, compartiment="medial", mesures=_mesures(300.0)),
        _region("cama", "soli", "D", 20, compartiment="posterior"),
    ]


def _inc(tipus: str, abast: str, efecte: str = "efecte declarat pel QC", **detall) -> dict:
    return {"tipus": tipus, "abast": abast, "efecte": efecte, "detall": detall}


def _build(incidencies=(), *, caps=None, regions=None, seqs=(SequenceClass.T1, SequenceClass.DIXON_FF)):
    qc = fx.FakeQC(incidencies=list(incidencies), capacitats=dict(caps or CAPS_PDFF))
    return build_fingerprint(**fx.build_kwargs(qc=qc, regions=regions if regions is not None else _regions(),
                                               series=fx.series(*seqs)))


def _reg(fp, rid: str) -> dict:
    return next(r for r in fp["regions"] if r["id_regio"] == rid)


def _camps(fp) -> dict[str, dict]:
    return {n["camp"]: n for n in fp["no_avaluable"]}


def _assert_na(fp, rid: str, camp: str, codi: str, *frags: str) -> None:
    bloc, clau = camp.split(".", 1)
    m = _reg(fp, rid)[bloc][clau]
    assert m["estat"] == "no_avaluable" and m["motiu_codi"] == codi
    assert "valor" not in m and "unitat" not in m and "incertesa" not in m  # absent, mai 0
    for f in frags:
        assert f in m["motiu"], (f, m["motiu"])
    n = _camps(fp)[f"regions[{rid}].{camp}"]
    assert n["motiu_codi"] == codi and n["id_regio"] == rid and n["motiu"] == m["motiu"]


def _assert_ok(fp, rid: str, camp: str) -> None:
    bloc, clau = camp.split(".", 1)
    assert _reg(fp, rid)[bloc][clau]["estat"] == "avaluable", (rid, camp)
    assert f"regions[{rid}].{camp}" not in _camps(fp)


# --------------------------------------------------------------------------------------------- base

def test_sense_incidencies_no_canvia_cap_mesura():
    regs = _regions()
    assert apply_qc_effects(regs, [], CAPS_PDFF, fx.series(SequenceClass.T1)) == regs
    fp = _build()
    for r in fp["regions"]:
        assert all(m["estat"] == "avaluable" for m in r["mesures"].values())


# --------------------------------------------------------------------------------------------- truncament

def test_truncament_volum_no_avaluable_amb_codi_i_motiu_tracable():
    inc = _inc("truncament", "cuixa.sartori.D", "cobertura parcial del múscul (volum complet no avaluable)",
               en_pla=False, en_z=True, talls=(0, 1))
    fp = _build([inc])
    _assert_na(fp, "cuixa.sartori.D", "mesures.volum", "QC_ARTEFACTE",
               "truncament", "qc.incidencies[0]", "cuixa.sartori.D", "volum complet no avaluable")
    m = _reg(fp, "cuixa.sartori.D")["mesures"]["volum"]
    assert m["origen"] == "motor1" and m["parametres"]["efecte_qc"] == "qc.incidencies[0]"
    # La resta de mesures de la regió i les altres regions no canvien (abast = una regió).
    for camp in ("mesures.csa_max", "mesures.fraccio_area_greix_t1", "mesures.pdff", "escales.mercuri_intern_0_5"):
        _assert_ok(fp, "cuixa.sartori.D", camp)
    for rid in ("cuixa.gracil.E", "cuixa.adductor_major.E", "cama.soli.D"):
        _assert_ok(fp, rid, "mesures.volum")
    validate_fingerprint(fp)


def test_truncament_es_propaga_als_agregats():
    fp = _build([_inc("truncament", "cuixa.gracil.E")])
    agg = next(a for a in fp["agregats"] if "cuixa.gracil.E" in a["membres"] and a["nivell"] == "compartiment")
    assert agg["mesures"]["volum"]["estat"] == "no_avaluable"
    assert agg["mesures"]["volum"]["motiu_codi"] == "QC_ARTEFACTE"
    assert _camps(fp)[f"agregats[{agg['id']}].mesures.volum"]["motiu_codi"] == "QC_ARTEFACTE"


def test_truncament_d_una_regio_absent_no_afecta_cap_altra():
    fp = _build([_inc("truncament", "cuixa.vast_lateral.D")])
    for r in fp["regions"]:
        assert r["mesures"]["volum"]["estat"] == "avaluable"


# --------------------------------------------------------------------------------------------- talls oblics

def test_talls_oblics_arees_no_avaluables_nomes_a_l_estacio_i_costat_de_l_os():
    inc = _inc("talls_oblics", "femur.D", "cal reformatar perpendicular a l'os abans de mesurar àrees",
               lateralitat="D", angle_graus=22.0, n_talls=8)
    fp = _build([inc])
    for camp in ("mesures.csa_max", "mesures.focus_max_mm2", "mesures.n_focus"):
        _assert_na(fp, "cuixa.sartori.D", camp, "QC_ARTEFACTE", "talls_oblics", "femur.D")
    for camp in ("mesures.volum", "mesures.fraccio_area_greix_t1", "mesures.pdff"):
        _assert_ok(fp, "cuixa.sartori.D", camp)
    # Costat esquerre de la cuixa i cama dreta (tíbia): sense canvis.
    for rid in ("cuixa.gracil.E", "cuixa.adductor_major.E", "cama.soli.D"):
        _assert_ok(fp, rid, "mesures.csa_max")


def test_talls_oblics_de_la_tibia_afecta_la_cama():
    fp = _build([_inc("talls_oblics", "tibia.D")])
    _assert_na(fp, "cama.soli.D", "mesures.csa_max", "QC_ARTEFACTE", "tibia.D")
    _assert_ok(fp, "cuixa.sartori.D", "mesures.csa_max")


def test_talls_oblics_amb_abast_sense_format_falla_en_tancat():
    fp = _build([_inc("talls_oblics", "desconegut")])
    for r in fp["regions"]:
        assert r["mesures"]["csa_max"]["estat"] == "no_avaluable"


# --------------------------------------------------------------------------------------------- FF

def test_intercanvi_greix_aigua_pdff_no_avaluable_amb_el_seu_codi():
    inc = _inc("intercanvi_greix_aigua", "fused_ff", "PDFF dels músculs de la zona → no_avaluable (INTERCANVI_GREIX_AIGUA)",
               talls=(3, 5), n_voxels=40)
    fp = _build([inc])
    for r in fp["regions"]:
        _assert_na(fp, r["id_regio"], "mesures.pdff", "INTERCANVI_GREIX_AIGUA", "intercanvi_greix_aigua", "fused_ff")
        _assert_ok(fp, r["id_regio"], "mesures.fraccio_area_greix_t1")
    agg = next(a for a in fp["agregats"] if "pdff" in a["mesures"])
    assert agg["mesures"]["pdff"]["motiu_codi"] == "INTERCANVI_GREIX_AIGUA"


def test_rang_fisic_ff_pdff_no_avaluable_i_capacitat_falsa_valida():
    """Amb el mapa FF fora de rang, el QC posa capacitats.pdff = False: la PDFF avaluable ja no
    contradiu la capacitat (V7) perquè l'efecte la fa no_avaluable abans de validar."""
    inc = _inc("rang_fisic_ff", "sint.dixon_ff.1", "error d'escala: s'atura el càlcul de PDFF", minim=-3.0, maxim=140.0)
    fp = _build([inc], caps={**CAPS_PDFF, "pdff": False})
    for r in fp["regions"]:
        _assert_na(fp, r["id_regio"], "mesures.pdff", "QC_ARTEFACTE", "rang_fisic_ff", "s'atura el càlcul de PDFF")
    assert fp["capacitats"]["pdff"] is False
    validate_fingerprint(fp)


def test_primera_incidencia_guanya():
    fp = _build([_inc("intercanvi_greix_aigua", "fused_ff"), _inc("rang_fisic_ff", "fused_ff")])
    _assert_na(fp, "cuixa.sartori.D", "mesures.pdff", "INTERCANVI_GREIX_AIGUA", "qc.incidencies[0]")


# --------------------------------------------------------------------------------------------- sense efecte i desconeguts

@pytest.mark.parametrize("tipus", sorted(SENSE_EFECTE))
def test_incidencies_sense_efecte_no_canvien_cap_mesura(tipus):
    regs = _regions()
    out = apply_qc_effects(regs, [_inc(tipus, "sint.t1.1")], CAPS_PDFF, fx.series(SequenceClass.T1))
    assert [r.to_dict() for r in out] == [r.to_dict() for r in regs]


def test_moviment_entre_estacions_al_fingerprint_no_invalida_mesures():
    fp = _build([_inc("moviment_entre_estacions", "sint.t1.1", "registre rígid pendent; revisar contorns al solapament")])
    assert not [n for n in fp["no_avaluable"] if n["camp"].startswith("regions[")]
    assert fp["qc"]["incidencies"][0]["tipus"] == "moviment_entre_estacions"


@pytest.mark.parametrize("tipus", ["buits_material", "biaix_n4"])
def test_avisos_po7_es_conserven_al_fingerprint(tipus):
    fp = _build([_inc(tipus, "sint.t1.1")])
    assert fp["qc"]["incidencies"][0]["tipus"] == tipus
    assert not [n for n in fp["no_avaluable"] if n["camp"].startswith("regions[")]


def test_tipus_desconegut_falla_en_tancat():
    with pytest.raises(FingerprintBuildError, match="desconegut"):
        _build([_inc("ghosting_nou", "sint.t1.1")])


@pytest.mark.parametrize("falta", ["tipus", "abast", "efecte"])
def test_incidencia_incompleta_falla_en_tancat(falta):
    inc = _inc("truncament", "cuixa.sartori.D")
    del inc[falta]
    with pytest.raises(QCEffectsError, match=falta):
        apply_qc_effects(_regions(), [inc], CAPS_PDFF, fx.series(SequenceClass.T1))


def test_totes_les_incidencies_de_run_qc_son_a_la_taula():
    """Cada ``_inc("<tipus>", ...)`` de ``processing/qc/report.py`` (R2) té fila a la taula o és
    declarat sense efecte. Es llegeix el codi font (cap import de R2 al codi de R4)."""
    text = (ROOT / "muscledecode" / "processing" / "qc" / "report.py").read_text(encoding="utf-8")
    tipus = set(re.findall(r"_inc\(\s*\"([a-z0-9_]+)\"", text))
    assert {"truncament", "talls_oblics", "intercanvi_greix_aigua", "rang_fisic_ff", "buits_material", "biaix_n4"} <= tipus
    assert tipus <= set(EFECTES_INCIDENCIES) | set(SENSE_EFECTE), tipus - set(EFECTES_INCIDENCIES) - set(SENSE_EFECTE)
    assert not set(EFECTES_INCIDENCIES) & set(SENSE_EFECTE)


def test_la_taula_nomes_fa_servir_codis_i_camps_coneguts():
    for e in EFECTES_INCIDENCIES.values():
        assert isinstance(e.motiu_codi, MotiuNoAvaluable) and e.abast in ("regio", "os", "global")
        assert e.camps and all(c.split(".", 1)[0] in ("mesures", "escales") for c in e.camps)
    for cap, e in EFECTES_CAPACITATS.items():
        assert cap in fx.ALL_TRUE and e.sequencies and e.camps


# --------------------------------------------------------------------------------------------- capacitats

def test_grau_t1_fals_sense_t1_sequencia_absent():
    fp = _build(caps={**CAPS_PDFF, "grau_t1": False}, seqs=(SequenceClass.STIR, SequenceClass.DIXON_FF))
    for r in fp["regions"]:
        rid = r["id_regio"]
        for camp in ("mesures.fraccio_area_greix_t1", "mesures.n_focus", "mesures.focus_max_mm2",
                     "escales.mercuri_intern_0_5"):
            _assert_na(fp, rid, camp, "SEQUENCIA_ABSENT", "capacitats.grau_t1", "T1")
        for camp in ("mesures.volum", "mesures.csa_max", "mesures.pdff"):
            _assert_ok(fp, rid, camp)
    g = _reg(fp, "cuixa.sartori.D")["escales"]["mercuri_intern_0_5"]
    assert "valor" not in g and "origen_llindars" not in g and g["derivat_de"] == ["fraccio_area_greix_t1"]
    validate_fingerprint(fp)


def test_grau_t1_fals_amb_t1_present_no_es_sequencia_absent():
    fp = _build(caps={**CAPS_PDFF, "grau_t1": False})
    _assert_na(fp, "cuixa.sartori.D", "mesures.fraccio_area_greix_t1", "QC_ARTEFACTE", "capacitats.grau_t1")


# --------------------------------------------------------------------------------------------- derivats

def test_grau_derivat_d_una_mesura_invalidada_tambe_no_avaluable():
    """Un grau amb ``derivat_de`` cap a una mesura que el QC invalida no pot quedar avaluable."""
    regs = [_region("cuixa", "sartori", "D", 10, compartiment="anterior")]
    regs[0] = dataclasses.replace(regs[0], escales={"mercuri_intern_0_5": dataclasses.replace(
        regs[0].escales["mercuri_intern_0_5"], derivat_de=["mesures.volum"])})
    [out] = apply_qc_effects(regs, [_inc("truncament", "cuixa.sartori.D")], CAPS_PDFF, fx.series(SequenceClass.T1))
    g = out.escales["mercuri_intern_0_5"]
    assert g.estat is Estat.NO_AVALUABLE and g.valor is None and g.motiu_codi is MotiuNoAvaluable.QC_ARTEFACTE
    assert "Derivada de mesures.volum" in g.motiu and "truncament" in g.motiu


def test_contralateral_i_distribucio_derivats_es_propaguen_a_la_parella():
    parella = ["cuixa.sartori.D", "cuixa.sartori.E"]
    ai = _m(4.0, "%", parametres={"mesura_font": "volum", "parella": parella, "definicio": "D − E"})
    dg = _m(1.0, "pp", parametres={"mesura_font": "fraccio_area_greix_t1", "parella": parella})
    dist = {"greix_periferia": _m(30.0, "%", parametres={"mesura_font": "fraccio_area_greix_t1"})}
    regs = [
        _region("cuixa", "sartori", "D", 10, compartiment="anterior",
                contralateral={"index_asimetria_volum": ai, "delta_greix_pp": dg}, distribucio=dist),
        _region("cuixa", "sartori", "E", 11, compartiment="anterior",
                contralateral={"index_asimetria_volum": ai, "delta_greix_pp": dg}, distribucio=dist),
    ]
    fp = _build([_inc("truncament", "cuixa.sartori.E")], regions=regs)
    for rid in parella:  # el volum de l'esquerre invalida l'índex dels dos costats
        _assert_na(fp, rid, "contralateral.index_asimetria_volum", "QC_ARTEFACTE",
                   "Derivada de mesures.volum de cuixa.sartori.E", "truncament")
        _assert_ok(fp, rid, "contralateral.delta_greix_pp")
        _assert_ok(fp, rid, "distribucio.greix_periferia")
    _assert_ok(fp, "cuixa.sartori.D", "mesures.volum")
    fp2 = _build(regions=regs, caps={**CAPS_PDFF, "grau_t1": False}, seqs=(SequenceClass.DIXON_FF,))
    for rid in parella:
        _assert_na(fp2, rid, "distribucio.greix_periferia", "SEQUENCIA_ABSENT", "fraccio_area_greix_t1")
        _assert_na(fp2, rid, "contralateral.delta_greix_pp", "SEQUENCIA_ABSENT")
    validate_fingerprint(fp2)


# --------------------------------------------------------------------------------------------- regles generals

def test_no_sobreescriu_un_no_avaluable_existent():
    mes = {**_mesures(), "volum": fx.na(MotiuNoAvaluable.MASCARA_INSUFICIENT, "màscara amb 3 vòxels (< 10)")}
    regs = [_region("cuixa", "sartori", "D", 10, compartiment="anterior", mesures=mes)]
    fp = _build([_inc("truncament", "cuixa.sartori.D")], regions=regs)
    m = _reg(fp, "cuixa.sartori.D")["mesures"]["volum"]
    assert m["motiu_codi"] == "MASCARA_INSUFICIENT" and m["motiu"] == "màscara amb 3 vòxels (< 10)"
    assert "efecte_qc" not in m.get("parametres", {})


def test_mesures_expertes_no_es_toquen():
    mes = {**_mesures(), "volum": fx.vol(100.0, origen="expert")}
    regs = [_region("cuixa", "sartori", "D", 10, compartiment="anterior", mesures=mes)]
    [out] = apply_qc_effects(regs, [_inc("truncament", "cuixa.sartori.D")], CAPS_PDFF, fx.series(SequenceClass.T1))
    assert out.mesures["volum"] is mes["volum"]


def test_idempotent_no_modifica_entrades_i_mai_un_zero():
    regs = _regions()
    abans = [r.to_dict() for r in regs]
    incs = [_inc("truncament", "cuixa.sartori.D"), _inc("talls_oblics", "femur.E"),
            _inc("intercanvi_greix_aigua", "fused_ff")]
    caps = {**CAPS_PDFF, "grau_t1": False}
    seqs = fx.series(SequenceClass.STIR)
    un = apply_qc_effects(regs, incs, caps, seqs)
    dos = apply_qc_effects(un, incs, caps, seqs)
    assert [r.to_dict() for r in dos] == [r.to_dict() for r in un]
    assert [r.to_dict() for r in regs] == abans
    for r in un:
        for _, v in r.iter_no_avaluable():
            assert v.valor is None
    # Al fingerprint: cap valor 0 inventat i el mateix resultat dues vegades (determinista).
    fp = _build(incs, caps=caps, seqs=(SequenceClass.STIR, SequenceClass.DIXON_FF))
    assert json.dumps(fp, ensure_ascii=False) == json.dumps(
        _build(incs, caps=caps, seqs=(SequenceClass.STIR, SequenceClass.DIXON_FF)), ensure_ascii=False)
    for n in fp["no_avaluable"]:
        if n["camp"].startswith("regions["):
            bloc, clau = n["camp"].split("].", 1)[1].split(".", 1)
            assert "valor" not in _reg(fp, n["id_regio"])[bloc][clau]


def test_totes_les_incidencies_juntes_donen_un_fingerprint_valid():
    incs = [
        _inc("truncament", "cuixa.adductor_major.E"),
        _inc("talls_oblics", "femur.D"),
        _inc("intercanvi_greix_aigua", "fused_ff"),
        _inc("rang_fisic_ff", "sint.dixon_ff.1"),
        _inc("moviment_entre_estacions", "sint.t1.1"),
        _inc("gruix_tall", "sint.t1.1", gruix_tall_mm=8.0, maxim_mm=6.0),
        _inc("buit_cobertura", "fused", buit_mm=(10.0, 20.0)),
        _inc("z_reinicia", "sint.t1.1"),
        _inc("mascara_buida", "cuixa.vast_lateral.D"),
    ]
    fp = _build(incs, caps={**CAPS_PDFF, "pdff": False, "topografia": False})
    validate_fingerprint(fp)
    assert len(fp["qc"]["incidencies"]) == len(incs)
    _assert_na(fp, "cuixa.adductor_major.E", "mesures.volum", "QC_ARTEFACTE", "qc.incidencies[0]")
    _assert_na(fp, "cuixa.sartori.D", "mesures.csa_max", "QC_ARTEFACTE", "qc.incidencies[1]")
    _assert_na(fp, "cama.soli.D", "mesures.pdff", "INTERCANVI_GREIX_AIGUA", "qc.incidencies[2]")


def test_qcreport_real_de_r2_es_compatible():
    """Amb el ``QCReport`` real de R2 (només el contenidor, sense executar ``run_qc``)."""
    from muscledecode.processing.qc import QCReport

    qc = QCReport(puntuacio_estacio={"sint.t1.1": 0.9},
                  incidencies=[_inc("truncament", "cuixa.sartori.D", "cobertura parcial del múscul (volum complet no avaluable)")],
                  capacitats=dict(CAPS_PDFF), error_orientacio=False)
    fp = build_fingerprint(**fx.build_kwargs(qc=qc, regions=_regions(),
                                             series=fx.series(SequenceClass.T1, SequenceClass.DIXON_FF)))
    _assert_na(fp, "cuixa.sartori.D", "mesures.volum", "QC_ARTEFACTE", "truncament")
