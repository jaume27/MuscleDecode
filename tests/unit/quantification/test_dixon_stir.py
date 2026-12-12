"""JA-18 · Dixon i STIR sintètics amb identitat, geometria i unitats explícites."""
import json
from dataclasses import replace

import numpy as np
import pytest

from muscledecode.model.types import Estat, MuscleId, MotiuNoAvaluable as Motiu, SequenceClass as Seq
from muscledecode.processing.quantification.edema import edema_stir, mediana_stir_estacio
from muscledecode.processing.quantification.fat_dixon import contractile_volume, fat_dixon
from muscledecode.processing.quantification.morphometry import morphometry
from r3_quant_helpers import mascara, volum


def cas(seq=Seq.DIXON_FF, data=None):
    if data is None:
        data = np.full((5, 6, 7), 20.0)
    v = volum(data)
    return replace(v, series=replace(v.series, sequence=seq)), mascara(np.ones_like(data, bool))


def dixon(v, m, **kw):
    opcions = dict(dos_punts=False, qc_validat=True, unitat="%", intercanvi=False)
    return fat_dixon(v, m, **{**opcions, **kw})


def bloquejat(out, motiu):
    assert out
    for m in out.values():
        assert m.estat is Estat.NO_AVALUABLE and m.valor is None
        assert m.motiu_codi is motiu and m.motiu
        json.dumps(m.to_dict(), allow_nan=False)


def test_pdff_erosio_estadistics_i_immutabilitat():
    data = np.full((5, 6, 7), 100.0)
    data[1:-1, 1:-1, 1:-1] = np.arange(60).reshape(3, 4, 5)
    v, m = cas(data=data)
    abans = v.data.copy()
    out = dixon(v, m)
    assert set(out) == {"pdff", "pdff_mediana", "pdff_p10", "pdff_p90"}
    for nom, valor in (("pdff", 29.5), ("pdff_mediana", 29.5), ("pdff_p10", 5.9), ("pdff_p90", 53.1)):
        assert out[nom].valor == pytest.approx(valor) and out[nom].unitat == "%"
        assert out[nom].parametres["n_voxels"] == 60
        json.dumps(out[nom].to_dict(), allow_nan=False)
    np.testing.assert_array_equal(v.data, abans)
    assert m.data.all()


def test_dos_punts_separat_i_volum_contractil():
    v, m = cas()
    ff = dixon(v, m, dos_punts=True)
    assert "pdff" not in ff and ff["ff_dixon_2p"].valor == 20
    vol = morphometry(m)["volum"]
    pdff = dixon(v, m)
    vc = contractile_volume(vol, pdff["pdff"], mateixa_regio_i_interval=True)
    assert vc.valor == pytest.approx(vol.valor * 0.8) and vc.unitat == "cm3"
    for entrada in (ff["ff_dixon_2p"], pdff["pdff_mediana"]):
        assert contractile_volume(vol, entrada, mateixa_regio_i_interval=True).valor is None
    assert contractile_volume(vol, pdff["pdff"], mateixa_regio_i_interval=False).valor is None


@pytest.mark.parametrize("seq", [None, Seq.T1, Seq.DIXON_W, Seq.DIXON_F])
def test_absent_o_seq_incorrecta_mai_usa_t1(seq):
    v, m = cas(seq or Seq.T1)
    if seq is None:
        v = None
    bloquejat(dixon(v, m), Motiu.SEQUENCIA_ABSENT)
    bloquejat(edema_stir(v, m, 1.0, qc_validat=True), Motiu.SEQUENCIA_ABSENT)


@pytest.mark.parametrize("canvi", ["origen", "forma", "estacio", "qc"])
def test_mapa_incompatible(canvi):
    for seq in (Seq.DIXON_FF, Seq.STIR):
        v, m = cas(seq)
        if canvi == "origen":
            afi = v.geometry.affine_ras.copy()
            afi[0, 3] += 1
            v = replace(v, geometry=replace(v.geometry, affine_ras=afi))
        if canvi == "forma":
            m = replace(m, data=m.data[:-1])
        if canvi == "estacio":
            v = replace(v, series=replace(v.series, estacio_estimada="cama"))
        ok = canvi != "qc"
        out = dixon(v, m, qc_validat=ok) if seq == Seq.DIXON_FF else edema_stir(v, m, 1, qc_validat=ok)
        bloquejat(out, Motiu.QC_ARTEFACTE)


@pytest.mark.parametrize("valor", [-1, 101, np.nan, np.inf])
def test_dixon_sense_reescalar_retallar_ni_omplir(valor):
    v, m = cas(data=np.full((5, 6, 7), valor))
    bloquejat(dixon(v, m), Motiu.QC_ARTEFACTE if np.isfinite(valor) else Motiu.VALORS_NO_FINITS)


def test_dixon_unites_intercanvi_i_minim_despres_erosio():
    v, m = cas(data=np.zeros((3, 4, 7)))
    assert dixon(v, m)["pdff"].valor == 0  # 1 × 2 × 5 = 10
    bloquejat(dixon(v, m, unitat="fracció"), Motiu.QC_ARTEFACTE)
    bloquejat(dixon(v, m, intercanvi=True), Motiu.INTERCANVI_GREIX_AIGUA)
    bloquejat(dixon(*cas(data=np.zeros((3, 4, 6)))), Motiu.MASCARA_INSUFICIENT)


def test_stir_mediana_de_la_unio_i_llindar_estricte():
    data = np.full((3, 4, 10), 10.0)
    data[:, :, :2] = 20
    data[:, :, 2] = 15
    v, m = cas(Seq.STIR, data)
    target = np.indices(data.shape)[2] < 3
    d = replace(m, data=target)
    e = replace(m, data=~target, muscle=replace(m.muscle, lateralitat="E"))
    ref = mediana_stir_estacio(v, [d, e, d], qc_validat=True)
    assert ref == 10
    res = edema_stir(v, d, ref, qc_validat=True, llindar_relatiu=1.5)
    assert res["stir_ratio"].valor == 2 and res["stir_ratio"].unitat == "1"
    assert res["stir_hiperintens_pct"].valor == pytest.approx(200 / 3)
    assert res["stir_hiperintens_pct"].unitat == "%"
    parcial = edema_stir(v, d, ref, qc_validat=True)
    assert parcial["stir_ratio"].valor == 2
    assert parcial["stir_hiperintens_pct"].motiu_codi is Motiu.LLINDAR_NO_CALIBRAT
    assert mediana_stir_estacio(v, [], qc_validat=True) is None
    assert mediana_stir_estacio(v, [d, e], qc_validat=False) is None


@pytest.mark.parametrize("ref", [0, -1, np.nan, None])
def test_stir_sense_referencia(ref):
    v, m = cas(Seq.STIR)
    bloquejat(edema_stir(v, m, ref, qc_validat=True), Motiu.SENSE_NORMA_REFERENCIA)


def test_stir_valors_invalids_i_sector():
    v, m = cas(Seq.STIR, np.full((5, 6, 7), np.nan))
    bloquejat(edema_stir(v, m, 1.0, qc_validat=True), Motiu.VALORS_NO_FINITS)
    assert mediana_stir_estacio(v, [m], qc_validat=True) is None
    sector = replace(m, muscle=MuscleId("cuixa", "compartiment_anterior", "D", "anterior"))
    bloquejat(edema_stir(v, sector, 1.0, qc_validat=True), Motiu.MASCARA_NO_IDENTIFICABLE)
    bloquejat(dixon(cas()[0], sector), Motiu.MASCARA_NO_IDENTIFICABLE)
