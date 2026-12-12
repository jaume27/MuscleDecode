"""PO-9: omissions per regió, tall i costat; retall amb origen diferent de zero i referències a la
mateixa graella (contracte C1)."""

from __future__ import annotations

import dataclasses
from functools import lru_cache

import numpy as np
import pytest

from muscledecode.processing.segmentation import (
    CompartmentSegmenter,
    SegmentationError,
    reinsereix_resultat,
    retalla_interval,
)
from muscledecode.processing.segmentation.interval import afi_retall
from tools.synthetic import make_phantom

SHAPE = (6, 128, 224)
REGIONS = {f"cuixa.compartiment_{c}.{s}" for c in ("anterior", "medial", "posterior") for s in "DE"}


@lru_cache(maxsize=1)
def _base():
    img, masks, ver = make_phantom(seed=7, shape=SHAPE)
    return img, masks, ver, CompartmentSegmenter().segment(img, {})


def _x_columnes(img) -> np.ndarray:
    a = np.asarray(img.geometry.affine_ras, float)
    i = np.arange(SHAPE[2])
    return a[0, 0] * i + a[0, 3]  # sense rotació al fantoma


def _sense_dreta(img, talls) -> np.ndarray:
    d = np.array(img.data, dtype=np.float32, copy=True)
    fons = float(np.median(d[:, :4, :4]))
    dreta = _x_columnes(img) > 0
    for k in talls:
        d[k][:, dreta] = fons
    return d


def _seg(img, d):
    return CompartmentSegmenter().segment(dataclasses.replace(img, data=d), {})


def _regions(lat):
    return [r for r in REGIONS if r.endswith("." + lat)]


def test_cas_net_sense_omissions_i_amb_geometria():
    img, _, _, r = _base()
    assert set(r.omissions) == REGIONS and all(v == {} for v in r.omissions.values())
    assert r.geometry is img.geometry and r.interval is None
    assert r.omissions_costat("D") == {} and r.talls_sense_segmentacio == {}
    for nom in ("cos", "fons", "greix_subcutani", "femur"):
        assert r.referencies[nom].shape == SHAPE and r.origen_referencies[nom] == "automatica"


def test_eliminar_un_costat_conserva_l_altre():
    img, _, _, r0 = _base()
    r = _seg(img, _sense_dreta(img, [1, 2]))
    for rid in _regions("D"):
        assert r.omissions[rid] == {1: "COSTAT_ABSENT", 2: "COSTAT_ABSENT"}
        assert not r.masks[rid].data[[1, 2]].any()
    for rid in _regions("E"):
        assert r.omissions[rid] == {}
        a, b = r.masks[rid].data[[1, 2]], r0.masks[rid].data[[1, 2]]
        assert a.any() and (a ^ b).sum() <= 0.01 * b.sum(), rid
    assert r.omissions_costat("D") == {1: "COSTAT_ABSENT", 2: "COSTAT_ABSENT"}
    assert r.omissions_costat("E") == {}
    assert r.talls_sense_segmentacio == {1: "UNA_SOLA_CUIXA", 2: "UNA_SOLA_CUIXA"}  # compatible amb la UI
    assert not r.referencies["cos"][1][:, _x_columnes(img) > 0].any()


def test_costat_atribuible_des_d_un_sol_tall_amb_dues_cuixes():
    img, _, _, _ = _base()
    r = _seg(img, _sense_dreta(img, range(1, 6)))
    assert r.omissions_costat("D") == {k: "COSTAT_ABSENT" for k in range(1, 6)}
    assert r.omissions_costat("E") == {}
    assert all(r.masks[rid].data[1:].any() for rid in _regions("E"))


def test_lateralitat_incerta_es_declara():
    img, _, _, _ = _base()
    with pytest.raises(SegmentationError) as e:
        _seg(img, _sense_dreta(img, range(6)))
    assert e.value.codi == "SENSE_COMPARTIMENTS" and "LATERALITAT_INCERTA" in e.value.detall


def test_dues_cuixes_unides_no_s_atribueixen_a_un_costat():
    img, _, _, _ = _base()
    d = np.array(img.data, dtype=np.float32, copy=True)
    x = _x_columnes(img)
    a = np.asarray(img.geometry.affine_ras, float)
    y = a[1, 1] * np.arange(SHAPE[1]) + a[1, 3]
    pont = (np.abs(y)[:, None] < 10) & (np.abs(x)[None, :] < 15)
    d[3][pont] = float(np.percentile(d[3], 99))
    r = _seg(img, d)
    assert r.omissions_costat("D") == {3: "LATERALITAT_INCERTA"} == r.omissions_costat("E")


