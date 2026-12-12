"""Format, tipus, determinisme i immutabilitat del fantoma.

Executar des de l'arrel del repositori:  python -m pytest tests/unit/synthetic -q
"""
from __future__ import annotations

import numpy as np
import pytest

from muscledecode.model.types import ImageVolume, MuscleMask
from synthetic_helpers import SMALL
from tools.synthetic import VERSIO, default_thigh_muscles, make_phantom
from tools.synthetic import phantom as ph

CLAUS_VERITAT = {
    "versio", "fraccio_area_greix", "fraccio_mascara", "fraccio_per_tall", "patro", "pendent_z",
    "centre_ras_mm", "etiquetes", "truncat", "truncat_z", "talls", "mapa_greix", "senyal_ideal",
    "referencies", "biaix", "sigma_soroll", "intensitats", "parametres",
}


# ------------------------------------------------------------------ determinisme
def test_mateixa_llavor_mateix_fantoma():
    a, ma, va = make_phantom(seed=7, **SMALL)
    b, mb, vb = make_phantom(seed=7, **SMALL)
    np.testing.assert_array_equal(a.data, b.data)
    assert va["fraccio_area_greix"] == vb["fraccio_area_greix"]
    for rid in ma:
        np.testing.assert_array_equal(ma[rid].data, mb[rid].data)
        np.testing.assert_array_equal(va["mapa_greix"][rid], vb["mapa_greix"][rid])


def test_llavors_diferents_donen_imatges_diferents():
    a, _, _ = make_phantom(seed=1, **SMALL)
    b, _, _ = make_phantom(seed=2, **SMALL)
    assert not np.array_equal(a.data, b.data)


def test_llavors_diferents_mateixa_geometria_i_fraccions():
    """La llavor canvia el soroll i la disposició del greix, no la geometria ni les fraccions."""
    _, ma, va = make_phantom(seed=1, **SMALL)
    _, mb, vb = make_phantom(seed=2, **SMALL)
    for rid in ma:
        np.testing.assert_array_equal(ma[rid].data, mb[rid].data)
        assert va["fraccio_area_greix"][rid] == pytest.approx(vb["fraccio_area_greix"][rid], abs=1e-9)


# ------------------------------------------------------------------ format i tipus
def test_forma_i_tipus(net):
    img, masks, _ = net
    assert isinstance(img, ImageVolume)
    assert masks and all(isinstance(m, MuscleMask) for m in masks.values())
    assert img.data.shape == SMALL["shape"]
    assert img.data.dtype == np.float32
    assert np.all(np.isfinite(img.data))
    for mk in masks.values():
        assert mk.data.shape == SMALL["shape"] and mk.data.dtype == bool


def test_serie_i_metadades(net):
    img, _, _ = net
    s = img.series
    assert s.sequence.value == "T1"
    assert s.estacio_estimada == "cuixa"
    assert s.n_talls == SMALL["shape"][0]
    assert s.gruix_tall_mm == s.separacio_talls_mm == SMALL["spacing_mm"][0]
    assert s.rescale == (1.0, 0.0)
    assert s.z_reinicia is False
    assert s.series_uid == "sintetic-3"
    assert img.es_original is True
    assert img.transformacions == []


def test_veritat_te_totes_les_claus(net):
    _, masks, ver = net
    assert set(ver) == CLAUS_VERITAT
    assert ver["versio"] == VERSIO
    for clau in ("fraccio_area_greix", "fraccio_mascara", "fraccio_per_tall", "patro", "pendent_z",
                 "centre_ras_mm", "etiquetes", "truncat", "truncat_z", "talls", "mapa_greix"):
        assert set(ver[clau]) == set(masks), clau


def test_mascares_metadades(net):
    _, masks, ver = net
    etiquetes = [mk.etiqueta_mascara for mk in masks.values()]
    assert len(set(etiquetes)) == len(etiquetes)                     # úniques
    for rid, mk in masks.items():
        assert mk.estat == "ok"
        assert mk.font == "expert"
        assert mk.confianca == 1.0 and mk.revisio_requerida is False
        assert mk.sequencia_base.value == "T1"
        assert mk.etiqueta_mascara == ver["etiquetes"][rid]
        assert mk.geometry is not None


def test_ids_de_regio(net):
    _, masks, _ = net
    esperats = {f"cuixa.{nom}.{c}" for nom in ph.LAYOUT_CUIXA for c in ("D", "E")}
    assert set(masks) == esperats
    for rid, mk in masks.items():
        assert rid == mk.muscle.id_regio
        assert mk.muscle.estacio == "cuixa"
        assert mk.muscle.compartiment in {"anterior", "medial", "posterior"}


def test_un_sol_costat():
    _, masks, _ = make_phantom(seed=0, muscles=default_thigh_muscles(costats=("E",)), **SMALL)
    assert all(rid.endswith(".E") for rid in masks) and len(masks) == len(ph.LAYOUT_CUIXA)


def test_un_sol_tall():
    img, masks, ver = make_phantom(seed=0, shape=(1, 96, 208), spacing_mm=(8.4, 1.0, 1.0))
    assert img.data.shape[0] == 1
    assert all(len(v) == 1 for v in ver["fraccio_per_tall"].values())


# ------------------------------------------------------------------ immutabilitat
def test_imatge_de_nomes_lectura(net):
    img, _, _ = net
    assert not img.data.flags.writeable
    with pytest.raises(ValueError):
        img.data[0, 0, 0] = 1.0


def test_afi_de_nomes_lectura(net):
    img, _, _ = net
    with pytest.raises(ValueError):
        img.geometry.affine_ras[0, 0] = 5.0


def test_mascares_de_nomes_lectura(net):
    _, masks, _ = net
    mk = next(iter(masks.values()))
    with pytest.raises(ValueError):
        mk.data[0, 0, 0] = True


def test_veritat_arrays_de_nomes_lectura(net):
    _, _, ver = net
    arrays = [ver["senyal_ideal"], ver["biaix"], *ver["referencies"].values(),
              *ver["mapa_greix"].values(), *ver["fraccio_per_tall"].values()]
    for a in arrays:
        assert not a.flags.writeable


def test_no_modifica_la_llista_de_musculs():
    musc = default_thigh_muscles()
    copia = [(m.muscle, m.centre_mm, m.semieixos_mm, m.fraccio_greix, m.patro, m.pendent_z) for m in musc]
    make_phantom(seed=0, muscles=musc, **SMALL)
    assert copia == [(m.muscle, m.centre_mm, m.semieixos_mm, m.fraccio_greix, m.patro, m.pendent_z) for m in musc]
