"""JR-12 · Revisió i invalidació de decisions sobre el fantoma de la Ruta B (funcions reals).

Flux: anàlisi → revisió completa (acceptar, rebutjar, no avaluable) → el metge corregeix un
contorn → recàlcul H2 + H3 amb la GMM **conjunta** de ``config/default.yaml`` → ``reconcile`` →
les decisions afectades tornen a ``proposada`` (també d'altres regions si l'ajust conjunt les
canvia) → nova revisió → informe text/HTML en memòria.
"""
from __future__ import annotations

import dataclasses
from typing import Any

import numpy as np
import pytest

from muscledecode.app.config import Config, load_config
from muscledecode.app.session import Session
from muscledecode.domain.grading import REFERENCIES as REF_GRADING
from muscledecode.domain.grading import Thresholds, escales_t1
from muscledecode.domain.knowledge import evaluate_signs, load_default_rules
from muscledecode.domain.report import (
    ReportNotReadyError, build_report, finding_version, findings_from_fingerprint, render_report, version_fn)
from muscledecode.domain.review import DecisionRecord, ReviewStateMachine
from muscledecode.model.types import AuditEntry, MuscleMask, ReviewDecision
from muscledecode.processing.fingerprint import attach_signs, build_fingerprint
from muscledecode.processing.quantification.regions import REFERENCIES as REF_QUANT
from muscledecode.processing.quantification.regions import observacions_regions
from muscledecode.processing.segmentation import edit_contour

try:
    from ._fantoma_h3 import USUARI, VERSIONS, rellotge_fix, sessio_analitzada
except ImportError:
    from _fantoma_h3 import USUARI, VERSIONS, rellotge_fix, sessio_analitzada

REGIO_CORREGIDA = "cuixa.adductor_major.D"
ID_CORREGIT = f"regions[{REGIO_CORREGIDA}].mesures.volum"
ID_REBUTJAT = "regions[cuixa.sartori.D].mesures.focus_max_mm2"
ID_NO_AVALUABLE = "regions[cuixa.semitendinos.E].mesures.n_focus"
TALL_ESBORRAT = 4


def _fingerprint(sessio: Session, masks: dict[str, MuscleMask], config: Config) -> dict[str, Any]:
    """H2 → escales → H3 → signes, com ``RunAnalysis`` (vegeu ``test_h3_cua.fingerprint_h3``)."""
    llindars = Thresholds.des_de_config(config.section("grading"))
    per_id = observacions_regions(sessio.derived["relativa_T1"], masks,
                                  focus_min_mm2=config.section("demo")["focus_min_mm2"],
                                  **config.section("quantificacio_t1"))
    regions = [dataclasses.replace(o, escales=escales_t1(o.mesures, llindars)) for o in per_id.values()]
    fp = build_fingerprint(sessio.study, sessio.study.series, sessio.fused["T1"], sessio.qc, regions, None,
                           config.sha256, VERSIONS, referencies={**REF_QUANT, **REF_GRADING})
    return attach_signs(fp, evaluate_signs(fp, load_default_rules()))


@pytest.fixture(scope="module")
def cas() -> dict[str, Any]:
    config = load_config()
    assert config.section("quantificacio_t1")["abast"] == "conjunt"      # la GMM conjunta de la demo
    sessio = sessio_analitzada(config)
    masks = {**sessio.masks, REGIO_CORREGIDA: edit_contour(sessio.masks[REGIO_CORREGIDA], TALL_ESBORRAT,
                                                             np.empty((0, 2)))}
    return {"config": config, "sessio": sessio, "fp": sessio.fingerprint, "fp_nou": _fingerprint(sessio, masks, config)}


def _revisio_completa(fp: dict[str, Any]):
    findings = {f.id: f for f in findings_from_fingerprint(fp)}
    audit: list[AuditEntry] = []
    records: dict[str, DecisionRecord] = {}
    m = ReviewStateMachine(findings, audit, clock=rellotge_fix, version_of=version_fn(fp), records=records)
    m.apply(ReviewDecision(ID_REBUTJAT, "rebutjar", motiu="focus no plausible (prova)"), USUARI)
    m.apply(ReviewDecision(ID_NO_AVALUABLE, "no_avaluable", motiu="artefacte al tall (prova)"), USUARI)
    for f in m.pending():
        m.apply(ReviewDecision(f.id, "acceptar"), USUARI)
    assert m.can_close_report()
    return m, findings, audit, records


