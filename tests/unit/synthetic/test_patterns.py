"""Patrons espacials del greix: radials, estriat, focal i homogeni."""
from __future__ import annotations

import numpy as np
import pytest
from scipy import ndimage

from synthetic_helpers import SMALL, bandes_radials, voxel_to_ras
from tools.synthetic import default_thigh_muscles, make_phantom
from tools.synthetic import phantom as ph

VL = "cuixa.vast_lateral.D"


def _vl(f, patro, seed=0):
    musc = default_thigh_muscles(fraccions={"vast_lateral": (f, patro)}, costats=("D",))
    return make_phantom(seed=seed, muscles=musc, sigma_soroll=0.0, **SMALL)


@pytest.mark.parametrize("f", [0.2, 0.4, 0.6])
def test_periferic_te_mes_greix_a_la_vora(f):
    _, masks, ver = _vl(f, "periferic")
    vora, nucli = bandes_radials(ver["mapa_greix"][VL][0], masks[VL].data[0])
    assert vora - nucli > 0.3


@pytest.mark.parametrize("f", [0.2, 0.4, 0.6])
def test_central_te_mes_greix_al_nucli(f):
    _, masks, ver = _vl(f, "central")
    vora, nucli = bandes_radials(ver["mapa_greix"][VL][0], masks[VL].data[0])
    assert nucli - vora > 0.3


@pytest.mark.parametrize("seed", range(5))
def test_homogeni_sense_predomini_radial(seed):
    _, masks, ver = _vl(0.4, "homogeni", seed=seed)
    vora, nucli = bandes_radials(ver["mapa_greix"][VL][0], masks[VL].data[0])
    assert abs(vora - nucli) < 0.35


def test_periferic_es_un_anell_complet():
    """Amb fracció prou alta, tota la vora del múscul és majoritàriament greix.

    (Els vòxels de vora no arriben a 1: part del vòxel cau fora del múscul; és volum parcial.)"""
    _, masks, ver = _vl(0.5, "periferic")
    m = masks[VL].data[0]
    vora = m & ~ndimage.binary_erosion(m)
    assert ver["mapa_greix"][VL][0][vora].min() > 0.5


def _fase_estries(ver, masks, img):
    """Fase (0–2π) de cada vòxel greixós respecte al període de les estries."""
    mapa = ver["mapa_greix"][VL][0]
    j, i = np.nonzero(mapa > 0.5)
    x, y, _ = voxel_to_ras(img.geometry.affine_ras, 0, j, i)
    ang = np.deg2rad(ph.ANGLE_ESTRIES_GRAUS)
    proj = x * np.cos(ang) + y * np.sin(ang)
    return 2 * np.pi * (proj % ph.PERIODE_ESTRIES_MM) / ph.PERIODE_ESTRIES_MM


@pytest.mark.parametrize("f", [0.3, 0.5])
def test_estriat_te_periodicitat_correcta(f):
    """El greix es concentra en una fase de l'ona de 6 mm (longitud del vector resultant alta)."""
    img, masks, ver = _vl(f, "estriat")
    fase = _fase_estries(ver, masks, img)
    r = np.hypot(np.cos(fase).mean(), np.sin(fase).mean())
    assert r > 0.5


def test_homogeni_no_te_periodicitat():
    img, masks, ver = _vl(0.4, "homogeni")
    fase = _fase_estries(ver, masks, img)
    r = np.hypot(np.cos(fase).mean(), np.sin(fase).mean())
    assert r < 0.25


def test_estriat_te_moltes_bandes():
    _, _, ver = _vl(0.4, "estriat")
    _, n = ndimage.label(ver["mapa_greix"][VL][0] > 0.5)
    assert n >= 3


@pytest.mark.parametrize("seed", range(4))
def test_focal_es_un_sol_focus(seed):
    _, _, ver = _vl(0.3, "focal", seed=seed)
    lab, n = ndimage.label(ver["mapa_greix"][VL][0] > 0.5)
    mides = np.bincount(lab.ravel())[1:]
    assert mides.max() >= 0.9 * mides.sum()


def test_homogeni_es_dispers():
    _, _, ver = _vl(0.3, "homogeni")
    _, n = ndimage.label(ver["mapa_greix"][VL][0] > 0.5)
    assert n >= 4


def test_patrons_diferents_mateixa_fraccio_imatges_diferents():
    mapes = {p: _vl(0.4, p)[2]["mapa_greix"][VL][0] for p in ph.PATRONS}
    noms = list(mapes)
    for a in range(len(noms)):
        for b in range(a + 1, len(noms)):
            assert not np.array_equal(mapes[noms[a]], mapes[noms[b]]), (noms[a], noms[b])


def test_periferic_i_central_son_complementaris():
    """Amb f = 0,5, el greix perifèric i el central gairebé no se solapen."""
    _, masks, vp = _vl(0.5, "periferic")
    _, _, vc = _vl(0.5, "central")
    p, c = vp["mapa_greix"][VL][0] > 0.5, vc["mapa_greix"][VL][0] > 0.5
    assert (p & c).sum() <= 0.1 * masks[VL].data[0].sum()
