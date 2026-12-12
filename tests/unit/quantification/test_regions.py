"""Observacions per regió (R3 · JA-2): contracte H2 i compatibilitat amb el fingerprint (R4)."""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass, field
from types import SimpleNamespace

import numpy as np
import pytest

from muscledecode.model.types import Estat, MotiuNoAvaluable, RegionObservation, Study
from muscledecode.model.validate import FingerprintValidationError, validate_fingerprint
from muscledecode.processing.fingerprint import build_fingerprint
from muscledecode.processing.quantification.fat_t1 import CLAUS
from muscledecode.processing.quantification.regions import (
    REFERENCIES, localitzacio, observa_regions, observacions_regions,
)
from r3_quant_helpers import RECOMANADA, fantoma_rel, geometria, mascara, volum

CLAUS_REGIO = set(CLAUS) | {"volum", "csa_max"}


@pytest.fixture(scope="module")
def fantoma():
    return fantoma_rel(seed=1, sigma=0.05)


@pytest.fixture(scope="module")
def resultat(fantoma):
    rel, masks, _ = fantoma
    return observa_regions(rel, masks, focus_min_mm2=0.0, **RECOMANADA)


def test_una_observacio_real_per_mascara(fantoma, resultat):
    _, masks, _ = fantoma
    obs = resultat.observacions
    assert list(obs) == list(masks) and resultat.sense_evidencia == {}
    for rid, o in obs.items():
        assert isinstance(o, RegionObservation) and o.id_regio == rid
        assert o.segmentacio is masks[rid] and o.muscle == masks[rid].muscle
        assert set(o.mesures) == CLAUS_REGIO
        assert o.escales == {}
        assert set(o.distribucio) == {"greix_periferia", "greix_intermedia", "greix_centre",
                                      "radial_periferic_central"}                # JA-7
        assert set(o.contralateral) == {"index_asimetria_volum", "delta_greix_pp"}   # JA-4: el fantoma té D i E


def test_mesures_de_greix_son_les_de_fat_t1(resultat):
    for rid, o in resultat.observacions.items():
        for k in CLAUS:
            assert o.mesures[k] is resultat.greix[rid].mesures[k]


def test_volum_coincideix_amb_els_voxels(fantoma, resultat):
    _, masks, _ = fantoma
    for rid, o in resultat.observacions.items():
        dx, dy, dz = masks[rid].geometry.spacing_mm
        assert math.isclose(o.mesures["volum"].valor, masks[rid].data.sum() * dx * dy * dz / 1000.0)


def test_evidencia_al_tall_de_area_maxima_i_al_de_mes_greix(fantoma, resultat):
    rel, masks, _ = fantoma
    a = rel.geometry.affine_ras
    for rid, o in resultat.observacions.items():
        m = masks[rid].data
        area = m.reshape(m.shape[0], -1).sum(axis=1)
        ev0 = o.evidencia_visual[0]
        assert ev0.tall_index == int(np.argmax(area)) == o.localitzacio["tall_index"]
        assert ev0.etiqueta_mascara == masks[rid].etiqueta_mascara
        yy, xx = np.nonzero(m[ev0.tall_index])
        esperat = a @ np.array([xx.mean(), yy.mean(), ev0.tall_index, 1.0])
        assert np.allclose(ev0.coordenada_ras_mm, esperat[:3])
        fpt = resultat.greix[rid].fraccio_per_tall
        k2 = int(np.nanargmax(np.where(area > 0, fpt, np.nan)))
        talls = [e.tall_index for e in o.evidencia_visual]
        assert talls == ([ev0.tall_index] if k2 == ev0.tall_index else [ev0.tall_index, k2])


def test_centroide_coincideix_amb_la_veritat_del_fantoma(fantoma, resultat):
    _, _, ver = fantoma
    for rid, o in resultat.observacions.items():
        x, y, _ = o.localitzacio["centroide_ras_mm"]
        cx, cy = ver["centre_ras_mm"][rid]
        assert abs(x - cx) < 1.0 and abs(y - cy) < 1.0, rid


