"""JO-4: SaveFinalReport només escriu l'informe revisat, on diu el metge, i si l'exportació és permesa."""
from __future__ import annotations

import pytest

from muscledecode.app import (
    ApplyDecision, EventBus, ExportNotAllowedError, OpenStudy, ReportBlockedError, RunAnalysis,
    SaveFinalReport, Session, load_config,
)
from muscledecode.app.config import Config
from muscledecode.app.usecases.save_report import DEFAULTS_INFORME
from muscledecode.io import synthetic_ref
from muscledecode.model.types import ReviewDecision

PDF = b"%PDF-1.4 sintetic"


@pytest.fixture
def ctx():
    s, b = Session(), EventBus()
    s.usuari = "jtv"
    OpenStudy(s, b).execute(synthetic_ref())
    RunAnalysis(s, b, load_config()).execute()
    return s, b


def _review_all(s, b, decisio="acceptar"):
    ap = ApplyDecision(s, b)
    for fid in list(s.findings):
        ap.execute(ReviewDecision(fid, decisio))


def test_blocked_until_every_finding_is_reviewed(ctx, tmp_path):
    s, b = ctx
    saver = SaveFinalReport(s, b, load_config())
    assert "per revisar" in saver.blocking_reason()
    with pytest.raises(ReportBlockedError):
        saver.execute(PDF, tmp_path / "informe.pdf")
    assert not (tmp_path / "informe.pdf").exists()
    _review_all(s, b)
    assert saver.blocking_reason() is None
    out = saver.execute(PDF, tmp_path / "informe.pdf")
    assert out.read_bytes() == PDF
    last = s.audit[-1]
    assert last.accio == "desar_informe" and last.usuari == "jtv"
    assert str(tmp_path) not in last.detall and "informe.pdf" in last.detall      # mai la ruta


def test_clinical_cases_need_explicit_authorization(ctx, tmp_path):
    s, b = ctx
    _review_all(s, b)
    s.sintetic = False                                    # com si fos un cas clínic
    assert not SaveFinalReport(s, b, load_config()).export_allowed()
    assert "autorització" in SaveFinalReport(s, b, load_config()).blocking_reason()
    with pytest.raises(ExportNotAllowedError):
        SaveFinalReport(s, b, load_config()).execute(PDF, tmp_path / "x.pdf")
    autoritzat = Config(data={**load_config().data, "informe": {"exportacio_autoritzada": True}}, sha256="x" * 64)
    assert SaveFinalReport(s, b, autoritzat).execute(PDF, tmp_path / "x.pdf").exists()


@pytest.mark.parametrize("pdf, nom, error", [
    (b"no soc un pdf", "a.pdf", ValueError),
    (PDF, "a.txt", ValueError),
    (PDF, "no_existeix/a.pdf", FileNotFoundError),
])
def test_only_pdfs_into_existing_folders(ctx, tmp_path, pdf, nom, error):
    s, b = ctx
    _review_all(s, b)
    with pytest.raises(error):
        SaveFinalReport(s, b).execute(pdf, tmp_path / nom)


def test_config_keys_match_defaults():
    assert set(load_config().section("informe")) == set(DEFAULTS_INFORME)
    assert load_config().section("informe")["exportacio_autoritzada"] is False
