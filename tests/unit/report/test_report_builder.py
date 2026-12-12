"""Tests de ``domain.report``: frases ancorades, terminologia, limitacions, troballes revisades,
determinisme i fallada en tancat (secció 9.4, contracte [PS 4.3], D16)."""

from __future__ import annotations

import copy
import random

import pytest

import r4_report_fixtures as rx

from muscledecode.domain.report import (
    Report, ReportContractError, ReportNotReadyError, ReportSentence, build_report, check_report,
    findings_from_fingerprint, render_report, resolve_camp)
from muscledecode.domain.report import phrasing as ph
from muscledecode.domain.report.contract import CAMP_PLANTILLA, SECTIONS
from muscledecode.model.types import DiseaseScore, EvidenciaVisual, ReviewDecision, Suggestion
from muscledecode.model.validate import FingerprintValidationError

FAT = "regions[cuixa.sartori.D].mesures.fraccio_area_greix_t1"


def _report(fp=None, decide=None, suggestions=None):
    fp = fp if fp is not None else rx.fingerprint_b()
    sm = rx.reviewed(fp, decide, suggestions)
    return fp, sm, build_report(fp, sm.findings.values())


# --------------------------------------------------------------------------------------------- contracte

def test_cada_frase_te_camp_i_les_de_regio_id_regio():
    fp, _, r = _report()
    for seccio, s in r.sentences():
        assert s.camp
        if s.camp != CAMP_PLANTILLA:
            resolve_camp(fp, s.camp)  # existeix
        if s.camp.startswith("regions["):
            assert s.id_regio == ph.parse_camp(s.camp)[1]
            assert s.evidencia and all(e.id_regio == s.id_regio for e in s.evidencia)
    assert tuple(r.seccions) == SECTIONS


def test_mai_fraccio_de_greix():
    _, _, r = _report()
    textos = [s.text for _, s in r.sentences()]
    assert any("proporció de l'àrea muscular amb senyal de greix en T1" in t for t in textos)
    for fmt in ("text", "html"):
        out = render_report(r, fmt).decode("utf-8").lower()
        assert "fracció de greix" not in out and "fraccio de greix" not in out
    assert not any(ph.FORBIDDEN.search(t) for t in textos)


def test_tots_els_no_avaluable_a_limitacions():
    fp, _, r = _report()
    lim = [s for s in r.seccions["limitacions"]]
    camps = {s.camp for s in lim}
    assert len(fp["no_avaluable"]) > 0
    for i, item in enumerate(fp["no_avaluable"]):
        assert f"no_avaluable[{i}]" in camps
        s = next(x for x in lim if x.camp == f"no_avaluable[{i}]")
        assert item["motiu_codi"] in s.text


def test_calibrat_localment_i_referencia_adulta_com_a_limitacio():
    _, _, r = _report()
    camps = {s.camp for s in r.seccions["limitacions"]}
    assert "regions[cuixa.gracil.E].escales.mercuri_intern_0_5.origen_llindars" in camps
    assert "regions[cuixa.adductor_major.E].escales.mercuri_intern_0_5.referencia_adulta" in camps
    text = render_report(r).decode()
    assert "calibrat localment" in text and "d'adults" in text


def test_limitacio_nomes_si_la_frase_en_depen():
    rebutja = lambda f: ReviewDecision(f.id, "rebutjar" if "adductor_major" in f.id else "acceptar")  # noqa: E731
    _, _, r = _report(decide=rebutja)
    camps = {s.camp for s in r.seccions["limitacions"]}
    assert not any("adductor_major.E].escales.mercuri_intern_0_5.referencia_adulta" in c for c in camps)
    assert not any("adductor_major" in s.camp for s in r.seccions["troballes"])  # rebutjada: no surt


def test_capacitats_i_qc_primer():
    _, _, r = _report()
    t = [s.camp for s in r.seccions["tecnica"]]
    assert t[0] == "proveniencia.ruta" and "capacitats" in t
    assert any(s.camp == "qc.no_avaluat[0]" for s in r.seccions["limitacions"])


def test_signes_com_a_concordanca():
    _, _, r = _report()
    ctx = [s for s in r.seccions["patrons"] if s.camp.startswith("signes[")]
    assert ctx and all(s.tipus == "context" for s in ctx)
    s = next(x for x in ctx if x.camp == "signes[signe_fictici_d]")
    assert s.text.startswith("Es compleixen 1 de 2 condicions del signe «signe_fictici_d» descrit per Font fictícia 2020")
    assert "especificitat publicada 90,0 %" in s.text and "no un diagnòstic" in s.text
    assert any("catàleg de signes i patrons és incomplet" in x.text for x in r.seccions["patrons"])


