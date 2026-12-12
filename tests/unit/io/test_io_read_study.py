"""`io.read_study` de punta a punta sobre estudis DICOM sintètics fets amb el fantoma de R3.

Cobreix les proves de la secció 9.1: noms desordenats, reinici de z entre blocs, sèrie
repetida, lateralitat amb afí invertida, PatientPosition incoherent i camps identificatius.
"""
from __future__ import annotations

import dataclasses
from functools import lru_cache

import numpy as np
import pytest

pytest.importorskip("pydicom")

from dicom_factory import SECRET_MARKERS, SeriesSpec, phantom_uint16, ras_of_voxel, write_series  # noqa: E402
from muscledecode.io import StudyReadError, StudyRef, list_studies, read_study, read_study_detailed  # noqa: E402
from muscledecode.io._model import SequenceClass as SC  # noqa: E402
from tools.synthetic import make_phantom  # noqa: E402

SZ = 8.4


@lru_cache(maxsize=None)
def _phantom(nz=12, seed=0):
    img, masks, truth = make_phantom(seed=seed, shape=(nz, 128, 224), sigma_soroll=0.02)
    return phantom_uint16(img), masks, truth


def _station(k0, n, **kw):
    """Estació amb els talls [k0, k0+n) del fantoma (tall 0 superior, a z=100 mm)."""
    ph, _, _ = _phantom()
    return SeriesSpec(data=ph[k0:k0 + n], step_mm=-SZ, centre_lps=(0.0, 0.0, 100.0 - SZ * k0), **kw)


def _read(path):
    return read_study_detailed(StudyRef("estudi_test", path))


# --- un estudi normal ----------------------------------------------------------------------------

def test_shuffled_files_are_sorted_and_values_kept_in_place(tmp_path):
    ph, _, _ = _phantom()
    write_series(tmp_path / "cuixa", _station(0, 8), seed=3)
    res = _read(tmp_path)
    (uid, v), = res.volumes.items()
    d = np.asarray(v.data)
    assert uid == "serie_01" and d.dtype == np.float32 and not d.flags.writeable
    assert v.es_original and v.transformacions == []
    # cada valor és al seu lloc físic: el tall k del fantoma és a z = 100 − 8,4·k
    for k, j, i in [(0, 10, 20), (5, 64, 112), (7, 127, 223)]:
        ras = np.array([(223 / 2 - i) * 1.0, (127 / 2 - j) * 1.0, 100.0 - SZ * k])   # LPS→RAS amb IOP estàndard
        idx = np.round(np.linalg.solve(v.geometry.affine_ras, np.r_[ras, 1])[:3]).astype(int)
        assert d[idx[2], idx[1], idx[0]] == ph[k, j, i]
    assert np.all(np.diag(v.geometry.affine_ras)[:3] > 0)          # RAS+ canònica
    assert v.geometry.orientacio_original == "LPS"
    assert v.geometry.patient_position == "FFS"
    np.testing.assert_allclose(v.geometry.spacing_mm, (1.0, 1.0, SZ))


def test_series_info_and_study_fields(tmp_path):
    write_series(tmp_path / "a", _station(0, 6, age="018M", rescale=(2.0, 0.0)))
    res = _read(tmp_path)
    s = res.study.series[0]
    assert res.study.id_pseudonim == "estudi_test" and res.study.edat_anys == 1.5
    assert s.sequence is SC.T1 and s.n_talls == 6 and s.z_reinicia is False
    assert s.gruix_tall_mm == SZ and s.separacio_talls_mm == pytest.approx(SZ)
    assert s.camp_T == 1.5 and s.fabricant == "SYNTH" and s.rescale == (2.0, 0.0)
    assert s.estacio_estimada is None
    v = res.volumes[s.series_uid]
    assert float(np.asarray(v.data).max()) == pytest.approx(2 * float(_phantom()[0][:6].max()))


