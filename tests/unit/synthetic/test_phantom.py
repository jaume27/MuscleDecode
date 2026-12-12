"""Proves del generador de fantomes (R3).

Executar des de l'arrel del repositori:  python -m pytest tests/unit/synthetic -q
"""
from __future__ import annotations

import numpy as np
import pytest
from scipy import ndimage

from tools.synthetic import PhantomMuscle, default_thigh_muscles, make_phantom
from tools.synthetic.phantom import I_GREIX, I_MUSCUL

SMALL = dict(shape=(4, 128, 224), spacing_mm=(8.4, 1.0, 1.0))


@pytest.fixture(scope="module")
def net():
    """Fantoma sense soroll ni biaix: per comprovar la veritat geomètrica."""
    return make_phantom(seed=3, sigma_soroll=0.0, biaix=None, **SMALL)


def _centroid_ras(mask3d: np.ndarray, affine: np.ndarray) -> np.ndarray:
    k, j, i = np.argwhere(mask3d).mean(axis=0)
    return (affine @ np.array([i, j, k, 1.0]))[:3]


# ---------------------------------------------------------------- determinisme i format
def test_mateixa_llavor_mateix_fantoma():
    a, _, va = make_phantom(seed=7, **SMALL)
    b, _, vb = make_phantom(seed=7, **SMALL)
    np.testing.assert_array_equal(a.data, b.data)
    assert va["fraccio_area_greix"] == vb["fraccio_area_greix"]


def test_llavors_diferents_donen_soroll_diferent():
    a, _, _ = make_phantom(seed=1, **SMALL)
    b, _, _ = make_phantom(seed=2, **SMALL)
    assert not np.array_equal(a.data, b.data)


def test_imatge_original_de_nomes_lectura(net):
    img, _, _ = net
    assert img.es_original
    assert not img.data.flags.writeable
    with pytest.raises(ValueError):
        img.data[0, 0, 0] = 1.0


def test_forma_tipus_i_serie(net):
    img, _, _ = net
    assert img.data.shape == SMALL["shape"]
    assert img.data.dtype == np.float32
    assert img.series.sequence.value == "T1"
    assert img.geometry.spacing_mm == (1.0, 1.0, 8.4)   # ordre de l'afí: (dx, dy, dz)


# ---------------------------------------------------------------- màscares
def test_mascares_exclusives_no_buides_i_amb_id_correcte(net):
    _, masks, _ = net
    assert len(masks) == 16                              # 8 músculs × 2 costats
    suma = np.zeros(SMALL["shape"], dtype=int)
    for rid, mk in masks.items():
        assert rid == mk.muscle.id_regio
        assert rid.count(".") == 2 and rid.endswith((".D", ".E"))
        assert mk.data.dtype == bool and mk.data.any()
        assert mk.data.shape == SMALL["shape"]
        suma += mk.data
    assert suma.max() == 1                               # cap vòxel a dos músculs


def test_layout_no_retalla_els_musculs(net):
    """Cada múscul conserva l'àrea de la seva el·lipse (no queda tapat pel fèmur o un veí)."""
    _, masks, _ = net
    for m in default_thigh_muscles():
        a, b = m.semieixos_mm
        esperada = np.pi * a * b                          # mm², píxel d'1 mm
        real = masks[m.muscle.id_regio].data[0].sum()
        assert real == pytest.approx(esperada, rel=0.08), m.muscle.id_regio


def test_lateralitat_des_de_lafi(net):
    img, masks, _ = net
    for rid, mk in masks.items():
        x = _centroid_ras(mk.data, img.geometry.affine_ras)[0]
        if rid.endswith(".D"):
            assert x > 0, f"{rid} hauria de ser a +x (dreta, RAS)"
        else:
            assert x < 0, f"{rid} hauria de ser a −x (esquerra, RAS)"


def test_orientacio_radiologica_columna0_es_dreta(net):
    img, _, _ = net
    a = img.geometry.affine_ras
    x_col0 = (a @ np.array([0, 0, 0, 1.0]))[0]
    x_colN = (a @ np.array([SMALL["shape"][2] - 1, 0, 0, 1.0]))[0]
    assert x_col0 > 0 > x_colN


