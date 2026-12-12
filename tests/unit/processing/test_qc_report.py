"""Tests de `run_qc` amb el fantoma de R3 (secció 9.2, «Proves»)."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from r2_helpers import SZ, Block, SequenceClass, ff_map_from_truth, long_phantom, make_stations

from muscledecode.processing.preproc import fuse_stations, mask_to_geometry, resample_nearest
from muscledecode.processing.qc import run_qc
from tools.synthetic import make_phantom


def _study(gruix=SZ, gap=False, sigma=0.02, **kw):
    blocks = [Block(0, 10), Block(13 if gap else 7, 10)]
    st, long = make_stations(blocks, sigma=sigma, gruix_tall_mm=gruix, **kw)
    return [s.series for s in st], {s.series.series_uid: s for s in st}, fuse_stations(st, weighted=True), long


def _types(report):
    return [i["tipus"] for i in report.incidencies]


def _refs_on(fv, *names):
    img, _, truth = long_phantom()
    shape = fv.volume.data.shape
    return {n: resample_nearest(truth["referencies"][n], img.geometry, fv.volume.geometry, shape, fill=False) for n in names}


# --- Capacitats ------------------------------------------------------------------------------


def test_t1_only_thick_slices_capacities():
    """Com les dades de desenvolupament: només T1, 8,4 mm."""
    series, vols, fused, _ = _study()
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
    series, vols, fused, _ = _study(gruix=5.0)
    assert run_qc(series, vols, fused).capacitats["topografia"] is True
    series, vols, fused, _ = _study(gruix=5.0, gap=True)
    r = run_qc(series, vols, fused)
    assert r.capacitats["topografia"] is False
    (buit,) = [i for i in r.incidencies if i["tipus"] == "buit_cobertura"]
    assert buit["detall"]["buit_mm"] == pytest.approx((-13 * SZ, -9 * SZ))


def test_other_sequences_enable_their_capacities():
    series, vols, fused, _ = _study()
    extra = [dataclasses.replace(series[0], series_uid=u, sequence=s) for u, s in (("S", SequenceClass.STIR), ("D", SequenceClass.DTI))]
    caps = run_qc(series + extra, vols, fused).capacitats
    assert caps["edema"] and caps["dti"] and not caps["grau_atrofia"]


# --- Soroll i ghosting -----------------------------------------------------------------------------


def test_snr_and_clean_ghosting_score():
    series, vols, fused, _ = _study(sigma=0.02)  # σ = 0,02 × 1000 = 20
    r = run_qc(series, vols, fused)
    for uid in ("E0", "E1"):
        assert r.puntuacio_estacio[uid] > 0.9
        assert r.metriques[uid]["sigma_soroll"] == pytest.approx(20.0, rel=0.1)
        assert r.metriques[uid]["snr"] > 10


def test_ghosting_along_phase_direction_lowers_score():
    _, _, truth = long_phantom()
    ideal = np.asarray(truth["senyal_ideal"])
    ghosted = ideal + 0.1 * np.roll(ideal, ideal.shape[1] // 2, axis=1)  # fantasma desplaçat mig FOV en y
    st, _ = make_stations([Block(0, 4)], source=ghosted, sigma=0.02)
    g = st[0]
    r = run_qc([g.series], {"E0": g}, None)
    assert r.puntuacio_estacio["E0"] < 0.5
    assert r.metriques["E0"]["ratio_fons_fase_frequencia"] > 1.5
    # Si `io` diu que la fase és en x, el senyal extra en y no es compta com a ghosting.
    r_x = run_qc([g.series], {"E0": g}, None, phase_axis={"E0": "x"})
    assert r_x.puntuacio_estacio["E0"] == 1.0


def test_station_without_measurable_background_is_declared_not_evaluated():
    st, _ = make_stations([Block(0, 3)], source=np.full((24, 128, 224), 500.0))
    r = run_qc([st[0].series], {"E0": st[0]}, None)
    assert "E0" not in r.puntuacio_estacio
    assert any(x["comprovacio"] == "ghosting" and x["abast"] == "E0" for x in r.no_avaluat)


# --- Truncament ---------------------------------------------------------------------------------


def test_truncation_in_plane_matches_r3_truth():
    """Fantoma de R3 amb FOV estret: el QC marca en pla exactament els músculs que R3 dona per truncats."""
    img, masks, truth = make_phantom(seed=2, shape=(3, 100, 170), permetre_truncament=True, sigma_soroll=0.02)
    fused = fuse_stations([img], weighted=True)
    r = run_qc([img.series], {img.series.series_uid: img}, fused, masks)
    trunc = {i["abast"]: i["detall"] for i in r.incidencies if i["tipus"] == "truncament"}
    en_pla = {rid for rid, d in trunc.items() if d["en_pla"]}
    assert en_pla == {rid for rid, t in truth["truncat"].items() if t}
    assert en_pla, "el FOV estret ha de truncar algun múscul"
    # Els músculs del fantoma ocupen tots els talls: cap no està sencer en z.
    assert set(trunc) == set(masks) and all(d["en_z"] for d in trunc.values())


def test_truncation_next_to_a_gap_and_empty_masks():
    series, vols, fused, (img, masks, _) = _study(gap=True)
    shape, geom = fused.volume.data.shape, fused.volume.geometry  # E0 a 0..9, buit a 10..12, E1 a 13..22
    template = mask_to_geometry(masks["cuixa.sartori.D"], geom, shape)

    def box(region):
        m = np.zeros(shape, bool)
        m[region] = True
        return dataclasses.replace(template, data=m)

    cases = {
        "interior": box(np.s_[3:7, 50:60, 100:110]),
        "al_buit": box(np.s_[6:10, 50:60, 100:110]),
        "travessa_buit": box(np.s_[8:15, 50:60, 100:110]),
        "buida": box(np.s_[0:0]),
        "no_id": dataclasses.replace(box(np.s_[0:0]), estat="no_identificable"),
    }
    r = run_qc(series, vols, fused, cases)
    trunc = {i["abast"]: i["detall"] for i in r.incidencies if i["tipus"] == "truncament"}
    assert set(trunc) == {"al_buit", "travessa_buit"}
    assert all(d["en_z"] and not d["en_pla"] for d in trunc.values())
    assert [i["abast"] for i in r.incidencies if i["tipus"] == "mascara_buida"] == ["buida"]


def test_masks_must_be_on_the_fused_grid():
    series, vols, fused, (img, masks, _) = _study()
    with pytest.raises(ValueError, match="mask_to_geometry"):
        run_qc(series, vols, fused, {"cuixa.gracil.D": masks["cuixa.gracil.D"]})  # és a la graella del fantoma llarg
    ok = {"cuixa.gracil.D": mask_to_geometry(masks["cuixa.gracil.D"], fused.volume.geometry, fused.volume.data.shape)}
    run_qc(series, vols, fused, ok)


# --- Talls oblics -------------------------------------------------------------------------------


def test_straight_femur_is_not_oblique():
    series, vols, fused, _ = _study()
    r = run_qc(series, vols, fused, referencies=_refs_on(fused, "femur"))
    assert "talls_oblics" not in _types(r)
    eix = r.metriques["eix_os"]
    assert set(eix) == {"femur.D", "femur.E"}
    assert all(v["angle_graus"] < 1.0 for v in eix.values())


def test_tilted_femur_is_flagged_per_side():
    series, vols, fused, _ = _study()
    femur = _refs_on(fused, "femur")["femur"]
    # 3 mm de desplaçament anteroposterior (eix y) per tall de 8,4 mm → atan(3 / 8,4) ≈ 19,7° > 15°.
    tilted = np.stack([np.roll(s, 3 * k, axis=1) for k, s in enumerate(femur)])
    r = run_qc(series, vols, fused, referencies={"femur": tilted})
    obl = {i["abast"]: i["detall"]["angle_graus"] for i in r.incidencies if i["tipus"] == "talls_oblics"}
    assert set(obl) == {"femur.D", "femur.E"}
    assert all(a == pytest.approx(np.degrees(np.arctan(3 / SZ)), abs=1.0) for a in obl.values())


def test_too_few_bone_slices_is_not_evaluated():
    series, vols, fused, _ = _study()
    femur = _refs_on(fused, "femur")["femur"].copy()
    femur[2:] = False
    r = run_qc(series, vols, fused, referencies={"femur": femur})
    assert {x.get("abast") for x in r.no_avaluat if x["comprovacio"] == "talls_oblics"} == {"femur.D", "femur.E"}


# --- Mapes FF (la màscara de greix subcutani viatja de la graella T1 a la del mapa) ----------------


def _ff_study(transform=lambda ff: ff):
    _, _, truth = long_phantom()
    ff = transform(ff_map_from_truth(truth))
    blocks = [Block(0, 8, downsample=2, uid="FA"), Block(6, 8, downsample=2, uid="FB")]  # mapa a 2 mm
    st, _ = make_stations(blocks, source=ff, sequence=SequenceClass.DIXON_FF)
    t1 = make_stations([Block(0, 14)])[0]
    fused_t1 = fuse_stations(t1, weighted=True)  # graella d'1 mm: la de la segmentació
    fused_ff = fuse_stations(st, weighted=False)
    refs = _refs_on(fused_t1, "greix_subcutani")
    series = [s.series for s in st] + [t1[0].series]
    return series, {s.series.series_uid: s for s in st}, fused_t1, fused_ff, refs


def test_good_ff_map_allows_pdff():
    series, vols, fused, fused_ff, refs = _ff_study()
    r = run_qc(series, vols, fused, fused_ff=fused_ff, referencies=refs)
    assert r.capacitats["pdff"] is True
    assert not {"rang_fisic_ff", "intercanvi_greix_aigua"} & set(_types(r))


def test_subcutaneous_mask_erosion_prevents_false_swaps_from_partial_volume():
    """Sense erosió, la vora del greix subcutani al mapa de 2 mm (barrejada amb el fons) dona FF < 70 %."""
    series, vols, fused, fused_ff, refs = _ff_study()
    r = run_qc(series, vols, fused, fused_ff=fused_ff, referencies=refs, params={"ff_erosio_greix_subcutani_vox": 0})
    assert "intercanvi_greix_aigua" in _types(r)
    assert r.parametres["ff_erosio_greix_subcutani_vox"] == 0


def test_ff_scale_0_1_is_caught_by_subcutaneous_median():
    series, vols, fused, fused_ff, refs = _ff_study(lambda ff: ff / 100.0)
    r = run_qc(series, vols, fused, fused_ff=fused_ff, referencies=refs)
    assert r.capacitats["pdff"] is False
    (inc,) = [i for i in r.incidencies if i["tipus"] == "rang_fisic_ff"]
    assert inc["detall"]["mediana_greix_subcutani"] == pytest.approx(1.0)


def test_ff_values_outside_physical_range_stop_pdff():
    series, vols, fused, fused_ff, _ = _ff_study(lambda ff: ff + 10.0)
    r = run_qc(series, vols, fused, fused_ff=fused_ff)
    assert r.capacitats["pdff"] is False
    assert {i["abast"] for i in r.incidencies if i["tipus"] == "rang_fisic_ff"} == {"FA", "FB"}
    assert any(x["comprovacio"] == "ff_greix_subcutani" for x in r.no_avaluat)


def test_fat_water_swap_cluster_is_reported_with_slices():
    _, _, truth = long_phantom()
    sat = np.asarray(truth["referencies"]["greix_subcutani"])

    def swap(ff):
        out = ff.copy()
        zone = sat.copy()
        zone[:9] = False  # només a partir del tall 9 del fantoma llarg
        zone[:, 64:] = False  # i només a la meitat anterior
        out[zone] = 30.0
        return out

    series, vols, fused, fused_ff, refs = _ff_study(swap)
    r = run_qc(series, vols, fused, fused_ff=fused_ff, referencies=refs)
    swaps = [i for i in r.incidencies if i["tipus"] == "intercanvi_greix_aigua"]
    assert swaps, "s'ha de detectar la zona amb FF < 70 % dins del greix subcutani"
    for s in swaps:
        k0, k1 = s["detall"]["talls"]
        assert k0 >= 9  # el mapa fusionat comença al tall 0 del fantoma llarg
    assert r.capacitats["pdff"] is True  # l'intercanvi afecta músculs concrets, no tot l'estudi


# --- Orientació, z reiniciada, moviment, entrades intactes -----------------------------------


def test_singular_affine_sets_error_orientacio_and_blocks_everything():
    series, vols, fused, _ = _study()
    bad = np.asarray(vols["E1"].geometry.affine_ras).copy()
    bad[:3, 0] = 0
    vols["E1"] = dataclasses.replace(vols["E1"], geometry=dataclasses.replace(vols["E1"].geometry, affine_ras=bad))
    r = run_qc(series, vols, fused)
    assert r.error_orientacio and not any(r.capacitats.values())
    assert "orientacio" in _types(r)


def test_z_reinicia_and_motion_are_reported():
    st, _ = make_stations([Block(0, 10), Block(7, 10, shift_px=(0, 4))], sigma=0.02)
    fused = fuse_stations(st, weighted=True)
    other = dataclasses.replace(st[0].series, series_uid="C", z_reinicia=True)
    r = run_qc([st[0].series, st[1].series, other], {s.series.series_uid: s for s in st}, fused)
    assert "z_reinicia" in _types(r)
    (mov,) = [i for i in r.incidencies if i["tipus"] == "moviment_entre_estacions"]
    assert mov["abast"] == "E1"


def test_run_qc_does_not_modify_inputs():
    series, vols, fused, _ = _study()
    refs = _refs_on(fused, "femur")
    before = {k: np.asarray(v.data).copy() for k, v in vols.items()}
    fused_before = fused.volume.data.copy()
    femur_before = refs["femur"].copy()
    run_qc(series, vols, fused, referencies=refs)
    for k, v in vols.items():
        np.testing.assert_array_equal(v.data, before[k])
    np.testing.assert_array_equal(fused.volume.data, fused_before)
    np.testing.assert_array_equal(refs["femur"], femur_before)
