"""Efectes del QC sobre les mesures (JR-2, decisió D5 / compatibilitat C9) [PROPOSTA].

El ``QCReport`` de R2 declara incidències (``{"tipus", "abast", "efecte", "detall"}``) i
``capacitats``, però ningú no les aplicava a les mesures de R3 (C9). Aquest mòdul ho fa en un sol
lloc i amb una **taula declarativa** «incidència → mesures afectades → ``motiu_codi``»:

- ``EFECTES_INCIDENCIES``: incidències que invaliden mesures.
- ``EFECTES_CAPACITATS``: capacitats a ``False`` que invaliden mesures.
- ``SENSE_EFECTE``: incidències conegudes que, de manera explícita, no invaliden cap mesura (amb el
  motiu). Un ``tipus`` que no és a cap de les dues taules fa fallar la construcció (falla en
  tancat): una comprovació nova de R2 s'ha d'afegir aquí abans d'arribar al fingerprint.

Regles d'aplicació (``apply_qc_effects``):

1. Només s'invaliden mesures i graus del Motor 1 (``origen="motor1"``) que són ``avaluable``. Un
   ``no_avaluable`` existent **no se sobreescriu** (conserva el seu codi i motiu); els valors
   experts no es toquen.
2. Una mesura invalidada passa a ``Estat.NO_AVALUABLE`` amb el codi de la taula, ``valor``,
   ``unitat`` i ``incertesa`` absents (**mai 0**), i un ``motiu`` que cita la incidència
   (``qc.incidencies[i]``, el seu ``tipus``, ``abast`` i ``efecte``). Es conserven ``origen``,
   ``metode``, ``sequencia``, ``capa`` i ``criteri_ref``; a ``parametres`` s'hi afegeix
   ``efecte_qc`` amb el camí de la causa.
3. Els valors **derivats** d'una mesura invalidada també s'invaliden, amb el mateix codi:
   ``escales`` amb ``derivat_de`` que hi apunta, i ``distribucio``/``contralateral`` amb
   ``parametres["mesura_font"]`` igual a la clau (a ``contralateral``, de qualsevol regió de
   ``parametres["parella"]``).
4. ``abast`` de la incidència: ``regio`` (``id_regio`` exacte), ``os`` (``femur.D`` → regions de
   la cuixa dreta; ``tibia.E`` → cama esquerra) o ``global`` (totes les regions).
5. És idempotent i no modifica cap entrada: retorna regions noves (``dataclasses.replace``).

Les mesures que es fan no_avaluable entren soles a ``no_avaluable[]`` (el builder les recull de les
regions) i als agregats (que propaguen el codi del membre). Tot és en memòria.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal, Mapping, Optional, Sequence

from muscledecode.model.types import (
    Estat,
    Mesura,
    MotiuNoAvaluable,
    RegionObservation,
    SequenceClass,
    SeriesInfo,
    ValorEscala,
)

__all__ = [
    "AbastEfecte", "CapacityEffect", "EFECTES_CAPACITATS", "EFECTES_INCIDENCIES", "IncidentEffect",
    "QCEffectsError", "SENSE_EFECTE", "apply_qc_effects",
]

AbastEfecte = Literal["regio", "os", "global"]
"""Com es llegeix ``abast`` d'una incidència per decidir quines regions afecta."""

_BLOCS_MESURA = ("mesures", "distribucio", "contralateral")
_BLOCS = _BLOCS_MESURA + ("escales",)


class QCEffectsError(ValueError):
    """Una incidència del QC no es pot aplicar (tipus desconegut o camps que falten)."""


@dataclass(frozen=True)
class IncidentEffect:
    """Una fila de ``EFECTES_INCIDENCIES``.

    Camps:
        camps: camins relatius dins de la regió (``"mesures.volum"``…) que s'invaliden.
        motiu_codi: codi de ``no_avaluable`` (només codis de ``MotiuNoAvaluable``).
        abast: com s'interpreta ``abast`` de la incidència (vegeu ``AbastEfecte``).
        font: d'on surt la fila ([FONT]/[PROPOSTA]), per a la traçabilitat de ``DECISIONS_R4.md``.
    """

    camps: tuple[str, ...]
    motiu_codi: MotiuNoAvaluable
    abast: AbastEfecte
    font: str


@dataclass(frozen=True)
class CapacityEffect:
    """Una fila de ``EFECTES_CAPACITATS``: què s'invalida quan la capacitat és ``False``.

    ``sequencies`` són les sèries que fan possible la capacitat (regles de ``run_qc`` de R2). Si no
    n'hi ha cap a l'estudi, el codi és ``SEQUENCIA_ABSENT``; si n'hi ha però el QC ha retirat la
    capacitat, ``QC_ARTEFACTE`` [PROPOSTA].
    """

    camps: tuple[str, ...]
    sequencies: frozenset[SequenceClass]
    font: str


