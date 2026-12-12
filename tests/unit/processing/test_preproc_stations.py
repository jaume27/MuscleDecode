"""Tests de `fuse_stations` amb estacions tallades del fantoma de R3 (veritat coneguda vòxel a vòxel).

El fantoma de R3 és en orientació radiològica (afí amb els tres eixos negatius; el tall 0 és el més
superior). El volum fusionat conserva aquesta orientació: l'índex de tall creix cap a peu.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from r2_helpers import SZ, Block, SequenceClass, ff_map_from_truth, long_phantom, make_stations, ras_of_index
from scipy import ndimage
from skimage.registration import phase_cross_correlation

from muscledecode.processing.preproc import StationFusionError, fuse_stations, mask_to_geometry, resample_nearest


def _truth_on(fv) -> np.ndarray:
    """Senyal ideal del fantoma llarg portat a la graella del volum fusionat (NaN fora)."""
    img, _, truth = long_phantom()
    return resample_nearest(truth["senyal_ideal"], img.geometry, fv.volume.geometry, fv.volume.data.shape, fill=np.nan)


def _overlap(fv, a="E0", b="E1") -> tuple[int, int]:
    (a0, a1), (b0, b1) = fv.talls_per_estacio[a], fv.talls_per_estacio[b]
    return max(a0, b0), min(a1, b1)


def _dist(fv, uid, k) -> int:
    k0, k1 = fv.talls_per_estacio[uid]
    return min(k - k0 + 1, k1 - k + 1)


def test_overlap_reproduces_truth_and_orders_pelvis_to_foot():
    st, (img, _, truth) = make_stations([Block(0, 12), Block(8, 12)])
    fv = fuse_stations(st[::-1], weighted=True)  # ordre d'entrada invertit a propòsit
    assert [uid for _, uid in fv.estacions] == ["E0", "E1"]  # E0 és més superior (més a prop de la pelvis)
    assert fv.volume.data.shape == (20, 128, 224) and fv.volume.data.dtype == np.float32
    assert fv.buits_mm == [] and not fv.moviment_entre_estacions
    np.testing.assert_allclose(fv.volume.data, np.asarray(truth["senyal_ideal"])[:20], atol=1e-3)
    np.testing.assert_allclose(fv.volume.geometry.affine_ras, img.geometry.affine_ras)  # mateixa orientació
    assert fv.volume.es_original is False and fv.volume.series.n_talls == 20
    assert fv.volume.series.estacio_estimada == "cuixa"
    assert any("fuse_stations" in t for t in fv.volume.transformacions)


def test_overlap_uses_linear_weights():
    st, _ = make_stations([Block(0, 12), Block(8, 12, offset=100.0)])  # E1 té un desplaçament conegut
    fv = fuse_stations(st, weighted=True, min_fit_voxels=10**9)  # sense ajust: es veu la rampa
    lo, hi = _overlap(fv)
    per_slice = (fv.volume.data - _truth_on(fv)).reshape(20, -1).mean(axis=1)
    expected = [100 * _dist(fv, "E1", k) / (_dist(fv, "E0", k) + _dist(fv, "E1", k)) for k in range(lo, hi + 1)]
    np.testing.assert_allclose(expected, [20, 40, 60, 80])  # 4 talls compartits → rampa 1/5 … 4/5
    np.testing.assert_allclose(per_slice[lo : hi + 1], expected, atol=1e-2)
    np.testing.assert_allclose(per_slice[:lo], 0, atol=1e-2)
    np.testing.assert_allclose(per_slice[hi + 1 :], 100, atol=1e-2)


def test_intensity_adjustment_matches_lower_station_to_reference():
    st, _ = make_stations([Block(0, 12), Block(8, 12, gain=1.5, offset=40.0)])
    fv = fuse_stations(st, weighted=True)
    info = fv.ajust_intensitat["E1"]
    assert info["estat"] == "ajustat"
    assert info["a"] == pytest.approx(1 / 1.5, rel=1e-3)
    assert info["b"] == pytest.approx(-40 / 1.5, abs=0.5)
    np.testing.assert_allclose(fv.volume.data, _truth_on(fv), atol=0.5)


def test_intensity_adjustment_with_bias_and_noise():
    """Caiguda de senyal dins de cada bloc i soroll Rician: no queda cap salt d'intensitat entre talls."""
    blocks = [Block(0, 12, bias_z=0.2), Block(8, 12, gain=1.3, bias_z=0.2)]
    st, _ = make_stations(blocks, sigma=0.02)
    truth = None

    def max_jump(fv):
        nonlocal truth
        truth = _truth_on(fv) if truth is None else truth
        body = truth > 200
        ratio = np.array([np.median(fv.volume.data[k][body[k]] / truth[k][body[k]]) for k in range(20)])
        return np.max(np.abs(np.diff(ratio)))

    fv = fuse_stations(st, weighted=True)
    raw = fuse_stations(st, weighted=True, min_fit_voxels=10**9)  # mateixa fusió sense ajust
    assert fv.ajust_intensitat["E1"]["estat"] == "ajustat"
    # La rampa de 0,02 per tall és el biaix dins del bloc (el corregirà N4 per estació, no la fusió).
    assert max_jump(fv) < 0.025, "no hi ha d'haver cap salt d'intensitat entre talls"
    assert max_jump(raw) > 0.04


