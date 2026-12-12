"""Senyal: intensitats, volum parcial, biaix, soroll Rician/gaussià i escala."""
from __future__ import annotations

import numpy as np
import pytest
from scipy import ndimage

from synthetic_helpers import SMALL, interior
from tools.synthetic import I_FONS, I_GREIX, I_MUSCUL, default_thigh_muscles, make_phantom


# ------------------------------------------------------------------ intensitats
def test_senyal_ideal_igual_a_les_dades_sense_soroll_ni_biaix(net):
    img, _, ver = net
    np.testing.assert_allclose(img.data, ver["senyal_ideal"], rtol=1e-6)


def test_intensitats_de_referencia(net):
    img, _, ver = net
    e = ver["parametres"]["escala"]
    ref = ver["referencies"]
    assert np.allclose(img.data[ref["fons"]], I_FONS * e)
    assert np.allclose(img.data[ref["greix_subcutani"]], I_GREIX * e)
    assert ver["intensitats"]["muscul"] == I_MUSCUL * e


def test_barreja_lineal_dins_del_muscul(net):
    """A l'interior (sense volum parcial amb la vora), intensitat = múscul + f·(greix − múscul)."""
    img, masks, ver = net
    e = ver["parametres"]["escala"]
    for rid, mk in masks.items():
        ins = interior(mk.data)
        f = ver["mapa_greix"][rid][ins].mean()
        esperat = e * (I_MUSCUL + f * (I_GREIX - I_MUSCUL))
        assert img.data[ins].mean() == pytest.approx(esperat, rel=0.01), rid


def test_muscul_sa_interior_te_intensitat_de_muscul(net):
    img, masks, ver = net
    e = ver["parametres"]["escala"]
    for rid in ("cuixa.sartori.D", "cuixa.gracil.E"):
        ins = interior(masks[rid].data)
        assert np.allclose(img.data[ins], I_MUSCUL * e, rtol=1e-5)


# ------------------------------------------------------------------ volum parcial
def test_volum_parcial_crea_valors_intermedis(net):
    img, masks, ver = net
    e = ver["parametres"]["escala"]
    m = masks["cuixa.sartori.D"].data[0]
    vora = ndimage.binary_dilation(m) ^ ndimage.binary_erosion(m)
    v = img.data[0][vora] / e
    assert np.any((v > I_MUSCUL + 0.05) & (v < I_GREIX - 0.05))


def test_sense_volum_parcial_nomes_dos_nivells_dins_el_muscul():
    img, masks, ver = make_phantom(seed=1, sigma_soroll=0.0, volum_parcial=False, **SMALL)
    e = ver["parametres"]["escala"]
    for rid, mk in masks.items():
        vals = np.unique(img.data[mk.data] / e)
        assert np.all(np.isclose(vals, I_MUSCUL, atol=1e-4) | np.isclose(vals, I_GREIX, atol=1e-4)), rid
    assert ver["parametres"]["supermostreig"] == 1


def test_intermuscular_com_a_muscul_elimina_el_biaix_de_vora():
    """Si el teixit del voltant té intensitat de múscul, la vora d'un múscul sa no s'aclareix."""
    img_g, masks, ver = make_phantom(seed=0, sigma_soroll=0.0, **SMALL)
    img_m, _, _ = make_phantom(seed=0, sigma_soroll=0.0, intensitat_intermuscular=I_MUSCUL, **SMALL)
    e = ver["parametres"]["escala"]
    m = masks["cuixa.sartori.D"].data
    vora = m & ~interior(m)
    assert img_g.data[vora].mean() > I_MUSCUL * e * 1.05
    assert img_m.data[vora].mean() == pytest.approx(I_MUSCUL * e, rel=1e-4)
    assert ver["intensitats"]["intermuscular"] == I_GREIX * e


# ------------------------------------------------------------------ biaix
@pytest.mark.parametrize("tipus", ["lineal", "radial"])
def test_dades_son_senyal_ideal_per_biaix(tipus):
    img, _, ver = make_phantom(seed=1, sigma_soroll=0.0, biaix={"amplitud": 0.3, "tipus": tipus}, **SMALL)
    np.testing.assert_allclose(img.data, ver["senyal_ideal"] * ver["biaix"], rtol=1e-5, atol=1e-3)
    assert ver["biaix"].min() > 0


def test_biaix_lineal_varia_al_llarg_de_z():
    _, _, ver = make_phantom(seed=1, sigma_soroll=0.0, biaix={"amplitud": 0.3, "tipus": "lineal"},
                             shape=(4, 96, 208), spacing_mm=(8.4, 1.0, 1.0))
    b = ver["biaix"]
    assert b[0].mean() < b[-1].mean()


