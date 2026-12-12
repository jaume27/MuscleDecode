"""Tests de `fuse_stations` amb fantomes sintètics de veritat coneguda (secció 9.2, «Proves»)."""

from __future__ import annotations

import numpy as np
import pytest
from r2_doubles import SequenceClass, make_station, ras_grid, thigh_intensity

from muscledecode.processing.preproc import StationFusionError, fuse_stations

SZ = 8.4


def _truth(vol, **kw) -> np.ndarray:
    x, y, z = ras_grid(vol)
    return thigh_intensity(x, y, z, **kw)


def _overlap(fv, upper="A", lower="B") -> tuple[int, int]:
    """Índexs [lo, hi] dels talls compartits. A l'array l'índex creix cap a S: l'estació inferior
    queda als índexs baixos."""
    lo = max(fv.talls_per_estacio[upper][0], fv.talls_per_estacio[lower][0])
    hi = min(fv.talls_per_estacio[upper][1], fv.talls_per_estacio[lower][1])
    return lo, hi


def _two_overlapping(**kw_b):
    """Estació superior (pelvis/cuixa proximal) i inferior amb 4 talls compartits."""
    a = make_station("A", z_top_mm=0.0, n_slices=12, estacio="pelvis")
    b = make_station("B", z_top_mm=-8 * SZ, n_slices=12, estacio="cuixa", **kw_b)
    return a, b


def test_overlap_aligned_reproduces_truth_and_orders_pelvis_to_foot():
    a, b = _two_overlapping()
    fv = fuse_stations([b, a], weighted=True)  # ordre d'entrada invertit a propòsit
    assert [uid for _, uid in fv.estacions] == ["A", "B"]
    assert fv.volume.data.shape == (20, 128, 224)
    assert fv.volume.data.dtype == np.float32
    assert fv.buits_mm == []
    assert not fv.moviment_entre_estacions
    np.testing.assert_allclose(fv.volume.data, _truth(fv.volume), atol=1e-2)
    assert fv.volume.es_original is False
    assert fv.volume.series.n_talls == 20
    assert fv.volume.series.estacio_estimada is None  # dues estacions diferents
    assert any("fuse_stations" in t for t in fv.volume.transformacions)


def test_overlap_uses_linear_weights():
    a, b = _two_overlapping(offset=100.0)  # B té un desplaçament d'intensitat conegut
    fv = fuse_stations([a, b], weighted=True, min_fit_voxels=10**9)  # sense ajust: es veu la rampa
    lo, hi = _overlap(fv)
    diff = fv.volume.data - _truth(fv.volume)
    per_slice = diff.reshape(diff.shape[0], -1).mean(axis=1)
    # 4 talls compartits: pes de B = distància a la seva vora / suma → 4/5, 3/5, 2/5, 1/5 cap a S.
    np.testing.assert_allclose(per_slice[lo : hi + 1], [80, 60, 40, 20], atol=1e-2)
    np.testing.assert_allclose(per_slice[:lo], 100, atol=1e-2)  # només B
    np.testing.assert_allclose(per_slice[hi + 1 :], 0, atol=1e-2)  # només A


def test_intensity_adjustment_matches_lower_station_to_reference():
    a, b = _two_overlapping(gain=1.5, offset=40.0)
    fv = fuse_stations([a, b], weighted=True)
    info = fv.ajust_intensitat["B"]
    assert info["estat"] == "ajustat"
    assert info["a"] == pytest.approx(1 / 1.5, rel=0.02)
    only_b = slice(0, fv.talls_per_estacio["A"][0])
    truth = _truth(fv.volume)[only_b]
    body = truth > 500
    rel = np.abs(fv.volume.data[only_b][body] - truth[body]) / truth[body]
    assert np.median(rel) < 0.02


def test_gap_leaves_nan_slices_and_reports_buits():
    a = make_station("A", z_top_mm=0.0, n_slices=10)
    b = make_station("B", z_top_mm=-13 * SZ, n_slices=10)  # 3 talls buits entre A i B
    fv = fuse_stations([a, b], weighted=True)
    data = fv.volume.data
    empty = np.isnan(data).all(axis=(1, 2))
    assert empty.sum() == 3
    assert fv.buits_mm == [pytest.approx((-13 * SZ, -9 * SZ))]
    assert fv.ajust_intensitat["B"]["estat"].startswith("sense solapament")
    finite = ~empty
    np.testing.assert_allclose(data[finite], _truth(fv.volume)[finite], atol=1e-2)
    # Cap gradient travessa el buit: la diferència entre talls al voltant és NaN.
    assert np.isnan(np.diff(data, axis=0)[empty[1:] | empty[:-1]]).all()


