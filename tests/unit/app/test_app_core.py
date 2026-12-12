"""`app`: sessió, bus d'esdeveniments, configuració i casos d'ús (sense Qt, dades sintètiques)."""
from __future__ import annotations

import dataclasses
import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest

from muscledecode.app import (
    AnalysisFinished,
    AnalysisProgress,
    CloseStudy,
    ConfigError,
    EventBus,
    OpenStudy,
    RunAnalysis,
    Session,
    StudyClosed,
    StudyOpened,
    load_config,
)
from muscledecode.app.config import DEFAULT_CONFIG_PATH
from tools.subproces_net import executa_python_net
from muscledecode.app.usecases.run_analysis import CADENA, AnalysisError, validated_sections
from muscledecode.app.usecases.etapes import Etapes, _opcional
from muscledecode.app.config import Config
from muscledecode.model.types import (Estat, EvidenciaVisual, Mesura, MuscleId, RegionObservation,
                                      SequenceClass, ValorEscala)
from muscledecode.model.validate import validate_fingerprint
from muscledecode.processing.preproc import fuse_stations
from muscledecode.processing.segmentation import ExpertImportSegmenter
from muscledecode.io import StudyReadError, StudyRef, synthetic_ref
from muscledecode.processing.qc.report import DEFAULT_QC_PARAMS

ARREL = Path(__file__).resolve().parents[3]


class Recorder:
    def __init__(self, bus, *types):
        self.events = []
        for t in types:
            bus.subscribe(t, self.events.append)


@pytest.fixture
def app_ctx():   # no es diu «app»: el connector pytest-flask (si està instal·lat) en segresta el nom
    s, b = Session(), EventBus()
    rec = Recorder(b, StudyOpened, StudyClosed, AnalysisProgress, AnalysisFinished)
    return s, b, rec


# --- sessió i esdeveniments ----------------------------------------------------------------------

def test_session_clear_empties_containers_in_place(app_ctx):
    s, b, _ = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    vols, masks = s.volumes, s.masks          # referències que podria guardar una vista
    assert vols and masks and s.is_open
    s.clear()
    assert not s.is_open and vols == {} and masks == {} and s.audit == [] and s.qc is None


def test_event_bus_order_unsubscribe_and_errors():
    b, seen = EventBus(), []
    b.subscribe(StudyClosed, lambda e: seen.append(1))

    def boom(e):
        seen.append(2)
        raise RuntimeError("x")
    b.subscribe(StudyClosed, boom)
    b.subscribe(StudyClosed, lambda e: seen.append(3))
    with pytest.raises(RuntimeError):
        b.publish(StudyClosed())
    assert seen == [1, 2, 3]                   # un subscriptor que falla no talla els altres
    b.unsubscribe(StudyClosed, boom)
    b.publish(StudyClosed())
    assert seen == [1, 2, 3, 1, 3]
    b.publish(StudyOpened("x", 1))             # sense subscriptors: res


# --- configuració --------------------------------------------------------------------------------

def test_default_config_hash_and_values_match_code():
    c = load_config()
    assert c.sha256 == hashlib.sha256(DEFAULT_CONFIG_PATH.read_bytes()).hexdigest()
    qc, fus = validated_sections(c)
    assert qc == {k: DEFAULT_QC_PARAMS[k] for k in qc} and set(qc) == set(DEFAULT_QC_PARAMS)
    assert fus == {"z_tol_frac": 0.25, "motion_threshold_vox": 1.0}
    assert c.section("fusio_t1_anonimitzat") == {"z_tol_frac": 0.5, "orient_tol": 0.02}
    with pytest.raises(TypeError):
        c.data["qc"]["marge_cos_px"] = 9       # la configuració carregada és immutable


@pytest.mark.parametrize("text, err", [("qc: [1, 2", "YAML"), ("- a\n- b\n", "diccionari"), ("", "diccionari")])
def test_invalid_config_fails_closed(tmp_path, text, err):
    p = tmp_path / "c.yaml"
    p.write_text(text)
    with pytest.raises(ConfigError, match=err):
        load_config(p)


