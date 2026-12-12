"""PO-13: proposta d'interval de cuixa, abstenció i comparació amb límits manuals."""

from __future__ import annotations

import pytest
from r2_estacions_sintetiques import volum

from muscledecode.processing.segmentation import compara_amb_manual, localitza_cuixa
from muscledecode.processing.segmentation.localization import _trams
from tools.synthetic import default_thigh_muscles, make_phantom

ESTUDI = ["pelvis"] * 3 + ["cuixa"] * 6 + ["cama"] * 4   # límits manuals de la cuixa: talls 3–8


@pytest.mark.parametrize("seed,sigma", [(0, 20.0), (1, 20.0), (2, 60.0)])
def test_pelvis_cuixa_cama_proposa_els_limits_manuals(seed, sigma):
    v, etiq = volum(ESTUDI, seed=seed, sigma=sigma)
    loc = localitza_cuixa(v)
    assert loc.interval == (3, 8) and loc.abstencio is None
    assert list(loc.per_tall) == etiq
    assert compara_amb_manual(loc, 3, 8) == {"fals_positius": [], "omissions": [], "abstencio": None}
    assert loc.revisio_requerida is True and loc.confianca is None


def test_fantoma_de_cuixa_amb_talls_sense_musculs_als_extrems():
    """Als talls 0 i 7 del fantoma només hi ha greix i fèmur (sense músculs): no es proposen."""
    img, _, _ = make_phantom(seed=1, shape=(8, 128, 224), sigma_soroll=0.05,
                             muscles=default_thigh_muscles(talls=(1, 7)))
    loc = localitza_cuixa(img)
    assert loc.interval == (1, 6)
    assert compara_amb_manual(loc, 0, 7) == {"fals_positius": [], "omissions": [0, 7], "abstencio": None}


@pytest.mark.parametrize("etiquetes,abstencio", [
    (["cama"] * 5, "SENSE_CUIXA"),
    (["pelvis"] * 5, "SENSE_CUIXA"),
    (["una_cuixa"] * 6, "UNA_SOLA_EXTREMITAT"),
    (["pelvis"] * 3 + ["cuixa"] * 2 + ["cama"] * 3, "EVIDENCIA_INSUFICIENT"),
    (["cuixa"] * 3 + ["cama"] * 2 + ["cuixa"] * 3, "AMBIGU"),
])
def test_abstencio(etiquetes, abstencio):
    v, _ = volum(etiquetes)
    loc = localitza_cuixa(v)
    assert loc.interval is None and loc.abstencio == abstencio and loc.revisio_requerida
    manual = compara_amb_manual(loc, 0, 2)
    assert manual["fals_positius"] == [] and manual["omissions"] == [0, 1, 2]


def test_un_tall_indeterminat_aillat_no_talla_el_tram():
    e = ["cuixa", "cuixa", "indeterminat", "cuixa", "cama", "indeterminat", "indeterminat", "cuixa"]
    assert _trams(e, "cuixa") == [(0, 3), (7, 7)]


def test_fals_positiu_es_registra():
    v, _ = volum(ESTUDI)
    loc = localitza_cuixa(v)
    assert compara_amb_manual(loc, 4, 8)["fals_positius"] == [3]


def test_volum_invalid():
    v, _ = volum(["cuixa"] * 3)
    import dataclasses
    with pytest.raises(ValueError):
        localitza_cuixa(dataclasses.replace(v, data=v.data[0]))
