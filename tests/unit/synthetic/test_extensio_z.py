"""Músculs que comencen i acaben dins del volum (PhantomMuscle.talls, fantoma v0.3)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from tools.synthetic import I_GREIX, I_MUSCUL, default_thigh_muscles, make_phantom

SHAPE = dict(shape=(6, 96, 208), spacing_mm=(8.4, 1.0, 1.0))


@pytest.fixture(scope="module")
def interior():
    return make_phantom(seed=5, muscles=default_thigh_muscles(talls=(1, 5)), sigma_soroll=0.0,
                        intensitat_intermuscular=I_GREIX, **SHAPE)


def test_mascares_nomes_als_talls_indicats(interior):
    _, masks, ver = interior
    for rid, m in masks.items():
        per_tall = m.data.reshape(m.data.shape[0], -1).any(axis=1)
        assert per_tall.tolist() == [False, True, True, True, True, False], rid
        assert ver["talls"][rid] == (1, 5)
        assert ver["truncat_z"][rid] is False


def test_per_defecte_ocupa_tots_els_talls_i_toca_z():
    _, masks, ver = make_phantom(seed=5, sigma_soroll=0.0, **SHAPE)
    for rid, m in masks.items():
        assert m.data.reshape(6, -1).any(axis=1).all()
        assert ver["talls"][rid] == (0, 6)
        assert ver["truncat_z"][rid] is True


def test_fora_del_rang_el_lloc_es_teixit_intermuscular():
    img, masks, ver = make_phantom(seed=5, muscles=default_thigh_muscles(talls=(1, 5)),
                                   sigma_soroll=0.0, intensitat_intermuscular=I_MUSCUL, **SHAPE)
    m2d = masks["cuixa.vast_lateral.D"].data[2]
    fora = ver["senyal_ideal"][0][m2d]
    # intermuscular = I_MUSCUL i el múscul no hi és → cap greix infiltrat
    np.testing.assert_allclose(fora, I_MUSCUL * 1000.0, rtol=0, atol=1e-3)


def test_fraccio_per_tall_nan_fora_del_rang(interior):
    _, _, ver = interior
    for rid, f in ver["fraccio_per_tall"].items():
        assert len(f) == 6
        assert math.isnan(f[0]) and math.isnan(f[5])
        assert np.isfinite(f[1:5]).all()


def test_fraccio_global_nomes_amb_talls_interiors(interior):
    _, masks, ver = interior
    for rid in masks:
        f = ver["fraccio_per_tall"][rid][1:5]
        assert ver["fraccio_area_greix"][rid] == pytest.approx(float(np.mean(f)), abs=0.01)
        assert ver["fraccio_mascara"][rid] == pytest.approx(ver["fraccio_area_greix"][rid], abs=0.05)


def test_mapa_greix_zero_fora_del_rang(interior):
    _, _, ver = interior
    for mapa in ver["mapa_greix"].values():
        assert mapa[0].sum() == 0 and mapa[5].sum() == 0


def test_talls_fora_del_volum_dona_error():
    with pytest.raises(ValueError, match="surt del volum"):
        make_phantom(seed=0, muscles=default_thigh_muscles(talls=(0, 7)), **SHAPE)


def test_talls_per_muscul_diferents():
    musc = default_thigh_muscles()
    for m in musc:
        if m.muscle.muscul == "sartori":
            m.talls = (2, 4)
    _, masks, ver = make_phantom(seed=1, muscles=musc, sigma_soroll=0.0, **SHAPE)
    s = masks["cuixa.sartori.E"].data.reshape(6, -1).any(axis=1)
    assert s.tolist() == [False, False, True, True, False, False]
    assert ver["truncat_z"]["cuixa.sartori.E"] is False
    assert ver["truncat_z"]["cuixa.gracil.E"] is True


def test_determinisme_sense_talls_no_canvia():
    """Sense `talls`, el fantoma és el mateix que abans (mateixa seqüència aleatòria)."""
    a, _, _ = make_phantom(seed=9, **SHAPE)
    b, _, _ = make_phantom(seed=9, muscles=default_thigh_muscles(talls=None), **SHAPE)
    np.testing.assert_array_equal(a.data, b.data)
