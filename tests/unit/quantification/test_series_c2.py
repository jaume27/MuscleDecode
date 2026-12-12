"""JA-16 · Sèries llestes per a JO-13 amb salts explícits."""
from dataclasses import replace

import numpy as np

from muscledecode.processing.quantification.series_c2 import series_per_tall
from test_resultat_c2 import CONFIG, D, E, calcula, cas


def indexs(serie):
    return [[p.tall for p in tram] for tram in serie.trams]


def test_buit_de_contorn_i_costat_sense_contorn():
    img, seg = cas()
    data = seg.masks[D].data.copy()
    data[2] = False
    seg.masks[D] = replace(seg.masks[D], data=data)
    resultat = series_per_tall(calcula(img, seg))
    assert len(resultat) == 6
    for nom, unitat in (("area", "mm2"), ("greix_t1", "%")):
        d = resultat[D][nom]
        assert d.id_regio == D and d.costat == "D" and d.versio_contorns == 1
        assert d.unitat == unitat and d.mesura == nom
        assert indexs(d) == [[1], [3]]
        assert d.punts[1].valor is None and d.punts[1].motiu == "SENSE_CONTORN"
        assert indexs(resultat[E][nom]) == [[1, 2, 3]]
        absent = resultat["cuixa.compartiment_medial.E"][nom]
        assert absent.costat == "E" and absent.trams == ()
        assert len(absent.punts) == 3 and all(p.motiu == "SENSE_CONTORN" for p in absent.punts)


def test_separa_referencies_exclusions_i_zero_mesurat():
    img, seg = cas()
    seg.referencies["fons"][2] = False
    excl = (img.data == 110) & seg.masks[D].data
    r = series_per_tall(calcula(img, seg, exclusions_qc={"senyal": excl}, exclusions_per_regio={E: {1: "QC"}}))
    assert indexs(r[D]["area"]) == [[1, 2, 3]]
    assert indexs(r[D]["greix_t1"]) == [[1], [3]]
    assert [p.valor for p in r[D]["greix_t1"].punts] == [0, None, 0]
    assert r[D]["greix_t1"].punts[1].motiu == "SENSE_FONS"
    assert indexs(r[E]["greix_t1"]) == [[3]]
    assert r[E]["area"].punts[0].motiu == "EXCLUSIO_QC"


def test_unio_estimada_trenca_la_linia_sense_perdre_punts():
    r = series_per_tall(calcula(*cas(), config=replace(CONFIG, unions_estimades=(3,))))
    for serie in r[D].values():
        assert indexs(serie) == [[1, 2], [3]]
        assert serie.unions_estimades == (3,)
        assert np.isfinite([p.valor for p in serie.punts]).all()