def test_marcada_no_avaluable_va_a_limitacions():
    def decide(f):
        if f.id == "regions[cuixa.sartori.D].mesures.volum":
            return ReviewDecision(f.id, "no_avaluable", motiu="artefacte")
        return ReviewDecision(f.id, "acceptar")
    _, _, r = _report(decide=decide)
    assert any(x.camp == "regions[cuixa.sartori.D].mesures.volum" and "marcat com a no avaluable" in x.text
               for x in r.seccions["limitacions"])
    assert not any(x.camp == "regions[cuixa.sartori.D].mesures.volum" for x in r.seccions["troballes"])


def test_correccio_sense_recalcul_no_tanca_l_informe():
    """D14: mentre no s'ha recalculat, el fingerprint té el valor antic; l'informe no es pot tancar."""
    fp = rx.fingerprint_b()
    sm = rx.reviewed(fp, decide=lambda f: ReviewDecision(f.id, "corregir", correccio={"poligon": [[0, 0], [1, 1], [2, 0]]})
                     if f.id == FAT else ReviewDecision(f.id, "acceptar"))
    assert not sm.can_close_report() and [f.id for f in sm.pending()] == [FAT]
    with pytest.raises(ReportNotReadyError, match="sense recalcular"):
        build_report(fp, sm.findings.values())


def test_correccio_recalculada_i_reacceptada():
    fp = rx.fingerprint_b()
    sm = rx.reviewed(fp, decide=lambda f: ReviewDecision(f.id, "corregir", correccio={"poligon": [[0, 0], [1, 1], [2, 0]]})
                     if f.id == FAT else ReviewDecision(f.id, "acceptar"))
    sm.reopen_after_recompute(FAT, "metge1")  # app ha recalculat i revalidat el fingerprint
    sm.apply(ReviewDecision(FAT, "acceptar"), "metge1")
    assert sm.can_close_report()
    r = build_report(fp, sm.findings.values())
    assert any(x.camp == FAT for x in r.seccions["troballes"])
    assert [(e.abans, e.despres) for e in sm.audit if e.finding_id == FAT] == [
        ("proposada", "corregida"), ("corregida", "proposada"), ("proposada", "acceptada")]


def test_troballa_sense_revisar_no_s_omet_en_silenci():
    fp, sm, _ = _report()
    fs = [f for f in sm.findings.values() if f.id != FAT]
    with pytest.raises(ReportNotReadyError, match="sense revisar"):
        build_report(fp, fs)


def test_troballa_d_un_fingerprint_anterior_es_rebutja():
    fp_amb_signes, sm, _ = _report()
    fp_sense = rx.fingerprint_b(with_signs=False)
    with pytest.raises(ReportNotReadyError, match="ja no proposa"):
        build_report(fp_sense, sm.findings.values())


def _fp_amb_dues_asimetries():
    from r4_fp_fixtures import build_kwargs, fat, region
    from muscledecode.processing.fingerprint import build_fingerprint
    regions = [region("sartori", "D", 10, mesures={"fraccio_area_greix_t1": fat(20.0)}),
               region("sartori", "E", 11, mesures={"fraccio_area_greix_t1": fat(30.0)}),
               region("gracil", "D", 12, mesures={"fraccio_area_greix_t1": fat(40.0)}),
               region("gracil", "E", 13, mesures={"fraccio_area_greix_t1": fat(20.0)})]
    fp = build_fingerprint(**build_kwargs(regions=regions))
    assert len(fp["troballes_atipiques"]) == 2
    return fp


def test_id_de_troballa_atipica_estable_si_la_llista_canvia_d_ordre():
    fp = _fp_amb_dues_asimetries()
    rebutjar = lambda f: ReviewDecision(f.id, "rebutjar" if f.id.startswith("atipica:") and "sartori" in f.id else "acceptar")
    sm = rx.reviewed(fp, decide=rebutjar)
    reordenat = copy.deepcopy(fp)
    reordenat["troballes_atipiques"].reverse()  # p. ex. després d'un recàlcul
    for doc in (fp, reordenat):
        r = build_report(doc, sm.findings.values())
        [s] = [x for x in r.seccions["troballes"] if x.camp.startswith("troballes_atipiques[")]
        assert all("gracil" in c for c in resolve_camp(doc, s.camp)["camps_suport"])  # l'acceptada, mai la rebutjada


