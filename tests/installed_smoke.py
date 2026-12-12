"""Prova del paquet instal·lat. Executar amb python -I tests/installed_smoke.py."""

from muscledecode.app import ApplyDecision, BuildReport, ComparePatterns, EventBus, OpenStudy, RunAnalysis, Session
from muscledecode.model.types import ReviewDecision
from muscledecode.domain.report.templates_io import read_template
from muscledecode.io import synthetic_ref
from muscledecode.model.validate import validate_fingerprint


def main():
    session, bus = Session(usuari="prova"), EventBus()
    OpenStudy(session, bus).execute(synthetic_ref())
    RunAnalysis(session, bus).execute()
    assert session.resultat["estat"] == "completa", session.resultat
    validate_fingerprint(session.fingerprint)
    assert session.findings and len(session.regions) == 16
    assert read_template("informe.j2") and read_template("informe.html.j2")
    assert ComparePatterns(session, bus).execute() is None
    review, report = ApplyDecision(session, bus), BuildReport(session, bus)
    assert not report.can_close_report()
    for fid in list(session.findings):
        review.execute(ReviewDecision(fid, "acceptar"))
    assert report.can_close_report()
    result = report.execute()
    assert result.rendered["html"] and result.rendered["text"]
    assert session.audit[-1].usuari == "prova"


if __name__ == "__main__":
    main()
