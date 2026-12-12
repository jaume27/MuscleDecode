"""Construcció del Muscle Fingerprint (secció 9.4; blocs de la secció 8.7).

Dues entrades públiques, una per ruta, i una funció per afegir els signes:

- ``build_fingerprint``: Ruta B (Motor 1). Rep sèries, volum fusionat i QC de R2, i les regions
  de R3. Omple ``estudi``, ``proveniencia``, ``adquisicio``, ``qc``, ``capacitats``, ``regions[]``,
  ``agregats[]``, ``signes[]``, ``troballes_atipiques[]``, ``no_avaluable[]`` i ``referencies[]``.
- ``build_fingerprint_expert``: Ruta C. Només anotacions expertes, sense Motor 1 [PROPOSTA D7].
- ``attach_signs``: afegeix ``signes[]`` a un fingerprint ja construït [PROPOSTA D6]. Els signes
  els avalua ``domain.knowledge`` sobre el fingerprint, i per tant arriben després.

Totes tres **validen abans de retornar** (``validate_fingerprint``): si el resultat no compleix el
contracte, llancen ``FingerprintValidationError`` i no surt cap fingerprint. Les precondicions del
builder llancen ``FingerprintBuildError``.

El builder **no calcula cap mesura**: no converteix unitats, no omple buits i no decideix què és
avaluable. Això és feina de R3, i el QC el fa R2. L'única excepció són els efectes declarats pel QC
(JR-2, D5/C9): ``qc_effects.apply_qc_effects`` hi aplica la taula «incidència → mesures → codi» i
deixa les mesures afectades ``no_avaluable`` (mai 0), sobre còpies. Tot és en memòria (secció 13).
"""

from __future__ import annotations

import copy
import math
from typing import Any, Iterable, Mapping, Optional, Sequence, Union

import numpy as np

from muscledecode.model import labels
from muscledecode.model.compartments import is_compartment_sector
from muscledecode.model.types import (
    Estat,
    MotiuNoAvaluable,
    RegionObservation,
    SequenceClass,
    SeriesInfo,
    SignResult,
    Study,
)
from muscledecode.model.validate import schema_version, sign_path, region_field_path, validate_fingerprint

from .aggregates import build_aggregates
from .atypical import asymmetry_findings
from .protocols import FusedLike, QCLike
from .qc_effects import QCEffectsError, apply_qc_effects

__all__ = [
    "FingerprintBuildError", "build_fingerprint", "build_fingerprint_expert", "attach_signs",
    "CAPACITATS", "REQUIRED_SEQUENCES",
]

CAPACITATS: tuple[str, ...] = ("grau_t1", "pdff", "edema", "grau_atrofia", "volum", "topografia", "dti")
"""Les 7 capacitats de [PS 1.3], en l'ordre del document."""

REQUIRED_SEQUENCES: Mapping[str, frozenset[SequenceClass]] = {
    "grau_t1": frozenset({SequenceClass.T1}),
    "pdff": frozenset({SequenceClass.DIXON_FF}),
    "edema": frozenset({SequenceClass.STIR, SequenceClass.T2_MAP}),
    "volum": frozenset({SequenceClass.T1, SequenceClass.DIXON_W, SequenceClass.DIXON_F, SequenceClass.DIXON_IP,
                        SequenceClass.DIXON_OP, SequenceClass.DIXON_FF}),
    "dti": frozenset({SequenceClass.DTI}),
}
"""Seqüències que fan possible cada capacitat (regles de ``run_qc`` de R2, secció 9.2)."""

_MAX_DETAIL_ARRAY = 16


class FingerprintBuildError(ValueError):
    """Les entrades no permeten construir un fingerprint (p. ex. error d'orientació)."""


# ---------------------------------------------------------------------------------------------
# Conversió a JSON (detall de QC)
# ---------------------------------------------------------------------------------------------


def _jsonable(x: Any, path: str) -> Any:
    """Converteix el ``detall`` lliure d'una incidència a tipus JSON.

    - escalars de numpy → Python; tuples → llistes; ``NaN``/``inf`` → ``None`` (absent, no 0);
    - arrays petits (≤ 16 elements) → llistes. Un array més gran **es rebutja**: cap dada d'imatge
      pot entrar al JSON.
    """
    if x is None or isinstance(x, (bool, str)):
        return x
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if math.isfinite(float(x)) else None
    if isinstance(x, np.ndarray):
        if x.size > _MAX_DETAIL_ARRAY:
            raise FingerprintBuildError(f"{path}: array de {x.size} elements; cap dada d'imatge pot anar al JSON")
        return [_jsonable(v, path) for v in x.tolist()]
    if isinstance(x, Mapping):
        return {str(k): _jsonable(v, f"{path}.{k}") for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v, f"{path}[{i}]") for i, v in enumerate(x)]
    if isinstance(x, SequenceClass):
        return x.value
    raise FingerprintBuildError(f"{path}: tipus {type(x).__name__} no serialitzable")


