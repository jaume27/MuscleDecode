"""Contracte H1 (Pol → Joan i Jaume): imatge relativa Ĩ (R4 · JR-9).

Comprova el contracte de la §3 de ``docs/tasques_equip.md`` sobre un fantoma:

- signatura ``relative_intensity_t1(vol, referencies) -> ImageVolume``;
- les referències ``greix_subcutani`` i ``fons`` surten de ``SegmentationResult.referencies``
  (``ExpertImportSegmenter`` real, a la graella del volum);
- la geometria no canvia: forma ``(z, y, x)``, afí i ``spacing_mm = (dx, dy, dz)``;
- els ``NaN`` es conserven (C12) i un tall sense referència queda ``NaN``, mai 0;
- ``transformacions`` conserva la traça anterior i declara explícitament el NLM (C6).

TODO(pendent): PO-3. Mentre ``preproc.intensity`` no existeixi, es prova el doble de
``_fantoma_contractes``; quan existeixi, aquests mateixos tests proven la funció real.
"""

from __future__ import annotations

import dataclasses
import inspect

import numpy as np
import pytest

from muscledecode.model.types import ImageVolume
from tools.synthetic.relativa import relativa_des_de_veritat

import _fantoma_contractes as fc


@pytest.fixture(scope="module")
def c() -> fc.Cadena:
    return fc.cadena()


def _volum_amb(vol: ImageVolume, data: np.ndarray) -> ImageVolume:
    d = np.asarray(data, dtype=np.float32)
    d.flags.writeable = False
    return dataclasses.replace(vol, data=d)


# ------------------------------------------------------------------ signatura i origen


def test_signatura_de_la_seccio_3() -> None:
    sig = inspect.signature(fc.relative_intensity_t1)
    assert list(sig.parameters) == ["vol", "referencies"]
    assert all(p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD for p in sig.parameters.values())
    assert sig.return_annotation in (ImageVolume, "ImageVolume")


def test_fa_servir_la_funcio_real_quan_po3_existeix() -> None:
    import importlib.util

    existeix = importlib.util.find_spec("muscledecode.processing.preproc.intensity") is not None
    assert fc.ES_PO3_REAL is existeix
    if not existeix:  # TODO(pendent): PO-3
        assert fc.relative_intensity_t1 is fc.relative_intensity_t1_doble


def test_referencies_de_la_segmentacio_a_la_graella_del_volum(c: fc.Cadena) -> None:
    """PO-2 / requisit de H1: ``greix_subcutani`` i ``fons`` a ``SegmentationResult.referencies``."""
    refs = c.seg.referencies
    assert {"greix_subcutani", "fons"} <= set(refs)
    for nom in ("greix_subcutani", "fons"):
        assert refs[nom].dtype == bool and refs[nom].shape == c.fused.volume.data.shape
        # Cada tall té referència (el fantoma les té a tots els talls).
        assert refs[nom].reshape(fc.NZ, -1).any(axis=1).all()
    assert not (refs["greix_subcutani"] & refs["fons"]).any()


# ------------------------------------------------------------------ geometria


def test_geometria_i_eixos_es_conserven(c: fc.Cadena) -> None:
    vol, rel = c.fused.volume, c.rel
    assert isinstance(rel, ImageVolume)
    assert rel.data.shape == vol.data.shape == (fc.NZ, 128, 224)  # (z, y, x)
    np.testing.assert_array_equal(np.asarray(rel.geometry.affine_ras), np.asarray(vol.geometry.affine_ras))
    assert rel.geometry.spacing_mm == vol.geometry.spacing_mm
    # Convenció T2 de DECISIONS_R4: columnes de l'afí = (x, y, z) i spacing_mm = (dx, dy, dz).
    normes = np.linalg.norm(np.asarray(rel.geometry.affine_ras)[:3, :3], axis=0)
    np.testing.assert_allclose(normes, rel.geometry.spacing_mm)
    dz = c.veritat["parametres"]["spacing_mm_zyx"][0]
    assert rel.geometry.spacing_mm[2] == pytest.approx(dz)
    assert rel.series == vol.series
    assert np.issubdtype(rel.data.dtype, np.floating)
    assert rel.es_original is False


