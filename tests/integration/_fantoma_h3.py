"""Sessió sintètica de sis talls amb el flux real de la Ruta B (JR-3)."""
from muscledecode.app import Config, EventBus, OpenStudy, RunAnalysis, Session
from muscledecode.app.usecases.run_analysis import _versions
from muscledecode.io import synthetic_ref

VERSIONS = _versions()
USUARI = "metge_prova"


def rellotge_fix() -> str:
    return "2026-01-01T00:00:00+00:00"


def sessio_analitzada(config: Config, llavor: int = 7) -> Session:
    s, bus = Session(usuari=USUARI), EventBus()
    OpenStudy(s, bus).execute(synthetic_ref(seed=llavor, nz=6, estacions=((0, 6, 1.0),)))
    RunAnalysis(s, bus, config).execute()
    assert s.resultat["estat"] == "completa", s.resultat
    assert {"greix_subcutani", "fons"} <= s.referencies.keys()
    return s