def test_correccio_i_ajust_conjunt_reobren_les_decisions_afectades(cas) -> None:
    fp, fp_nou = cas["fp"], cas["fp_nou"]
    m, findings, audit, records = _revisio_completa(fp)
    build_report(fp, findings.values(), records=records)                  # control: revisió vigent

    # El metge corregeix el contorn: la troballa queda corregida i bloqueja l'informe.
    m.apply(ReviewDecision(ID_CORREGIT, "corregir", motiu="el múscul no és al darrer tall (prova)",
                           correccio={"contorn": {"tall": TALL_ESBORRAT, "poligons": []}}), USUARI)
    with pytest.raises(ReportNotReadyError):
        build_report(fp, findings.values(), records=records)

    # Sense conciliar, el fingerprint nou fa desfasades les decisions afectades.
    vigent = ReviewStateMachine(dict(findings), [], version_of=version_fn(fp_nou), records=dict(records))
    assert not vigent.can_close_report()

    n = len(audit)
    res = m.reconcile(findings_from_fingerprint(fp_nou), USUARI, motiu="recàlcul H2+H3 després de corregir el contorn",
                      version_of=version_fn(fp_nou))
    assert ID_CORREGIT in res.reopened
    # Una decisió es conserva només si la versió calculada (valor, evidència, contorns) és la mateixa.
    for fid in res.kept:
        f = findings[fid]
        if f.estat != "proposada":
            assert records[fid].versio == finding_version(fp_nou, f)
    altres = [fid for fid in res.reopened if REGIO_CORREGIDA not in fid]
    nous_ids = {f.id: f for f in findings_from_fingerprint(fp_nou)}
    for fid in altres:          # cap reobertura gratuïta: la versió anterior era una altra
        assert finding_version(fp, nous_ids[fid]) != finding_version(fp_nou, nous_ids[fid])
    # Una entrada d'auditoria automàtica per cada transició del recàlcul.
    auto = audit[n:]
    assert len(auto) == len(res.reopened) + len(res.updated) + len(res.retired) + len(res.added)
    assert all(e.detall.startswith("automàtic") and e.usuari == USUARI for e in auto)
    assert {e.finding_id for e in auto if e.despres == "proposada" and e.abans != "proposada"} == set(res.reopened)

    # Mentre quedi alguna cosa reoberta o nova, no hi ha informe.
    assert set(m.blocking()) == set(res.reopened) | set(res.added) | set(res.updated)
    with pytest.raises(ReportNotReadyError):
        build_report(fp_nou, findings.values(), records=records)

    for fid in m.blocking():
        m.apply(ReviewDecision(fid, "acceptar"), USUARI)
    assert m.can_close_report()
    informe = build_report(fp_nou, findings.values(), records=records)
    text, html = render_report(informe, "text"), render_report(informe, "html")
    assert isinstance(text, bytes) and isinstance(html, bytes)
    assert f'data-camp="{ID_CORREGIT}"' in html.decode("utf-8")
    assert findings[ID_REBUTJAT].estat in ("rebutjada", "proposada", "acceptada")


def test_l_ajust_conjunt_canvia_alguna_altra_regio(cas) -> None:
    """Amb ``abast: conjunt``, esborrar un tall d'un múscul canvia l'ajust de tots: alguna troballa
    d'una altra regió canvia de versió i es reobre encara que el metge no l'hagi tocat."""
    fp, fp_nou = cas["fp"], cas["fp_nou"]
    m, findings, _, _ = _revisio_completa(fp)
    res = m.reconcile(findings_from_fingerprint(fp_nou), USUARI, motiu="ajust conjunt", version_of=version_fn(fp_nou))
    assert any(REGIO_CORREGIDA not in fid for fid in res.reopened), res
    assert res.kept, "les troballes que no depenen de l'ajust conserven la decisió"


def test_un_recalcul_identic_conserva_totes_les_decisions(cas) -> None:
    fp = cas["fp"]
    m, findings, audit, records = _revisio_completa(fp)
    n = len(audit)
    fp_igual = _fingerprint(cas["sessio"], cas["sessio"].masks, cas["config"])
    res = m.reconcile(findings_from_fingerprint(fp_igual), USUARI, motiu="recàlcul sense canvis",
                      version_of=version_fn(fp_igual))
    assert not res.changed and len(audit) == n and m.can_close_report()
    estats = {k: f.estat for k, f in findings.items()}
    assert estats[ID_REBUTJAT] == "rebutjada" and estats[ID_NO_AVALUABLE] == "no_avaluable"
    assert render_report(build_report(fp_igual, findings.values(), records=records), "html")