def test_thickness_is_never_copied_from_spacing(tmp_path):
    # C8 (docs/provisionals_i_compatibilitat.md): gruix ← SliceThickness, separació ← posicions
    write_series(tmp_path / "fi", _station(0, 4, slice_thickness=5.0), seed=1)
    write_series(tmp_path / "sense" / "s", _station(0, 4, extra={}), seed=2)
    a = next(iter(_read(tmp_path / "fi").volumes.values())).series
    assert a.gruix_tall_mm == 5.0 and a.separacio_talls_mm == pytest.approx(SZ)
    import pydicom
    for p in (tmp_path / "sense" / "s").iterdir():
        ds = pydicom.dcmread(p)
        del ds.SliceThickness
        ds.save_as(p, enforce_file_format=True)
    res = _read(tmp_path / "sense")
    b = next(iter(res.volumes.values())).series
    assert b.gruix_tall_mm is None and b.separacio_talls_mm == pytest.approx(SZ)
    assert [i.codi for i in res.incidencies] == ["GRUIX_ABSENT"]
    run_qc = pytest.importorskip("muscledecode.processing.qc").run_qc
    fuse = pytest.importorskip("muscledecode.processing.preproc").fuse_stations
    vols = res.volumes
    qc = run_qc(res.study.series, vols, fuse(list(vols.values()), weighted=True))
    assert qc.capacitats["topografia"] is False          # gruix desconegut → no s'afirma topografia


def test_two_stations_order_and_fusion_by_r2(tmp_path):
    fuse_stations = pytest.importorskip("muscledecode.processing.preproc").fuse_stations
    write_series(tmp_path / "peu_primer", _station(6, 6), seed=1)      # inferior, a una carpeta «abans»
    write_series(tmp_path / "pelvis", _station(0, 8), seed=2)          # solapa 2 talls
    res = _read(tmp_path)
    vols = list(res.volumes.values())
    assert [v.series.series_uid for v in vols] == ["serie_01", "serie_02"]
    s_centre = [ras_of_voxel(v, (v.data.shape[0] - 1) / 2, 0, 0)[2] for v in vols]
    assert s_centre[0] > s_centre[1]                                   # pelvis → peu
    assert not any(v.series.z_reinicia for v in vols) and res.series_repetides == []
    fv = fuse_stations(vols, weighted=True)
    assert fv.volume.data.shape[0] == 12 and fv.buits_mm == []


def test_dixon_in_one_series_uid_splits_by_image_type(tmp_path):
    ph, _, _ = _phantom()
    uid = "1.2.826.0.1.3680043.8.498.1"
    base = dict(data=ph[:4], step_mm=-SZ, tr=6.0, te=2.0, scanning="GR", series_uid=uid)
    write_series(tmp_path / "dixon", SeriesSpec(image_type=("ORIGINAL", "PRIMARY", "W"), **base), seed=1)
    write_series(tmp_path / "dixon", SeriesSpec(image_type=("ORIGINAL", "PRIMARY", "F"), **base), seed=2)
    res = _read(tmp_path)
    assert sorted(v.series.sequence.value for v in res.volumes.values()) == ["DIXON_F", "DIXON_W"]
    assert all(v.data.shape[0] == 4 for v in res.volumes.values())


def test_three_plane_localizer_does_not_break_the_study(tmp_path):
    uid = "1.2.826.0.1.3680043.8.498.2"
    loc = np.full((1, 32, 32), 500, np.uint16)
    for n, iop in enumerate([(1, 0, 0, 0, 1, 0), (0, 1, 0, 0, 0, -1), (1, 0, 0, 0, 0, -1)]):
        write_series(tmp_path / "loc", SeriesSpec(data=loc, iop=iop, tr=8.0, te=4.0, scanning="GR",
                                                   series_uid=uid, description="localizer"), seed=n)
    write_series(tmp_path / "t1", _station(0, 4))
    res = _read(tmp_path)
    seqs = sorted(v.series.sequence.value for v in res.volumes.values())
    assert seqs == ["DESCONEGUDA"] * 3 + ["T1"]


# --- reinici de z i sèries repetides (secció 4: col6/sma, tk2) --------------------------------------

