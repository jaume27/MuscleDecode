"""fat_t1: resultats exactes sobre casos construïts a mà (sense soroll), mètode a mètode (R3)."""
from __future__ import annotations

import numpy as np
import pytest

from muscledecode.processing.quantification import fat_t1
from r3_quant_helpers import geometria, mascara, volum

I_M, I_G = 0.3, 1.0


def cas_exacte():
    """2 talls; màscara 10×10 al tall 0 (30 greix) i 5×5 al tall 1 (25 greix, tot greix).
    Fracció per tall: 30 % i 100 %; fracció del múscul = (30 + 25) / 125 = 44 % (no 65 %)."""
    d = np.zeros((2, 20, 20))
    m = np.zeros_like(d, bool)
    m[0, 5:15, 5:15] = True
    m[1, 5:10, 5:10] = True
    d[m] = I_M
    d[0, 5:8, 5:15] = I_G      # 30 vòxels de greix
    d[1, 5:10, 5:10] = I_G     # 25
    d[0, 0, :] = 0.0           # fons explícit
    return volum(d), mascara(m)


TOTS = [
    ("gmm2", {}), ("gmm2", dict(ancorar_greix=True)), ("gmm2", dict(variancia_comuna=True)),
    ("gmm2", dict(ancorar_greix=True, variancia_comuna=True)),
    ("gmm2_suau", {}), ("llindar", dict(llindar=0.65)), ("otsu", {}), ("lineal", dict(mu_muscul=I_M)),
]


@pytest.mark.parametrize("metode,kw", TOTS, ids=lambda v: str(v))
def test_fraccio_exacta_amb_dues_intensitats_pures(metode, kw):
    rel, mk = cas_exacte()
    r = fat_t1(rel, mk, metode, focus_min_mm2=0.0, **kw)
    assert r.mesures["fraccio_area_greix_t1"].valor == pytest.approx(44.0, abs=1e-6)
    np.testing.assert_allclose(r.fraccio_per_tall, [30.0, 100.0], atol=1e-6)


def test_ponderacio_per_area_no_mitjana_de_talls():
    rel, mk = cas_exacte()
    v = fat_t1(rel, mk, "llindar", llindar=0.65, focus_min_mm2=0.0).mesures["fraccio_area_greix_t1"].valor
    assert v == pytest.approx(44.0) and v != pytest.approx(65.0)


def test_llindar_inclou_el_valor_igual_a_t():
    rel, mk = cas_exacte()
    assert fat_t1(rel, mk, "llindar", llindar=1.0, focus_min_mm2=0.0).mesures[
        "fraccio_area_greix_t1"].valor == pytest.approx(44.0)
    assert fat_t1(rel, mk, "llindar", llindar=1.0001, focus_min_mm2=0.0).mesures[
        "fraccio_area_greix_t1"].valor == 0.0


def test_otsu_registra_el_llindar_entre_les_dues_classes():
    rel, mk = cas_exacte()
    p = fat_t1(rel, mk, "otsu", focus_min_mm2=0.0).mesures["fraccio_area_greix_t1"].parametres
    assert I_M <= p["llindar_otsu"] < I_G and p["nbins"] == 256


def test_lineal_dona_fraccio_parcial_per_voxel():
    d = np.zeros((1, 10, 10))
    m = np.zeros_like(d, bool)
    m[0, 2:8, 2:8] = True
    d[m] = 0.65                               # meitat de camí entre múscul (0,3) i greix (1,0)
    r = fat_t1(volum(d), mascara(m), "lineal", mu_muscul=0.3, focus_min_mm2=0.0)
    assert r.mesures["fraccio_area_greix_t1"].valor == pytest.approx(50.0)
    assert r.mesures["fraccio_area_greix_t1"].parametres["origen_mu_muscul"] == "donat"
    np.testing.assert_allclose(r.prob_greix[0], 0.5)
    d[m] = 1.3                                # per sobre del greix → retallat a 1
    assert fat_t1(volum(d), mascara(m), "lineal", mu_muscul=0.3, focus_min_mm2=0.0).mesures[
        "fraccio_area_greix_t1"].valor == pytest.approx(100.0)


