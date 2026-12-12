"""Contracte H3 (Jordi → Joan): del diccionari de H2 al fingerprint (R4 · JR-9).

Fa la seqüència de l'exemple de H3 (``docs/tasques_equip.md`` §3) amb les funcions reals:

    per_id = observacions_regions(rel, masks, ...)
    regions = [dataclasses.replace(obs, escales=escales_t1(obs.mesures, llindars)) for obs in per_id.values()]
    fp = build_fingerprint(study, series, fused, qc, regions, None, sha, versions, referencies=...)

i comprova que:

- el diccionari s'ha de convertir en llista: passar-lo directament (o les seves claus) falla amb
  ``FingerprintBuildError`` i un missatge que diu ``list(per_id.values())``;
- el fingerprint conserva els ``id_regio``, les escales aplicades, la geometria de l'evidència i
  el ``no_avaluable`` (absent, mai 0 ni ``NaN``) que arriben de H1 i H2;
- res de l'entrada es modifica.

Els signes, les troballes i l'informe són de JR-3 (``test_h3_cua*``): aquí no es repeteixen.
"""

from __future__ import annotations

import copy
import dataclasses
import math
from typing import Any, Iterator

import pytest

from muscledecode.domain.grading import ESCALA_MERCURI, POLITIQUES, Thresholds
from muscledecode.model.types import ID_REGIO_PATTERN, RegionObservation, Study
from muscledecode.model.validate import FingerprintValidationError, validate_fingerprint
from muscledecode.processing.fingerprint import FingerprintBuildError, build_fingerprint, build_fingerprint_expert
from muscledecode.processing.quantification.regions import observacions_regions

import _fantoma_contractes as fc

LLINDARS = Thresholds(politica_no_calibrat="no_avaluable")
"""D4 no està decidida: els tests que no depenen de la política fan servir aquesta, i els que sí, totes dues."""


@pytest.fixture(scope="module")
def c() -> fc.Cadena:
    return fc.cadena()


@pytest.fixture(scope="module")
def per_id() -> dict[str, RegionObservation]:
    return fc.per_id_de()


@pytest.fixture(scope="module")
def fp(c: fc.Cadena, per_id) -> dict[str, Any]:
    return build_fingerprint(**fc.fingerprint_kwargs(c, fc.regions_amb_escales(per_id, LLINDARS)))


def _floats(x: Any) -> Iterator[float]:
    if isinstance(x, float):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _floats(v)
    elif isinstance(x, list):
        for v in x:
            yield from _floats(v)


def _regio(fp: dict[str, Any], rid: str) -> dict[str, Any]:
    return next(r for r in fp["regions"] if r["id_regio"] == rid)


# ------------------------------------------------------------------ conversió diccionari → llista


def test_diccionari_directe_falla_explicitament(c: fc.Cadena, per_id) -> None:
    per_id_graduat = {o.id_regio: o for o in fc.regions_amb_escales(per_id, LLINDARS)}
    with pytest.raises(FingerprintBuildError, match=r"diccionari.*list\(per_id\.values\(\)\)"):
        build_fingerprint(**fc.fingerprint_kwargs(c, per_id_graduat))


def test_llista_de_claus_falla_explicitament(c: fc.Cadena, per_id) -> None:
    with pytest.raises(FingerprintBuildError, match=r"regions\[0\] és str.*list\(per_id\.values\(\)\)"):
        build_fingerprint(**fc.fingerprint_kwargs(c, list(per_id)))


def test_parelles_clau_valor_fallen(c: fc.Cadena, per_id) -> None:
    with pytest.raises(FingerprintBuildError, match=r"regions\[0\] és tuple"):
        build_fingerprint(**fc.fingerprint_kwargs(c, list(per_id.items())))


def test_ruta_c_tambe_rebutja_el_diccionari(per_id) -> None:
    study = Study(id_pseudonim="SINT-JR9", edat_anys=None, series=[])
    with pytest.raises(FingerprintBuildError, match=r"diccionari"):
        build_fingerprint_expert(study, per_id, fc.SHA, dict(fc.VERSIONS))


def test_valors_del_diccionari_i_llista_donen_el_mateix_fingerprint(c: fc.Cadena, per_id, fp) -> None:
    graduats = {o.id_regio: o for o in fc.regions_amb_escales(per_id, LLINDARS)}
    assert build_fingerprint(**fc.fingerprint_kwargs(c, graduats.values())) == fp


# ------------------------------------------------------------------ cadena completa


def test_cadena_completa_dona_un_fingerprint_valid(fp) -> None:
    validate_fingerprint(fp)
    assert fp["proveniencia"]["ruta"] == "B"
    assert fp["capacitats"]["grau_t1"] is True


def test_id_regio_es_conserven(fp, per_id) -> None:
    ids = [r["id_regio"] for r in fp["regions"]]
    assert sorted(ids) == sorted(per_id) and len(set(ids)) == len(ids)
    for r in fp["regions"]:
        assert ID_REGIO_PATTERN.match(r["id_regio"])
        estacio, muscul, lat = r["id_regio"].split(".")
        assert (r["estacio"], r["muscul"], r["lateralitat"]) == (estacio, muscul, lat)
        assert all(ev["id_regio"] == r["id_regio"] for ev in r["evidencia_visual"])