def test_mascara_buida_no_inventa_evidencia(fantoma):
    rel, masks, _ = fantoma
    rid = "cuixa.sartori.D"
    ms = dict(masks)
    ms[rid] = dataclasses.replace(ms[rid], data=np.zeros_like(ms[rid].data))
    r = observa_regions(rel, ms, focus_min_mm2=0.0, **RECOMANADA)
    assert rid not in r.observacions and "evidència visual" in r.sense_evidencia[rid]
    assert set(r.observacions) == set(ms) - {rid}
    assert rid not in observacions_regions(rel, ms, focus_min_mm2=0.0, **RECOMANADA)


def test_mascara_no_identificable_amb_voxels_surt_no_avaluable(fantoma):
    rel, masks, _ = fantoma
    rid = "cuixa.gracil.E"
    ms = dict(masks)
    ms[rid] = dataclasses.replace(ms[rid], estat="no_identificable")
    o = observacions_regions(rel, ms, focus_min_mm2=0.0, **RECOMANADA)[rid]
    for k, v in o.mesures.items():
        assert v.estat is Estat.NO_AVALUABLE and v.motiu_codi is MotiuNoAvaluable.MASCARA_NO_IDENTIFICABLE, k
    assert o.evidencia_visual and len(o.evidencia_visual) == 1   # sense fracció avaluable, només l'àrea màxima


def test_volum_amb_nan_conserva_estat(fantoma):
    """Talls sense Ĩ (NaN): la fracció T1 en prescindeix, però el volum és de la màscara."""
    rel, masks, _ = fantoma
    d = np.array(rel.data, dtype=np.float32)
    d[:] = np.nan
    rel_nan = volum(d, rel.geometry)
    o = observacions_regions(rel_nan, masks, focus_min_mm2=0.0, metode="gmm2")["cuixa.vast_lateral.D"]
    assert o.mesures["fraccio_area_greix_t1"].motiu_codi is MotiuNoAvaluable.VALORS_NO_FINITS
    assert o.mesures["volum"].estat is Estat.AVALUABLE


@pytest.mark.parametrize("lm, nivell", [
    (SimpleNamespace(cap_femoral_z=0.0, interlinia_genoll_z=-100.0), "proximal"),     # z ≈ −12,6 → u ≈ 0,13
    (SimpleNamespace(cap_femoral_z=30.0, interlinia_genoll_z=-60.0), "mig"),           # u ≈ 0,47
    (SimpleNamespace(cap_femoral_z=60.0, interlinia_genoll_z=-20.0), "distal"),        # u ≈ 0,91
])
def test_nivell_amb_landmarks(fantoma, lm, nivell):
    _, masks, _ = fantoma
    loc = localitzacio(masks["cuixa.vast_lateral.D"], lm)
    assert loc["nivell"] == nivell and 0.0 <= loc["z_normalitzat"] <= 1.0


@pytest.mark.parametrize("lm", [
    None,
    SimpleNamespace(cap_femoral_z=None, interlinia_genoll_z=-100.0),
    SimpleNamespace(cap_femoral_z=50.0, interlinia_genoll_z=0.0),     # el múscul queda fora [0, 1]
    SimpleNamespace(cap_femoral_z=5.0, interlinia_genoll_z=5.0),
])
def test_sense_landmarks_valids_no_hi_ha_nivell(fantoma, lm):
    _, masks, _ = fantoma
    loc = localitzacio(masks["cuixa.vast_lateral.D"], lm)
    assert "nivell" not in loc and "z_normalitzat" not in loc


def test_landmarks_arriben_des_d_observacions_regions(fantoma):
    rel, masks, _ = fantoma
    lm = SimpleNamespace(cap_femoral_z=0.0, interlinia_genoll_z=-100.0)
    obs = observacions_regions(rel, masks, focus_min_mm2=0.0, landmarks=lm, **RECOMANADA)
    assert all(o.localitzacio["nivell"] == "proximal" for o in obs.values())