def test_z_restart_blocks_are_chained_by_anatomy(tmp_path):
    """P12: blocs amb la mateixa z però anatomia diferent s'encadenen per continuïtat de
    la secció del cos, com `visor_casos.py`. La z entre blocs és estimada i es declara."""
    ph, _, _ = _phantom()
    # El segon bloc és una secció més petita (mateixos píxels amb PixelSpacing de 0,6 mm → àrea × 0,36),
    # com cames vs. cuixes: ha d'anar a sota.
    write_series(tmp_path / "bloc1", SeriesSpec(data=ph[:6], step_mm=-SZ, centre_lps=(0, 0, 0)), seed=1)
    write_series(tmp_path / "bloc2", SeriesSpec(data=ph[6:12], step_mm=-SZ, centre_lps=(0, 0, 0),
                                                pixel_spacing=(0.6, 0.6)), seed=2)
    res = _read(tmp_path)
    assert not any(v.series.z_reinicia for v in res.volumes.values())
    assert res.series_repetides == []
    assert sum(i.codi == "Z_ENCADENADA" for i in res.incidencies) == 2
    assert not any(i.codi == "Z_REINICIA" for i in res.incidencies)
    gran = next(v for v in res.volumes.values() if v.geometry.spacing_mm[0] == pytest.approx(1.0))
    petit = next(v for v in res.volumes.values() if v.geometry.spacing_mm[0] == pytest.approx(0.6))
    assert all(t.startswith("z_encadenada") for v in (gran, petit) for t in v.transformacions)
    z = lambda v: [float(v.geometry.affine_ras[2, 3]), float(v.geometry.affine_ras[2, 3] + SZ * (v.data.shape[0] - 1))]
    assert min(z(gran)) == pytest.approx(max(z(petit)) + SZ)          # just a sota, al mateix espaiat
    preproc = pytest.importorskip("muscledecode.processing.preproc")
    fv = preproc.fuse_stations(list(res.volumes.values()), weighted=True)
    assert fv.volume.data.shape[0] == 12 and all(abs(r) < 1e-6 for r in fv.residu_z_mm.values())


def test_repeated_series_with_other_fov_is_reported_not_restarted(tmp_path):
    ph, _, _ = _phantom()
    write_series(tmp_path / "tibia", _station(2, 6), seed=1)
    # «tibia-2»: mateixa regió, FOV més estret (es retallen 8 columnes a cada costat del fons)
    write_series(tmp_path / "tibia-2", SeriesSpec(data=ph[2:8, :, 8:-8], step_mm=-SZ,
                                                  centre_lps=(0.0, 0.0, 100.0 - SZ * 2)), seed=2)
    res = _read(tmp_path)
    assert res.series_repetides == [("serie_01", "serie_02")]
    assert not any(v.series.z_reinicia for v in res.volumes.values())
    assert any(i.codi == "SERIE_REPETIDA" for i in res.incidencies)
    preproc = pytest.importorskip("muscledecode.processing.preproc")
    with pytest.raises(preproc.StationFusionError) as e:      # R2 tampoc la compta dues vegades
        preproc.fuse_stations(list(res.volumes.values()), weighted=True)
    assert e.value.codi == "SERIE_REPETIDA"


def test_restart_with_similar_anatomy_still_fails_closed(tmp_path):
    # Límit conegut: si l'anatomia dels dos blocs és gairebé igual (el fantoma de cuixa varia poc
    # en z), el perfil d'àrea no distingeix z reiniciada de sèrie repetida. Sigui quin sigui el
    # diagnòstic, la fusió es refusa: mai s'uneixen dos blocs per una z que no és fiable.
    ph, _, _ = _phantom()
    write_series(tmp_path / "bloc1", SeriesSpec(data=ph[:6], step_mm=-SZ), seed=1)
    write_series(tmp_path / "bloc2", SeriesSpec(data=ph[6:12], step_mm=-SZ), seed=2)
    res = _read(tmp_path)
    vols = list(res.volumes.values())
    assert res.series_repetides or all(v.series.z_reinicia for v in vols)
    preproc = pytest.importorskip("muscledecode.processing.preproc")
    with pytest.raises(preproc.StationFusionError):
        preproc.fuse_stations(vols, weighted=True)


