"""Contracte H2 (Jaume → Joan): regions mesurades i escales (R4 · JA-2, JA-3 reals; JR-9).

Sobre la Ĩ de la cadena del fantoma (H1) es criden les funcions reals:

- ``observacions_regions`` (JA-2): una ``RegionObservation`` per ``id_regio``, amb el format
  ``estacio.muscul.D|E``, la lateralitat derivada de l'afí, la geometria ``(z, y, x)`` i
  ``spacing_mm = (dx, dy, dz)`` aplicada a les mesures i a l'evidència, i les **escales buides**;
- els ``NaN`` de Ĩ (buit de la fusió) s'exclouen i es compten, i una regió sense cap vòxel finit
  surt ``no_avaluable`` amb codi, mai 0;
- ``escales_t1`` (JA-3) aplicat amb ``dataclasses.replace`` sobre observacions que arriben amb
  ``escales`` buit, amb les dues polítiques de D4 (sense triar-ne cap).
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from muscledecode.domain.grading import ESCALA_MERCURI, POLITIQUES, Thresholds, escales_t1
from muscledecode.domain.grading.thresholds import TALL_2_3_PCT, TALL_3_4_PCT
from muscledecode.model import labels
from muscledecode.model.types import ID_REGIO_PATTERN, Estat, MotiuNoAvaluable, RegionObservation
from muscledecode.processing.quantification.regions import observacions_regions

import _fantoma_contractes as fc

CLAUS_H2 = {"fraccio_area_greix_t1", "n_focus", "focus_max_mm2", "volum", "csa_max"}


@pytest.fixture(scope="module")
def c() -> fc.Cadena:
    return fc.cadena()


@pytest.fixture(scope="module")
def per_id() -> dict[str, RegionObservation]:
    return fc.per_id_de()


@pytest.fixture(scope="module")
def per_id_sense_ref(c: fc.Cadena) -> dict[str, RegionObservation]:
    """Ĩ tota ``NaN`` (cap tall té referència de fons) → H2."""
    rel = fc.relative_intensity_t1(c.fused.volume, fc.referencies_sense_fons(c))
    return observacions_regions(rel, c.masks, focus_min_mm2=0.0, **fc.GMM_RECOMANADA)


# ------------------------------------------------------------------ identificadors


def test_una_observacio_per_mascara_amb_clau_id_regio(c: fc.Cadena, per_id) -> None:
    assert isinstance(per_id, dict)
    assert set(per_id) == set(c.masks) and len(per_id) == 16
    cataleg = set(labels.all_region_ids())
    for rid, obs in per_id.items():
        assert isinstance(obs, RegionObservation)
        assert obs.id_regio == rid and ID_REGIO_PATTERN.match(rid)
        assert rid in cataleg
        assert obs.muscle.lateralitat == rid.rsplit(".", 1)[1]
        assert obs.segmentacio is c.masks[rid]


def test_cada_muscul_te_els_dos_costats(per_id) -> None:
    musculs = {rid.rsplit(".", 1)[0] for rid in per_id}
    assert {f"{m}.{lat}" for m in musculs for lat in ("D", "E")} == set(per_id)


def test_lateralitat_coherent_amb_l_afi(c: fc.Cadena, per_id) -> None:
    """RAS+: +x és la dreta del pacient. D ha de quedar a x > 0 i E a x < 0 (fantoma centrat)."""
    for rid, obs in per_id.items():
        x = obs.localitzacio["centroide_ras_mm"][0]
        assert (x > 0) if obs.muscle.lateralitat == "D" else (x < 0), rid
        assert np.sign(x) == np.sign(c.veritat["centre_ras_mm"][rid][0])
    for rid in per_id:
        if rid.endswith(".D"):
            d, e = per_id[rid], per_id[rid[:-1] + "E"]
            assert d.localitzacio["centroide_ras_mm"][0] > e.localitzacio["centroide_ras_mm"][0]


# ------------------------------------------------------------------ geometria (z, y, x)


def test_mesures_fan_servir_dx_dy_dz_en_l_ordre_correcte(c: fc.Cadena, per_id) -> None:
    dx, dy, dz = c.rel.geometry.spacing_mm
    assert dz != dx, "el fantoma té talls separats: dz distingeix els eixos"
    for rid, obs in per_id.items():
        m = np.asarray(c.masks[rid].data, dtype=bool)
        assert m.shape == c.rel.data.shape
        per_tall = m.reshape(m.shape[0], -1).sum(axis=1)   # eix 0 = z
        assert obs.mesures["volum"].valor == pytest.approx(m.sum() * dx * dy * dz / 1000.0)
        assert obs.mesures["volum"].unitat == "cm3"
        assert obs.mesures["csa_max"].valor == pytest.approx(per_tall.max() * dx * dy / 100.0)
        assert obs.mesures["csa_max"].unitat == "cm2"


def test_localitzacio_i_evidencia_amb_l_afi_sobre_x_y_z(c: fc.Cadena, per_id) -> None:
    a = np.asarray(c.rel.geometry.affine_ras, dtype=np.float64)
    for rid, obs in per_id.items():
        m = np.asarray(c.masks[rid].data, dtype=bool)
        zz, yy, xx = np.nonzero(m)
        esperat = a @ np.array([xx.mean(), yy.mean(), zz.mean(), 1.0])
        np.testing.assert_allclose(obs.localitzacio["centroide_ras_mm"], esperat[:3], atol=1e-6)
        assert 0 <= obs.localitzacio["tall_index"] < fc.NZ
        for ev in obs.evidencia_visual:
            assert ev.id_regio == rid and ev.etiqueta_mascara == c.masks[rid].etiqueta_mascara
            assert 0 <= ev.tall_index < fc.NZ and m[ev.tall_index].any()
            ys, xs = np.nonzero(m[ev.tall_index])
            punt = a @ np.array([xs.mean(), ys.mean(), ev.tall_index, 1.0])
            np.testing.assert_allclose(ev.coordenada_ras_mm, punt[:3], atol=1e-6)


# ------------------------------------------------------------------ contingut i escales buides


def test_mesures_de_h2_i_escales_buides(per_id) -> None:
    for rid, obs in per_id.items():
        assert CLAUS_H2 <= set(obs.mesures), rid
        assert obs.escales == {}, "processing no pot omplir escales (les posa domain.grading)"
        assert all(m.origen == "motor1" for m in obs.mesures.values())


# ------------------------------------------------------------------ NaN (C12)


def test_el_buit_de_la_fusio_s_exclou_i_es_compta(c: fc.Cadena, per_id) -> None:
    rel = np.asarray(c.rel.data)
    for rid, obs in per_id.items():
        f = obs.mesures["fraccio_area_greix_t1"]
        assert f.estat is Estat.AVALUABLE and np.isfinite(f.valor), rid
        m = np.asarray(c.masks[rid].data, dtype=bool)
        n_nan = int((m & ~np.isfinite(rel)).sum())
        assert n_nan == int(m[fc.TALL_BUIT].sum()) > 0
        assert f.parametres["n_voxels_exclosos_no_finits"] == n_nan


def test_sense_cap_valor_finit_es_no_avaluable_amb_codi_mai_0(per_id_sense_ref) -> None:
    for rid, obs in per_id_sense_ref.items():
        for clau in ("fraccio_area_greix_t1", "n_focus", "focus_max_mm2"):
            m = obs.mesures[clau]
            assert m.estat is Estat.NO_AVALUABLE and m.valor is None, (rid, clau)
            assert isinstance(m.motiu_codi, MotiuNoAvaluable) and m.motiu
        # El volum surt de la màscara, no de Ĩ.
        assert obs.mesures["volum"].estat is Estat.AVALUABLE
        assert obs.escales == {}


# ------------------------------------------------------------------ escales (JA-3) sobre escales buides


@pytest.mark.parametrize("politica", POLITIQUES)
def test_escales_s_apliquen_sobre_observacions_sense_escales(per_id, politica: str) -> None:
    llindars = Thresholds(politica_no_calibrat=politica)  # type: ignore[arg-type]
    abans = {rid: dataclasses.asdict(o)["mesures"] for rid, o in per_id.items()}
    regions = fc.regions_amb_escales(per_id, llindars)
    assert [r.id_regio for r in regions] == list(per_id)
    for r in regions:
        orig = per_id[r.id_regio]
        assert orig.escales == {}, "replace no ha de tocar l'observació original"
        assert r is not orig and r.mesures == orig.mesures and r.evidencia_visual == orig.evidencia_visual
        assert r.segmentacio is orig.segmentacio
        assert set(r.escales) == {ESCALA_MERCURI}
        g = r.escales[ESCALA_MERCURI]
        assert g.origen == "motor1" and g.derivat_de == ["fraccio_area_greix_t1"]
        f = float(r.mesures["fraccio_area_greix_t1"].valor)
        if TALL_2_3_PCT <= f <= TALL_3_4_PCT:
            assert g.estat is Estat.AVALUABLE and g.valor == 3
        elif politica == "no_avaluable":
            assert g.estat is Estat.NO_AVALUABLE and g.valor is None
            assert g.motiu_codi is MotiuNoAvaluable.LLINDAR_NO_CALIBRAT
        else:
            assert g.estat is Estat.AVALUABLE and g.valor == ("0–2" if f < TALL_2_3_PCT else "4–5")
    assert {rid: dataclasses.asdict(o)["mesures"] for rid, o in per_id.items()} == abans


def test_el_fantoma_cobreix_els_tres_trams_de_mercuri(per_id) -> None:
    fr = [float(o.mesures["fraccio_area_greix_t1"].valor) for o in per_id.values()]
    assert min(fr) < TALL_2_3_PCT and max(fr) > TALL_3_4_PCT
    assert any(TALL_2_3_PCT <= f <= TALL_3_4_PCT for f in fr)


@pytest.mark.parametrize("politica", POLITIQUES)
def test_fraccio_no_avaluable_dona_grau_no_avaluable_amb_el_mateix_codi(per_id_sense_ref, politica: str) -> None:
    regions = fc.regions_amb_escales(per_id_sense_ref, Thresholds(politica_no_calibrat=politica))  # type: ignore[arg-type]
    for r in regions:
        g, f = r.escales[ESCALA_MERCURI], r.mesures["fraccio_area_greix_t1"]
        assert g.estat is Estat.NO_AVALUABLE and g.valor is None
        assert g.motiu_codi is f.motiu_codi


def test_escales_t1_no_inventa_grau_sense_fraccio(per_id) -> None:
    obs = next(iter(per_id.values()))
    sense = {k: v for k, v in obs.mesures.items() if k != "fraccio_area_greix_t1"}
    assert escales_t1(sense, Thresholds(politica_no_calibrat="no_avaluable")) == {}