def test_biaix_radial_maxim_al_centre():
    _, _, ver = make_phantom(seed=1, sigma_soroll=0.0, biaix={"amplitud": 0.3, "tipus": "radial"}, **SMALL)
    b = ver["biaix"][0]
    ny, nx = b.shape
    assert b[ny // 2, nx // 2] > b[0, 0] and b[ny // 2, nx // 2] > b[-1, -1]


def test_biaix_amplitud_zero_es_neutre():
    _, _, ver = make_phantom(seed=1, sigma_soroll=0.0, biaix={"amplitud": 0.0, "tipus": "lineal"}, **SMALL)
    assert np.allclose(ver["biaix"], 1.0)


@pytest.mark.parametrize("amplitud", [0.1, 0.3, 0.5])
def test_biaix_augmenta_la_variacio_del_greix_subcutani(amplitud):
    img0, _, v0 = make_phantom(seed=1, sigma_soroll=0.0, biaix=None, **SMALL)
    img1, _, _ = make_phantom(seed=1, sigma_soroll=0.0, biaix={"amplitud": amplitud, "tipus": "lineal"}, **SMALL)
    sub = v0["referencies"]["greix_subcutani"]
    cv0 = img0.data[sub].std() / img0.data[sub].mean()
    cv1 = img1.data[sub].std() / img1.data[sub].mean()
    assert cv0 < 1e-6 and cv1 > amplitud / 10


# ------------------------------------------------------------------ soroll
def test_rician_fons_es_rayleigh(amb_soroll):
    """Senyal 0: magnitud Rayleigh, mitjana σ·√(π/2) i desviació σ·√((4−π)/2)."""
    img, _, ver = amb_soroll
    fons = img.data[ver["referencies"]["fons"]]
    s = ver["sigma_soroll"]
    assert fons.mean() == pytest.approx(s * np.sqrt(np.pi / 2), rel=0.03)
    assert fons.std() == pytest.approx(s * np.sqrt((4 - np.pi) / 2), rel=0.05)
    assert fons.min() >= 0


def test_rician_amb_snr_alt_es_aproximadament_gaussia(amb_soroll):
    img, _, ver = amb_soroll
    g = img.data[ver["referencies"]["greix_subcutani"]]
    s, a = ver["sigma_soroll"], ver["intensitats"]["greix"]
    assert g.mean() == pytest.approx(np.sqrt(a ** 2 + s ** 2), rel=0.005)
    assert g.std() == pytest.approx(s, rel=0.1)


def test_gaussia_fons_mitjana_zero_i_sigma():
    img, _, ver = make_phantom(seed=9, sigma_soroll=0.03, rician=False, **SMALL)
    fons = img.data[ver["referencies"]["fons"]]
    s = ver["sigma_soroll"]
    assert abs(fons.mean()) < 0.05 * s
    assert fons.std() == pytest.approx(s, rel=0.05)
    assert fons.min() < 0                                 # el gaussià pot ser negatiu


def test_rician_mai_negatiu(amb_soroll):
    img, _, _ = amb_soroll
    assert img.data.min() >= 0


def test_sense_soroll_dades_exactes():
    img, _, ver = make_phantom(seed=0, sigma_soroll=0.0, **SMALL)
    np.testing.assert_array_equal(img.data, ver["senyal_ideal"])


@pytest.mark.parametrize("sigma", [0.01, 0.05, 0.1])
def test_soroll_escala_amb_sigma(sigma):
    img, _, ver = make_phantom(seed=3, sigma_soroll=sigma, rician=False, **SMALL)
    resid = img.data - ver["senyal_ideal"]
    assert resid.std() == pytest.approx(sigma * ver["parametres"]["escala"], rel=0.05)


# ------------------------------------------------------------------ escala
def test_escala_es_lineal():
    a, _, _ = make_phantom(seed=4, escala=1000.0, **SMALL)
    b, _, _ = make_phantom(seed=4, escala=2000.0, **SMALL)
    np.testing.assert_allclose(b.data, 2 * a.data, rtol=1e-5)


def test_contrast_greix_muscul_es_visible(amb_soroll):
    img, masks, ver = amb_soroll
    sa = img.data[interior(masks["cuixa.gracil.D"].data)].mean()
    greix = img.data[ver["referencies"]["greix_subcutani"]].mean()
    assert greix / sa == pytest.approx(I_GREIX / I_MUSCUL, rel=0.05)


def test_mes_greix_dona_mes_senyal(amb_soroll):
    """L'ordre de les intensitats mitjanes interiors segueix l'ordre de les fraccions (sense soroll fort)."""
    img, masks, ver = make_phantom(seed=0, sigma_soroll=0.0, intensitat_intermuscular=I_MUSCUL, **SMALL)
    rids = [r for r in masks if r.endswith(".D")]
    f = np.array([ver["fraccio_mascara"][r] for r in rids])
    s = np.array([img.data[masks[r].data].mean() for r in rids])
    assert np.all(np.diff(s[np.argsort(f)]) >= -1e-3)