# ---------------------------------------------------------------- veritat de greix
def test_fraccions_veritat_iguals_a_les_demanades(net):
    _, _, ver = net
    for m in default_thigh_muscles():
        assert ver["fraccio_area_greix"][m.muscle.id_regio] == pytest.approx(m.fraccio_greix, abs=0.01)


def test_mapa_greix_coherent_amb_la_veritat(net):
    """La mitjana del mapa de greix de baixa resolució dins la màscara s'acosta a la veritat."""
    _, masks, ver = net
    for rid, mk in masks.items():
        f_map = ver["mapa_greix"][rid][mk.data].mean()
        assert f_map == pytest.approx(ver["fraccio_area_greix"][rid], abs=0.06), rid


def test_intensitat_sense_soroll_reflecteix_la_fraccio(net):
    """Sense soroll ni biaix, la intensitat mitjana dins el múscul és la barreja lineal múscul–greix."""
    img, masks, ver = net
    e = ver["parametres"]["escala"]
    for rid, mk in masks.items():
        # interior erosionat: a la vora hi ha volum parcial amb el greix del voltant (efecte real, no infiltració)
        interior = np.stack([ndimage.binary_erosion(t) for t in mk.data])
        f = ver["mapa_greix"][rid][interior].mean()
        esperat = e * (I_MUSCUL + f * (I_GREIX - I_MUSCUL))
        assert img.data[interior].mean() == pytest.approx(esperat, rel=0.05), rid


def _fraccio_per_banda(mapa: np.ndarray, mascara2d: np.ndarray) -> tuple[float, float]:
    edt = ndimage.distance_transform_edt(mascara2d)
    u = edt / edt.max()
    return mapa[(u > 0) & (u <= 0.3)].mean(), mapa[u >= 0.7].mean()


@pytest.mark.parametrize("patro, signe", [("periferic", +1), ("central", -1)])
def test_patrons_radials(patro, signe):
    musc = [m for m in default_thigh_muscles(fraccions={"vast_lateral": (0.4, patro)}, costats=("D",))]
    _, masks, ver = make_phantom(seed=5, muscles=musc, sigma_soroll=0.0, **SMALL)
    rid = "cuixa.vast_lateral.D"
    vora, nucli = _fraccio_per_banda(ver["mapa_greix"][rid][0], masks[rid].data[0])
    assert signe * (vora - nucli) > 0.3


def test_homogeni_sense_predomini_radial_fort():
    musc = default_thigh_muscles(fraccions={"vast_lateral": (0.4, "homogeni")}, costats=("D",))
    _, masks, ver = make_phantom(seed=5, muscles=musc, sigma_soroll=0.0, **SMALL)
    rid = "cuixa.vast_lateral.D"
    vora, nucli = _fraccio_per_banda(ver["mapa_greix"][rid][0], masks[rid].data[0])
    assert abs(vora - nucli) < 0.3


def test_gradient_proximal_distal():
    musc = default_thigh_muscles(costats=("D",))
    for m in musc:
        if m.muscle.muscul == "semitendinos":
            m.fraccio_greix, m.pendent_z, m.patro = 0.4, 0.4, "homogeni"
    _, _, ver = make_phantom(seed=2, muscles=musc, sigma_soroll=0.0, **SMALL)
    f = ver["fraccio_per_tall"]["cuixa.semitendinos.D"]
    assert np.all(np.diff(f) > 0)
    assert f[-1] - f[0] == pytest.approx(0.4, abs=0.03)


def test_asimetria_per_costat():
    musc = default_thigh_muscles(per_costat={"E": {"adductor_major": (0.15, "homogeni")}})
    _, _, ver = make_phantom(seed=4, muscles=musc, sigma_soroll=0.0, **SMALL)
    fd = ver["fraccio_area_greix"]["cuixa.adductor_major.D"]
    fe = ver["fraccio_area_greix"]["cuixa.adductor_major.E"]
    assert fd - fe == pytest.approx(0.65 - 0.15, abs=0.02)


def test_fraccions_extremes():
    musc = default_thigh_muscles(fraccions={"vast_lateral": (1.0, "homogeni"), "sartori": (0.0, "homogeni")},
                                 costats=("D",))
    _, _, ver = make_phantom(seed=0, muscles=musc, sigma_soroll=0.0, **SMALL)
    assert ver["fraccio_area_greix"]["cuixa.vast_lateral.D"] == 1.0
    assert ver["fraccio_area_greix"]["cuixa.sartori.D"] == 0.0