def test_ff_map_values_are_never_changed():
    """Mapa FF: cap ajust, cap barreja, cap interpolació (també amb resolucions en pla diferents)."""
    ff = lambda x, y, z, shift_xy=(0, 0): np.clip(thigh_intensity(x, y, z) / 10.0, 0, 100)  # noqa: E731
    a = make_station("A", z_top_mm=0.0, n_slices=10, sequence=SequenceClass.DIXON_FF, intensity=ff)
    b = make_station(
        "B", z_top_mm=-6 * SZ, n_slices=10, sequence=SequenceClass.DIXON_FF, intensity=ff,
        spacing=(0.7, 0.7, SZ), shape_yx=(183, 320), gain=1.0, offset=3.0,  # B diferent: es detectaria si es barregés
    )
    fv = fuse_stations([a, b], weighted=False)
    out = fv.volume.data
    allowed = np.union1d(np.asarray(a.data).ravel(), np.asarray(b.data).ravel())
    vals = out[np.isfinite(out)]
    assert np.isin(vals, allowed).all(), "el mapa fusionat conté valors que no existien"
    assert fv.ajust_intensitat == {}
    # Al solapament mana l'estació més lluny de la vora: el primer tall compartit és d'A.
    lo, hi = _overlap(fv)
    assert hi - lo + 1 == 4
    # El tall compartit més inferior és la vora d'A → mana B; el més superior és la vora de B → mana A.
    assert np.isin(out[lo][np.isfinite(out[lo])], np.asarray(b.data)).all()
    # La graella de 0,7 mm sobresurt 0,3 mm del FOV d'A (x > 111, y > 63): allà només hi ha B.
    org = np.asarray(fv.volume.geometry.affine_ras)[:3, 3]
    in_x = org[0] + 0.7 * np.arange(out.shape[2]) <= 111.0 + 1e-6
    in_y = org[1] + 0.7 * np.arange(out.shape[1]) <= 63.0 + 1e-6
    top = out[hi][np.ix_(in_y, in_x)]
    assert np.isin(top[np.isfinite(top)], np.asarray(a.data)).all()


def test_ff_map_with_weighted_true_is_refused():
    a = make_station("A", z_top_mm=0.0, n_slices=5, sequence=SequenceClass.DIXON_FF)
    with pytest.raises(StationFusionError) as e:
        fuse_stations([a], weighted=True)
    assert e.value.codi == "MAPA_PONDERAT"


def test_motion_between_stations_is_detected_not_corrected():
    a, b = _two_overlapping(shift_xy=(3.0, 0.0), sigma=5.0, seed=1)
    fv = fuse_stations([a, b], weighted=True)
    assert fv.moviment_entre_estacions
    (m,) = fv.moviment_detall
    assert m["estacio"] == "B" and m["estat"] == "avaluat"
    assert abs(m["desplacament_px"][1]) == pytest.approx(3.0, abs=0.3)
    assert abs(m["desplacament_px"][0]) < 0.3


def test_no_motion_with_noise():
    a = make_station("A", z_top_mm=0.0, n_slices=12, sigma=8.0, seed=2)
    b = make_station("B", z_top_mm=-8 * SZ, n_slices=12, sigma=8.0, seed=3)
    fv = fuse_stations([a, b], weighted=True)
    assert not fv.moviment_entre_estacions
    assert np.hypot(*fv.moviment_detall[0]["desplacament_px"]) < 0.5


def test_different_inplane_resolution_and_fov():
    a = make_station("A", z_top_mm=0.0, n_slices=10, spacing=(1.0, 1.0, SZ))
    b = make_station(
        "B", z_top_mm=-6 * SZ, n_slices=10, spacing=(0.7, 0.7, SZ), shape_yx=(150, 260), origin_xy=(-90.0, -52.0)
    )
    fv = fuse_stations([a, b], weighted=True)
    assert fv.volume.geometry.spacing_mm[:2] == pytest.approx((0.7, 0.7))
    data = fv.volume.data
    assert fv.talls_per_estacio["B"][0] == 0
    assert np.isnan(data[0]).any(), "fora del FOV de B (estació petita) hi ha d'haver NaN"
    assert not np.isnan(data[-1]).any(), "A cobreix tota la graella en pla"
    finite = np.isfinite(data)
    err = np.abs(data[finite] - _truth(fv.volume)[finite])
    # Interpolació lineal d'un camp amb vores de ~1,5 mm i amplitud ~1000: error petit al pla,
    # concentrat a les vores (volum parcial). Llindars de test, no clínics.
    assert np.median(err) < 5.0 and np.percentile(err, 99) < 60


def test_lateralitat_preserved_with_flipped_x_axis():
    """Un vòxel en una posició RAS coneguda continua a la mateixa posició RAS després de fusionar."""
    def marker(x, y, z, shift_xy=(0, 0)):
        return np.where((np.abs(x - 40) < 0.5) & (np.abs(y - 10) < 0.5), 5000.0, 0.0) + thigh_intensity(x, y, z)

    a = make_station("A", z_top_mm=0.0, n_slices=6, flip_x=True, intensity=marker)
    b = make_station("B", z_top_mm=-4 * SZ, n_slices=6, flip_x=True, intensity=marker)
    fv = fuse_stations([a, b], weighted=True)
    assert np.sign(fv.volume.geometry.affine_ras[0, 0]) == -1  # orientació original conservada
    k, j, i = np.unravel_index(np.nanargmax(fv.volume.data), fv.volume.data.shape)
    x, y, _, _ = fv.volume.geometry.affine_ras @ np.array([i, j, k, 1.0])
    assert x == pytest.approx(40, abs=0.6) and y == pytest.approx(10, abs=0.6)