def test_normal_overlap_is_neither_restart_nor_repeat(tmp_path):
    write_series(tmp_path / "a", _station(0, 7), seed=1)
    write_series(tmp_path / "b", _station(4, 7), seed=2)      # 3 de 7 talls: 43 % < 70 %
    res = _read(tmp_path)
    assert res.series_repetides == [] and not any(v.series.z_reinicia for v in res.volumes.values())


# --- lateralitat ---------------------------------------------------------------------------------

def _marked_phantom():
    ph = _phantom()[0][:4].copy()
    ph[:, 50:70, 30:50] = 4000          # marca a les columnes baixes = costat dret del pacient
    return ph


def test_laterality_comes_from_the_affine_even_with_mirrored_acquisition(tmp_path):
    ph = _marked_phantom()
    write_series(tmp_path / "std" / "s", SeriesSpec(data=ph, step_mm=-SZ))
    # Mateix pacient adquirit amb la fila cap a la dreta (IOP invertida): els píxels
    # queden emmirallats i la normal apunta cap als peus.
    write_series(tmp_path / "inv" / "s", SeriesSpec(data=ph[:, :, ::-1], iop=(-1, 0, 0, 0, 1, 0), step_mm=SZ))
    a = next(iter(_read(tmp_path / "std").volumes.values()))
    b = next(iter(_read(tmp_path / "inv").volumes.values()))
    assert b.geometry.orientacio_original == "RPI"
    np.testing.assert_array_equal(np.asarray(a.data), np.asarray(b.data))
    np.testing.assert_allclose(a.geometry.affine_ras, b.geometry.affine_ras, atol=1e-6)
    for v in (a, b):
        k, j, i = np.nonzero(np.asarray(v.data) == 4000)
        x_ras = np.asarray(v.geometry.affine_ras)[0, 0] * i + np.asarray(v.geometry.affine_ras)[0, 3]
        assert np.all(x_ras > 0)           # RAS +x = dreta del pacient


def test_unknown_patient_position_stops_the_case(tmp_path):
    write_series(tmp_path / "s", _station(0, 4, patient_position="XYZ"))
    with pytest.raises(StudyReadError) as e:
        _read(tmp_path)
    assert e.value.codi == "ORIENTACIO"


def test_missing_patient_position_opens_with_a_warning(tmp_path):
    """Dades anonimitzades: PatientPosition buit a tots els talls. L'afí surt d'IOP/IPP igualment."""
    write_series(tmp_path / "s", _station(0, 4, patient_position=None))
    res = _read(tmp_path)
    (v,) = res.volumes.values()
    assert v.geometry.patient_position == ""
    assert [i.codi for i in res.incidencies] == ["POSICIO_PACIENT_ABSENT"]
    assert np.all(np.diag(v.geometry.affine_ras)[:3] > 0)


def test_legs_ffs_and_trunk_hfs_in_one_study_are_fine(tmp_path):
    write_series(tmp_path / "a", _station(0, 6, patient_position="HFS"), seed=1)
    write_series(tmp_path / "b", _station(6, 6, patient_position="FFS"), seed=2)
    res = _read(tmp_path)
    assert {v.geometry.patient_position for v in res.volumes.values()} == {"HFS", "FFS"}


# --- falla en tancat ---------------------------------------------------------------------------------

def test_missing_slice_rejects_that_series_only(tmp_path):
    paths = write_series(tmp_path / "forat", _station(0, 8), seed=1)   # en ordre de tall
    paths[3].unlink()
    write_series(tmp_path / "bona", _station(0, 4, description="t1_bona"), seed=2)
    res = _read(tmp_path)
    assert [v.series.descripcio for v in res.volumes.values()] == ["t1_bona"]
    assert [i.codi for i in res.incidencies] == ["ESPAIAT_IRREGULAR"]