def test_lineal_sense_mu_fa_servir_la_gmm():
    rel, mk = cas_exacte()
    p = fat_t1(rel, mk, "lineal", focus_min_mm2=0.0, ancorar_greix=True).mesures["fraccio_area_greix_t1"].parametres
    assert p["origen_mu_muscul"] == "gmm" and p["mu_muscul"] == pytest.approx(I_M, abs=1e-6)


def test_gmm_suau_es_la_mitjana_de_la_probabilitat():
    rng = np.random.default_rng(1)
    d = np.zeros((1, 50, 50))
    m = np.zeros_like(d, bool)
    m[0, 5:45, 5:45] = True
    d[m] = np.where(rng.random(m.sum()) < 0.4, 1.0, 0.3) + rng.normal(0, 0.08, m.sum())
    r = fat_t1(volum(d), mascara(m), "gmm2_suau", focus_min_mm2=0.0)
    assert r.mesures["fraccio_area_greix_t1"].valor == pytest.approx(100 * float(np.nanmean(r.prob_greix)), rel=1e-5)


def test_regla_monotona_de_la_gmm():
    """Amb variàncies lliures, la posterior pot girar a les cues; la regla monòtona ho evita."""
    rng = np.random.default_rng(2)
    d = np.zeros((1, 60, 60))
    m = np.zeros_like(d, bool)
    m[0, 5:55, 5:55] = True
    n = int(m.sum())
    d[m] = np.where(rng.random(n) < 0.3, rng.normal(1.0, 0.02, n), rng.normal(0.3, 0.1, n))
    r = fat_t1(volum(d), mascara(m), focus_min_mm2=0.0)
    aj = r.ajust
    p = r.prob_greix[0].ravel()                       # retall = la màscara sencera (50 × 50)
    xs = np.asarray(volum(d).data[0, 5:55, 5:55], dtype=np.float64).ravel()
    assert p.size == n and np.isfinite(p).all()
    assert (xs <= aj.mu_muscul).any() and (xs >= aj.mu_greix).any()
    assert np.all(p[xs <= aj.mu_muscul] == 0.0)
    assert np.all(p[xs >= aj.mu_greix] == 1.0)


# ------------------------------------------------------------------ MidGrey
def _midgrey(d, m, **kw):
    return fat_t1(volum(d), mascara(m), "midgrey", focus_min_mm2=0.0, **kw)


def test_midgrey_regio_uniforme_amb_c_zero_no_es_greix():
    """Comportament d'ImageJ: màx = mín → llindar = valor − C; amb C = 0, Ĩ > Ĩ és fals."""
    d = np.full((1, 30, 30), 1.0)
    m = np.zeros_like(d, bool)
    m[0, 5:25, 5:25] = True
    assert _midgrey(d, m, radi_mm=3.0, constant_c=0.0, finestra="quadrada").mesures[
        "fraccio_area_greix_t1"].valor == 0.0
    assert _midgrey(d, m, radi_mm=3.0, constant_c=0.01, finestra="quadrada").mesures[
        "fraccio_area_greix_t1"].valor == 100.0


def test_midgrey_vora_entre_muscul_i_greix():
    """Meitat esquerra múscul, meitat dreta greix: amb C = 0 només és greix la banda de greix a
    menys d'un radi de la vora; el costat del múscul mai."""
    d = np.full((1, 30, 30), I_M)
    d[0, :, 15:] = I_G
    m = np.ones_like(d, bool)
    r = _midgrey(d, m, radi_mm=2.0, constant_c=0.0, finestra="quadrada")
    p = r.prob_greix[0]
    assert np.all(p[:, :15] == 0)
    assert np.all(p[:, 15:17] == 1) and np.all(p[:, 18:] == 0)


def test_midgrey_finestra_i_espaiat_fisic():
    d = np.full((1, 30, 30), I_M)
    d[0, :, 15:] = I_G
    m = np.ones_like(d, bool)
    g = geometria(spacing_xy=(0.5, 0.5))
    r = fat_t1(volum(d, g), mascara(m, g), "midgrey", focus_min_mm2=0.0, radi_mm=2.0, constant_c=0.0,
               finestra="circular")
    # 2 mm amb píxel de 0,5 mm = 4 píxels → banda de 4 columnes
    assert np.all(r.prob_greix[0][:, 15:19] == 1) and np.all(r.prob_greix[0][:, 20:] == 0)
    p = r.mesures["fraccio_area_greix_t1"].parametres
    assert p["finestra"] == "circular" and p["ambit_max_min"] == "tall sencer" and "brillant" in p["polaritat"]