def test_unknown_config_key_is_refused(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("qc:\n  gruix_max_topografi_mm: 5\n")   # errada tipogràfica
    with pytest.raises(ConfigError, match="desconegudes"):
        validated_sections(load_config(p))


# --- obrir i tancar --------------------------------------------------------------------------------

def test_open_synthetic_study_fills_session_and_publishes(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    assert s.study.id_pseudonim == "sintetic_00" and list(s.volumes) == ["serie_01", "serie_02"]
    assert len(s.masks) == 16 and all(not np.asarray(v.data).flags.writeable for v in s.volumes.values())
    assert rec.events == [StudyOpened("sintetic_00", 2)]


def test_opening_a_second_study_closes_the_first(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref(seed=0))
    OpenStudy(s, b).execute(synthetic_ref(seed=1))
    assert [type(e).__name__ for e in rec.events] == ["StudyOpened", "StudyClosed", "StudyOpened"]
    assert s.study.id_pseudonim == "sintetic_01" and len(s.audit) == 1


def test_failed_open_leaves_session_empty(app_ctx, tmp_path):
    s, b, _ = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    with pytest.raises(StudyReadError):
        OpenStudy(s, b).execute(StudyRef("x", tmp_path / "no_existeix"))
    assert not s.is_open and not s.volumes and not s.masks


def test_close_study_empties_and_only_publishes_if_open(app_ctx):
    s, b, rec = app_ctx
    CloseStudy(s, b).execute()
    assert rec.events == []
    OpenStudy(s, b).execute(synthetic_ref())
    CloseStudy(s, b).execute()
    assert not s.is_open and isinstance(rec.events[-1], StudyClosed)


# --- anàlisi (JO-1 i JO-8) -----------------------------------------------------------------------
#
# `Etapes` amb funcions falses (secció 1.4 de docs/tasques_equip.md): proven la integració de la
# cadena abans que H1 (Pol) i H2 (Jaume) siguin a main. Les falses retornen objectes reals de
# `muscledecode.model`, de manera que el fingerprint de R4 els valida de debò.

def _nomes_segmentacio():
    """Les peces que hi ha avui a main per a la cadena: només la segmentació d'en Pol."""
    return Etapes(segmentador=ExpertImportSegmenter())


def _config_amb(**seccions):
    base = load_config()
    data = {k: v for k, v in base.data.items()}
    data.update(seccions)
    return Config(data=data, sha256=base.sha256)


def _rel_falsa(vol, referencies):
    """H1 falsa: comprova el contracte (claus de referència, mateixa graella) i retorna el volum."""
    assert set(referencies) == {"greix_subcutani", "fons"}
    assert all(np.asarray(r).shape == vol.data.shape for r in referencies.values())
    return dataclasses.replace(vol, es_original=False, transformacions=list(vol.transformacions) + ["relativa_falsa"])


def _observacions_falses(rel, masks, *, focus_min_mm2, **_):
    """H2 falsa: una RegionObservation per màscara, amb una fracció fictícia (20 %)."""
    out = {}
    for rid, m in masks.items():
        ks = np.flatnonzero(np.asarray(m.data).any(axis=(1, 2)))
        tall = int(ks[len(ks) // 2]) if ks.size else 0
        out[rid] = RegionObservation(
            muscle=m.muscle, segmentacio=m,
            mesures={"fraccio_area_greix_t1": Mesura(Estat.AVALUABLE, 20.0, "%", capa="semiquantitativa",
                                                      sequencia=SequenceClass.T1, origen="motor1")},
            escales={}, distribucio={}, contralateral={}, etiquetes_morfologiques=[],
            localitzacio={"tall_index": tall},
            evidencia_visual=[EvidenciaVisual(rid, tall, (0.0, 0.0, 0.0), m.etiqueta_mascara)],
        )
    return out


def _escales_falses(mesures, llindars):
    return {"mercuri_intern_0_5": ValorEscala("mercuri_intern_0_5", Estat.AVALUABLE, 1, origen_llindars="publicat",
                                              derivat_de=["fraccio_area_greix_t1"], origen="motor1")}


def _cadena_falsa(**over):
    kw = dict(segmentador=ExpertImportSegmenter(), intensitat_relativa=_rel_falsa,
              observacions_regions=_observacions_falses, escales_t1=_escales_falses)
    kw.update(over)
    return Etapes(**kw)


CONFIG_FOCUS = {"quantificacio": {"focus_min_mm2": 4.0}}


def test_run_analysis_on_synthetic_study_with_todays_main(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    originals = {k: np.asarray(v.data).copy() for k, v in s.volumes.items()}
    seen = []
    RunAnalysis(s, b, etapes=_nomes_segmentacio()).execute(seen.append)
    fused = s.derived["fusio_T1"]
    assert fused.data.shape == (14, 128, 224) and not fused.es_original
    assert len(s.masks) == 16 and all(np.asarray(m.data).shape == fused.data.shape for m in s.masks.values())
    assert {"greix_subcutani", "fons"} <= set(s.referencies)          # PO-2: referències del fantoma
    assert s.qc is not None and s.qc.capacitats["grau_t1"] is True
    estats = {st["pas"]: st["estat"] for st in s.analisi}
    assert [estats[p] for p in ("fusio_T1", "segmentacio", "qc")] == ["fet"] * 3
    assert all(estats[p] == "pendent" for p in CADENA[2:])            # n4 … troballes
    pct = [e.percent for e in seen]
    assert pct == sorted(pct) and pct[-1] == 100.0
    assert s.resultat["estat"] == "parcial" and s.resultat["pas"] == "n4"
    fin = rec.events[-1]
    assert isinstance(fin, AnalysisFinished) and fin.ok and fin.estat == "parcial"
    assert s.fingerprint is None and s.findings == {}                 # cap resultat inventat
    assert "sha256=" in s.audit[-1].detall and "estat=parcial" in s.audit[-1].detall
    for k, v in s.volumes.items():                       # els originals no es toquen
        np.testing.assert_array_equal(np.asarray(v.data), originals[k])


def test_default_stages_produce_valid_fingerprint_and_proposals(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    RunAnalysis(s, b).execute()
    assert rec.events[-1].ok and s.resultat["estat"] == "completa", s.resultat
    validate_fingerprint(s.fingerprint)
    assert len(s.fingerprint["regions"]) == len(s.regions) == 16
    assert s.findings and all(f.estat == "proposada" for f in s.findings.values())
    assert {"lawal_2021", "li_2015"} <= {r["id"] for r in s.fingerprint["referencies"]}
    assert all("mercuri_intern_0_5" in r.escales for r in s.regions.values())
    assert any("fantoma" in st["detall"] for st in s.analisi)
    CloseStudy(s, b).execute()
    assert not s.sintetic


def test_qc_exclusions_do_not_change_source_image(app_ctx):
    from muscledecode.app.usecases.run_analysis import _aplica_exclusions
    s, b, _ = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    vol = next(iter(s.volumes.values()))
    excl = np.zeros_like(vol.data, dtype=bool)
    excl[0, 0, 0] = True
    out = _aplica_exclusions(vol, {"buits_material": excl})
    assert np.isnan(out.data[excl]).all() and np.isfinite(vol.data[excl]).all()
    assert np.array_equal(vol.data[~excl], out.data[~excl]) and not out.data.flags.writeable
    with pytest.raises(ValueError):
        _aplica_exclusions(vol, {"buits_material": excl[0]})


def test_invalid_config_discards_previous_results(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    RunAnalysis(s, b, _config_amb(**CONFIG_FOCUS), etapes=_cadena_falsa()).execute()
    assert s.fingerprint and s.findings
    RunAnalysis(s, b, _config_amb(qc={"incorrecte": 1})).execute()
    assert not rec.events[-1].ok and s.resultat["pas"] == "configuracio"
    assert s.fingerprint is None and not s.findings and not s.regions


def test_full_chain_with_fake_stages_gives_valid_fingerprint_and_findings(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    RunAnalysis(s, b, _config_amb(**CONFIG_FOCUS), etapes=_cadena_falsa()).execute()
    pendents = [st for st in s.analisi if st["estat"] != "fet"]
    assert [st["pas"] for st in pendents] == ["n4"]      # N4 (PO-4) és l'única peça que falta
    assert s.resultat["estat"] == "parcial"
    validate_fingerprint(s.fingerprint)                  # el JSON compleix el contracte de R4
    assert len(s.fingerprint["regions"]) == 16 and len(s.regions) == 16
    assert all(r.escales["mercuri_intern_0_5"].valor == 1 for r in s.regions.values())
    assert s.findings and all(f.estat == "proposada" for f in s.findings.values())
    assert all(f.id == k for k, f in s.findings.items())
    assert rec.events[-1] == AnalysisFinished(ok=True, estat="parcial", pas="n4",
                                              motiu="1 passos sense fer: n4")


def test_complete_when_every_stage_exists(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    n4_fals = lambda vol, mask, **p: dataclasses.replace(vol, es_original=False)  # noqa: E731
    RunAnalysis(s, b, _config_amb(**CONFIG_FOCUS), etapes=_cadena_falsa(n4_correct=n4_fals)).execute()
    assert s.resultat == {"estat": "completa", "pas": "", "motiu": ""}
    assert "n4_T1" in s.derived and rec.events[-1].estat == "completa"


def test_failed_stage_is_reported_and_previous_results_are_discarded(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    cfg = _config_amb(**CONFIG_FOCUS)
    RunAnalysis(s, b, cfg, etapes=_cadena_falsa()).execute()
    assert s.findings and s.fingerprint is not None

    def h2_que_peta(*a, **k):
        raise RuntimeError("GMM sense convergència")
    RunAnalysis(s, b, cfg, etapes=_cadena_falsa(observacions_regions=h2_que_peta)).execute()
    assert s.resultat["estat"] == "fallida" and s.resultat["pas"] == "observacions"
    assert "GMM sense convergència" in s.resultat["motiu"]
    assert s.findings == {} and s.fingerprint is None and s.regions == {}   # res d'abans
    fin = rec.events[-1]
    assert not fin.ok and fin.estat == "fallida" and fin.pas == "observacions"
    assert next(st for st in s.analisi if st["pas"] == "observacions")["estat"] == "error"


def test_invalid_fingerprint_fails_closed(app_ctx):
    s, b, _ = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())

    def h2_muscul_inventat(rel, masks, **k):         # un múscul que no és a la taula d'etiquetes (L3)
        obs = _observacions_falses(rel, masks, **k)
        rid, o = next(iter(obs.items()))
        mid = MuscleId("cuixa", "muscul_inventat", o.muscle.lateralitat)
        m = dataclasses.replace(o.segmentacio, muscle=mid)
        obs[rid] = dataclasses.replace(o, muscle=mid, segmentacio=m, evidencia_visual=[
            dataclasses.replace(o.evidencia_visual[0], id_regio=mid.id_regio)])
        return obs
    RunAnalysis(s, b, _config_amb(**CONFIG_FOCUS), etapes=_cadena_falsa(observacions_regions=h2_muscul_inventat)).execute()
    assert s.resultat["estat"] == "fallida" and s.resultat["pas"] == "fingerprint"   # falla en tancat
    assert s.fingerprint is None and s.findings == {}


def test_missing_focus_setting_leaves_measures_pending(app_ctx):
    s, b, _ = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    # Mateix pseudònim i mateixes dades de prova, però fora de la font sintètica.
    s.sintetic = False
    RunAnalysis(s, b, etapes=_cadena_falsa()).execute()
    obs = next(st for st in s.analisi if st["pas"] == "observacions")
    assert obs["estat"] == "pendent" and "focus_min_mm2" in obs["detall"]
    assert s.resultat["estat"] == "parcial" and s.fingerprint is None


def test_study_without_annotations_is_partial(app_ctx):
    s, b, _ = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    s.anotacions.clear()
    s.masks.clear()
    RunAnalysis(s, b, etapes=_nomes_segmentacio()).execute()
    seg = next(st for st in s.analisi if st["pas"] == "segmentacio")
    assert seg["estat"] == "pendent" and "PO-5" in seg["detall"]
    assert s.qc is not None and s.resultat["estat"] == "parcial" and s.masks == {}


def test_study_without_t1_is_not_evaluable(app_ctx):
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(synthetic_ref())
    for k, v in list(s.volumes.items()):                 # el mateix estudi, però declarat com a STIR
        s.volumes[k] = dataclasses.replace(v, series=dataclasses.replace(v.series, sequence=SequenceClass.STIR))
    RunAnalysis(s, b, etapes=_nomes_segmentacio()).execute()
    assert s.resultat["estat"] == "no_avaluable" and s.resultat["pas"] == "lectura"
    assert not rec.events[-1].ok and s.findings == {}


def test_analysis_without_study_is_refused(app_ctx):
    s, b, _ = app_ctx
    with pytest.raises(AnalysisError):
        RunAnalysis(s, b).execute()


def test_z_restart_study_is_chained_and_fused(app_ctx, tmp_path):
    """P12: blocs amb la z reiniciada s'encadenen a `io` (Z_ENCADENADA) i la fusió els accepta."""
    pytest.importorskip("pydicom")
    sys.path.insert(0, str(ARREL / "tests" / "unit" / "io"))
    from dicom_factory import SeriesSpec, phantom_uint16, write_series
    from tools.synthetic import make_phantom
    img, _, _ = make_phantom(seed=0, shape=(12, 128, 224))
    ph = phantom_uint16(img)
    write_series(tmp_path / "cas" / "b1", SeriesSpec(data=ph[:6], step_mm=-8.4), seed=1)
    write_series(tmp_path / "cas" / "b2", SeriesSpec(data=ph[6:], step_mm=-8.4, pixel_spacing=(0.6, 0.6)), seed=2)
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(StudyRef("estudi_01", tmp_path / "cas"))
    RunAnalysis(s, b).execute()
    assert sum(i.codi == "Z_ENCADENADA" for i in s.incidencies_lectura) == 2
    assert any(st["pas"] == "fusio_T1" and st["estat"] == "fet" for st in s.analisi)
    assert s.fused["T1"].volume.data.shape[0] == 12 and s.qc is not None
    assert any("Z_ENCADENADA" in st["detall"] for st in s.analisi)
    assert rec.events[-1].pas != "fusio_T1"


def test_repeated_series_keeps_the_widest_fov(app_ctx, tmp_path):
    """Si hi ha repeticions es fusiona només la de més cobertura en pla, i queda registrat."""
    pytest.importorskip("pydicom")
    sys.path.insert(0, str(ARREL / "tests" / "unit" / "io"))
    from dicom_factory import SeriesSpec, phantom_uint16, write_series
    from tools.synthetic import make_phantom
    img, _, _ = make_phantom(seed=0, shape=(8, 128, 224))
    ph = phantom_uint16(img)
    write_series(tmp_path / "cas" / "tibia", SeriesSpec(data=ph[2:8], step_mm=-8.4), seed=1)
    write_series(tmp_path / "cas" / "tibia-2", SeriesSpec(data=ph[2:8, :, 8:-8], step_mm=-8.4), seed=2)
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(StudyRef("estudi_01", tmp_path / "cas"))
    assert len(s.series_repetides) == 1
    RunAnalysis(s, b).execute()
    pas = next(st for st in s.analisi if st["pas"] == "series_repetides")
    estreta = min(s.volumes, key=lambda u: s.volumes[u].data.shape[2])
    assert pas["estat"] == "fet" and pas["detall"].startswith(f"{estreta} exclosa")
    assert any(st["pas"] == "fusio_T1" and st["estat"] == "fet" for st in s.analisi)
    assert len(s.fused["T1"].estacions) == 1
    assert estreta in s.volumes and estreta not in s.qc.metriques
    assert all(ev.percent <= 100.0 for ev in rec.events if hasattr(ev, "percent"))


def test_optional_stage_lookup():
    assert _opcional("muscledecode.no_existeix", "x") is None                        # mòdul encara no fet
    assert _opcional("muscledecode.processing.preproc", "funcio_que_no_hi_es") is None
    assert _opcional("muscledecode.processing.preproc", "fuse_stations") is fuse_stations


def test_app_does_not_import_qt():
    code = ("import sys; sys.path.insert(0, %r); import muscledecode.app, muscledecode.io;"
            "print([m for m in sys.modules if m.startswith(('PySide', 'PyQt', 'pyqtgraph'))])") % str(ARREL)
    out = executa_python_net(code, timeout=120)   # mateixos camins que pytest (C17)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


@pytest.mark.parametrize("anonim", [False, True])
def test_desalineacio_en_z_nomes_amb_t1_de_reserva(app_ctx, tmp_path, anonim):
    pytest.importorskip("pydicom")
    sys.path.insert(0, str(ARREL / "tests" / "unit" / "io"))
    from dicom_factory import SeriesSpec, phantom_uint16, write_series
    from tools.synthetic import make_phantom
    img, _, _ = make_phantom(seed=0, shape=(12, 128, 224))
    ph = phantom_uint16(img)
    tags = dict(tr=0, te=0, ti=0, patient_position=None, slice_thickness=0) if anonim else {}
    for i, z in enumerate([0, -6 * 8.4 - 3.5]):
        write_series(tmp_path / str(i), SeriesSpec(data=ph[i*6:i*6+6], step_mm=-8.4,
                     centre_lps=(0, 0, z), **tags), seed=i)
    s, b, rec = app_ctx
    OpenStudy(s, b).execute(StudyRef("estudi_01", tmp_path))
    RunAnalysis(s, b).execute()
    pas = next(st for st in s.analisi if st["pas"] == "fusio_T1")
    if anonim:
        assert pas["estat"] == "fet" and "3.50 mm" in pas["detall"]
        assert s.qc.capacitats["topografia"] is False
    else:
        assert pas["estat"] == "error" and "DESALINEACIO_Z" in pas["detall"]
        assert not rec.events[-1].ok


@pytest.mark.parametrize("param", ["z_tol_frac: 0.51", "orient_tol: 0.03", "orient_tol: .nan", "altre: 1"])
def test_tolerancies_de_reserva_invalides(tmp_path, param):
    path = tmp_path / "config.yaml"
    path.write_text(f"fusio_t1_anonimitzat:\n  {param}\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        validated_sections(load_config(path))


def test_q2_al_fitxer_local_i_fantomes_amb_demo(app_ctx, tmp_path):
    """Q2 no té valor compartit; el fitxer local el pot fixar i els fantomes continuen amb el de demo."""
    assert "focus_min_mm2" not in load_config().section("quantificacio")
    local = tmp_path / "local.yaml"
    local.write_text("quantificacio:\n  focus_min_mm2: 10.0\n", encoding="utf-8")
    cfg = load_config(local=local)
    assert cfg.section("quantificacio")["focus_min_mm2"] == 10.0
    vistos = []

    def obs(rel, masks, *, focus_min_mm2, **kw):
        vistos.append(focus_min_mm2)
        return _observacions_falses(rel, masks, focus_min_mm2=focus_min_mm2, **kw)
    for sintetic, esperat in ((True, 0.0), (False, 10.0)):
        s, b, _ = app_ctx
        OpenStudy(s, b).execute(synthetic_ref())
        s.sintetic = sintetic
        RunAnalysis(s, b, cfg, etapes=_cadena_falsa(observacions_regions=obs)).execute()
        assert vistos[-1] == esperat
        assert next(st for st in s.analisi if st["pas"] == "observacions")["estat"] == "fet"