def test_gap_leaves_nan_slices_and_reports_buits():
    st, _ = make_stations([Block(0, 8), Block(11, 8)])  # 3 talls del fantoma no adquirits
    fv = fuse_stations(st, weighted=True)
    data = fv.volume.data
    empty = np.isnan(data).all(axis=(1, 2))
    assert np.flatnonzero(empty).tolist() == [8, 9, 10]
    assert fv.buits_mm == [pytest.approx((-11 * SZ, -7 * SZ))]
    assert fv.ajust_intensitat["E1"]["estat"].startswith("sense solapament")
    np.testing.assert_allclose(data[~empty], _truth_on(fv)[~empty], atol=1e-3)
    assert np.isnan(np.diff(data, axis=0)[empty[1:] | empty[:-1]]).all()  # cap gradient travessa el buit


def test_ff_map_values_are_never_changed():
    """Mapa FF: cap ajust, cap barreja; al solapament mana l'estació més lluny de la vora del FOV."""
    _, _, truth = long_phantom()
    ff = ff_map_from_truth(truth)
    st, _ = make_stations([Block(0, 10), Block(6, 10, offset=3.0)], source=ff, sequence=SequenceClass.DIXON_FF)
    fv = fuse_stations(st, weighted=False)
    out = fv.volume.data
    assert fv.ajust_intensitat == {}
    lo, hi = _overlap(fv)
    assert hi - lo + 1 == 4
    for k in range(lo, hi + 1):
        winner = max(("E0", "E1"), key=lambda u: (_dist(fv, u, k), u == "E0"))
        src = st[0] if winner == "E0" else st[1]
        np.testing.assert_array_equal(out[k], np.asarray(src.data)[k - fv.talls_per_estacio[winner][0]])


def test_ff_map_with_different_resolution_creates_no_new_values():
    _, _, truth = long_phantom()
    ff = ff_map_from_truth(truth)
    st, _ = make_stations([Block(0, 10), Block(6, 10, downsample=2)], source=ff, sequence=SequenceClass.DIXON_FF)
    fv = fuse_stations(st, weighted=False)
    allowed = np.union1d(np.asarray(st[0].data).ravel(), np.asarray(st[1].data).ravel())
    vals = fv.volume.data[np.isfinite(fv.volume.data)]
    assert np.isin(vals, allowed).all(), "el mapa fusionat conté valors que no existien"


def test_ff_map_with_weighted_true_is_refused():
    st, _ = make_stations([Block(0, 5)], sequence=SequenceClass.DIXON_FF)
    with pytest.raises(StationFusionError) as e:
        fuse_stations(st, weighted=True)
    assert e.value.codi == "MAPA_PONDERAT"