def test_hipotesi_marcada_no_avaluable_sense_frase_contradictoria():
    scores = [DiseaseScore("FICTICIA_1", 75.0, 0.5, ["a"], [], [], abstencio=False)]
    sug = [Suggestion("Perfils ficticis", [], scores)]
    fp = rx.fingerprint_b(with_signs=False)
    _, _, r = _report(fp, decide=lambda f: ReviewDecision(f.id, "no_avaluable", motiu="x") if f.origen == "motor2"
                      else ReviewDecision(f.id, "acceptar"), suggestions=sug)
    textos = [s.text for s in r.seccions["patrons"]]
    assert textos[0].startswith("Hipòtesi FICTICIA_1: marcada com a no avaluable")
    assert not any(t.startswith("Cap patró revisat") for t in textos)
    assert not any("rànquing exploratori" in t for t in textos)


def test_observacio_i_mesura_separades():
    _, _, r = _report()
    tipus = {s.tipus for s in r.seccions["troballes"]}
    assert tipus == {"observacio", "mesura"}
    text = render_report(r).decode()
    assert text.index("Observacions:") < text.index("Mesures:")


def test_motor2_com_a_hipotesi_mai_probabilitat():
    scores = [DiseaseScore("FICTICIA_1", 75.0, 0.5, ["a"], [], [], abstencio=False),
              DiseaseScore("FICTICIA_2", None, 0.0, [], [], ["b"], abstencio=True, motiu_abstencio="x")]
    sug = [Suggestion("Perfils ficticis", [], scores)]
    fp = rx.fingerprint_b()
    fs = findings_from_fingerprint(fp, sug)
    assert [f.id for f in fs if f.origen == "motor2"] == ["motor2[FICTICIA_1]"]  # abstenció: no és troballa
    _, _, r = _report(fp, suggestions=sug)
    [h] = [s for s in r.seccions["patrons"] if s.tipus == "hipotesi"]
    assert "75,0 sobre 100" in h.text and "No és una probabilitat diagnòstica" in h.text
    assert "%" not in h.text.split("(")[0]  # S no es presenta com a percentatge


def test_ruta_c():
    fp = rx.fingerprint_c()
    _, _, r = _report(fp)
    [s] = [x for x in r.seccions["troballes"] if x.camp.startswith("regions[")]
    assert "llegit per un expert" in s.text and s.evidencia[0].etiqueta_mascara is None
    assert r.seccions["tecnica"][0].text.startswith("Informe a partir d'anotacions expertes")


# --------------------------------------------------------------------------------------------- determinisme

def test_sortida_identica_en_dues_execucions():
    a = [render_report(_report()[2], f) for f in ("text", "html")]
    b = [render_report(_report()[2], f) for f in ("text", "html")]
    assert a == b


def test_l_ordre_de_les_troballes_no_canvia_l_informe():
    fp, sm, r = _report()
    fs = list(sm.findings.values())
    random.Random(4).shuffle(fs)
    assert render_report(build_report(fp, fs)) == render_report(r)


def test_build_report_no_modifica_el_fingerprint():
    fp = rx.fingerprint_b()
    abans = copy.deepcopy(fp)
    _report(fp)
    assert fp == abans


# --------------------------------------------------------------------------------------------- fallada en tancat

def test_no_es_tanca_amb_pendents():
    fp = rx.fingerprint_b()
    sm = rx.reviewed(fp, decide=lambda f: None if f.id == FAT else ReviewDecision(f.id, "acceptar"))
    assert not sm.can_close_report()
    with pytest.raises(ReportNotReadyError, match="pendents"):
        build_report(fp, sm.findings.values())


def test_fingerprint_invalid_no_dona_informe():
    fp, sm, _ = _report()
    bad = copy.deepcopy(fp)
    bad["regions"][0]["mesures"]["volum"].pop("unitat")
    with pytest.raises(FingerprintValidationError):
        build_report(bad, sm.findings.values())


def test_troballa_amb_camp_inexistent():
    fp, sm, _ = _report()
    fs = list(sm.findings.values())
    import dataclasses
    fs[0] = dataclasses.replace(fs[0], camps_suport=["regions[cuixa.sartori.D].mesures.no_existeix"])
    with pytest.raises(ReportContractError, match="no existeix"):
        build_report(fp, fs)


def test_troballes_repetides_i_plantilla_desconeguda():
    fp, sm, _ = _report()
    fs = list(sm.findings.values())
    with pytest.raises(ValueError, match="repetides"):
        build_report(fp, fs + fs[:1])
    with pytest.raises(ValueError, match="plantilla"):
        build_report(fp, fs, template="../../secrets.j2")