# ---------------------------------------------------------------------------------------------
# Blocs
# ---------------------------------------------------------------------------------------------


def _check_inputs(study: Study, config_sha256: str, versions: Mapping[str, str]) -> None:
    if not isinstance(study, Study):
        raise FingerprintBuildError("study ha de ser un muscledecode.model.Study")
    if not isinstance(config_sha256, str):
        raise FingerprintBuildError("config_sha256 ha de ser una cadena hexadecimal de 64 caràcters")
    if not isinstance(versions, Mapping) or not versions:
        raise FingerprintBuildError("versions ha de ser un dict no buit {llibreria: versió}")


def _estudi(study: Study, series: Sequence[SeriesInfo]) -> dict[str, Any]:
    out: dict[str, Any] = {"id_pseudonim": study.id_pseudonim}
    if study.edat_anys is not None:
        out["edat_anys"] = float(study.edat_anys)
    camps = {float(s.camp_T) for s in series if s.camp_T is not None}
    if len(camps) == 1:
        out["camp_T"] = camps.pop()
    return out


def _proveniencia(config_sha256: str, versions: Mapping[str, str], ruta: str) -> dict[str, Any]:
    return {
        "config_sha256": config_sha256,
        "versions": {str(k): str(versions[k]) for k in sorted(versions)},
        "esquema": f"r4-provisional-{schema_version()}",
        "ruta": ruta,
    }


def _series_entry(s: SeriesInfo) -> dict[str, Any]:
    if not isinstance(s, SeriesInfo):
        raise FingerprintBuildError("series ha de contenir SeriesInfo")
    out: dict[str, Any] = {
        "series_uid": s.series_uid,
        "sequencia": s.sequence.value,
        "estacio": s.estacio_estimada,
        "n_talls": int(s.n_talls),
        "z_reinicia": bool(s.z_reinicia),
    }
    # C8 (R1): sense SliceThickness, `io` deixa el gruix a None. Un valor absent no s'inventa:
    # la clau s'omet (l'esquema no l'exigeix) i l'informe no en diu res.
    for clau, v in (("gruix_tall_mm", s.gruix_tall_mm), ("separacio_talls_mm", s.separacio_talls_mm)):
        if v is not None:
            out[clau] = float(v)
    if s.camp_T is not None:
        out["camp_T"] = float(s.camp_T)
    if s.fabricant is not None:
        out["fabricant"] = s.fabricant
    return out


def _adquisicio(series: Sequence[SeriesInfo], fused: Optional[FusedLike]) -> dict[str, Any]:
    out: dict[str, Any] = {"series": [_series_entry(s) for s in series]}
    if fused is not None:
        if not isinstance(fused, FusedLike):
            raise FingerprintBuildError("fused no té els camps de FusedVolume (estacions, buits_mm, moviment_entre_estacions)")
        out["estacions"] = [{"estacio": est, "series_uid": uid} for est, uid in fused.estacions]
        out["buits_mm"] = [[float(a), float(b)] for a, b in fused.buits_mm]
        out["moviment_entre_estacions"] = bool(fused.moviment_entre_estacions)
    return out


def _qc_block(qc: QCLike) -> dict[str, Any]:
    if not isinstance(qc, QCLike):
        raise FingerprintBuildError("qc no té els camps de QCReport (puntuacio_estacio, incidencies, capacitats, error_orientacio)")
    if qc.error_orientacio:
        # [PS 2.5] i R2: amb l'orientació no fiable s'atura el cas. No es construeix cap fingerprint.
        raise FingerprintBuildError("error d'orientació al QC: el cas s'atura i no hi ha fingerprint")
    out: dict[str, Any] = {
        "puntuacio_estacio": {str(k): _jsonable(qc.puntuacio_estacio[k], f"qc.puntuacio_estacio.{k}")
                              for k in sorted(qc.puntuacio_estacio)},
        "incidencies": [],
        "error_orientacio": False,
    }
    for i, inc in enumerate(qc.incidencies):
        item = {k: str(inc[k]) for k in ("tipus", "abast", "efecte")}
        if inc.get("detall"):
            item["detall"] = _jsonable(inc["detall"], f"qc.incidencies[{i}].detall")
        out["incidencies"].append(item)
    no_avaluat = getattr(qc, "no_avaluat", None)
    if no_avaluat:
        out["no_avaluat"] = _jsonable(list(no_avaluat), "qc.no_avaluat")
    return out