def test_motius_diferents_per_costat_en_el_mateix_tall():
    img, masks, ver, _ = _base()
    d = np.array(img.data, dtype=np.float32, copy=True)
    dreta = (_x_columnes(img) > 0)[None, :]
    mus = float(np.median(d[masks["cuixa.sartori.D"].data]))
    d[2][ver["referencies"]["femur"][2] & dreta] = mus          # fèmur dret invisible
    cuixa_esq = ver["referencies"]["cos"][4] & ~dreta
    d[4][cuixa_esq] = float(np.percentile(d[4], 99))            # cuixa esquerra uniforme (sense contrast)
    r = _seg(img, d)
    assert r.omissions_costat("D") == {2: "SENSE_FEMUR"}
    assert r.omissions_costat("E") == {4: "CUIXA_SENSE_CONTRAST"}
    assert all(r.masks[rid].data[2].any() for rid in _regions("E"))
    assert all(r.masks[rid].data[4].any() for rid in _regions("D"))
    assert set(r.talls_sense_segmentacio) == {2, 4}


# ---- retall i reinserció ------------------------------------------------------------------

def test_retall_amb_origen_diferent_de_zero():
    img, _, _, r0 = _base()
    crop = retalla_interval(img, 2, 4)
    a, ac = np.asarray(img.geometry.affine_ras), np.asarray(crop.geometry.affine_ras)
    for vox in ([0, 0, 0, 1], [17, 33, 2, 1]):
        full = np.array(vox, float) + [0, 0, 2, 0]
        assert np.allclose(ac @ vox, a @ full)
    assert crop.data.shape == (3, *SHAPE[1:]) and not crop.data.flags.writeable
    assert crop.series.n_talls == 3 and crop.transformacions[-1] == "retall_talls(2, 4)"
    assert img.transformacions == [] or img.transformacions[-1] != "retall_talls(2, 4)"

    rc = CompartmentSegmenter().segment(crop, {})
    assert rc.geometry is crop.geometry
    rf = reinsereix_resultat(rc, img, 2)
    assert rf.interval == (2, 4) and rf.geometry is img.geometry
    for rid, m in rf.masks.items():
        assert m.data.shape == SHAPE and m.geometry is img.geometry and not m.data.flags.writeable
        assert not m.data[[0, 1, 5]].any()
        ref = r0.masks[rid].data[2:5]
        assert (m.data[2:5] ^ ref).sum() <= 0.01 * ref.sum(), rid
    for nom, ref in rf.referencies.items():
        assert ref.shape == SHAPE and not ref[[0, 1, 5]].any(), nom
        assert ref[2:5].any(), nom
    f0 = r0.referencies["femur"][2:5]
    assert (rf.referencies["femur"][2:5] ^ f0).sum() <= 0.02 * f0.sum()


def test_reinsercio_desplaca_les_omissions():
    img, _, _, _ = _base()
    vol = dataclasses.replace(img, data=_sense_dreta(img, [3]))
    rf = reinsereix_resultat(CompartmentSegmenter().segment(retalla_interval(vol, 2, 5), {}), vol, 2)
    assert rf.omissions_costat("D") == {3: "COSTAT_ABSENT"}
    assert rf.talls_sense_segmentacio == {3: "UNA_SOLA_CUIXA"}


def test_errors_de_retall_i_geometria():
    img, _, _, _ = _base()
    for p, u in [(-1, 2), (3, 2), (0, 6), (True, 2), (1.0, 2)]:
        with pytest.raises(SegmentationError) as e:
            retalla_interval(img, p, u)
        assert e.value.codi == "INTERVAL_INVALID"
    rc = CompartmentSegmenter().segment(retalla_interval(img, 2, 4), {})
    with pytest.raises(SegmentationError) as e:
        reinsereix_resultat(rc, img, 1)  # origen equivocat
    assert e.value.codi == "GEOMETRIA_INCOMPATIBLE"
    with pytest.raises(SegmentationError) as e:
        reinsereix_resultat(rc, img, 4)  # no hi cap
    assert e.value.codi == "INTERVAL_INVALID"


def test_afi_retall():
    a = np.eye(4)
    a[:3, 2] = [0.0, 0.5, 8.4]
    assert np.allclose(afi_retall(a, 3)[:3, 3], [0.0, 1.5, 25.2])