#: Taula «incidència → mesures afectades → codi». Vegeu la secció JR-2 de ``docs/DECISIONS_R4.md``.
EFECTES_INCIDENCIES: Mapping[str, IncidentEffect] = MappingProxyType({
    # run_qc: efecte «cobertura parcial del múscul (volum complet no avaluable)»; C9: volum.
    "truncament": IncidentEffect(
        camps=("mesures.volum",),
        motiu_codi=MotiuNoAvaluable.QC_ARTEFACTE,  # TODO(pendent): codi oficial de [PS] (truncament)
        abast="regio",
        font="[FONT C9 + efecte de run_qc] mesures; [PROPOSTA] codi QC_ARTEFACTE",
    ),
    # run_qc: «cal reformatar perpendicular a l'os abans de mesurar àrees»; C9: àrees no fiables.
    "talls_oblics": IncidentEffect(
        camps=("mesures.csa_max", "mesures.focus_max_mm2", "mesures.n_focus"),
        motiu_codi=MotiuNoAvaluable.QC_ARTEFACTE,
        abast="os",
        font="[FONT C9] àrees (csa_max, focus_max_mm2); [PROPOSTA] n_focus (llindar en mm2), "
             "abast os → estació i costat, codi QC_ARTEFACTE",
    ),
    # run_qc: «PDFF dels músculs de la zona → no_avaluable (INTERCANVI_GREIX_AIGUA)».
    "intercanvi_greix_aigua": IncidentEffect(
        camps=("mesures.pdff",),
        motiu_codi=MotiuNoAvaluable.INTERCANVI_GREIX_AIGUA,
        abast="global",  # el fingerprint no té la geometria del mapa FF per localitzar la «zona»
        font="[FONT efecte de run_qc] mesura i codi; [PROPOSTA] abast global",
    ),
    # run_qc: «error d'escala: s'atura el càlcul de PDFF» (capacitats.pdff = False a tot l'estudi).
    "rang_fisic_ff": IncidentEffect(
        camps=("mesures.pdff",),
        motiu_codi=MotiuNoAvaluable.QC_ARTEFACTE,
        abast="global",
        font="[FONT efecte de run_qc] mesura i abast; [PROPOSTA] codi QC_ARTEFACTE",
    ),
})

#: Taula «capacitat = False → mesures afectades». El codi depèn de si hi ha la seqüència.
EFECTES_CAPACITATS: Mapping[str, CapacityEffect] = MappingProxyType({
    # C9: capacitats["grau_t1"] = False → SEQUENCIA_ABSENT.
    "grau_t1": CapacityEffect(
        camps=("mesures.fraccio_area_greix_t1", "mesures.n_focus", "mesures.focus_max_mm2",
               "escales.mercuri_intern_0_5"),
        sequencies=frozenset({SequenceClass.T1}),
        font="[FONT C9] SEQUENCIA_ABSENT; [PROPOSTA] mesures T1 de fat_t1 i Mercuri",
    ),
})

#: Incidències conegudes de ``run_qc`` que **no** invaliden cap mesura, amb el motiu [PROPOSTA].
SENSE_EFECTE: Mapping[str, str] = MappingProxyType({
    "moviment_entre_estacions": "efecte declarat: revisar contorns al solapament (acció de revisió); "
                                "no invalida mesures [PROPOSTA, a confirmar amb el Joan]",
    "gruix_tall": "afecta gradient proximal–distal i topografia (capacitats.topografia); cap mesura "
                  "actual en depèn [PENDENT: quan hi hagi mesures de topografia]",
    "buit_cobertura": "els músculs que travessen el buit ja surten com a truncament en z [PROPOSTA]",
    "z_reinicia": "acció de io (encadenar blocs); no és un efecte sobre mesures",
    "mascara_buida": "R3 ja dona MASCARA_INSUFICIENT o no construeix la regió",
    "biaix_n4": "indicador de qualitat per estació, sense invalidació automàtica de mesures (PO-7)",
    "buits_material": "RunAnalysis exclou els vòxels afectats abans de quantificar el greix T1 (PO-7)",
    "orientacio": "error_orientacio atura el cas abans (cap fingerprint)",
})


@dataclass(frozen=True)
class _Cause:
    motiu_codi: MotiuNoAvaluable
    motiu: str
    camp: str  # camí de la causa al fingerprint (qc.incidencies[i], capacitats.x o regions[...])


# ---------------------------------------------------------------------------------------------
# Abast
# ---------------------------------------------------------------------------------------------

