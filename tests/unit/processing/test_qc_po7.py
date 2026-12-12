"""PO-7: capacitat de volum (C13), biaix N4 per estació i buits de material (P11) del QC."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from r2_helpers import SZ, Block, SequenceClass, long_phantom, make_stations

from muscledecode.processing.preproc import body_mask, fuse_stations, mask_to_geometry, n4_bias_field, resample_nearest
from muscledecode.processing.qc import DEFAULT_QC_PARAMS, DEFAULT_QC_PARAMS_EXTRA, run_qc


def _study(blocks=None, sigma=0.02):
    st, long = make_stations(blocks or [Block(0, 10), Block(7, 10)], sigma=sigma)
    return st, [s.series for s in st], {s.series.series_uid: s for s in st}, fuse_stations(st, weighted=True)


def _refs_on(fv, *names):
    img, _, truth = long_phantom()
    shape = fv.volume.data.shape
    return {n: resample_nearest(truth["referencies"][n], img.geometry, fv.volume.geometry, shape, fill=False)
            for n in names}


def _no_eval(r, comprovacio):
    return [x for x in r.no_avaluat if x["comprovacio"] == comprovacio]


def _types(r):
    return [i["tipus"] for i in r.incidencies]


# --- C13: volum només amb imatges ponderades -------------------------------------------------------

@pytest.mark.parametrize("seq,volum", [
    (SequenceClass.T1, True), (SequenceClass.DIXON_OP, True), (SequenceClass.DIXON_W, True),
    (SequenceClass.DIXON_FF, False), (SequenceClass.DIXON_IP, False), (SequenceClass.STIR, False),
])
def test_capacitat_de_volum_nomes_amb_t1_o_dixon_fase_oposada_o_aigua(seq, volum):
    _, series, vols, fused = _study()
    nomes = [dataclasses.replace(s, sequence=seq) for s in series]
    assert run_qc(nomes, vols, fused).capacitats["volum"] is volum


# --- Biaix N4 [PS 5.4] -------------------------------------------------------------------------------

def _camps(stations):
    return {s.series.series_uid: n4_bias_field(s, body_mask(s) & np.isfinite(s.data))[1] for s in stations}


def test_estacio_amb_biaix_gran_es_marca_i_la_neta_no():
    st, series, vols, fused = _study([Block(0, 10, bias_z=0.6), Block(7, 10)])
    r = run_qc(series, vols, fused, camps_biaix=_camps(st))
    (inc,) = [i for i in r.incidencies if i["tipus"] == "biaix_n4"]
    assert inc["abast"] == "E0" and inc["detall"]["amplitud"] > 0.30
    assert r.metriques["E1"]["biaix_n4_amplitud"] < 0.30
    assert not _no_eval(r, "biaix_n4")


def test_sense_camps_el_biaix_no_s_avalua_i_un_camp_mal_format_falla():
    st, series, vols, fused = _study()
    assert _no_eval(run_qc(series, vols, fused), "biaix_n4")
    camps = _camps(st)
    parcial = run_qc(series, vols, fused, camps_biaix={"E0": camps["E0"]})
    assert [x["abast"] for x in _no_eval(parcial, "biaix_n4")] == ["E1"]
    with pytest.raises(ValueError):
        run_qc(series, vols, fused, camps_biaix={"E0": camps["E0"][:2], "E1": camps["E1"]})


def test_el_llindar_del_30_per_cent_es_configurable():
    st, series, vols, fused = _study([Block(0, 10, bias_z=0.6), Block(7, 10)])
    r = run_qc(series, vols, fused, camps_biaix=_camps(st), params={"biaix_n4_max": 5.0})
    assert "biaix_n4" not in _types(r) and r.parametres["biaix_n4_max"] == 5.0


# --- Buits de material [PS 2.5] ----------------------------------------------------------------------

def _amb_buit(fused, radi_px=8, talls=(3, 4, 5)):
    """Disc de senyal de fons dins d'un múscul (com un buit de fixació ortopèdica)."""
    img, masks, _ = long_phantom()
    g, shape = fused.volume.geometry, fused.volume.data.shape
    m = mask_to_geometry(next(iter(masks.values())), g, shape).data
    d = np.asarray(fused.volume.data, np.float32).copy()
    yy, xx = np.mgrid[0:shape[1], 0:shape[2]]
    k0 = talls[0]
    cy, cx = np.argwhere(m[k0]).mean(axis=0)
    disc = (yy - cy) ** 2 + (xx - cx) ** 2 <= radi_px ** 2
    rng = np.random.default_rng(0)
    for k in talls:
        d[k][disc] = np.abs(rng.normal(0, 20, disc.sum()))
    vol = dataclasses.replace(fused.volume, data=d)
    return dataclasses.replace(fused, volume=vol), disc