# ---------------------------------------------------------------- volum parcial, biaix, soroll
def test_volum_parcial_crea_valors_intermedis(net):
    img, masks, ver = net
    e = ver["parametres"]["escala"]
    vora = ndimage.binary_dilation(masks["cuixa.sartori.D"].data[0]) ^ ndimage.binary_erosion(
        masks["cuixa.sartori.D"].data[0])
    v = img.data[0][vora] / e
    assert np.any((v > I_MUSCUL + 0.05) & (v < I_GREIX - 0.05))


def test_sense_volum_parcial_nomes_dos_nivells_dins_el_muscul():
    img, masks, ver = make_phantom(seed=1, sigma_soroll=0.0, volum_parcial=False, **SMALL)
    e = ver["parametres"]["escala"]
    vals = np.unique(img.data[masks["cuixa.vast_medial.D"].data] / e)
    assert np.all(np.isclose(vals, I_MUSCUL, atol=1e-4) | np.isclose(vals, I_GREIX, atol=1e-4))


def test_biaix_augmenta_la_variacio_del_greix_subcutani():
    _, _, v0 = make_phantom(seed=1, sigma_soroll=0.0, biaix=None, **SMALL)
    img0, _, _ = make_phantom(seed=1, sigma_soroll=0.0, biaix=None, **SMALL)
    img1, _, v1 = make_phantom(seed=1, sigma_soroll=0.0, biaix={"amplitud": 0.3, "tipus": "lineal"}, **SMALL)
    sub = v0["referencies"]["greix_subcutani"]
    cv0 = img0.data[sub].std() / img0.data[sub].mean()
    cv1 = img1.data[sub].std() / img1.data[sub].mean()
    assert cv1 > cv0 + 0.03
    assert v1["biaix"].min() > 0


def test_biaix_invalid():
    with pytest.raises(ValueError):
        make_phantom(seed=1, biaix={"amplitud": 5.0, "tipus": "lineal"}, **SMALL)


def test_soroll_rician_al_fons():
    """Al fons (senyal 0) la magnitud Rician és Rayleigh: mitjana ≈ σ·√(π/2)."""
    img, _, ver = make_phantom(seed=9, sigma_soroll=0.03, rician=True, **SMALL)
    fons = ver["referencies"]["fons"]
    sigma = ver["sigma_soroll"]
    assert img.data[fons].mean() == pytest.approx(sigma * np.sqrt(np.pi / 2), rel=0.05)
    assert img.data[fons].min() >= 0


def test_soroll_gaussia_al_fons_te_mitjana_zero():
    img, _, ver = make_phantom(seed=9, sigma_soroll=0.03, rician=False, **SMALL)
    fons = ver["referencies"]["fons"]
    assert abs(img.data[fons].mean()) < 0.1 * ver["sigma_soroll"]


# ---------------------------------------------------------------- referències i errors
def test_referencies_presents_i_coherents(net):
    """Fons i greix subcutani són estrictes (sense volum parcial), per servir de referència a Ĩ."""
    _, masks, ver = net
    ref = ver["referencies"]
    for clau in ("fons", "greix_subcutani", "greix_intermuscular", "femur", "cos"):
        assert ref[clau].shape == SMALL["shape"] and ref[clau].any()
    assert not np.any(ref["fons"] & ref["cos"])
    for mk in masks.values():
        assert not np.any(mk.data & ref["greix_subcutani"])


def test_muscul_repetit_dona_error():
    m = default_thigh_muscles(costats=("D",))
    with pytest.raises(ValueError):
        make_phantom(seed=0, muscles=m + [m[0]], **SMALL)


def test_muscul_fora_de_la_cuixa_dona_error():
    m = default_thigh_muscles(costats=("D",))[0]
    fora = PhantomMuscle(muscle=m.muscle, centre_mm=(0.0, 0.0), semieixos_mm=(3.0, 3.0), fraccio_greix=0.2)
    with pytest.raises(ValueError):
        make_phantom(seed=0, muscles=[fora], **SMALL)


def test_no_escriu_cap_fitxer(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    make_phantom(seed=0, **SMALL)
    assert list(tmp_path.iterdir()) == []
