"""L'empremta muscular no admet sectors de compartiment (R4 · JR-10).

Els compartiments van al resultat paral·lel ``muscledecode.model.compartments``. El builder els
rebutja amb un missatge que ho diu, i el validador de l'empremta continua rebutjant-los com a
músculs desconeguts (``labels.py``). Dades fictícies.
"""

from __future__ import annotations

import pytest

from muscledecode.model.validate import FingerprintValidationError, validate_fingerprint
from muscledecode.processing.fingerprint import FingerprintBuildError, build_fingerprint

import r4_fp_fixtures as fx


def _sector(comp: str = "anterior", lat: str = "D"):
    return fx.region(f"compartiment_{comp}", lat, 900, compartiment=comp)


def test_builder_rebutja_un_sector_i_indica_el_resultat_paral_lel() -> None:
    with pytest.raises(FingerprintBuildError, match=r"compartiment_anterior\.D.*CompartmentResult"):
        build_fingerprint(**fx.build_kwargs(regions=[*fx.default_regions(), _sector()]))


def test_builder_rebutja_nomes_sectors() -> None:
    with pytest.raises(FingerprintBuildError, match="no entren a l'empremta"):
        build_fingerprint(**fx.build_kwargs(regions=[_sector("medial", "E")]))


def test_validador_de_l_empremta_rebutja_un_sector() -> None:
    fp = build_fingerprint(**fx.build_kwargs())
    reg = dict(fp["regions"][0])
    reg.update(id_regio="cuixa.compartiment_anterior.D", muscul="compartiment_anterior", lateralitat="D")
    reg["evidencia_visual"] = [dict(e, id_regio=reg["id_regio"]) for e in reg["evidencia_visual"]]
    fp["regions"] = [*fp["regions"], reg]
    with pytest.raises(FingerprintValidationError, match="múscul desconegut 'compartiment_anterior'"):
        validate_fingerprint(fp)


def test_ruta_b_sense_sectors_continua_funcionant() -> None:
    fp = build_fingerprint(**fx.build_kwargs())
    validate_fingerprint(fp)
    assert not any("compartiment_" in r["id_regio"] for r in fp["regions"])
