"""Entrada ``regions`` del builder (R4 · JR-9): el diccionari de H2 no es pot passar tal qual.

Contracte H3 (``docs/tasques_equip.md`` §3): ``observacions_regions`` retorna
``dict[id_regio, RegionObservation]`` i la integració l'ha de convertir en una llista
(``list(per_id.values())``) abans de cridar el fingerprint. Recórrer el diccionari donaria les
claus. Aquests tests comproven que l'error és explícit (``FingerprintBuildError``) i diu què cal fer.
Totes les dades són fictícies.
"""

from __future__ import annotations

from typing import Any

import pytest

from muscledecode.processing.fingerprint import (
    FingerprintBuildError,
    build_fingerprint,
    build_fingerprint_expert,
)

import r4_fp_fixtures as fx


def _per_id() -> dict[str, Any]:
    return {r.id_regio: r for r in fx.default_regions()}


# ------------------------------------------------------------------ Ruta B · build_fingerprint


def test_diccionari_d_observacions_falla_i_diu_com_convertir_lo() -> None:
    with pytest.raises(FingerprintBuildError, match=r"diccionari.*list\(per_id\.values\(\)\)"):
        build_fingerprint(**fx.build_kwargs(regions=_per_id()))


def test_diccionari_buit_falla_com_a_diccionari_no_com_a_llista_buida() -> None:
    with pytest.raises(FingerprintBuildError, match=r"diccionari"):
        build_fingerprint(**fx.build_kwargs(regions={}))


def test_claus_del_diccionari_fallen_amb_l_index_i_el_tipus() -> None:
    claus = list(_per_id())
    with pytest.raises(FingerprintBuildError, match=r"regions\[0\].*str.*list\(per_id\.values\(\)\)"):
        build_fingerprint(**fx.build_kwargs(regions=claus))


def test_vista_de_claus_falla() -> None:
    with pytest.raises(FingerprintBuildError, match=r"regions\[0\].*str"):
        build_fingerprint(**fx.build_kwargs(regions=_per_id().keys()))


def test_parelles_clau_valor_fallen() -> None:
    with pytest.raises(FingerprintBuildError, match=r"regions\[0\].*tuple"):
        build_fingerprint(**fx.build_kwargs(regions=list(_per_id().items())))


@pytest.mark.parametrize("entrada", ["cuixa.sartori.D", b"cuixa", None, 3])
def test_entrades_que_no_son_llistes_fallen_amb_el_tipus(entrada: Any) -> None:
    with pytest.raises(FingerprintBuildError, match=rf"no {type(entrada).__name__}"):
        build_fingerprint(**fx.build_kwargs(regions=entrada))


def test_una_sola_observacio_sense_llista_falla_clarament() -> None:
    with pytest.raises(FingerprintBuildError, match=r"no RegionObservation"):
        build_fingerprint(**fx.build_kwargs(regions=fx.default_regions()[0]))


def test_llista_buida_continua_fallant() -> None:
    with pytest.raises(FingerprintBuildError, match=r"almenys una regió"):
        build_fingerprint(**fx.build_kwargs(regions=[]))


def test_valors_del_diccionari_i_llista_donen_el_mateix_fingerprint() -> None:
    per_id = _per_id()
    a = build_fingerprint(**fx.build_kwargs(regions=list(per_id.values())))
    b = build_fingerprint(**fx.build_kwargs(regions=per_id.values()))
    c = build_fingerprint(**fx.build_kwargs(regions=tuple(per_id.values())))
    assert a == b == c


def test_el_diccionari_no_es_modifica_quan_falla() -> None:
    per_id = _per_id()
    abans = dict(per_id)
    with pytest.raises(FingerprintBuildError):
        build_fingerprint(**fx.build_kwargs(regions=per_id))
    assert per_id == abans and all(per_id[k] is abans[k] for k in abans)


# ------------------------------------------------------------------ Ruta C · build_fingerprint_expert


def test_ruta_c_diccionari_falla_i_diu_com_convertir_lo() -> None:
    r = fx.expert_region()
    with pytest.raises(FingerprintBuildError, match=r"diccionari.*list\(per_id\.values\(\)\)"):
        build_fingerprint_expert(fx.study(), {r.id_regio: r}, fx.SHA, dict(fx.VERSIONS))


def test_ruta_c_claus_fallen() -> None:
    r = fx.expert_region()
    with pytest.raises(FingerprintBuildError, match=r"regions\[0\].*str"):
        build_fingerprint_expert(fx.study(), [r.id_regio], fx.SHA, dict(fx.VERSIONS))


def test_ruta_c_valors_del_diccionari_funcionen() -> None:
    r = fx.expert_region()
    fp = build_fingerprint_expert(fx.study(), {r.id_regio: r}.values(), fx.SHA, dict(fx.VERSIONS))
    assert [x["id_regio"] for x in fp["regions"]] == [r.id_regio]
