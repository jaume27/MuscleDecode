"""Capçaleres anonimitzades com les de les dades de desenvolupament (12/12/2026).

Totes les sèries tenen `PatientPosition` buit, `SliceThickness` = 0 i TR/TE/TI = 0. Aquí es
reprodueixen amb DICOM sintètics (cap dada clínica) i es comprova que:
- un camp buit o a 0 es tracta com a desconegut, mai com un valor (gruix 0 mm, TR 0 ms…);
- la seqüència T1 es reconeix per la descripció **i** el contrast, i si el contrast no ho
  confirma es deixa `DESCONEGUDA`;
- tot queda declarat amb una incidència.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pytest

pytest.importorskip("pydicom")

from dicom_factory import SeriesSpec, phantom_uint16, write_series  # noqa: E402
from muscledecode.io import StudyRef, classify_sequence, read_study_detailed  # noqa: E402
from muscledecode.io._model import SequenceClass as SC  # noqa: E402
from muscledecode.io.dicom.contrast import (  # noqa: E402
    INDEX_MIN_T1, descripcio_diu_t1, index_greix_subcutani,
)
from tools.synthetic import make_phantom  # noqa: E402

ANONIM = dict(tr=0.0, te=0.0, ti=0.0, patient_position=None, slice_thickness=0.0)


@lru_cache(maxsize=None)
def _ph():
    img, _, _ = make_phantom(seed=0, shape=(6, 128, 224), sigma_soroll=0.02)
    return phantom_uint16(img)


def _stir_simulat() -> np.ndarray:
    """El mateix fantoma amb el greix suprimit (com un STIR), per sobre del soroll de fons."""
    d = _ph().astype(float)
    d = np.where(d > 0.6 * d.max(), 0.08 * d.max(), d)
    d = d + np.abs(np.random.default_rng(0).normal(0, 0.01 * d.max(), d.shape))
    return np.clip(np.round(d), 0, 4095).astype(np.uint16)


def _read(path):
    return read_study_detailed(StudyRef("estudi_test", path))


def test_t1_anonimitzat_es_reconeix_per_descripcio_i_contrast(tmp_path):
    write_series(tmp_path / "s", SeriesSpec(data=_ph(), step_mm=-8.4, description="t1_tse_ax 2 blocs", **ANONIM))
    res = _read(tmp_path)
    (v,) = res.volumes.values()
    assert v.series.sequence is SC.T1
    assert v.series.gruix_tall_mm is None                      # 0 → desconegut, no 0 mm
    assert v.series.separacio_talls_mm == pytest.approx(8.4)
    assert v.geometry.patient_position == ""
    codis = sorted(i.codi for i in res.incidencies)
    assert codis == ["GRUIX_ABSENT", "POSICIO_PACIENT_ABSENT", "SEQUENCIA_PER_DESCRIPCIO"]
    assert "índex de greix subcutani" in next(i.detall for i in res.incidencies if i.codi == "SEQUENCIA_PER_DESCRIPCIO")


def test_amb_contrast_de_stir_no_es_diu_t1(tmp_path):
    write_series(tmp_path / "s", SeriesSpec(data=_stir_simulat(), step_mm=-8.4, description="AXIAL T1 TIRM",
                                            scanning="SE\\IR", **ANONIM))
    res = _read(tmp_path)
    (v,) = res.volumes.values()
    assert v.series.sequence is SC.DESCONEGUDA
    assert any(i.codi == "SEQUENCIA_NO_VERIFICADA" for i in res.incidencies)


def test_sense_t1_a_la_descripcio_queda_desconeguda_sense_reserva(tmp_path):
    write_series(tmp_path / "s", SeriesSpec(data=_ph(), step_mm=-8.4, description="localizer", **ANONIM))
    res = _read(tmp_path)
    (v,) = res.volumes.values()
    assert v.series.sequence is SC.DESCONEGUDA
    assert not any(i.codi.startswith("SEQUENCIA_") for i in res.incidencies)


def test_gruix_0_fa_la_topografia_no_avaluable(tmp_path):
    preproc = pytest.importorskip("muscledecode.processing.preproc")
    qc = pytest.importorskip("muscledecode.processing.qc")
    write_series(tmp_path / "s", SeriesSpec(data=_ph(), step_mm=-8.4, slice_thickness=0.0))
    res = _read(tmp_path)
    vols = list(res.volumes.values())
    assert vols[0].series.gruix_tall_mm is None
    r = qc.run_qc(res.study.series, res.volumes, preproc.fuse_stations(vols, weighted=True))
    assert r.capacitats["topografia"] is False


def test_les_regles_no_prenen_un_zero_per_un_valor():
    base = {"ScanningSequence": "SE", "SeriesDescription": "t1_tse"}
    assert classify_sequence({**base, "RepetitionTime": 0, "EchoTime": 0}) is SC.DESCONEGUDA
    assert classify_sequence({**base, "RepetitionTime": 550, "EchoTime": 12}) is SC.T1
    assert classify_sequence({"ScanningSequence": ["SE", "IR"], "InversionTime": 0,
                              "RepetitionTime": 0, "EchoTime": 0}) is SC.DESCONEGUDA
    assert classify_sequence({"ScanningSequence": ["SE", "IR"], "InversionTime": 150,
                              "RepetitionTime": 4000, "EchoTime": 30}) is SC.STIR


@pytest.mark.parametrize("desc, esperat", [("TRAT1 TSE", True), ("t1_tse_TRA_448", True), ("AXIAL  T1 TIRM CAMES", True),
                                           ("t1_tse_ax 2 blocs", True), ("T2 STIR", False), ("T12 map", False),
                                           ("", False), (None, False)])
def test_descripcio_diu_t1(desc, esperat):
    assert descripcio_diu_t1(desc) is esperat


def test_index_de_greix_subcutani_separa_t1_i_stir():
    t1 = index_greix_subcutani(_ph(), 1.0)
    stir = index_greix_subcutani(_stir_simulat(), 1.0)
    assert t1 is not None and t1 >= INDEX_MIN_T1
    assert stir is not None and stir < INDEX_MIN_T1


def test_index_no_mesurable():
    assert index_greix_subcutani(np.zeros((2, 32, 32)), 1.0) is None
    assert index_greix_subcutani(np.full((2, 32, 32), np.nan), 1.0) is None
    assert index_greix_subcutani(_ph(), 0.0) is None
    assert index_greix_subcutani(_ph(), 1e-12) is None


@pytest.mark.parametrize("tags", [
    {"tr": 1200.0}, {"te": 60.0}, {"ti": 150.0}, {"tr": 550.0, "te": 12.0, "scanning": "IR"},
    {"scanning": "GR"}, {"description": "STIR", "tr": 550.0, "te": 12.0},
    {"description": "T1 STIR"}, {"description": "T1 T2"}, {"description": "T1 map"},
])
def test_contrast_no_anulla_etiquetes_incompatibles(tmp_path, tags):
    write_series(tmp_path / "s", SeriesSpec(data=_ph(), **{**ANONIM, **tags}))
    (v,) = _read(tmp_path).volumes.values()
    assert v.series.sequence is not SC.T1


def test_t1_tirm_amb_temps_buits_i_contrast_compatible(tmp_path):
    write_series(tmp_path / "s", SeriesSpec(data=_ph(), description="T1 TIRM", scanning="SE\\IR", **ANONIM))
    (v,) = _read(tmp_path).volumes.values()
    assert v.series.sequence is SC.T1


def test_gruix_absent_en_un_sol_tall_invalida_el_gruix_de_la_serie(tmp_path):
    import pydicom
    paths = write_series(tmp_path / "s", SeriesSpec(data=_ph(), slice_thickness=5.0))
    ds = pydicom.dcmread(paths[2])
    ds.SliceThickness = 0
    ds.save_as(paths[2])
    res = _read(tmp_path)
    (v,) = res.volumes.values()
    assert v.series.gruix_tall_mm is None
    assert any(i.codi == "GRUIX_ABSENT" for i in res.incidencies)


def test_z_reiniciada_no_desplaca_una_estacio_independent(tmp_path):
    for i, (z, px) in enumerate([(0, 1.0), (0, 0.6), (-300, 1.0)]):
        write_series(tmp_path / str(i), SeriesSpec(data=_ph(), centre_lps=(0, 0, z),
                     pixel_spacing=(px, px)), seed=i)
    res = _read(tmp_path)
    assert sum(v.series.z_reinicia for v in res.volumes.values()) == 2
    assert not any(i.codi == "Z_ENCADENADA" for i in res.incidencies)
    assert min(v.geometry.affine_ras[2, 3] for v in res.volumes.values()) == pytest.approx(-300)


def test_z_amb_cost_empatat_no_inventa_un_ordre(tmp_path):
    data = np.repeat(_ph()[:1], 6, axis=0)
    for i, px in enumerate([1.0, 0.89]):
        write_series(tmp_path / str(i), SeriesSpec(data=data, pixel_spacing=(px, px)), seed=i)
    res = _read(tmp_path)
    assert all(v.series.z_reinicia for v in res.volumes.values())
    assert not any(i.codi == "Z_ENCADENADA" for i in res.incidencies)


def test_dos_parells_separats_no_s_encadenen_com_un_bloc(tmp_path):
    for i, (z, px) in enumerate([(0, 1.0), (0, 0.7), (-300, 0.5), (-300, 0.3)]):
        write_series(tmp_path / str(i), SeriesSpec(data=_ph(), centre_lps=(0, 0, z),
                     pixel_spacing=(px, px)), seed=i)
    res = _read(tmp_path)
    assert sum(v.series.z_reinicia for v in res.volumes.values()) == 4
    assert not any(i.codi == "Z_ENCADENADA" for i in res.incidencies)


def test_z_reiniciada_no_desplaca_mapes(tmp_path):
    for i, px in enumerate([1.0, 0.6]):
        write_series(tmp_path / str(i), SeriesSpec(data=_ph(), pixel_spacing=(px, px),
                     image_type=("DERIVED", "PRIMARY", "FF")), seed=i)
    res = _read(tmp_path)
    assert len(res.volumes) == 2
    assert all(v.series.sequence is SC.DIXON_FF and v.series.z_reinicia for v in res.volumes.values())
    assert not any(i.codi == "Z_ENCADENADA" for i in res.incidencies)