def test_buit_dins_d_un_muscul_es_detecta_i_s_exclou():
    _, series, vols, fused = _study()
    amb, disc = _amb_buit(fused)
    r = run_qc(series, vols, amb, referencies=_refs_on(fused, "femur"))
    buits = [i for i in r.incidencies if i["tipus"] == "buits_material"]
    assert sorted(i["detall"]["tall"] for i in buits) == [3, 4, 5]
    excl = r.mascares_exclusio["buits_material"]
    assert not excl.flags.writeable and excl.shape == fused.volume.data.shape
    for k in (3, 4, 5):
        assert (excl[k] & disc).sum() / disc.sum() > 0.9
    assert not excl[[0, 1, 2, 6]].any()


def _cortical_fosca(fused, refs):
    """Al fantoma la cortical té volum parcial amb la medul·la; aquí és senyal nul, com en un T1 real."""
    from scipy import ndimage
    fem = refs["femur"]
    anell = fem & ~ndimage.binary_erosion(fem, structure=np.ones((1, 3, 3), bool), iterations=2)
    d = np.asarray(fused.volume.data, np.float32).copy()
    d[anell] = np.abs(np.random.default_rng(1).normal(0, 20, anell.sum()))
    return dataclasses.replace(fused, volume=dataclasses.replace(fused.volume, data=d)), anell


def test_sense_buits_l_os_cortical_no_dona_falsos_positius():
    _, series, vols, fused = _study()
    refs = _refs_on(fused, "femur")
    fosc, anell = _cortical_fosca(fused, refs)
    assert anell.sum(axis=(1, 2)).max() >= DEFAULT_QC_PARAMS_EXTRA["buits_area_min_mm2"]  # píxel d'1 mm²: un anell sol ja passaria
    r = run_qc(series, vols, fosc, referencies=refs)
    assert "buits_material" not in _types(r) and not _no_eval(r, "buits_material")
    assert "buits_material" not in r.mascares_exclusio


def test_sense_os_de_referencia_els_buits_no_s_avaluen():
    _, series, vols, fused = _study()
    amb, _ = _amb_buit(fused)
    r = run_qc(series, vols, amb)
    assert _no_eval(r, "buits_material") and "buits_material" not in _types(r)


def test_un_buit_petit_com_un_vas_no_es_marca():
    _, series, vols, fused = _study()
    amb, _ = _amb_buit(fused, radi_px=3)  # ~28 mm² < 100 mm²
    r = run_qc(series, vols, amb, referencies=_refs_on(fused, "femur"))
    assert "buits_material" not in _types(r)


# --- Limitacions declarades (D6) -----------------------------------------------------------------------

def test_regio_per_bloc_queda_declarada_com_a_limitacio():
    _, series, vols, fused = _study()
    (x,) = _no_eval(run_qc(series, vols, fused), "regio_per_bloc")
    assert "D6" in x["motiu"]


def test_parametres_nous_fora_del_contracte_de_config():
    assert not set(DEFAULT_QC_PARAMS_EXTRA) & set(DEFAULT_QC_PARAMS)
    _, series, vols, fused = _study()
    assert set(DEFAULT_QC_PARAMS_EXTRA) <= set(run_qc(series, vols, fused).parametres)
    assert SZ > 6.0  # el fantoma de R2 té talls gruixuts com les dades reals