def test_midgrey_fa_servir_el_tall_sencer_no_nomes_la_mascara():
    """Un vòxel de greix fora de la màscara però dins la finestra canvia el llindar (com ImageJ)."""
    d = np.full((1, 20, 20), I_M)
    m = np.zeros_like(d, bool)
    m[0, 5:15, 5:10] = True
    sense = _midgrey(d, m, radi_mm=2.0, constant_c=0.1, finestra="quadrada")
    assert sense.mesures["fraccio_area_greix_t1"].valor == 100.0    # uniforme: llindar = 0,3 − 0,1
    d[0, 5:15, 11] = I_G                      # greix a 2 px fora de la màscara
    amb = _midgrey(d, m, radi_mm=2.0, constant_c=0.1, finestra="quadrada")
    # només la darrera columna de la màscara (9) és a ≤ 2 px del greix (11): llindar = 0,65 − 0,1 > 0,3
    assert amb.mesures["fraccio_area_greix_t1"].valor == pytest.approx(80.0)


# ------------------------------------------------------------------ focus (definició provisional)
def cas_focus(spacing=1.0):
    d = np.full((2, 30, 30), I_M)
    m = np.zeros_like(d, bool)
    m[:, 2:28, 2:28] = True
    d[0, 4:7, 4:7] = I_G            # quadrat 3×3 = 9 px
    d[0, 15, 15] = I_G              # 1 px aïllat
    d[0, 20, 20] = I_G              # parell en diagonal (només connectat amb connectivitat 8)
    d[0, 21, 21] = I_G
    d[1, 10:12, 10:12] = I_G        # 2×2 = 4 px al segon tall
    g = geometria(spacing_xy=(spacing, spacing))
    return volum(d, g), mascara(m, g)


@pytest.mark.parametrize("conn,min_mm2,n,maxa", [
    (8, 0.0, 4, 9.0),     # 3 al tall 0 (quadrat, aïllat, diagonal) + 1 al tall 1
    (4, 0.0, 5, 9.0),     # la diagonal es parteix en 2
    (8, 2.0, 3, 9.0),     # cau l'aïllat
    (4, 2.0, 2, 9.0),     # cauen l'aïllat i les dues meitats de la diagonal
    (8, 5.0, 1, 9.0),
    (8, 10.0, 0, 0.0),
])
def test_focus_connectivitat_i_mida_minima(conn, min_mm2, n, maxa):
    rel, mk = cas_focus()
    r = fat_t1(rel, mk, "llindar", llindar=0.65, focus_min_mm2=min_mm2, connectivitat_focus=conn)
    assert r.mesures["n_focus"].valor == n
    assert r.mesures["focus_max_mm2"].valor == pytest.approx(maxa)


def test_focus_arees_en_mm2_amb_l_espaiat():
    rel, mk = cas_focus(spacing=0.5)
    r = fat_t1(rel, mk, "llindar", llindar=0.65, focus_min_mm2=0.0)
    assert r.mesures["focus_max_mm2"].valor == pytest.approx(9 * 0.25)
    r2 = fat_t1(rel, mk, "llindar", llindar=0.65, focus_min_mm2=1.0)   # 4 px × 0,25 = 1 mm² entra just
    assert r2.mesures["n_focus"].valor == 2


def test_focus_nomes_dins_la_mascara():
    rel, mk = cas_focus()
    d = np.array(rel.data)
    d[0, 0:2, 0:2] = I_G           # greix fora de la màscara
    r = fat_t1(volum(d), mk, "llindar", llindar=0.65, focus_min_mm2=0.0)
    assert r.mesures["n_focus"].valor == 4


def test_focus_per_metodes_suaus_fa_servir_p_mes_gran_que_mig():
    rel, mk = cas_focus()
    r = fat_t1(rel, mk, "lineal", mu_muscul=I_M, focus_min_mm2=0.0)
    assert r.mesures["n_focus"].valor == 4
    assert r.mesures["n_focus"].parametres["mapa_binari"] == "P(greix) > 0,5"
