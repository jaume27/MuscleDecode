"""PO-10: validació del pla B per escenaris (soroll, biaix, FOV, infiltració) i separació dels errors
de detecció del fèmur i de frontera. Taula completa: `validacio_compartiments.py`."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from muscledecode.model.types import MuscleId, MuscleMask, SequenceClass
from muscledecode.processing.segmentation import CompartmentSegmenter, SegmentationError, SegmentationResult
from muscledecode.processing.segmentation.validation import metriques_compartiments, resum
from tests.unit.segmentation.validacio_compartiments import avalua
from tools.synthetic import make_phantom


@pytest.mark.parametrize("nom,cob_min", [
    ("base", 0.95),
    ("biaix lineal 40 %", 0.95),
    ("FOV truncat (180 × 96 mm)", 0.94),
    ("infiltració 60 %", 0.85),     # abans de PO-10: 0,78
    ("infiltració 90 %", 0.80),     # abans de PO-10: 0,50
])
def test_escenaris(nom, cob_min):
    v = avalua(nom, llavors=(0,))
    assert v["errors"] == 0
    assert v["cobertura_min"] >= cob_min
    assert v["contaminacio_max"] <= 0.01          # el greix subcutani no entra als compartiments
    assert v["mal_assignat_max"] <= 0.02          # frontera entre compartiments
    assert v["femur_dice_min"] >= 0.95 and v["talls_sense_femur"] == 0


def test_separa_l_error_del_femur_de_l_error_de_frontera():
    """Amb el fèmur de referència, el que queda és error de frontera i d'envolupant. La diferència
    amb el fèmur detectat és la part atribuïble a la detecció (mesurada: ≤ 0,01)."""
    for nom, gap_max in (("base", 0.02), ("infiltració 90 %", 0.05)):
        det, ora = avalua(nom, llavors=(0,)), avalua(nom, oracle=True, llavors=(0,))
        assert ora["femur_dice_min"] == 1.0 and ora["femur_error_mm_max"] == 0.0
        assert -0.02 <= ora["cobertura_min"] - det["cobertura_min"] <= gap_max, nom
        assert ora["contaminacio_max"] <= 0.01


def test_femur_lliurat_al_context():
    img, _, ver = make_phantom(seed=0, shape=(6, 128, 224))
    r = CompartmentSegmenter().segment(img, {"referencies": {"femur": ver["referencies"]["femur"]}})
    assert r.origen_referencies["femur"] == "context"
    assert np.array_equal(r.referencies["femur"], ver["referencies"]["femur"] & r.referencies["cos"])
    with pytest.raises(SegmentationError) as e:
        CompartmentSegmenter().segment(img, {"referencies": {"femur": np.zeros((2, 2, 2), bool)}})
    assert e.value.codi == "REFERENCIA_INVALIDA"
    buit = np.zeros(img.data.shape, bool)
    buit[3:] = ver["referencies"]["femur"][3:]
    r2 = CompartmentSegmenter().segment(img, {"referencies": {"femur": buit}})
    assert r2.omissions_costat("D") == {0: "SENSE_FEMUR", 1: "SENSE_FEMUR", 2: "SENSE_FEMUR"}


def test_metriques_amb_mascares_conegudes():
    from muscledecode.model.types import Geometry
    shape = (1, 10, 20)
    a = np.eye(4)
    a[0, 3] = -9.5  # columnes 0–9 a x < 0 (E) i 10–19 a x > 0 (D)
    geo = Geometry(affine_ras=a, spacing_mm=(1.0, 1.0, 1.0), orientacio_original="LPS", patient_position="FFS")

    def mm(rid, comp, lat, data):
        mid = MuscleId("cuixa", rid, lat, comp)
        return MuscleMask(muscle=mid, data=data, geometry=geo, font="compartiments", etiqueta_mascara=1,
                          estat="ok", confianca=None, dice_plecs=None, revisio_requerida=True, sequencia_base=SequenceClass.T1)

    veritat, seg = {}, {}
    for n, comp in enumerate(("anterior", "medial", "posterior")):
        for lat, x0 in (("D", 10), ("E", 0)):
            d = np.zeros(shape, bool)
            d[0, 3 * n:3 * n + 2, x0 + 2:x0 + 6] = True       # 8 vòxels de múscul
            veritat[f"m{n}{lat}"] = mm(f"m{n}", comp, lat, d)
            s = d.copy()
            s[0, 3 * n + 2, x0 + 2:x0 + 6] = True              # + 4 vòxels de greix intermuscular
            seg[f"cuixa.compartiment_{comp}.{lat}"] = mm(f"compartiment_{comp}", comp, lat, s)
    sub = np.zeros(shape, bool)
    sub[0, 9] = True
    res = SegmentationResult(masks=seg, omissions={k: {} for k in seg}, geometry=geo)
    m = metriques_compartiments(res, veritat, {"greix_subcutani": sub})
    assert m["regions"]["cuixa.compartiment_medial.D"]["dice"] == pytest.approx(16 / 20)
    assert m["regions"]["cuixa.compartiment_medial.D"]["cobertura"] == 1.0
    assert m["costats"]["E"]["mal_assignat"] == 0.0
    # Un compartiment que s'emporta el múscul del veí → mal assignat
    s = np.asarray(seg["cuixa.compartiment_anterior.D"].data) | np.asarray(veritat["m1D"].data)
    seg2 = dict(seg, **{"cuixa.compartiment_anterior.D": dataclasses.replace(seg["cuixa.compartiment_anterior.D"], data=s)})
    m2 = metriques_compartiments(dataclasses.replace(res, masks=seg2), veritat, {"greix_subcutani": sub})
    assert m2["costats"]["D"]["mal_assignat"] == pytest.approx(8 / 24)
    assert resum(m2)["mal_assignat_max"] == pytest.approx(8 / 24)


def test_un_tall_sense_musculs_no_inventa_envolupant():
    """Tall de greix pur amb fèmur (com el tall 0 de la demo): ni el soroll ni el volum parcial de la
    cortical han de fer aparèixer una vora de múscul."""
    from muscledecode.processing.segmentation import retalla_interval
    from tools.synthetic import default_thigh_muscles
    img, _, _ = make_phantom(seed=7, shape=(8, 128, 224), sigma_soroll=0.05,
                             muscles=default_thigh_muscles(talls=(1, 7)))
    r = CompartmentSegmenter().segment(img, {})
    assert r.omissions_costat("D").get(0) == "SENSE_ENVOLUPANT" == r.omissions_costat("E").get(0)
    assert not any(m.data[0].any() for m in r.masks.values())
    assert all(m.data[3].any() for m in r.masks.values())
    with pytest.raises(SegmentationError) as e:
        CompartmentSegmenter().segment(retalla_interval(img, 0, 0), {})
    assert e.value.codi == "SENSE_COMPARTIMENTS"