def test_single_station_identity_and_inputs_untouched():
    a = make_station("A", z_top_mm=0.0, n_slices=5, dtype=np.uint16)
    before = np.asarray(a.data).copy()
    fv = fuse_stations([a], weighted=True)
    np.testing.assert_array_equal(fv.volume.data, before.astype(np.float32))
    np.testing.assert_allclose(fv.volume.geometry.affine_ras, a.geometry.affine_ras)
    np.testing.assert_array_equal(a.data, before)
    assert a.data.flags.writeable is False and a.es_original is True
    assert fv.volume.series.estacio_estimada == "cuixa"


def test_small_z_misalignment_is_absorbed_and_traced():
    a = make_station("A", z_top_mm=0.0, n_slices=8)
    b = make_station("B", z_top_mm=-6 * SZ - 1.0, n_slices=8)  # 1 mm de desalineació
    fv = fuse_stations([a, b], weighted=True)
    assert fv.residu_z_mm["B"] == pytest.approx(-1.0, abs=1e-6)


@pytest.mark.parametrize(
    "build, codi",
    [
        (lambda: [], "LLISTA_BUIDA"),
        (lambda: [make_station("A", z_top_mm=0, n_slices=4, z_reinicia=True)], "Z_REINICIA"),
        (
            lambda: [
                make_station("A", z_top_mm=0, n_slices=4),
                make_station("B", z_top_mm=-40, n_slices=4, sequence=SequenceClass.STIR),
            ],
            "SEQUENCIA_MIXTA",
        ),
        (
            lambda: [make_station("A", z_top_mm=0, n_slices=4), make_station("B", z_top_mm=-40, n_slices=4, flip_x=True)],
            "ORIENTACIO",
        ),
        (
            lambda: [
                make_station("A", z_top_mm=0, n_slices=4),
                make_station("B", z_top_mm=-40, n_slices=4, spacing=(1, 1, 6.0)),
            ],
            "ESPAIAT_Z",
        ),
        (
            lambda: [make_station("A", z_top_mm=0, n_slices=6), make_station("B", z_top_mm=-3 * SZ - 4.2, n_slices=6)],
            "DESALINEACIO_Z",
        ),
        (
            # «tibia» i «tibia-2»: mateixa regió, FOV diferent
            lambda: [
                make_station("tibia", z_top_mm=0, n_slices=10),
                make_station("tibia-2", z_top_mm=-SZ, n_slices=9, shape_yx=(100, 200), origin_xy=(-100, -50)),
            ],
            "SERIE_REPETIDA",
        ),
    ],
)
def test_unsafe_inputs_fail_closed(build, codi):
    with pytest.raises(StationFusionError) as e:
        fuse_stations(build(), weighted=True)
    assert e.value.codi == codi


def test_corrupt_data_fails_closed():
    import dataclasses

    a = make_station("A", z_top_mm=0, n_slices=4)
    with pytest.raises(StationFusionError) as e:
        fuse_stations([dataclasses.replace(a, data=np.zeros((4, 10)))], weighted=True)
    assert e.value.codi == "DIMENSIONS"
    bad = np.asarray(a.data).copy()
    bad[0, 0, 0] = np.inf
    with pytest.raises(StationFusionError) as e:
        fuse_stations([dataclasses.replace(a, data=bad)], weighted=True)
    assert e.value.codi == "VALORS_NO_FINITS"
    with pytest.raises(StationFusionError) as e:
        fuse_stations([dataclasses.replace(a, data=np.full((4, 8, 8), np.nan, np.float32))], weighted=True)
    assert e.value.codi == "VALORS_NO_FINITS"


def test_spacing_convention_mismatch_fails_closed():
    import dataclasses

    a = make_station("A", z_top_mm=0, n_slices=4)
    geom = dataclasses.replace(a.geometry, spacing_mm=(SZ, 1.0, 1.0))  # ordre (z, y, x): no és la convenció
    with pytest.raises(StationFusionError) as e:
        fuse_stations([dataclasses.replace(a, geometry=geom)], weighted=True)
    assert e.value.codi == "GEOMETRIA"


def test_grid_size_guard():
    a = make_station("A", z_top_mm=0, n_slices=4)
    with pytest.raises(StationFusionError) as e:
        fuse_stations([a], weighted=True, max_voxels=1000)
    assert e.value.codi == "GRAELLA_MASSA_GRAN"