def test_escales_aplicades_arriben_al_fingerprint(fp, per_id) -> None:
    for obs in fc.regions_amb_escales(per_id, LLINDARS):
        r = _regio(fp, obs.id_regio)
        assert r["escales"] == {k: v.to_dict() for k, v in obs.escales.items()}
        assert set(r["escales"]) == {ESCALA_MERCURI}
        assert r["escales_expert"] == {}


def test_sense_la_conversio_amb_escales_no_hi_ha_graus(c: fc.Cadena, per_id) -> None:
    """Saltar-se ``escales_t1`` no falla, però el fingerprint queda sense graus: ho ha de fer la integració."""
    sense = build_fingerprint(**fc.fingerprint_kwargs(c, list(per_id.values())))
    assert all(r["escales"] == {} for r in sense["regions"])


@pytest.mark.parametrize("politica", POLITIQUES)
def test_les_dues_politiques_de_d4_donen_un_fingerprint_valid(c: fc.Cadena, per_id, politica: str) -> None:
    llindars = Thresholds(politica_no_calibrat=politica)  # type: ignore[arg-type]
    fp = build_fingerprint(**fc.fingerprint_kwargs(c, fc.regions_amb_escales(per_id, llindars)))
    validate_fingerprint(fp)
    camps = {n["camp"] for n in fp["no_avaluable"]}
    for r in fp["regions"]:
        g = r["escales"][ESCALA_MERCURI]
        cami = f"regions[{r['id_regio']}].escales.{ESCALA_MERCURI}"
        assert (cami in camps) is (g["estat"] == "no_avaluable")


def test_geometria_de_l_evidencia_es_conserva(fp, per_id) -> None:
    for rid, obs in per_id.items():
        r = _regio(fp, rid)
        assert r["evidencia_visual"] == [ev.to_dict() for ev in obs.evidencia_visual]
        assert r["localitzacio"] == obs.localitzacio
        assert r["segmentacio"]["etiqueta_mascara"] == obs.segmentacio.etiqueta_mascara
        assert r["mesures"]["volum"] == obs.mesures["volum"].to_dict()


def test_cap_nan_ni_inf_al_fingerprint(fp) -> None:
    assert all(math.isfinite(v) for v in _floats(fp))


def test_el_buit_de_la_fusio_queda_declarat(c: fc.Cadena, fp) -> None:
    assert fp["adquisicio"]["buits_mm"] == [[float(a), float(b)] for a, b in c.fused.buits_mm]
    assert len(fp["adquisicio"]["buits_mm"]) == 1


def test_no_modifica_les_observacions(c: fc.Cadena, per_id) -> None:
    regions = fc.regions_amb_escales(per_id, LLINDARS)
    abans = [copy.deepcopy(o.to_dict()) for o in regions]
    ids = [id(o) for o in regions]
    build_fingerprint(**fc.fingerprint_kwargs(c, regions))
    assert [o.to_dict() for o in regions] == abans and [id(o) for o in regions] == ids
    assert all(o.escales == {} for o in per_id.values())


# ------------------------------------------------------------------ NaN de H1 fins a H3


@pytest.fixture(scope="module")
def fp_sense_ref(c: fc.Cadena) -> dict[str, Any]:
    rel = fc.relative_intensity_t1(c.fused.volume, fc.referencies_sense_fons(c))
    per_id = observacions_regions(rel, c.masks, focus_min_mm2=0.0, **fc.GMM_RECOMANADA)
    return build_fingerprint(**fc.fingerprint_kwargs(c, fc.regions_amb_escales(per_id, LLINDARS)))


def test_no_avaluable_arriba_sense_valor_i_amb_codi(fp_sense_ref) -> None:
    validate_fingerprint(fp_sense_ref)
    camps = {n["camp"]: n["motiu_codi"] for n in fp_sense_ref["no_avaluable"]}
    for r in fp_sense_ref["regions"]:
        f = r["mesures"]["fraccio_area_greix_t1"]
        g = r["escales"][ESCALA_MERCURI]
        assert f["estat"] == g["estat"] == "no_avaluable"
        assert "valor" not in f and "valor" not in g          # absent, no 0
        assert g["motiu_codi"] == f["motiu_codi"]
        rid = r["id_regio"]
        assert camps[f"regions[{rid}].mesures.fraccio_area_greix_t1"] == f["motiu_codi"]
        assert camps[f"regions[{rid}].escales.{ESCALA_MERCURI}"] == g["motiu_codi"]
        assert r["mesures"]["volum"]["estat"] == "avaluable"
    assert all(math.isfinite(v) for v in _floats(fp_sense_ref))


def test_una_mesura_amb_nan_no_pot_entrar_al_fingerprint(c: fc.Cadena, per_id) -> None:
    """Un ``NaN`` com a valor no es pot colar: el model o el validador l'aturen (mai surt com a 0)."""
    obs = fc.regions_amb_escales(per_id, LLINDARS)
    vol = obs[0].mesures["volum"]
    with pytest.raises((ValueError, FingerprintValidationError)):
        trencada = dataclasses.replace(vol, valor=float("nan"))
        regions = [dataclasses.replace(obs[0], mesures={**obs[0].mesures, "volum": trencada}), *obs[1:]]
        build_fingerprint(**fc.fingerprint_kwargs(c, regions))
