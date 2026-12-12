"""Tests de rànquing, conformal, informe i agregació per pacient."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "report"))

import r4_report_fixtures as rx  # noqa: E402

from muscledecode.domain.report import build_report  # noqa: E402
from muscledecode.model.types import DiseaseScore, ReviewDecision  # noqa: E402
from tools.eval import conformal_metrics, rank_of, ranking_metrics, report_metrics, summarize_by_patient  # noqa: E402


# --------------------------------------------------------------------------------------------- rànquing

def test_rank_pessimista_amb_empats():
    s = {"A": 80.0, "B": 80.0, "C": 50.0, "D": None}
    assert rank_of(s, "A") == 2 and rank_of(s, "B") == 2 and rank_of(s, "C") == 3
    assert rank_of(s, "D") is None and rank_of(s, "Z") is None


def test_ranking_metrics():
    casos = [{"A": 90.0, "B": 10.0}, {"A": 90.0, "B": 10.0}, {"A": 50.0, "B": None}, {"A": 10.0, "B": 20.0, "C": 5.0}]
    veritat = ["A", "B", "B", "C"]
    m = ranking_metrics(casos, veritat, k=(1, 2))
    assert m["n_casos"] == 4 and m["n_sense_rang"] == 1
    assert m["top_1"] == pytest.approx(1 / 4) and m["top_2"] == pytest.approx(2 / 4)
    assert m["mrr"] == pytest.approx((1 + 1 / 2 + 0 + 1 / 3) / 4)
    assert m["cobertura"] == pytest.approx(3 / 4)
    assert m["abstencio"] == pytest.approx((0 + 0 + 0.5 + 0) / 4)
    assert m["rang_mitja"] == pytest.approx(2.0)


def test_ranking_accepta_disease_score():
    d = [DiseaseScore("A", 70.0, 1.0, [], [], [], abstencio=False),
         DiseaseScore("B", None, 0.0, [], [], [], abstencio=True, motiu_abstencio="x")]
    m = ranking_metrics([d], ["B"])
    assert m["top_1"] == 0 and m["cobertura"] == 0 and m["abstencio"] == 0.5


@pytest.mark.parametrize("args", [([], []), ([{"A": 1.0}], []), ([{"A": float("nan")}], ["A"])])
def test_ranking_entrades_invalides(args):
    with pytest.raises(ValueError):
        ranking_metrics(*args)


def test_conformal_metrics():
    m = conformal_metrics([["A", "B"], ["A"], None, ["C"]], ["A", "B", "A", "C"])
    assert m["n_inactiu"] == 1
    assert m["cobertura_empirica"] == pytest.approx(2 / 3) and m["mida_mitjana"] == pytest.approx(4 / 3)
    assert m["cobertura_per_classe"]["B"] == {"n": 1, "cobertura": 0.0}
    assert math.isnan(conformal_metrics([None], ["A"])["cobertura_empirica"])


# --------------------------------------------------------------------------------------------- informe

def _report(decide=None):
    fp = rx.fingerprint_b(with_signs=False)
    sm = rx.reviewed(fp, decide)
    return fp, build_report(fp, sm.findings.values())


def test_report_metrics_perfecte():
    fp, r = _report()
    ref = [{"id_regio": "cuixa.sartori.D", "clau": "fraccio_area_greix_t1"},
           {"id_regio": "cuixa.gracil.E", "clau": "mercuri_intern_0_5"}]
    m = report_metrics(r, ref, fp=fp)
    assert m["omissions"] == 0 and m["errors_lateralitat"] == 0 and m["sensibilitat"] == 1.0
    assert m["tracabilitat"] == 1.0
    assert m["afirmacions_no_sustentades"] == m["n_reportades"] - 2  # la resta no és a la referència


def test_report_metrics_omissio_i_lateralitat():
    fp, r = _report(decide=lambda f: ReviewDecision(f.id, "rebutjar" if "adductor_major" in f.id else "acceptar"))
    ref = [{"id_regio": "cuixa.sartori.E", "clau": "volum"},          # surt al D: lateralitat
           {"id_regio": "cuixa.adductor_major.E", "clau": "volum"}]   # rebutjada: omissió
    m = report_metrics(r, ref, fp=fp)
    assert m["omissions"] == 2 and m["errors_lateralitat"] == 1 and m["sensibilitat"] == 0.0


def test_report_metrics_referencia_invalida():
    _, r = _report()
    with pytest.raises(ValueError):
        report_metrics(r, [{"id_regio": "cuixa.sartori.D"}])


# --------------------------------------------------------------------------------------------- agregació

def test_agregacio_per_pacient_no_per_muscul():
    # P1 té 4 músculs a 0,9 i P2 un sol múscul a 0,5: la mitjana és entre pacients (0,7), no 0,82.
    r = summarize_by_patient({"P1": [0.9] * 4, "P2": [0.5]}, min_pacients=2)
    assert r["mitjana"] == pytest.approx(0.7) and r["n_pacients"] == 2 and r["n_observacions"] == 5


def test_agregacio_nan_a_part():
    r = summarize_by_patient({"P1": [0.8, float("nan")], "P2": [float("nan")], "P3": [0.6]}, min_pacients=2)
    assert r["n_nan"] == 2 and r["n_pacients_amb_valor"] == 2 and r["mitjana"] == pytest.approx(0.7)


def test_un_sol_pacient_s_avisa():
    with pytest.warns(UserWarning, match="independents"):
        r = summarize_by_patient({"P1": [0.9, 0.8]}, min_pacients=1)
    assert r["un_sol_pacient"] and r["mitjana"] == pytest.approx(0.85) and math.isnan(r["desviacio"])


def test_supressio_amb_pocs_pacients():
    r = summarize_by_patient({"P1": [0.9], "P2": [0.8]}, min_pacients=5)
    assert r["suprimit"] and r["mitjana"] is None and "5" in r["motiu"]


def test_min_pacients_obligatori():
    with pytest.raises(TypeError):
        summarize_by_patient({"P1": [1.0]})  # type: ignore[call-arg]
    with pytest.raises(ValueError):
        summarize_by_patient({"P1": [1.0]}, min_pacients=0)


def test_s_de_numpy_s_accepta():
    """DiseaseScore admet S de numpy; les mètriques també."""
    import numpy as np
    from muscledecode.model.types import DiseaseScore
    from tools.eval.ranking import rank_of
    ds = [DiseaseScore("h", np.float32(80.0), 1.0, [], [], [], False), DiseaseScore("g", np.float64(90.0), 1.0, [], [], [], False)]
    assert rank_of(ds, "h") == 2 and rank_of({"h": np.int64(5)}, "h") == 1
    with pytest.raises(ValueError):
        rank_of({"h": np.bool_(True)}, "h")

