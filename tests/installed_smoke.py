"""Prova del paquet instal·lat. Executar amb python -I tests/installed_smoke.py."""

from muscledecode.app import EventBus, OpenStudy, RunAnalysis, Session
from muscledecode.domain.report.templates_io import read_template
from muscledecode.io import synthetic_ref
from muscledecode.model.validate import validate_fingerprint


def main():
    session, bus = Session(), EventBus()
    OpenStudy(session, bus).execute(synthetic_ref())
    RunAnalysis(session, bus).execute()
    assert session.resultat["estat"] == "completa", session.resultat
    validate_fingerprint(session.fingerprint)
    assert session.findings and len(session.regions) == 16
    assert read_template("informe.j2") and read_template("informe.html.j2")


if __name__ == "__main__":
    main()