def test_no_modifica_l_entrada(c: fc.Cadena) -> None:
    vol = c.fused.volume
    abans_data = np.array(vol.data, copy=True)
    abans_tr = list(vol.transformacions)
    refs = {k: np.array(v, copy=True) for k, v in c.seg.referencies.items()}
    fc.relative_intensity_t1(vol, c.seg.referencies)
    np.testing.assert_array_equal(vol.data, abans_data)
    assert vol.transformacions == abans_tr
    for k, v in refs.items():
        np.testing.assert_array_equal(c.seg.referencies[k], v)


# ------------------------------------------------------------------ NaN (C12)


def test_el_buit_de_la_fusio_es_queda_nan(c: fc.Cadena) -> None:
    entrada = np.asarray(c.fused.volume.data)
    assert np.isnan(entrada[fc.TALL_BUIT]).all(), "la fusió real ha de deixar el buit en NaN"
    sortida = np.asarray(c.rel.data)
    assert np.isnan(sortida[np.isnan(entrada)]).all()
    assert not (sortida[np.isnan(entrada)] == 0).any()
    # Als talls amb dades i referència, Ĩ és finita.
    altres = [k for k in range(fc.NZ) if k != fc.TALL_BUIT]
    assert np.isfinite(sortida[altres]).all()


def test_nan_puntuals_es_conserven(c: fc.Cadena) -> None:
    vol = c.fused.volume
    d = np.array(vol.data, dtype=np.float32, copy=True)
    forat = np.zeros(d.shape, dtype=bool)
    forat[2, 40:60, 30:90] = True          # dins de la cuixa D: múscul, greix i fons
    forat[7, :, 112] = True                # una columna sencera
    d[forat] = np.nan
    rel = fc.relative_intensity_t1(_volum_amb(vol, d), c.seg.referencies)
    out = np.asarray(rel.data)
    assert np.isnan(out[forat]).all()
    assert np.isfinite(out[2][~forat[2]]).all() and np.isfinite(out[7][~forat[7]]).all()


def test_tall_sense_referencia_queda_nan_mai_0(c: fc.Cadena) -> None:
    refs = dict(c.seg.referencies)
    fons = np.array(refs["fons"], copy=True)
    fons[3] = False
    refs["fons"] = fons
    out = np.asarray(fc.relative_intensity_t1(c.fused.volume, refs).data)
    assert np.isnan(out[3]).all()
    assert np.isfinite(out[2]).all() and np.isfinite(out[4]).all()


def test_sense_cap_referencia_tot_es_nan(c: fc.Cadena) -> None:
    out = np.asarray(fc.relative_intensity_t1(c.fused.volume, fc.referencies_sense_fons(c)).data)
    assert np.isnan(out).all()


# ------------------------------------------------------------------ valors


def test_greix_subcutani_val_1_a_cada_tall(c: fc.Cadena) -> None:
    """Per definició (5.6): la mediana de Ĩ al greix subcutani de cada tall és 1."""
    out = np.asarray(c.rel.data, dtype=np.float64)
    greix = c.seg.referencies["greix_subcutani"]
    for k in range(fc.NZ):
        if k == fc.TALL_BUIT:
            continue
        assert float(np.median(out[k][greix[k]])) == pytest.approx(1.0, abs=1e-5)


def test_coincideix_amb_l_eina_de_r3(c: fc.Cadena) -> None:
    """Criteri de PO-3: Ĩ coincideix amb ``tools/synthetic/relativa.py`` (± tolerància declarada)."""
    if fc.ES_PO3_REAL:
        pytest.skip("TODO(pendent): PO-3 ha de declarar la tolerància respecte de relativa.py (C5)")
    ref = relativa_des_de_veritat(c.fused.volume, {"referencies": c.seg.referencies})
    np.testing.assert_allclose(np.asarray(c.rel.data), np.asarray(ref.data), rtol=0, atol=1e-6, equal_nan=True)


# ------------------------------------------------------------------ traçabilitat (C6)


def test_transformacions_declarades(c: fc.Cadena) -> None:
    abans = list(c.fused.volume.transformacions)
    despres = list(c.rel.transformacions)
    assert abans, "la fusió real ja deixa una traça"
    assert despres[: len(abans)] == abans and len(despres) > len(abans)
    noves = " ".join(despres[len(abans):]).lower()
    assert "nlm" in noves, "C6: transformacions ha de dir explícitament si hi ha NLM"
