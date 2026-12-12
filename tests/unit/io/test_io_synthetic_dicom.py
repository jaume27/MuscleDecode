"""Estudis DICOM sintètics per practicar (tools/r1_estudis_demo.py): marca i contorns del fantoma."""
from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("pydicom")

ARREL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ARREL / "tools"))
import r1_estudis_demo as demo  # noqa: E402

from muscledecode.app import EventBus, OpenStudy, RunAnalysis, Session, load_config  # noqa: E402
from muscledecode.io import StudyRef, read_study_detailed  # noqa: E402
from muscledecode.io.sources.synthetic import attach_synthetic_truth, synthetic_marker  # noqa: E402


@pytest.fixture(scope="module")
def pacient(tmp_path_factory):
    folder = tmp_path_factory.mktemp("proves") / "pacient_sintetic_01"
    demo.escriu_pacient(folder, seed=1)
    return folder


def test_generator_writes_two_marked_t1_stations(pacient):
    res = read_study_detailed(StudyRef("pacient_01", pacient))
    assert len(res.study.series) == 2 and all(s.sequence.value == "T1" for s in res.study.series)
    assert synthetic_marker(res) == (1, demo.NZ)
    assert "SINTETIC" not in res.study.id_pseudonim and res.anotacions == {}   # el lector clínic no hi posa res


def test_truth_is_attached_only_to_marked_studies(pacient):
    res = read_study_detailed(StudyRef("pacient_01", pacient))
    amb = attach_synthetic_truth(res)
    assert len(amb.anotacions) == 16 and "greix_subcutani" in amb.referencies
    s0 = res.study.series[0]
    barrejat = dataclasses.replace(res, study=dataclasses.replace(
        res.study, series=[dataclasses.replace(s0, descripcio="t1_tse_tra"), *res.study.series[1:]]))
    assert synthetic_marker(barrejat) is None and attach_synthetic_truth(barrejat).anotacions == {}


def test_full_chain_from_a_dicom_folder(pacient):
    s, b = Session(), EventBus()
    OpenStudy(s, b).execute(StudyRef("pacient_01", pacient))
    assert s.sintetic and len(s.masks) == 16
    RunAnalysis(s, b, load_config()).execute()
    assert s.resultat["estat"] == "completa" and s.findings
    # les imatges són les del fantoma, al mateix lloc físic que els contorns
    fus = s.derived["fusio_T1"]
    assert fus.data.shape[0] == demo.NZ and np.isfinite(np.asarray(fus.data)).all()


def test_generator_refuses_the_repository(tmp_path):
    with pytest.raises(SystemExit):
        demo.main([str(ARREL / "sortida")])
