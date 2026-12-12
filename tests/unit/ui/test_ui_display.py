"""`ui.widgets.display` (sense Qt): convenció radiològica des de l'afí i contorns."""
from __future__ import annotations

import numpy as np
import pytest

from muscledecode.ui.widgets.display import (
    auto_levels,
    contour_overlay,
    mask_slice,
    orientation_labels,
    same_grid,
    screen_slice,
)

RAS = np.diag([0.7, 0.8, 8.4, 1.0])                  # RAS+ canònica (com surt d'io)
RADIOLOGICAL = np.diag([-0.7, -0.8, -8.4, 1.0])      # com el fantoma de R3


def _marked(affine):
    """Volum amb una marca a la dreta i anterior del pacient, segons l'afí."""
    d = np.zeros((2, 10, 12), np.float32)
    i = 11 if affine[0, 0] > 0 else 0            # índex x més a la dreta (+R)
    j = 9 if affine[1, 1] > 0 else 0             # índex y més anterior (+A)
    d[:, j, i] = 1.0
    return d


@pytest.mark.parametrize("affine", [RAS, RADIOLOGICAL])
def test_patient_right_is_screen_left_and_anterior_is_up(affine):
    ss = screen_slice(_marked(affine), affine, 1)
    r, c = np.argwhere(ss.image == 1.0)[0]
    assert (r, c) == (0, 0)                          # cantonada superior esquerra de la pantalla
    assert ss.labels == {"esquerra": "D", "dreta": "E", "dalt": "A", "baix": "P"}
    assert ss.pixel_mm == pytest.approx((0.7, 0.8))


def test_labels_follow_an_unusual_affine():
    coronal = np.array([[1.0, 0, 0, 0], [0, 0, 1.0, 0], [0, 1.0, 0, 0], [0, 0, 0, 1.0]])  # y de l'array = S
    lab = orientation_labels(coronal)
    assert lab["esquerra"] == "D" and lab["dreta"] == "E" and {lab["dalt"], lab["baix"]} == {"S", "I"}


def test_screen_slice_validates_input():
    with pytest.raises(ValueError):
        screen_slice(np.zeros((4, 4)), RAS, 0)
    with pytest.raises(IndexError):
        screen_slice(np.zeros((2, 4, 4)), RAS, 2)


def test_contour_is_only_the_border_and_masks_follow_the_flip():
    m = np.zeros((1, 8, 8), bool)
    m[0, 2:6, 1:5] = True
    ms = mask_slice(m, 0, True, False)
    ov = contour_overlay([ms], (8, 8))
    border = ov[..., 3] > 0
    assert border.sum() == 12 and not border[3:5, 4:6].any()      # 4×4 → 12 píxels de vora
    assert border[:, 7 - 1].any() and not border[:, 0].any()        # invertit en x
    with pytest.raises(ValueError):
        contour_overlay([np.zeros((3, 3), bool)], (8, 8))


def test_auto_levels_and_same_grid():
    assert auto_levels(np.full((2, 2), np.nan)) == (0.0, 1.0)
    assert auto_levels(np.ones((3, 3))) == (1.0, 2.0)
    lo, hi = auto_levels(np.arange(1000.0))
    assert 5 < lo < 15 and 990 < hi < 999
    assert same_grid(RAS, (2, 3, 4), RAS + 1e-6, (2, 3, 4)) and not same_grid(RAS, (2, 3, 4), RAS, (2, 3, 5))


# --- Empremta (JO-5) -------------------------------------------------------------------------------
from muscledecode.ui.widgets.display import fingerprint_rows  # noqa: E402


def _reg(rid, grau=None, fraccio=None, expert=None, no_aval=None, tall=7):
    est, mus, lat = rid.split(".")
    r = {"id_regio": rid, "estacio": est, "muscul": mus, "lateralitat": lat, "mesures": {}, "escales": {},
         "escales_expert": {}, "evidencia_visual": [{"id_regio": rid, "tall_index": tall}]}
    if fraccio is not None:
        r["mesures"]["fraccio_area_greix_t1"] = {"estat": "avaluable", "valor": fraccio, "unitat": "%"}
    if grau is not None:
        r["escales"]["mercuri_intern_0_5"] = {"estat": "avaluable", "valor": grau}
    if expert is not None:
        r["escales_expert"]["mercuri_intern_0_5"] = {"estat": "avaluable", "valor": expert, "origen": "expert"}
    if no_aval is not None:
        r["mesures"]["fraccio_area_greix_t1"] = {"estat": "no_avaluable", "motiu_codi": no_aval, "motiu": "massa petit"}
    return r