def _capacitats(qc: QCLike) -> dict[str, bool]:
    caps = dict(qc.capacitats)
    if set(caps) != set(CAPACITATS) or not all(isinstance(v, (bool, np.bool_)) for v in caps.values()):
        raise FingerprintBuildError(f"capacitats ha de tenir exactament {CAPACITATS} amb valors booleans")
    return {k: bool(caps[k]) for k in CAPACITATS}


def _capacity_limitations(caps: Mapping[str, bool], series: Sequence[SeriesInfo]) -> list[dict[str, Any]]:
    """``no_avaluable[]`` de les capacitats que falten, **només** quan el motiu és inequívoc [PROPOSTA].

    - Falta la seqüència necessària → ``SEQUENCIA_ABSENT``.
    - ``grau_atrofia`` → ``SENSE_NORMA_REFERENCIA`` (secció 5.10; R2 sempre la deixa a ``False``).

    TODO(pendent): una capacitat fallida per QC (p. ex. ``topografia`` per gruix de tall o buits, o
    ``pdff`` per un error d'escala) no té cap dels 5 codis coneguts. Queda a ``capacitats`` i a
    ``qc.incidencies``, que l'informe també llegeix.
    """
    present = {s.sequence for s in series}
    out: list[dict[str, Any]] = []
    for cap in CAPACITATS:
        if caps[cap]:
            continue
        if cap == "grau_atrofia":
            out.append({"camp": f"capacitats.{cap}", "motiu_codi": MotiuNoAvaluable.SENSE_NORMA_REFERENCIA.value,
                        "motiu": "Sense volum esperat pediàtric: el grau d'atròfia no es pot avaluar."})
        elif cap in REQUIRED_SEQUENCES and not (present & REQUIRED_SEQUENCES[cap]):
            noms = ", ".join(sorted(s.value for s in REQUIRED_SEQUENCES[cap]))
            out.append({"camp": f"capacitats.{cap}", "motiu_codi": MotiuNoAvaluable.SEQUENCIA_ABSENT.value,
                        "motiu": f"No hi ha cap sèrie {noms}."})
    return out


def _qc_effects(regions: list[RegionObservation], qc: QCLike, caps: Mapping[str, bool],
                series: Sequence[SeriesInfo]) -> list[RegionObservation]:
    """Efectes del QC sobre les mesures (JR-2, ``qc_effects.py``). Errors → ``FingerprintBuildError``."""
    try:
        return apply_qc_effects(regions, qc.incidencies, caps, series)
    except QCEffectsError as exc:
        raise FingerprintBuildError(str(exc)) from exc


def _sorted_regions(regions: Iterable[RegionObservation]) -> list[RegionObservation]:
    # Contracte H3 (JR-9): el diccionari de `observacions_regions` es recorreria per les claus.
    if isinstance(regions, Mapping):
        raise FingerprintBuildError(
            "regions és un diccionari: recórrer-lo donaria les claus (id_regio), no les observacions. "
            "Passa list(per_id.values()) amb les escales ja aplicades (contracte H3)")
    if isinstance(regions, (str, bytes, RegionObservation)) or not isinstance(regions, Iterable):
        raise FingerprintBuildError(f"regions ha de ser una llista de RegionObservation, no {type(regions).__name__}")
    regs = list(regions)
    if not regs:
        raise FingerprintBuildError("cal almenys una regió")
    for i, r in enumerate(regs):
        if not isinstance(r, RegionObservation):
            pista = " (sembla una clau id_regio: passa list(per_id.values()))" if isinstance(r, str) else ""
            raise FingerprintBuildError(
                f"regions ha de contenir RegionObservation: regions[{i}] és {type(r).__name__}{pista}")
        if is_compartment_sector(r.id_regio):
            # JR-10: els compartiments van al resultat paral·lel (model.compartments), no a l'empremta.
            raise FingerprintBuildError(
                f"regions[{i}] és el sector {r.id_regio!r}: els compartiments no entren a l'empremta muscular; "
                "fes servir muscledecode.model.compartments.CompartmentResult")
    order = {rid: i for i, rid in enumerate(labels.all_region_ids())}
    # Músculs desconeguts al final (el validador els rebutjarà amb un missatge clar).
    return sorted(regs, key=lambda r: (order.get(r.id_regio, len(order)), r.id_regio))


