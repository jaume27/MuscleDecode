"""La veritat de greix: fraccions exactes, per tall, gradients, asimetries i mapa de greix."""
from __future__ import annotations

import numpy as np
import pytest

from synthetic_helpers import SMALL, TALL
from tools.synthetic import PATRONS, default_thigh_muscles, make_phantom

FRACCIONS = [0.0, 0.01, 0.1, 0.3, 0.5, 0.75, 0.99, 1.0]
VL = "cuixa.vast_lateral.D"


def _un_vl(f, patro, **kw):
    musc = default_thigh_muscles(fraccions={"vast_lateral": (f, patro)}, costats=("D",))
    return make_phantom(seed=kw.pop("seed", 0), muscles=musc, sigma_soroll=0.0, **{**SMALL, **kw})


@pytest.mark.parametrize("patro", PATRONS)
@pytest.mark.parametrize("f", FRACCIONS)
def test_fraccio_exacta_per_a_tot_patro_i_fraccio(patro, f):
    """La fracció real (alta resolució) és la demanada, amb error ≤ mig vòxel d'alta resolució."""
    _, masks, ver = _un_vl(f, patro)
    n_hr = masks[VL].data[0].sum() * 16                      # vòxels d'alta resolució aproximats (×4×4)
    assert ver["fraccio_area_greix"][VL] == pytest.approx(f, abs=1.0 / n_hr + 1e-9)


@pytest.mark.parametrize("patro", PATRONS)
@pytest.mark.parametrize("f", [0.1, 0.5, 0.9])
def test_fraccio_vista_per_la_mascara_es_propera(patro, f):
    _, _, ver = _un_vl(f, patro)
    assert ver["fraccio_mascara"][VL] == pytest.approx(ver["fraccio_area_greix"][VL], abs=0.05)


def test_fraccions_per_defecte(net):
    _, _, ver = net
    for m in default_thigh_muscles():
        assert ver["fraccio_area_greix"][m.muscle.id_regio] == pytest.approx(m.fraccio_greix, abs=0.01)


def test_mapa_greix_rang_i_suport(net):
    _, masks, ver = net
    for rid, mk in masks.items():
        mapa = ver["mapa_greix"][rid]
        assert mapa.min() >= 0 and mapa.max() <= 1 + 1e-6
        assert np.all(mapa[~mk.data] == 0)                   # zero fora de la màscara


def test_mapa_greix_zero_i_u(net):
    _, masks, ver = net
    assert ver["mapa_greix"]["cuixa.sartori.D"].max() == 0
    _, m1, v1 = _un_vl(1.0, "homogeni")
    interior = v1["mapa_greix"][VL][m1[VL].data]
    assert np.median(interior) == pytest.approx(1.0)


def test_fraccio_per_tall_constant_sense_pendent(net):
    _, _, ver = net
    for rid, f in ver["fraccio_per_tall"].items():
        assert np.ptp(f) < 1e-9, rid


def test_mitjana_dels_talls_es_la_fraccio_global(net):
    _, _, ver = net
    for rid, f in ver["fraccio_per_tall"].items():
        assert f.mean() == pytest.approx(ver["fraccio_area_greix"][rid], abs=1e-9)


@pytest.mark.parametrize("pendent", [0.2, 0.4, -0.3])
def test_gradient_proximal_distal(pendent):
    musc = default_thigh_muscles(costats=("D",))
    for m in musc:
        if m.muscle.muscul == "semitendinos":
            m.fraccio_greix, m.pendent_z, m.patro = 0.5, pendent, "homogeni"
    _, _, ver = make_phantom(seed=2, muscles=musc, sigma_soroll=0.0, **TALL)
    f = ver["fraccio_per_tall"]["cuixa.semitendinos.D"]
    assert np.all(np.sign(np.diff(f)) == np.sign(pendent))
    assert f[-1] - f[0] == pytest.approx(pendent, abs=0.03)
    assert ver["pendent_z"]["cuixa.semitendinos.D"] == pendent


def test_gradient_es_retalla_a_0_i_1():
    musc = default_thigh_muscles(costats=("D",))
    for m in musc:
        if m.muscle.muscul == "vast_lateral":
            m.fraccio_greix, m.pendent_z = 0.5, 3.0
    _, _, ver = make_phantom(seed=2, muscles=musc, sigma_soroll=0.0, **TALL)
    f = ver["fraccio_per_tall"][VL]
    assert f[0] == 0.0 and f[-1] == 1.0
    assert np.all((f >= 0) & (f <= 1))


def test_asimetria_per_costat():
    musc = default_thigh_muscles(per_costat={"E": {"adductor_major": (0.15, "homogeni")}})
    _, _, ver = make_phantom(seed=4, muscles=musc, sigma_soroll=0.0, **SMALL)
    fd = ver["fraccio_area_greix"]["cuixa.adductor_major.D"]
    fe = ver["fraccio_area_greix"]["cuixa.adductor_major.E"]
    assert fd - fe == pytest.approx(0.65 - 0.15, abs=0.02)
    # la resta de músculs continuen simètrics
    for rid in ver["fraccio_area_greix"]:
        if "adductor_major" not in rid and rid.endswith(".D"):
            assert ver["fraccio_area_greix"][rid] == pytest.approx(
                ver["fraccio_area_greix"][rid[:-1] + "E"], abs=0.01)


def test_el_soroll_no_canvia_la_veritat():
    _, _, v0 = make_phantom(seed=5, sigma_soroll=0.0, **SMALL)
    _, _, v1 = make_phantom(seed=5, sigma_soroll=0.08, biaix={"amplitud": 0.4, "tipus": "radial"}, **SMALL)
    for rid in v0["fraccio_area_greix"]:
        assert v0["fraccio_area_greix"][rid] == v1["fraccio_area_greix"][rid]
        np.testing.assert_array_equal(v0["mapa_greix"][rid], v1["mapa_greix"][rid])