def test_duplicated_slice_rejects_series(tmp_path):
    paths = write_series(tmp_path / "dup", _station(0, 4), seed=1)
    (tmp_path / "dup" / "copia").write_bytes(paths[1].read_bytes())
    with pytest.raises(StudyReadError) as e:
        _read(tmp_path)
    assert e.value.codi == "SENSE_SERIES"


def test_corrupt_file_rejects_its_series_with_reason(tmp_path):
    import pydicom
    paths = write_series(tmp_path / "corrupta", _station(0, 4), seed=1)
    ds = pydicom.dcmread(paths[2])
    ds.PixelData = ds.PixelData[:100]
    ds.save_as(paths[2], enforce_file_format=True)
    write_series(tmp_path / "bona", _station(0, 4, description="t1_bona"), seed=2)
    res = _read(tmp_path)
    assert len(res.volumes) == 1
    assert [i.codi for i in res.incidencies] == ["FITXER_CORRUPTE"]


def test_non_dicom_files_are_counted_and_ignored(tmp_path):
    write_series(tmp_path / "s", _station(0, 3))
    (tmp_path / "s" / "LLEGEIX.txt").write_text("hola")
    (tmp_path / ".DS_Store").write_bytes(b"\x00\x01")
    res = _read(tmp_path)
    assert res.fitxers_llegits == 3 and res.fitxers_ignorats == 1      # els ocults ni es miren


def test_empty_and_missing_folders(tmp_path):
    (tmp_path / "buida").mkdir()
    with pytest.raises(StudyReadError) as e:
        _read(tmp_path / "buida")
    assert e.value.codi == "SENSE_DICOM"
    with pytest.raises(StudyReadError) as e:
        _read(tmp_path / "no_existeix")
    assert e.value.codi == "CARPETA_INEXISTENT"


# --- llistar estudis i anonimat ---------------------------------------------------------------

def test_list_studies_skips_empty_folders_and_uses_pseudonyms(tmp_path):
    write_series(tmp_path / "dmd" / "cames", _station(0, 2))
    (tmp_path / "sepn1").mkdir()                        # buida, com a les dades de desenvolupament
    write_series(tmp_path / "tk2" / "tibia", _station(0, 2))
    (tmp_path / "notes.txt").write_text("x")
    refs = list_studies(tmp_path)
    assert [r.id_pseudonim for r in refs] == ["estudi_01", "estudi_02"]
    assert [r.path.name for r in refs] == ["dmd", "tk2"]
    study, vols = read_study(refs[0])
    assert study.id_pseudonim == "estudi_01" and "dmd" not in repr(study)
    with pytest.raises(StudyReadError):
        list_studies(tmp_path / "notes.txt")


def test_no_identifying_value_reaches_any_output(tmp_path):
    write_series(tmp_path / "a", _station(0, 6), seed=1)
    write_series(tmp_path / "b", _station(0, 6, pixel_spacing=(0.6, 0.6)), seed=2)   # força incidències
    res = _read(tmp_path)
    text = repr(res.study) + repr(res.incidencies) + "".join(
        repr(dataclasses.replace(v, data=np.zeros(1))) for v in res.volumes.values())
    assert not any(m in text for m in SECRET_MARKERS)
    assert "1.2.826" not in text and "1.2.840.10008.5" not in text      # cap SeriesInstanceUID real
    assert all(v.series.series_uid.startswith("serie_") for v in res.volumes.values())


def test_jpeg_lossless_study_matches_uncompressed(tmp_path):
    write_series(tmp_path / "raw" / "s", _station(0, 5, transfer="explicit"))
    write_series(tmp_path / "jpg" / "s", _station(0, 5, transfer="jpegll"))
    a = next(iter(_read(tmp_path / "raw").volumes.values()))
    b = next(iter(_read(tmp_path / "jpg").volumes.values()))
    np.testing.assert_array_equal(np.asarray(a.data), np.asarray(b.data))