def _region_limitations(regions: Sequence[RegionObservation]) -> list[dict[str, Any]]:
    out = []
    for r in regions:
        for path, v in r.iter_no_avaluable():
            bloc, clau = path.split(".", 1)
            out.append({"camp": region_field_path(r.id_regio, bloc, clau), "id_regio": r.id_regio,
                        "motiu_codi": v.motiu_codi.value, "motiu": v.motiu})  # type: ignore[union-attr]
    return out


def _aggregate_limitations(agregats: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for a in agregats:
        for clau, m in a["mesures"].items():
            if m["estat"] == Estat.NO_AVALUABLE.value:
                out.append({"camp": f"agregats[{a['id']}].mesures.{clau}", "motiu_codi": m["motiu_codi"],
                            "motiu": m["motiu"]})
    return out


def _signs_block(signes: Optional[Sequence[SignResult]]) -> tuple[list[dict], list[dict]]:
    if not signes:
        return [], []
    seen: set[str] = set()
    out, limits = [], []
    for s in sorted(signes, key=lambda s: s.signe):
        if not isinstance(s, SignResult):
            raise FingerprintBuildError("signes ha de contenir SignResult")
        if s.signe in seen:
            raise FingerprintBuildError(f"signe duplicat: {s.signe!r}")
        seen.add(s.signe)
        out.append(s.to_dict())
        if s.estat is Estat.NO_AVALUABLE:
            limits.append({"camp": sign_path(s.signe), "motiu_codi": s.motiu_codi.value, "motiu": s.motiu})  # type: ignore[union-attr]
    return out, limits


def _referencies(referencies: Optional[Mapping[str, Union[str, Mapping[str, str]]]]) -> list[dict[str, str]]:
    """``{id: cita}`` o ``{id: {"cita": ..., "fitxer": ...}}`` → ``referencies[]`` ordenat per id.

    El builder no inventa cites: si una ``criteri_ref`` no és aquí, la validació falla.
    """
    out: list[dict[str, str]] = []
    for rid in sorted(referencies or {}):
        v = referencies[rid]  # type: ignore[index]
        if isinstance(v, str):
            out.append({"id": rid, "cita": v})
        elif isinstance(v, Mapping):
            item = {"id": rid, "cita": str(v.get("cita", ""))}
            if v.get("fitxer"):
                item["fitxer"] = str(v["fitxer"])
            out.append(item)
        else:
            raise FingerprintBuildError(f"referència {rid!r}: s'esperava una cita (str) o un dict")
    return out


def _assemble(*, estudi, proveniencia, adquisicio, qc, capacitats, regions, signes, referencies,
              extra_limitations, agregar: bool) -> dict[str, Any]:
    agregats = build_aggregates(regions) if agregar else []
    signes_json, sign_limits = _signs_block(signes)
    no_avaluable = extra_limitations + _region_limitations(regions) + _aggregate_limitations(agregats) + sign_limits
    fp = {
        "estudi": estudi,
        "proveniencia": proveniencia,
        "adquisicio": adquisicio,
        "qc": qc,
        "capacitats": capacitats,
        "regions": [r.to_dict() for r in regions],
        "agregats": agregats,
        "signes": signes_json,
        "troballes_atipiques": asymmetry_findings(regions),
        "no_avaluable": no_avaluable,
        "referencies": _referencies(referencies),
    }
    validate_fingerprint(fp)
    return fp


# ---------------------------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------------------------


def build_fingerprint(
    study: Study,
    series: list[SeriesInfo],
    fused: Optional[FusedLike],
    qc: QCLike,
    regions: list[RegionObservation],
    signes: Optional[list[SignResult]],
    config_sha256: str,
    versions: dict[str, str],
    *,
    referencies: Optional[Mapping[str, Union[str, Mapping[str, str]]]] = None,
    agregar: bool = True,
) -> dict[str, Any]:
    """Construeix i valida el fingerprint de la Ruta B (Motor 1).

    Args:
        study: estudi pseudonimitzat (``id_pseudonim``, ``edat_anys``).
        series: sèries classificades per ``io`` (R1).
        fused: ``FusedVolume`` de R2 (estacions, buits, moviment) o ``None`` si no hi ha fusió.
        qc: ``QCReport`` de R2. Amb ``error_orientacio`` → ``FingerprintBuildError``.
        regions: una ``RegionObservation`` per múscul i costat (R3). No es modifiquen.
        signes: ``SignResult`` ja avaluats o ``None`` (es poden afegir després amb ``attach_signs``).
        config_sha256: hash SHA-256 (hex en minúscules) de la configuració (secció 14.1).
        versions: ``{llibreria o model: versió}`` per a la reproduïbilitat.
        referencies: ``{id curt: cita}`` de totes les ``criteri_ref`` usades (ampliació de la §9.4).
        agregar: calcula ``agregats[]`` (``aggregates.py``); ``False`` el deixa buit.

    Returns:
        El fingerprint com a ``dict`` JSON, ja validat.

    Raises:
        FingerprintBuildError: entrades invàlides o cas aturat pel QC.
        FingerprintValidationError: el resultat no compleix el contracte (no surt cap informe).
    """
    _check_inputs(study, config_sha256, versions)
    regs = _sorted_regions(regions)
    qc_json = _qc_block(qc)  # comprova primer que qc té els camps de QCReport
    caps = _capacitats(qc)
    regs = _qc_effects(regs, qc, caps, series)  # JR-2 (D5/C9)
    return _assemble(
        estudi=_estudi(study, series), proveniencia=_proveniencia(config_sha256, versions, "B"),
        adquisicio=_adquisicio(series, fused), qc=qc_json, capacitats=caps, regions=regs,
        signes=signes, referencies=referencies, extra_limitations=_capacity_limitations(caps, series),
        agregar=agregar,
    )


def build_fingerprint_expert(
    study: Study,
    regions: list[RegionObservation],
    config_sha256: str,
    versions: dict[str, str],
    *,
    series: Optional[list[SeriesInfo]] = None,
    referencies: Optional[Mapping[str, Union[str, Mapping[str, str]]]] = None,
    signes: Optional[list[SignResult]] = None,
) -> dict[str, Any]:
    """Construeix i valida el fingerprint de la Ruta C (anotacions expertes, sense Motor 1).

    [PROPOSTA D7] Diferències amb la Ruta B:

    - Totes les mesures i graus han de ser ``origen="expert"`` (graus a ``escales_expert``);
      si no, ``FingerprintBuildError``.
    - No hi ha QC d'imatge: ``capacitats`` (que descriuen el que pot mesurar el Motor 1) són totes
      ``False``, i ``qc.incidencies`` diu explícitament que no hi ha Motor 1.
    - ``agregats[]`` es deixa buit: agregar anotacions expertes seria una mesura nova.
    """
    _check_inputs(study, config_sha256, versions)
    regs = _sorted_regions(regions)
    for r in regs:
        if r.escales:
            raise FingerprintBuildError(f"{r.id_regio}: la Ruta C no té graus derivats (escales)")
        for bloc in ("mesures", "distribucio", "contralateral"):
            for k, m in getattr(r, bloc).items():
                if m.origen != "expert":
                    raise FingerprintBuildError(f"{r.id_regio}.{bloc}.{k}: la Ruta C només admet origen expert")
    series = list(series or [])
    qc = {
        "puntuacio_estacio": {},
        "incidencies": [{
            "tipus": "sense_motor1", "abast": "estudi",
            "efecte": "Ruta C: només anotacions expertes; cap mesura ni QC d'imatge del Motor 1",
        }],
        "error_orientacio": False,
    }
    return _assemble(
        estudi=_estudi(study, series), proveniencia=_proveniencia(config_sha256, versions, "C"),
        adquisicio=_adquisicio(series, None), qc=qc, capacitats={k: False for k in CAPACITATS},
        regions=regs, signes=signes, referencies=referencies, extra_limitations=[], agregar=False,
    )


def attach_signs(fp: Mapping[str, Any], signes: list[SignResult]) -> dict[str, Any]:
    """Retorna una còpia de ``fp`` amb ``signes[]`` substituït i revalidat [PROPOSTA D6].

    Les limitacions de signes anteriors (``signes[...]`` a ``no_avaluable[]``) es treuen i s'hi
    afegeixen les dels signes nous. ``fp`` no es modifica.
    """
    out = copy.deepcopy(dict(fp))
    signes_json, sign_limits = _signs_block(signes)
    out["signes"] = signes_json
    out["no_avaluable"] = [n for n in out.get("no_avaluable", [])
                           if not str(n.get("camp", "")).startswith("signes[")] + sign_limits
    validate_fingerprint(out)
    return out