def _with(r: Report, seccio: str, s: ReportSentence) -> Report:
    sec = dict(r.seccions)
    sec[seccio] = sec[seccio] + (s,)
    return Report(seccions=sec, capcalera=r.capcalera, plantilla=r.plantilla)


@pytest.mark.parametrize("seccio,frase,match", [
    ("troballes", ReportSentence("Sartori dret: fracció de greix de 20 %.", "cuixa.sartori.D", FAT), "prohibida"),
    ("troballes", ReportSentence("Hi ha 3 músculs afectats.", None, CAMP_PLANTILLA), "xifres"),
    ("troballes", ReportSentence("Valor de 20 %.", None, "regions[cuixa.sartori.D].mesures.inventada"), "no existeix"),
    ("troballes", ReportSentence("Valor de 20 %.", "cuixa.gracil.E", FAT), "no coincideix"),
    ("limitacions", ReportSentence("Compatibilitat 50.", None, "motor2[X]"), "només pot anar a «patrons»"),
    ("troballes", ReportSentence("Valor de 20 %.", "cuixa.sartori.D", FAT,
                                 (EvidenciaVisual("cuixa.gracil.E", 1, (0.0, 0.0, 0.0), 12),)), "evidència"),
])
def test_check_report_detecta_violacions(seccio, frase, match):
    fp, _, r = _report()
    with pytest.raises(ReportContractError, match=match):
        check_report(_with(r, seccio, frase), fp)


def test_check_report_exigeix_tots_els_no_avaluable():
    fp, _, r = _report()
    sec = dict(r.seccions)
    sec["limitacions"] = tuple(s for s in sec["limitacions"] if s.camp != "no_avaluable[0]")
    with pytest.raises(ReportContractError, match=r"no_avaluable\[0\]"):
        check_report(Report(seccions=sec, capcalera=r.capcalera), fp)


def test_frase_sense_camp_no_es_pot_crear():
    with pytest.raises(ValueError, match="camp"):
        ReportSentence("Text", None, "")


# --------------------------------------------------------------------------------------------- redacció

def test_redaccio():
    assert ph.fmt_number(20.0) == "20,0" and ph.fmt_number(3) == "3"
    assert ph.region_name("cuixa.adductor_major.E") == "adductor major esquerre"
    assert ph.de("adductor major") == "de l'adductor major" and ph.de("sartori") == "del sartori"
    assert ph.describe_camp("capacitats.pdff") == "capacitat «PDFF (Dixon)»"
    assert ph.term("clau_nova") == "«clau_nova»"  # no s'inventen noms
    assert ph.humanize_keys("fraccio_area_greix_t1: diferència") .startswith("proporció de l'àrea muscular")
    with pytest.raises(ValueError):
        ph.fmt_number(float("nan"))
    assert ph.FORBIDDEN.search("Fracció de greix") and not ph.FORBIDDEN.search("fracció de greix física (PDFF)")


# --------------------------------------------------------------------------------------------- integració amb R3

def test_informe_del_fantoma_de_r3_si_esta_disponible():
    synth = pytest.importorskip("tools.synthetic")
    import numpy as np

    from muscledecode.model.types import Estat, Mesura, RegionObservation
    from muscledecode.processing.fingerprint import build_fingerprint

    _, mascares, veritat = synth.make_phantom(seed=0)
    regs = []
    for rid in sorted(mascares):
        mm = mascares[rid]
        k = int(np.argmax(mm.data.sum(axis=(1, 2))))
        j, i = (float(v.mean()) for v in np.nonzero(mm.data[k]))
        ras = mm.geometry.affine_ras @ np.array([i, j, k, 1.0])
        regs.append(RegionObservation(
            muscle=mm.muscle, segmentacio=mm,
            mesures={"fraccio_area_greix_t1": Mesura(Estat.AVALUABLE, 100.0 * veritat["fraccio_area_greix"][rid], "%",
                                                     metode="veritat del fantoma (test)", origen="motor1")},
            escales={}, distribucio={}, contralateral={}, etiquetes_morfologiques=[], localitzacio={},
            evidencia_visual=[EvidenciaVisual(rid, k, tuple(float(v) for v in ras[:3]), mm.etiqueta_mascara)],
        ))
    fp = build_fingerprint(**rx.fpx.build_kwargs(regions=regs, referencies={}))
    sm = rx.reviewed(fp)
    r = build_report(fp, sm.findings.values())
    fat = [s for s in r.seccions["troballes"] if s.camp.endswith("fraccio_area_greix_t1")]
    assert len(fat) == 16 and all(s.evidencia for s in fat)
    assert "fracció de greix" not in render_report(r).decode().lower()