_OS_ESTACIO: Mapping[str, str] = MappingProxyType({"femur": "cuixa", "tibia": "cama"})  # [PROPOSTA]


def _in_scope(kind: AbastEfecte, abast: str, region: RegionObservation) -> bool:
    """``True`` si ``region`` és dins de l'``abast`` de la incidència.

    - ``regio``: ``abast`` és un ``id_regio`` i només l'afecta a ell.
    - ``os``: ``"<os>.<D|E>"`` (format de ``run_qc``). L'os es tradueix a estació (fèmur → cuixa,
      tíbia → cama) [PROPOSTA]. Un os desconegut afecta totes les estacions d'aquell costat, i un
      ``abast`` sense format, totes les regions (falla en tancat).
    - ``global``: totes les regions.
    """
    if kind == "global":
        return True
    if kind == "regio":
        return abast == region.id_regio
    os_, _, costat = abast.partition(".")
    if costat not in ("D", "E"):
        return True
    if costat != region.muscle.lateralitat:
        return False
    estacio = _OS_ESTACIO.get(os_)
    return estacio is None or estacio == region.muscle.estacio


# ---------------------------------------------------------------------------------------------
# Causes directes
# ---------------------------------------------------------------------------------------------


def _incident_field(inc: Mapping[str, Any], clau: str, i: int) -> str:
    v = inc.get(clau) if isinstance(inc, Mapping) else None
    if not isinstance(v, str) or not v.strip():
        raise QCEffectsError(f"qc.incidencies[{i}]: falta {clau!r} (text no buit)")
    return v


def _direct_causes(
    regions: Sequence[RegionObservation],
    incidencies: Sequence[Mapping[str, Any]],
    capacitats: Mapping[str, bool],
    series: Sequence[SeriesInfo],
) -> dict[str, dict[str, _Cause]]:
    """``{id_regio: {camí relatiu: causa}}``. La primera causa guanya (ordre de ``incidencies`` i
    després de les capacitats), de manera determinista."""
    out: dict[str, dict[str, _Cause]] = {r.id_regio: {} for r in regions}
    for i, inc in enumerate(incidencies):
        tipus = _incident_field(inc, "tipus", i)
        abast = _incident_field(inc, "abast", i)
        text = _incident_field(inc, "efecte", i)
        efecte = EFECTES_INCIDENCIES.get(tipus)
        if efecte is None:
            if tipus in SENSE_EFECTE:
                continue
            raise QCEffectsError(
                f"qc.incidencies[{i}]: tipus {tipus!r} desconegut; cal afegir-lo a EFECTES_INCIDENCIES "
                "o a SENSE_EFECTE (processing/fingerprint/qc_effects.py) abans de construir el fingerprint")
        cause = _Cause(efecte.motiu_codi, f"Efecte del QC (qc.incidencies[{i}], «{tipus}», abast {abast}): {text}.",
                       f"qc.incidencies[{i}]")
        for r in regions:
            if _in_scope(efecte.abast, abast, r):
                for camp in efecte.camps:
                    out[r.id_regio].setdefault(camp, cause)
    present = {s.sequence for s in series}
    for cap, efecte_cap in EFECTES_CAPACITATS.items():
        if capacitats.get(cap, True):
            continue
        noms = ", ".join(sorted(s.value for s in efecte_cap.sequencies))
        if present & efecte_cap.sequencies:
            cause = _Cause(MotiuNoAvaluable.QC_ARTEFACTE,
                           f"Efecte del QC (capacitats.{cap} = false): el QC ha retirat la capacitat "
                           f"tot i haver-hi sèrie {noms}.", f"capacitats.{cap}")
        else:
            cause = _Cause(MotiuNoAvaluable.SEQUENCIA_ABSENT,
                           f"Efecte del QC (capacitats.{cap} = false): no hi ha cap sèrie {noms}.",
                           f"capacitats.{cap}")
        for r in regions:
            for camp in efecte_cap.camps:
                out[r.id_regio].setdefault(camp, cause)
    return out


def _value(region: RegionObservation, camp: str) -> Optional[Any]:
    bloc, _, clau = camp.partition(".")
    if bloc not in _BLOCS:
        raise QCEffectsError(f"camí {camp!r}: el bloc ha de ser un de {_BLOCS}")
    return getattr(region, bloc).get(clau)


def _invalidable(v: Any) -> bool:
    return v is not None and v.origen == "motor1" and v.estat is Estat.AVALUABLE


# ---------------------------------------------------------------------------------------------
# Construcció dels valors nous
# ---------------------------------------------------------------------------------------------


