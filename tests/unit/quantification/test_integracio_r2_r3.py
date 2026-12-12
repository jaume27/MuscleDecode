"""Integració R2 (Pol: fusió i QC) + R3 (fantoma i greix T1). Se salta si el codi de R2 no hi és."""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest

preproc = pytest.importorskip("muscledecode.processing.preproc")
qc = pytest.importorskip("muscledecode.processing.qc")

from muscledecode.processing.quantification import fat_t1_tots  # noqa: E402
from r3_quant_helpers import RECOMANADA, errors_pp  # noqa: E402
from tools.synthetic import default_thigh_muscles, make_phantom  # noqa: E402
from tools.synthetic.relativa import relativa_des_de_veritat  # noqa: E402


def _tipus(informe, tipus):
    return [i for i in informe.incidencies if i["tipus"] == tipus]


def test_qc_de_r2_no_marca_truncament_amb_musculs_interiors():
    img, masks, _ = make_phantom(seed=0, shape=(6, 128, 224), muscles=default_thigh_muscles(talls=(1, 5)))
    fv = preproc.fuse_stations([img], weighted=True)
    informe = qc.run_qc([img.series], {img.series.series_uid: img}, fv, masks)
    assert _tipus(informe, "truncament") == []


def test_qc_de_r2_marca_truncament_en_z_amb_el_fantoma_per_defecte():
    img, masks, ver = make_phantom(seed=0, shape=(6, 128, 224))
    fv = preproc.fuse_stations([img], weighted=True)
    informe = qc.run_qc([img.series], {img.series.series_uid: img}, fv, masks)
    marcats = {i["abast"] for i in _tipus(informe, "truncament")}
    assert marcats == {rid for rid, t in ver["truncat_z"].items() if t}


def test_fusio_de_dues_estacions_i_greix_t1():
    """Fantoma partit en dues estacions solapades → fusió de R2 → Ĩ → greix T1 de R3."""
    img, masks, ver = make_phantom(seed=3, shape=(12, 128, 224), sigma_soroll=0.04,
                                   muscles=default_thigh_muscles(talls=(1, 11)))

    def estacio(k0, k1, uid):
        a = np.array(img.geometry.affine_ras, copy=True)
        a[:3, 3] = (a @ np.array([0, 0, k0, 1.0]))[:3]
        g = dataclasses.replace(img.geometry, affine_ras=a)
        s = dataclasses.replace(img.series, series_uid=uid, n_talls=k1 - k0)
        return dataclasses.replace(img, data=img.data[k0:k1], geometry=g, series=s)

    fv = preproc.fuse_stations([estacio(4, 12, "B"), estacio(0, 8, "A")], weighted=True)
    assert fv.volume.data.shape == img.data.shape
    np.testing.assert_allclose(fv.volume.data, img.data, atol=1e-2 * float(np.max(img.data)))
    rel = relativa_des_de_veritat(fv.volume, ver)
    r = fat_t1_tots(rel, masks, focus_min_mm2=0.0, **RECOMANADA)
    e = np.array(list(errors_pp(r, ver).values()))
    assert np.abs(e).mean() < 2.0
