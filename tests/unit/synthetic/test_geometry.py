"""Geometria: afí, orientació, lateralitat i posició física dels músculs."""
from __future__ import annotations

import numpy as np
import pytest

from synthetic_helpers import SMALL, centroid_ras, voxel_to_ras
from tools.synthetic import default_thigh_muscles, local_to_ras, make_phantom, thigh_centre_mm
from tools.synthetic import phantom as ph


def test_afi_diagonal_i_spacing(net):
    img, _, _ = net
    a = img.geometry.affine_ras
    dz, dy, dx = SMALL["spacing_mm"]
    np.testing.assert_allclose(np.abs(np.diag(a)[:3]), [dx, dy, dz])
    assert img.geometry.spacing_mm == (dx, dy, dz)
    np.testing.assert_allclose(a[3], [0, 0, 0, 1])
    assert np.count_nonzero(a[:3, :3] - np.diag(np.diag(a[:3, :3]))) == 0


def test_orientacio_radiologica(net):
    img, _, _ = net
    a = img.geometry.affine_ras
    nz, ny, nx = SMALL["shape"]
    x0, xN = voxel_to_ras(a, 0, 0, [0, nx - 1])[0]
    assert x0 > 0 > xN                                  # columna 0 = dreta del pacient
    y0, yN = voxel_to_ras(a, 0, [0, ny - 1], 0)[1]
    assert y0 > 0 > yN                                  # fila 0 = anterior
    z0, z1 = voxel_to_ras(a, [0, 1], 0, 0)[2]
    assert z0 > z1                                      # tall 0 = més superior (proximal)


def test_centre_de_la_imatge_a_lorigen(net):
    img, _, _ = net
    nz, ny, nx = SMALL["shape"]
    x, y, _ = voxel_to_ras(img.geometry.affine_ras, 0, (ny - 1) / 2, (nx - 1) / 2)[:, 0]
    assert x == pytest.approx(0.0) and y == pytest.approx(0.0)


def test_lateralitat_des_de_lafi(net):
    img, masks, _ = net
    for rid, mk in masks.items():
        x = centroid_ras(mk.data, img.geometry.affine_ras)[0]
        assert (x > 0) if rid.endswith(".D") else (x < 0), rid


def test_centroide_coincideix_amb_el_centre_demanat(net):
    img, masks, ver = net
    for rid, mk in masks.items():
        c = centroid_ras(mk.data, img.geometry.affine_ras)
        cx, cy = ver["centre_ras_mm"][rid]
        assert c[0] == pytest.approx(cx, abs=0.6), rid
        assert c[1] == pytest.approx(cy, abs=0.6), rid


def test_anatomia_relativa(net):
    """Relacions esquemàtiques: RF anterior, ST posterior, VL més lateral que VM, sartori i gràcil medials."""
    img, masks, _ = net
    a = img.geometry.affine_ras
    for c in ("D", "E"):
        pos = {n: centroid_ras(masks[f"cuixa.{n}.{c}"].data, a) for n in ph.LAYOUT_CUIXA}
        dist_mitjana = {n: abs(p[0]) for n, p in pos.items()}
        assert pos["recte_femoral"][1] > pos["semitendinos"][1]
        assert dist_mitjana["vast_lateral"] > dist_mitjana["vast_medial"]
        assert dist_mitjana["gracil"] < abs(thigh_centre_mm(c)[0])
        assert dist_mitjana["sartori"] < abs(thigh_centre_mm(c)[0])


def test_simetria_especular_entre_costats(net):
    _, masks, _ = net
    for nom in ph.LAYOUT_CUIXA:
        d = masks[f"cuixa.{nom}.D"].data[0]
        e = masks[f"cuixa.{nom}.E"].data[0]
        assert d.sum() == pytest.approx(e.sum(), abs=2), nom
        # mirall horitzontal: amb nx parell el centre cau entre dues columnes
        assert (d & e[:, ::-1]).sum() >= 0.95 * d.sum(), nom


def test_layout_no_retalla_els_musculs(net):
    _, masks, _ = net
    dx = SMALL["spacing_mm"][2]
    for m in default_thigh_muscles():
        a, b = m.semieixos_mm
        assert masks[m.muscle.id_regio].data[0].sum() * dx * dx == pytest.approx(np.pi * a * b, rel=0.08)


def test_mascares_exclusives_i_dins_del_cos(net):
    _, masks, ver = net
    suma = sum(mk.data.astype(int) for mk in masks.values())
    assert suma.max() == 1
    ref = ver["referencies"]
    for mk in masks.values():
        assert not np.any(mk.data & ref["fons"])
        assert not np.any(mk.data & ref["greix_subcutani"])
        assert not np.any(mk.data & ref["femur"])
        assert np.all(ref["cos"][mk.data])


def test_mascara_constant_al_llarg_de_z(net):
    _, masks, _ = net
    for mk in masks.values():
        assert all(np.array_equal(mk.data[0], t) for t in mk.data)


@pytest.mark.parametrize("px", [0.67, 0.8, 1.0, 1.2])
def test_altres_mides_de_pixel(px):
    nx, ny = int(np.ceil(210 / px)), int(np.ceil(98 / px))
    img, masks, ver = make_phantom(seed=0, shape=(2, ny, nx), spacing_mm=(5.0, px, px), sigma_soroll=0.0)
    assert img.geometry.spacing_mm == (px, px, 5.0)
    for m in default_thigh_muscles():
        rid = m.muscle.id_regio
        a, b = m.semieixos_mm
        assert masks[rid].data[0].sum() * px * px == pytest.approx(np.pi * a * b, rel=0.12), (px, rid)
        c = centroid_ras(masks[rid].data, img.geometry.affine_ras)
        assert c[0] == pytest.approx(m.centre_mm[0], abs=px) and c[1] == pytest.approx(m.centre_mm[1], abs=px)


@pytest.mark.parametrize("shape", [(2, 96, 208), (2, 97, 209), (2, 120, 240)])
def test_mides_parells_i_senars(shape):
    img, masks, _ = make_phantom(seed=0, shape=shape, spacing_mm=(8.4, 1.0, 1.0), sigma_soroll=0.0)
    for rid, mk in masks.items():
        x = centroid_ras(mk.data, img.geometry.affine_ras)[0]
        assert (x > 0) if rid.endswith(".D") else (x < 0)


def test_local_to_ras():
    assert local_to_ras(10, 5, "D") == (ph.CENTRE_CUIXA_X_MM + 10, 5)
    assert local_to_ras(10, 5, "E") == (-ph.CENTRE_CUIXA_X_MM - 10, 5)
    assert thigh_centre_mm("D")[0] == -thigh_centre_mm("E")[0] > 0
