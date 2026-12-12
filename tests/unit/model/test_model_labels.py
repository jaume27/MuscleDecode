"""Tests de ``muscledecode.model.labels`` (identificadors provisionals de la secció 8.3)."""

from __future__ import annotations

import pytest

from muscledecode.model import labels


def test_taula_provisional_te_33_identificadors_unics():
    noms = [m for _, m in labels.all_muscles()]
    assert len(noms) == 33
    assert len(set(noms)) == 33, "cap identificador es pot repetir entre estacions"
    assert labels.LABELS_PROVISIONAL is True
    assert labels.N_LABELS_PS == 34  # discrepància documentada: [PS] en declara 34


def test_els_5_confirmats_per_ps_hi_son():
    for est, m in labels.CONFIRMED_PS:
        assert labels.is_known_muscle(est, m)


def test_region_ids_dos_costats_i_ordre_determinista():
    ids = labels.all_region_ids()
    assert len(ids) == 66
    assert ids[:2] == ["pelvis.gluti_major.D", "pelvis.gluti_major.E"]
    assert ids == labels.all_region_ids()


def test_parse_id_regio_roundtrip():
    mid = labels.parse_id_regio("cuixa.adductor_major.E", compartiment="medial")
    assert mid.id_regio == "cuixa.adductor_major.E" and mid.compartiment == "medial"


@pytest.mark.parametrize("rid", ["cuixa.sartori", "cuixa.sartori.R", "cuixa.Sartori.D", "braç.biceps.D", ""])
def test_parse_id_regio_format_invalid(rid):
    with pytest.raises(ValueError):
        labels.parse_id_regio(rid)


def test_parse_id_regio_muscul_desconegut_o_estacio_equivocada():
    with pytest.raises(ValueError, match="desconegut"):
        labels.parse_id_regio("cuixa.soli.D")
    assert labels.parse_id_regio("cuixa.inventat.D", strict=False).muscul == "inventat"


def test_station_of():
    assert labels.station_of("soli") == "cama"
    assert labels.station_of("inexistent") is None


def test_la_taula_no_es_pot_modificar_en_execucio():
    with pytest.raises(TypeError):
        labels.MUSCLES_BY_STATION["braç"] = ("biceps",)  # type: ignore[index]