def test_fingerprint_rows_keep_zero_not_evaluable_and_missing_apart():
    fp = {"regions": [_reg("cuixa.sartori.D", grau=0, fraccio=2.0), _reg("cuixa.sartori.E", no_aval="AREA_INSUFICIENT"),
                      _reg("cuixa.semitendinos.D", expert=4, tall=24)]}
    rows = {r.muscul: r for r in fingerprint_rows(fp)}
    sart, st = rows["sartori"], rows["semitendinos"]
    assert (sart.d.text, sart.d.estat, sart.d.grau) == ("0 · 2 %", "avaluable", 0)        # un 0 és un 0
    assert (sart.e.text, sart.e.estat, sart.e.grau) == ("n/a", "no_avaluable", None)
    assert "AREA_INSUFICIENT" in sart.e.detall
    assert (st.d.text, st.d.tall_index) == ("4 (expert)", 24)
    assert (st.e.text, st.e.estat) == ("—", "sense_dada")                                 # costat no mesurat


def test_fingerprint_shows_unavailable_grade_or_range_alongside_measured_fraction():
    d = _reg("cuixa.sartori.D", fraccio=65.0)
    d["escales"]["mercuri_intern_0_5"] = {"estat": "no_avaluable", "motiu_codi": "LLINDAR_NO_CALIBRAT"}
    e = _reg("cuixa.sartori.E", grau="4–5", fraccio=65.0)
    row, = fingerprint_rows({"regions": [d, e]})
    assert row.d.text == "n/a · 65 %" and "LLINDAR_NO_CALIBRAT" in row.d.detall
    assert row.e.text == "4–5 · 65 %" and row.e.grau is None


def test_fingerprint_rows_follow_the_anatomical_order_and_handle_no_fingerprint():
    fp = {"regions": [_reg("cama.soli.D", grau=1), _reg("cuixa.sartori.D", grau=2)]}
    assert [(r.estacio, r.muscul) for r in fingerprint_rows(fp)] == [("cuixa", "sartori"), ("cama", "soli")]
    assert fingerprint_rows(None) == [] and fingerprint_rows({"regions": []}) == []


# --- Visor tipus Starviewer ------------------------------------------------------------------------
from muscledecode.ui.widgets.display import (  # noqa: E402
    WL_PRESETS,
    corner_texts,
    distance_mm,
    drag_window_level,
    from_window_level,
    levels_from_preset,
    sync_position,
    sync_slice,
    thumbnail,
    to_window_level,
)


def test_window_level_round_trip_and_drag_direction():
    assert to_window_level(100, 300) == (200.0, 200.0)
    assert from_window_level(*to_window_level(100, 300)) == (100.0, 300.0)
    w, l = drag_window_level(200, 200, dx=10, dy=-10, rang=1000)   # dreta = més contrast, amunt = més brillant
    assert (w, l) == (250.0, 250.0)
    assert drag_window_level(1, 200, dx=-1000, dy=0, rang=1000)[0] > 0    # l'amplada mai és ≤ 0


def test_presets_are_percentiles_and_auto_matches_the_initial_window():
    v = np.arange(1001, dtype=float)
    assert levels_from_preset(v, "Rang complet (0–100 %)") == (0.0, 1000.0)
    assert levels_from_preset(v, "Automàtic (1–99,5 %)") == auto_levels(v)
    assert levels_from_preset(np.full(5, np.nan), list(WL_PRESETS)[0]) == (0.0, 1.0)


def test_distance_and_corner_texts_show_only_the_pseudonym():
    assert distance_mm((0, 0), (30, 40)) == 50.0
    t = corner_texts("sintetic_00", "fusio_T1", 4, 14, 200.0, 150.0, (1.5, 1.5), 2.0)
    assert t["sup_esq"] == "sintetic_00\nfusio_T1" and t["sup_dreta"] == "Tall 5/14"
    assert t["inf_esq"] == "W 200  L 150" and t["inf_dreta"] == "Zoom 2,0×\npíxel 1,50×1,50 mm"
    assert "fora del volum" in corner_texts("s", "x", 0, 8, 1.0, 1.0, fora_de_rang=True)["sup_dreta"]


def test_sync_uses_physical_position_not_slice_number():
    a = np.diag([1.0, 1.0, 5.0, 1.0])                      # talls de 5 mm
    b = np.diag([1.0, 1.0, 10.0, 1.0])                     # talls de 10 mm, mateix origen
    assert sync_slice(a, (20, 8, 8), 10, b, (10, 8, 8)) == 5           # z = 50 mm
    assert sync_slice(a, (20, 8, 8), 19, b, (5, 8, 8)) == 4            # fora del volum: últim tall
    assert sync_position(a, (20, 8, 8), 19, b, (5, 8, 8)) == (4, False)
    assert sync_position(a, (20, 8, 8), 10, b, (10, 8, 8)) == (5, True)
    c = b.copy()
    c[2, 3] = 30.0                                          # comença 30 mm més amunt
    assert sync_slice(a, (20, 8, 8), 10, c, (10, 8, 8)) == 2


def test_thumbnail_is_small_uint8_and_follows_the_radiological_view():
    vol = np.zeros((5, 64, 200))
    vol[:, :, :100] = 1000.0                               # x baixa = esquerra del pacient (afí RAS+)
    th = thumbnail(vol, np.eye(4), max_px=50)
    assert th.dtype == np.uint8 and max(th.shape) <= 50
    assert th[:, : th.shape[1] // 2].mean() < th[:, th.shape[1] // 2:].mean()  # esquerra del pacient → dreta de la pantalla