def test_no_modifica_les_entrades(fantoma):
    rel, masks, _ = fantoma
    abans_rel = np.array(rel.data, copy=True)
    abans = {k: m.data.copy() for k, m in masks.items()}
    observacions_regions(rel, masks, focus_min_mm2=0.0, **RECOMANADA)
    assert np.array_equal(rel.data, abans_rel, equal_nan=True)
    assert all(np.array_equal(masks[k].data, abans[k]) for k in masks)


def test_geometria_diferent_es_rebutja(fantoma):
    rel, masks, _ = fantoma
    altra = volum(np.zeros((rel.data.shape[0], 10, 10), np.float32), geometria())
    with pytest.raises(ValueError):
        observacions_regions(altra, masks, focus_min_mm2=0.0)


# ---------------------------------------------------------------- compatibilitat amb el fingerprint (H3)
@dataclass
class _Fused:
    estacions: list = field(default_factory=lambda: [("cuixa", "sintetic-0")])
    buits_mm: list = field(default_factory=list)
    moviment_entre_estacions: bool = False


@dataclass
class _QC:
    puntuacio_estacio: dict = field(default_factory=lambda: {"cuixa": 1.0})
    incidencies: list = field(default_factory=list)
    capacitats: dict = field(default_factory=lambda: {"grau_t1": True, "pdff": False, "edema": False,
                                                      "grau_atrofia": False, "volum": True,
                                                      "topografia": False, "dti": False})
    error_orientacio: bool = False


def _fingerprint(regions, referencies):
    rel_series = fantoma_rel(seed=1, sigma=0.05)[0].series
    return build_fingerprint(Study(id_pseudonim="SINT-R3", edat_anys=9.0, series=[rel_series]), [rel_series],
                             _Fused(), _QC(), regions, None, "0" * 64, {"muscledecode": "prova"},
                             referencies=referencies)


def test_la_llista_d_observacions_dona_un_fingerprint_valid(resultat):
    fp = _fingerprint(list(resultat.observacions.values()), REFERENCIES)
    validate_fingerprint(fp)
    assert {r["id_regio"] for r in fp["regions"]} == set(resultat.observacions)
    vl = next(r for r in fp["regions"] if r["id_regio"] == "cuixa.vast_lateral.D")
    assert vl["mesures"]["volum"]["unitat"] == "cm3" and vl["localitzacio"]["tall_index"] >= 0


def test_sense_referencies_el_fingerprint_falla_en_tancat(resultat):
    with pytest.raises(FingerprintValidationError):
        _fingerprint(list(resultat.observacions.values()), None)


# ---------------------------------------------------------------- seguretat
def test_no_escriu_al_disc_ni_obre_la_xarxa():
    from pathlib import Path
    from tools.subproces_net import executa_python_net
    codi = """
import sys
from tools.synthetic import make_phantom, default_thigh_muscles
from tools.synthetic.relativa import relativa_des_de_veritat
from muscledecode.processing.quantification.regions import observa_regions
import skimage.filters, scipy.ndimage
img, masks, ver = make_phantom(seed=0, shape=(2, 96, 208), muscles=default_thigh_muscles())
rel = relativa_des_de_veritat(img, ver)
def hook(event, args):
    if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
        raise RuntimeError(f"escriptura prohibida: {args[0]}")
    if event in ("socket.connect", "os.mkdir", "os.remove", "os.rename", "subprocess.Popen"):
        raise RuntimeError(f"prohibit: {event}")
sys.addaudithook(hook)
r = observa_regions(rel, masks, focus_min_mm2=0.0, metode="gmm2", abast="conjunt", ancorar_greix=True,
                    variancia_comuna=True)
assert len(r.observacions) == len(masks)
print("OK")
"""
    arrel = Path(__file__).resolve().parents[3]
    r = executa_python_net(codi, cwd=arrel, camins_extra=(str(arrel),), timeout=170)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip().endswith("OK")