def _invalidate(v: Any, cause: _Cause) -> Any:
    """Còpia ``no_avaluable`` d'una ``Mesura`` o d'un ``ValorEscala`` (mai amb valor 0)."""
    if isinstance(v, Mesura):
        return dataclasses.replace(v, estat=Estat.NO_AVALUABLE, valor=None, unitat=None, incertesa=None,
                                   motiu_codi=cause.motiu_codi, motiu=cause.motiu,
                                   parametres={**v.parametres, "efecte_qc": cause.camp})
    if isinstance(v, ValorEscala):
        return dataclasses.replace(v, estat=Estat.NO_AVALUABLE, valor=None, origen_llindars=None,
                                   motiu_codi=cause.motiu_codi, motiu=cause.motiu)
    raise QCEffectsError(f"tipus {type(v).__name__} inesperat")  # pragma: no cover (validat pel model)


def _derived(rid: str, clau: str, cause: _Cause) -> _Cause:
    return _Cause(cause.motiu_codi, f"Derivada de mesures.{clau} de {rid}, no avaluable. {cause.motiu}",
                  f"regions[{rid}].mesures.{clau}")


def _source_keys(clau_font: str) -> str:
    return clau_font[len("mesures."):] if clau_font.startswith("mesures.") else clau_font


def apply_qc_effects(
    regions: Sequence[RegionObservation],
    incidencies: Sequence[Mapping[str, Any]],
    capacitats: Mapping[str, bool],
    series: Sequence[SeriesInfo],
) -> list[RegionObservation]:
    """Aplica la taula d'efectes del QC a les regions i en retorna una llista nova.

    Args:
        regions: observacions de R3 (amb ``escales`` ja posades per ``domain.grading``). No es
            modifiquen.
        incidencies: ``QCReport.incidencies`` de R2 (``tipus``, ``abast`` i ``efecte`` obligatoris).
        capacitats: les 7 capacitats ja validades pel builder.
        series: sèries de l'estudi (per saber si falta la seqüència d'una capacitat).

    Returns:
        Les regions en el mateix ordre. Les que no canvien són els mateixos objectes; les altres,
        còpies amb les mesures afectades ``no_avaluable`` (vegeu el docstring del mòdul).

    Raises:
        QCEffectsError: incidència sense ``tipus``/``abast``/``efecte`` o amb un ``tipus`` que no és
            a cap taula.
    """
    regions = list(regions)
    direct = _direct_causes(regions, incidencies, capacitats, series)

    # 1. Canvis directes: només el que és motor1 i avaluable.
    changes: dict[str, dict[str, _Cause]] = {r.id_regio: {} for r in regions}
    for r in regions:
        for camp, cause in direct[r.id_regio].items():
            if _invalidable(_value(r, camp)):
                changes[r.id_regio][camp] = cause
    changed_measures = {rid: {_source_keys(c): cause for c, cause in ch.items() if c.startswith("mesures.")}
                        for rid, ch in changes.items()}

    # 2. Derivats: escales (derivat_de), distribucio i contralateral (parametres.mesura_font).
    for r in regions:
        rid, own = r.id_regio, changed_measures[r.id_regio]
        for clau, v in sorted(r.escales.items()):
            camp = f"escales.{clau}"
            if camp in changes[rid] or not _invalidable(v):
                continue
            font = next((_source_keys(d) for d in v.derivat_de if _source_keys(d) in own), None)
            if font is not None:
                changes[rid][camp] = _derived(rid, font, own[font])
        for bloc in ("distribucio", "contralateral"):
            for clau, m in sorted(getattr(r, bloc).items()):
                camp = f"{bloc}.{clau}"
                if camp in changes[rid] or not _invalidable(m):
                    continue
                font = m.parametres.get("mesura_font")
                if not isinstance(font, str):
                    continue
                font = _source_keys(font)
                fonts = [rid]
                if bloc == "contralateral":
                    parella = m.parametres.get("parella")
                    if isinstance(parella, (list, tuple)):
                        fonts = [str(p) for p in parella]
                for src in fonts:
                    cause = changed_measures.get(src, {}).get(font)
                    if cause is not None:
                        changes[rid][camp] = _derived(src, font, cause)
                        break

    # 3. Regions noves.
    out: list[RegionObservation] = []
    for r in regions:
        ch = changes[r.id_regio]
        if not ch:
            out.append(r)
            continue
        blocs: dict[str, dict[str, Any]] = {}
        for camp, cause in ch.items():
            bloc, _, clau = camp.partition(".")
            nou = blocs.setdefault(bloc, dict(getattr(r, bloc)))
            nou[clau] = _invalidate(nou[clau], cause)
        out.append(dataclasses.replace(r, **blocs))
    return out
