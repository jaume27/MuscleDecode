"""PO-2: referències automàtiques (`greix_subcutani`, `fons`, `cos`) contra la veritat del fantoma."""

from __future__ import annotations

import dataclasses
from functools import lru_cache

import numpy as np
import pytest

from muscledecode.processing.segmentation import (
    REFERENCIES_REQUERIDES, ExpertImportSegmenter, referencies_automatiques,
)
from tools.synthetic import make_phantom
from tools.synthetic.phantom import I_GREIX, default_thigh_muscles

ESCALA = 1000.0


@lru_cache(maxsize=4)
def _cas(biaix: str | None = None, sigma: float = 0.02, talls=None):
    spec = None if biaix is None else {"tipus": biaix, "amplitud": 0.3}
    muscles = None if talls is None else default_thigh_muscles(talls=talls)
    return make_phantom(seed=5, shape=(8, 128, 224), biaix=spec, sigma_soroll=sigma, muscles=muscles)


def _refs(img, masks, **params):
    return referencies_automatiques(img, masks, params or None)


@pytest.mark.parametrize("biaix", [None, "lineal", "radial"])
def test_el_greix_trobat_es_greix_i_cobreix_el_subcutani(biaix):
    img, masks, ver = _cas(biaix)
    g = _refs(img, masks)["greix_subcutani"]
    ideal = np.asarray(ver["senyal_ideal"]) / ESCALA
    assert g.any(axis=(1, 2)).all()  # tots els talls tenen referència
    assert (ideal[g] >= 0.9 * I_GREIX).mean() >= 0.99  # només greix (sense volum parcial)
    sub = np.asarray(ver["referencies"]["greix_subcutani"])
    assert (g & sub).sum() / sub.sum() >= 0.8


@pytest.mark.parametrize("biaix", [None, "lineal"])
def test_la_mediana_per_tall_coincideix_amb_la_de_la_veritat(biaix):
    img, masks, ver = _cas(biaix)
    d = np.asarray(img.data, float)
    g = _refs(img, masks)["greix_subcutani"]
    sub = np.asarray(ver["referencies"]["greix_subcutani"])
    for k in range(d.shape[0]):
        a, b = np.median(d[k][g[k]]), np.median(d[k][sub[k]])
        assert abs(a - b) / b < 0.01, (k, a, b)


def test_el_fons_es_fons_i_el_cos_conte_les_mascares():
    img, masks, ver = _cas()
    r = _refs(img, masks)
    fons_ver = np.asarray(ver["referencies"]["fons"])
    assert r["fons"].any() and (r["fons"] & fons_ver).sum() / r["fons"].sum() >= 0.99
    assert not (r["fons"] & r["cos"]).any()
    for m in masks.values():
        assert (np.asarray(m.data) & ~r["cos"]).sum() == 0


def test_tall_sense_mascares_no_te_greix_subcutani():
    img, masks, _ = _cas(talls=(1, 7))
    g = _refs(img, masks)["greix_subcutani"]
    assert not g[0].any() and not g[7].any() and g[1:7].any(axis=(1, 2)).all()


def test_mascares_no_identificables_o_buides_no_compten():
    img, masks, _ = _cas()
    sense = {k: dataclasses.replace(m, estat="no_identificable") for k, m in masks.items()}
    assert not _refs(img, sense)["greix_subcutani"].any()
    buides = {k: dataclasses.replace(m, data=np.zeros_like(m.data)) for k, m in masks.items()}
    assert not _refs(img, buides)["greix_subcutani"].any()


def test_nan_fora_del_fov_no_entra_a_cap_referencia():
    img, masks, _ = _cas()
    d = np.asarray(img.data, np.float32).copy()
    d[:, :, :20] = np.nan
    d[3] = np.nan
    r = _refs(dataclasses.replace(img, data=d), masks)
    for nom in ("fons", "greix_subcutani", "cos"):
        assert not r[nom][~np.isfinite(d)].any(), nom
    assert not r["greix_subcutani"][3].any()


def test_imatge_constant_no_dona_greix():
    img, masks, _ = _cas()
    r = _refs(dataclasses.replace(img, data=np.full(img.data.shape, 7.0, np.float32)), masks)
    assert not r["greix_subcutani"].any()


def test_parametres_i_errors():
    img, masks, _ = _cas()
    sense_erosio = _refs(img, masks, erosio_greix_px=0)["greix_subcutani"].sum()
    assert sense_erosio > _refs(img, masks)["greix_subcutani"].sum()
    rid = next(iter(masks))
    with pytest.raises(ValueError):
        referencies_automatiques(img, {rid: dataclasses.replace(masks[rid], data=masks[rid].data[:2])})
    with pytest.raises(ValueError):
        referencies_automatiques(np.zeros((4, 4)), masks)


def test_resultat_de_nomes_lectura_i_requerides_al_segmentador():
    img, masks, _ = _cas()
    r = ExpertImportSegmenter().segment(img, {"anotacions": masks})
    assert set(REFERENCIES_REQUERIDES) <= set(r.referencies)
    for a in r.referencies.values():
        assert a.dtype == bool and a.shape == img.data.shape and not a.flags.writeable
