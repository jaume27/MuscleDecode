from dataclasses import replace
from html import unescape

import pytest

from muscledecode.domain.report.compartments import build_compartment_report, ReportNotReadyError
from muscledecode.domain.review.compartments import CompartmentReview
from muscledecode.domain.review.state_machine import InvalidTransition
from muscledecode.model.compartment_qc import Incident
from muscledecode.model.types import ReviewDecision
from muscledecode.model.validate_compartments import load_example
from muscledecode.processing.fingerprint.compartment_qc import assess


def finish(review):
    for x in review.data.items:
        if review.machine.findings[x.key].estat == "proposada":
            d = ReviewDecision(x.key, "acceptar") if x.valor is not None else ReviewDecision(
                x.key, "no_avaluable", motiu="Sense dades")
            review.apply(d, "dr1")


def test_report_and_recalculation():
    c2 = load_example("sis_regions")
    data = assess(c2, [Incident("avis", "D", "<script>fictici</script>")])
    review = CompartmentReview("sintetic_07", data)
    with pytest.raises(ReportNotReadyError):
        build_compartment_report(review, data)
    finish(review)
    doc = build_compartment_report(review, data)
    assert doc.partial and doc.current(review, data)
    assert "<script>" not in doc.html and "&lt;script&gt;" in doc.html
    assert all(line in unescape(doc.html) for line in doc.text.splitlines() if line)
    item = data.items[0]
    review.apply(ReviewDecision(item.key, "corregir", correccio={"grau": 1}), "dr1")
    assert not doc.current(review, data)
    region = c2.regions[0]
    changed = replace(region, versio_contorns=region.versio_contorns + 1)
    updated = assess(replace(c2, regions=(changed, *c2.regions[1:])), data.incidents)
    with pytest.raises(ReportNotReadyError):
        build_compartment_report(review, updated)
    old = review.revision
    delta = review.reconcile(updated, "dr1", "edició", previous=old)
    assert item.key in delta.reopened and delta.kept
    with pytest.raises(InvalidTransition):
        review.reconcile(data, "dr1", "tardà", previous=old)
    finish(review)
    assert "versió " in build_compartment_report(review, updated).text
    assert not doc.current(review, updated)


def test_no_values_or_accepted_findings():
    data = assess(load_example("un_costat"), [Incident("error_orientacio", "global", "D/E")])
    review = CompartmentReview("sintetic_07", data)
    with pytest.raises(InvalidTransition):
        review.apply(ReviewDecision(data.items[0].key, "acceptar"), "dr1")
    finish(review)
    report = build_compartment_report(review, data)
    assert report.partial and "Sense mesures acceptades" in report.text
    assert "error_orientacio" in report.text and "4300" not in report.text


def test_rejection_blocks_dependent_comparison():
    data = assess(load_example("sis_regions"))
    review = CompartmentReview("sintetic_07", data)
    finish(review)
    pair = next(x for x in data.items if x.dependencies and x.valor is not None)
    review.apply(ReviewDecision(pair.dependencies[0], "rebutjar"), "dr1")
    assert pair.key in review.blocking()
    review.apply(ReviewDecision(pair.key, "rebutjar"), "dr1")
    assert not review.blocking()
