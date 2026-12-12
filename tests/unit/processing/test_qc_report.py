"""Tests de `run_qc` amb fantomes sintètics (secció 9.2, «Proves»)."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from r2_doubles import MuscleId, MuscleMask, SequenceClass, make_station, thigh_intensity

from muscledecode.processing.preproc import fuse_stations
from muscledecode.processing.qc import run_qc

SZ = 8.4
BIG = dict(shape_yx=(224, 288), origin_xy=(-144.0, -112.0))  # FOV amb fons a les dues direccions


def _study(gruix=8.4, gap=False, **kw):
    a = make_station("A", z_top_mm=0.0, n_slices=10, gruix_tall_mm=gruix, estacio="pelvis", **BIG, **kw)
    b = make_station("B", z_top_mm=(-13 if gap else -8) * SZ, n_slices=10, gruix_tall_mm=gruix, seed=9, **BIG, **kw)
    vols = {"A": a, "B": b}
    return [a.series, b.series], vols, fuse_stations([a, b], weighted=True)


def _types(report):
    return [i["tipus"] for i in report.incidencies]


def test_t1_only_thick_slices_capacities():
    """Com les dades de desenvolupament: només T1, 8,4 mm."""
    series, vols, fused = _study(sigma=10.0)
    r = run_qc(series, vols, fused)
    assert r.capacitats == {
        "grau_t1": True,
        "pdff": False,
        "edema": False,
        "grau_atrofia": False,
        "volum": True,
        "topografia": False,
        "dti": False,
    }
    assert _types(r).count("gruix_tall") == 2
    assert not r.error_orientacio
    assert {x["comprovacio"] for x in r.no_avaluat} >= {"talls_oblics", "buits_material", "biaix_n4", "truncament"}
    assert r.parametres["gruix_max_topografia_mm"] == 6.0


def test_thin_continuous_t1_allows_topography_but_gap_does_not():
    series, vols, fused = _study(gruix=5.0, sigma=10.0)
    assert run_qc(series, vols, fused).capacitats["topografia"] is True
    series, vols, fused = _study(gruix=5.0, gap=True, sigma=10.0)
    r = run_qc(series, vols, fused)
    assert r.capacitats["topografia"] is False
    (buit,) = [i for i in r.incidencies if i["tipus"] == "buit_cobertura"]
    assert buit["detall"]["buit_mm"] == pytest.approx((-13 * SZ, -9 * SZ))


def test_snr_and_clean_ghosting_score():
    series, vols, fused = _study(sigma=10.0)
    r = run_qc(series, vols, fused)
    for uid in ("A", "B"):
        assert r.puntuacio_estacio[uid] > 0.9
        assert r.metriques[uid]["sigma_soroll"] == pytest.approx(10.0, rel=0.1)
        assert r.metriques[uid]["snr"] > 10


def test_ghosting_along_phase_direction_lowers_score():
    def ghosted(x, y, z, shift_xy=(0, 0)):
        return thigh_intensity(x, y, z) + 0.1 * (thigh_intensity(x, y - 112, z) + thigh_intensity(x, y + 112, z))

    a = make_station("G", z_top_mm=0.0, n_slices=4, sigma=10.0, intensity=ghosted, **BIG)
    r = run_qc([a.series], {"G": a}, None)
    assert r.puntuacio_estacio["G"] < 0.5
    assert r.metriques["G"]["ratio_fons_fase_frequencia"] > 1.5
    # Si `io` diu que la fase és en x, el senyal extra en y no es compta com a ghosting.
    r_x = run_qc([a.series], {"G": a}, None, phase_axis={"G": "x"})
    assert r_x.puntuacio_estacio["G"] == 1.0


def test_station_without_measurable_background_is_declared_not_evaluated():
    uniform = lambda x, y, z, shift_xy=(0, 0): np.full(np.broadcast(x, y, z).shape, 500.0)  # noqa: E731
    a = make_station("F", z_top_mm=0.0, n_slices=3, shape_yx=(40, 40), intensity=uniform)
    r = run_qc([a.series], {"F": a}, None)
    assert "F" not in r.puntuacio_estacio
    assert any(x["comprovacio"] == "ghosting" and x["abast"] == "F" for x in r.no_avaluat)


def _mask(shape, region):
    m = np.zeros(shape, dtype=bool)
    m[region] = True
    return m


def test_truncation_per_muscle():
    series, vols, fused = _study(gap=True)
    shape = fused.volume.data.shape  # B a 0..9, buit a 10..12, A a 13..22
    masks = {
        "cuixa.interior.D": MuscleMask(MuscleId("cuixa", "interior", "D"), _mask(shape, np.s_[3:7, 100:120, 100:120])),
        "cuixa.vora_x.D": MuscleMask(MuscleId("cuixa", "vora_x", "D"), _mask(shape, np.s_[3:7, 100:120, -4:])),
        "cuixa.primer_tall.E": MuscleMask(MuscleId("cuixa", "primer_tall", "E"), _mask(shape, np.s_[0:3, 100:120, 100:120])),
        "cuixa.al_buit.E": MuscleMask(MuscleId("cuixa", "al_buit", "E"), _mask(shape, np.s_[6:10, 100:120, 100:120])),
        "cuixa.buida.E": MuscleMask(MuscleId("cuixa", "buida", "E"), np.zeros(shape, bool)),
        "cuixa.no_id.E": MuscleMask(MuscleId("cuixa", "no_id", "E"), np.zeros(shape, bool), estat="no_identificable"),
    }
    r = run_qc(series, vols, fused, masks)
    trunc = {i["abast"]: i["detall"] for i in r.incidencies if i["tipus"] == "truncament"}
    assert set(trunc) == {"cuixa.vora_x.D", "cuixa.primer_tall.E", "cuixa.al_buit.E"}
    assert trunc["cuixa.vora_x.D"]["en_pla"] and not trunc["cuixa.vora_x.D"]["en_z"]
    assert trunc["cuixa.primer_tall.E"]["en_z"] and trunc["cuixa.al_buit.E"]["en_z"]
    assert [i["abast"] for i in r.incidencies if i["tipus"] == "mascara_buida"] == ["cuixa.buida.E"]


def test_mask_with_wrong_geometry_is_an_error():
    series, vols, fused = _study()
    bad = {"x.y.D": MuscleMask(MuscleId("cuixa", "y", "D"), np.zeros((2, 2, 2), bool))}
    with pytest.raises(ValueError):
        run_qc(series, vols, fused, bad)


# --- Mapes FF ---------------------------------------------------------------------------------


def _ff_map(scale=1.0, offset=0.0, swap=False):
    def ff(x, y, z, shift_xy=(0, 0)):
        t1 = thigh_intensity(x, y, z)
        out = np.where(t1 > 800, 95.0, np.where(t1 > 150, 10.0, 0.0))  # greix 95 %, múscul 10 %, fons 0
        if swap:
            out = np.where((t1 > 800) & (y > 20) & (z < -30), 30.0, out)  # zona d'intercanvi greix–aigua
        return out * scale + offset

    return ff


def _ff_study(**kw):
    a = make_station("FA", z_top_mm=0.0, n_slices=8, sequence=SequenceClass.DIXON_FF, intensity=_ff_map(**kw), **BIG)
    b = make_station("FB", z_top_mm=-6 * SZ, n_slices=8, sequence=SequenceClass.DIXON_FF, intensity=_ff_map(**kw), **BIG)
    return [a.series, b.series], {"FA": a, "FB": b}, fuse_stations([a, b], weighted=False)


def _subcutaneous(fused_clean):
    # Referència de la segmentació (aquí, del mapa net): greix subcutani = vòxels a 95 %.
    return np.asarray(fused_clean.volume.data) > 90


def test_good_ff_map_allows_pdff():
    series, vols, fused_ff = _ff_study()
    r = run_qc(series, vols, None, fused_ff=fused_ff, referencies={"greix_subcutani": _subcutaneous(fused_ff)})
    assert r.capacitats["pdff"] is True
    assert not {"rang_fisic_ff", "intercanvi_greix_aigua"} & set(_types(r))


def test_ff_scale_0_1_is_caught_by_subcutaneous_median():
    _, _, clean = _ff_study()
    series, vols, fused_ff = _ff_study(scale=0.01)
    r = run_qc(series, vols, None, fused_ff=fused_ff, referencies={"greix_subcutani": _subcutaneous(clean)})
    assert r.capacitats["pdff"] is False
    (inc,) = [i for i in r.incidencies if i["tipus"] == "rang_fisic_ff"]
    assert inc["detall"]["mediana_greix_subcutani"] == pytest.approx(0.95)


def test_ff_values_outside_physical_range_stop_pdff():
    series, vols, fused_ff = _ff_study(offset=10.0)  # greix a 105 %
    r = run_qc(series, vols, None, fused_ff=fused_ff)
    assert r.capacitats["pdff"] is False
    assert {i["abast"] for i in r.incidencies if i["tipus"] == "rang_fisic_ff"} == {"FA", "FB"}
    assert any(x["comprovacio"] == "ff_greix_subcutani" for x in r.no_avaluat)


def test_fat_water_swap_cluster_is_reported_with_slices():
    _, _, clean = _ff_study()
    series, vols, fused_ff = _ff_study(swap=True)
    r = run_qc(series, vols, None, fused_ff=fused_ff, referencies={"greix_subcutani": _subcutaneous(clean)})
    swaps = [i for i in r.incidencies if i["tipus"] == "intercanvi_greix_aigua"]
    assert swaps, "s'ha de detectar la zona amb FF < 70 % dins del greix subcutani"
    z = np.asarray(fused_ff.volume.geometry.affine_ras)[2, 2] * np.arange(fused_ff.volume.data.shape[0]) + np.asarray(
        fused_ff.volume.geometry.affine_ras
    )[2, 3]
    for s in swaps:
        k0, k1 = s["detall"]["talls"]
        assert np.all(z[k0 : k1 + 1] < -30)
    assert r.capacitats["pdff"] is True  # l'intercanvi afecta músculs concrets, no tot l'estudi


# --- Orientació, z reiniciada, moviment, entrades intactes -----------------------------------


def test_singular_affine_sets_error_orientacio_and_blocks_everything():
    series, vols, fused = _study()
    bad_affine = np.asarray(vols["B"].geometry.affine_ras).copy()
    bad_affine[:3, 0] = 0
    vols["B"] = dataclasses.replace(vols["B"], geometry=dataclasses.replace(vols["B"].geometry, affine_ras=bad_affine))
    r = run_qc(series, vols, fused)
    assert r.error_orientacio
    assert not any(r.capacitats.values())
    assert "orientacio" in _types(r)


def test_z_reinicia_and_motion_are_reported():
    a = make_station("A", z_top_mm=0.0, n_slices=10, **BIG)
    b = make_station("B", z_top_mm=-7 * SZ, n_slices=10, shift_xy=(4.0, 0.0), sigma=5.0, **BIG)
    fused = fuse_stations([a, b], weighted=True)
    other = dataclasses.replace(a.series, series_uid="C", z_reinicia=True)
    r = run_qc([a.series, b.series, other], {"A": a, "B": b}, fused)
    assert "z_reinicia" in _types(r)
    (mov,) = [i for i in r.incidencies if i["tipus"] == "moviment_entre_estacions"]
    assert mov["abast"] == "B"


def test_run_qc_does_not_modify_inputs():
    series, vols, fused = _study(sigma=5.0)
    before = {k: np.asarray(v.data).copy() for k, v in vols.items()}
    fused_before = fused.volume.data.copy()
    run_qc(series, vols, fused)
    for k, v in vols.items():
        np.testing.assert_array_equal(v.data, before[k])
    np.testing.assert_array_equal(fused.volume.data, fused_before)