def test_motion_between_stations_is_detected_not_corrected():
    st, _ = make_stations([Block(0, 12), Block(8, 12, shift_px=(0, 3))], sigma=0.02)
    fv = fuse_stations(st, weighted=True)
    assert fv.moviment_entre_estacions
    (m,) = fv.moviment_detall
    assert m["estacio"] == "E1" and m["estat"] == "avaluat" and m["n_talls"] == 4
    assert abs(m["desplacament_px"][1]) == pytest.approx(3.0, abs=0.3)
    assert abs(m["desplacament_px"][0]) < 0.3
    assert abs(m["desplacament_mm"][1]) == pytest.approx(3.0, abs=0.3)


def test_no_motion_with_noise_and_gain():
    st, _ = make_stations([Block(0, 12), Block(8, 12, gain=1.4)], sigma=0.03)
    fv = fuse_stations(st, weighted=True)
    assert not fv.moviment_entre_estacions
    assert np.hypot(*fv.moviment_detall[0]["desplacament_px"]) < 0.5


def test_different_inplane_resolution_and_fov_stay_aligned():
    """E1 amb píxel de 2 mm i FOV retallat: graella d'1 mm, NaN fora del FOV i cap desplaçament."""
    blocks = [Block(0, 10), Block(6, 10, downsample=2, crop=(slice(10, 118), slice(20, 204)))]
    st, _ = make_stations(blocks)
    fv = fuse_stations(st, weighted=True)
    assert fv.volume.geometry.spacing_mm == pytest.approx((1.0, 1.0, SZ))
    data, truth = fv.volume.data, _truth_on(fv)
    k = fv.talls_per_estacio["E1"][1]  # tall només d'E1
    sl = data[k]
    assert np.isnan(sl[:5]).all() and np.isnan(sl[:, :15]).all(), "fora del FOV d'E1 hi ha d'haver NaN"
    valid = np.isfinite(sl)
    rows, cols = np.flatnonzero(valid.any(1)), np.flatnonzero(valid.any(0))
    box = np.s_[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
    shift, _, _ = phase_cross_correlation(truth[k][box], np.nan_to_num(sl[box]), upsample_factor=10)
    assert np.hypot(*shift) < 0.3, "l'estació remostrejada ha de quedar alineada amb la veritat"


def test_lateralitat_and_mask_overlay_after_fusion():
    """Les màscares de veritat portades a la graella fusionada cauen sobre el múscul correcte i la
    lateralitat surt de l'afí (R3: columna 0 = dreta del pacient)."""
    st, (img, masks, truth) = make_stations([Block(0, 10), Block(6, 10)])
    fv = fuse_stations(st, weighted=True)
    geom, shape = fv.volume.geometry, fv.volume.data.shape
    for rid, side in (("cuixa.vast_lateral.D", 1), ("cuixa.vast_lateral.E", -1)):
        m = mask_to_geometry(masks[rid], geom, shape)
        k, j, i = np.argwhere(m.data).mean(axis=0)
        assert np.sign(ras_of_index(geom.affine_ras, k, j, i)[0]) == side
    sart = mask_to_geometry(masks["cuixa.sartori.D"], geom, shape).data
    core = np.stack([ndimage.binary_erosion(s, iterations=1) for s in sart])
    assert np.mean(fv.volume.data[core]) == pytest.approx(300.0, abs=1.0)  # múscul sa (0 % de greix)


def test_single_station_identity_and_inputs_untouched():
    st, _ = make_stations([Block(0, 5)])
    a = dataclasses.replace(st[0], data=np.asarray(st[0].data).astype(np.uint16))
    a.data.flags.writeable = False
    before = np.asarray(a.data).copy()
    fv = fuse_stations([a], weighted=True)
    np.testing.assert_array_equal(fv.volume.data, before.astype(np.float32))
    np.testing.assert_allclose(fv.volume.geometry.affine_ras, a.geometry.affine_ras)
    np.testing.assert_array_equal(a.data, before)
    assert a.data.flags.writeable is False and a.es_original is True


def test_small_z_misalignment_is_absorbed_and_traced():
    st, _ = make_stations([Block(0, 8), Block(6, 8, z_offset_mm=1.0)])
    fv = fuse_stations(st, weighted=True)
    assert abs(fv.residu_z_mm["E1"]) == pytest.approx(1.0, abs=1e-6)
    assert fv.residu_z_mm["E0"] == 0.0


def _flip_x(vol):
    a = np.asarray(vol.geometry.affine_ras).copy()
    a[:3, 0] *= -1
    return dataclasses.replace(vol, geometry=dataclasses.replace(vol.geometry, affine_ras=a))


def _respace_z(vol, sz):
    a = np.asarray(vol.geometry.affine_ras).copy()
    a[:3, 2] *= sz / SZ
    sp = vol.geometry.spacing_mm
    return dataclasses.replace(vol, geometry=dataclasses.replace(vol.geometry, affine_ras=a, spacing_mm=(sp[0], sp[1], sz)))


def _series(vol, **kw):
    return dataclasses.replace(vol, series=dataclasses.replace(vol.series, **kw))


def _pair(b1=Block(6, 6)):
    st, _ = make_stations([Block(0, 6), b1])
    return st


@pytest.mark.parametrize(
    "build, codi",
    [
        (lambda: [], "LLISTA_BUIDA"),
        (lambda: [_series(_pair()[0], z_reinicia=True)], "Z_REINICIA"),
        (lambda: [_pair()[0], _series(_pair()[1], sequence=SequenceClass.STIR)], "SEQUENCIA_MIXTA"),
        (lambda: [_pair()[0], _flip_x(_pair()[1])], "ORIENTACIO"),
        (lambda: [_pair()[0], _respace_z(_pair()[1], 6.0)], "ESPAIAT_Z"),
        (lambda: _pair(Block(6, 6, z_offset_mm=SZ / 2)), "DESALINEACIO_Z"),
        # «tibia» i «tibia-2»: mateixa regió, FOV diferent
        (lambda: _pair(Block(0, 6, crop=(slice(0, 120), slice(0, 200)))), "SERIE_REPETIDA"),
    ],
)
def test_unsafe_inputs_fail_closed(build, codi):
    with pytest.raises(StationFusionError) as e:
        fuse_stations(build(), weighted=True)
    assert e.value.codi == codi


def test_corrupt_data_fails_closed():
    (a,) = make_stations([Block(0, 4)])[0]
    bad = np.asarray(a.data).copy()
    bad[0, 0, 0] = np.inf
    cases = {
        "DIMENSIONS": [np.zeros((4, 10)), np.zeros((4, 8, 8, 3)), np.zeros((4, 8, 8), dtype=bool)],
        "VALORS_NO_FINITS": [np.full((4, 8, 8), np.nan, np.float32), bad],
    }
    for codi, arrays in cases.items():
        for arr in arrays:
            with pytest.raises(StationFusionError) as e:
                fuse_stations([dataclasses.replace(a, data=arr)], weighted=True)
            assert e.value.codi == codi


def test_spacing_convention_mismatch_fails_closed():
    (a,) = make_stations([Block(0, 4)])[0]
    geom = dataclasses.replace(a.geometry, spacing_mm=(SZ, 1.0, 1.0))  # ordre (z, y, x): no és la convenció
    with pytest.raises(StationFusionError) as e:
        fuse_stations([dataclasses.replace(a, geometry=geom)], weighted=True)
    assert e.value.codi == "GEOMETRIA"


def test_grid_size_guard():
    (a,) = make_stations([Block(0, 4)])[0]
    with pytest.raises(StationFusionError) as e:
        fuse_stations([a], weighted=True, max_voxels=1000)
    assert e.value.codi == "GRAELLA_MASSA_GRAN"
