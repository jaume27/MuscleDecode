"""Informe estructurat a partir del fingerprint i de les troballes revisades (secció 9.4, §10.6).

``build_report(fp, findings)`` falla en tancat:

- el fingerprint ha de passar ``validate_fingerprint`` (si no, no hi ha informe);
- **D16**: cap troballa pot ser ``proposada`` ni ``corregida`` (``ReportNotReadyError``): una
  troballa ``corregida`` espera el recàlcul (D14) i el fingerprint encara té el valor antic;
- les troballes revisades han de ser **exactament** les que el fingerprint actual proposa
  (``findings_from_fingerprint``): una que falta no s'ha revisat i una que sobra és d'un fingerprint
  anterior. Totes dues donen ``ReportNotReadyError``; mai s'ometen en silenci;
- **JR-12**: una troballa revisada amb el mateix ``id`` però una frase o una evidència diferents de
  les que el fingerprint actual proposa és d'un càlcul anterior: ``ReportNotReadyError``;
- **JR-12**: si es donen ``records`` (``DecisionRecord`` de la màquina d'estats), cada troballa
  decidida n'ha de tenir un amb el mateix estat i la mateixa versió calculada
  (``finding_version``) que ara; si no, la decisió és desfasada i ``ReportNotReadyError``;
- l'informe resultant ha de complir el contracte (``check_report``).

Ordre del contracte [PS 4.3]: primer ``capacitats`` i ``qc`` (tècnica i limitacions), després les
troballes, els patrons i totes les limitacions. Les troballes ``rebutjada`` no surten; les
``no_avaluable`` van a limitacions. Després d'una correcció i del recàlcul, la troballa torna a
``proposada`` i el metge l'accepta amb el valor nou; la correcció queda a l'auditoria.

Les frases es **regeneren** des del fingerprint (no es copia ``Finding.afirmacio``), excepte les
del Motor 2, que no tenen camp al fingerprint. Sortida idèntica per a la mateixa entrada.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping, Optional

from muscledecode.domain.review.versioning import DecisionRecord
from muscledecode.model.types import Finding
from muscledecode.model.validate import validate_fingerprint

from . import phrasing as ph
from .contract import CAMP_PLANTILLA, MOTOR2_CAMP, SECTIONS, Report, ReportContractError, ReportSentence, check_report, resolve_camp
from .findings import atypical_id, evidence_of, findings_from_fingerprint
from .templates_io import template_exists
from .versioning import finding_version

__all__ = ["build_report", "ReportNotReadyError", "CAPABILITY_NAMES"]

CAPABILITY_NAMES = ph.CAPABILITY_NAMES


class ReportNotReadyError(ValueError):
    """La revisió no està completa (pendents, correccions sense recalcular o troballes desfasades)."""


def _S(text: str, camp: str, tipus: str, id_regio: Optional[str] = None, evidencia=(), finding_id=None) -> ReportSentence:
    return ReportSentence(text=text, id_regio=id_regio, camp=camp, evidencia=tuple(evidencia), tipus=tipus,  # type: ignore[arg-type]
                          finding_id=finding_id)


def _tecnica(fp: Mapping[str, Any]) -> list[ReportSentence]:
    out: list[ReportSentence] = []
    ruta = fp["proveniencia"].get("ruta")
    if ruta == "C":
        out.append(_S("Informe a partir d'anotacions expertes, sense processament automàtic del Motor 1.",
                      "proveniencia.ruta", "tecnica"))
    else:
        out.append(_S("Anàlisi automàtica de la RM (Motor 1) revisada pel metge.", "proveniencia.ruta", "tecnica"))
    if fp["estudi"].get("camp_T") is not None:
        out.append(_S(f"Camp magnètic de {ph.fmt_value(fp['estudi']['camp_T'], 'T')}.", "estudi.camp_T", "tecnica"))
    for i, s in enumerate(fp["adquisicio"].get("series", [])):
        txt = f"Sèrie {s['sequencia']}"
        if s.get("estacio"):
            txt += f" de {s['estacio']}"
        if s.get("n_talls") is not None:
            txt += f": {s['n_talls']} talls"
            if s.get("gruix_tall_mm") is not None:
                txt += f" de {ph.fmt_value(s['gruix_tall_mm'], 'mm')}"
        out.append(_S(txt + ".", f"adquisicio.series[{i}]", "tecnica"))
    caps = [CAPABILITY_NAMES.get(k, f"«{k}»") for k, v in fp["capacitats"].items() if v is True]
    if caps:
        out.append(_S("Capacitats disponibles en aquest estudi: " + ", ".join(caps) + ".", "capacitats", "tecnica"))
    out.append(_S(f"Versió de l'esquema del fingerprint: {fp['proveniencia'].get('esquema')}.", "proveniencia.esquema", "tecnica"))
    return out


def _qc_and_capacity_limits(fp: Mapping[str, Any]) -> list[ReportSentence]:
    out: list[ReportSentence] = []
    covered = {x["camp"] for x in fp.get("no_avaluable", [])}
    for k, v in fp["capacitats"].items():
        if v is False and f"capacitats.{k}" not in covered:
            out.append(_S(f"Capacitat «{CAPABILITY_NAMES.get(k, k)}» no disponible en aquest estudi.", f"capacitats.{k}", "limitacio"))
    qc = fp.get("qc", {})
    for i, inc in enumerate(qc.get("incidencies", [])):
        txt = f"Incidència de qualitat «{inc.get('tipus')}»"
        if inc.get("abast"):
            txt += f" (abast: {inc['abast']})"
        if inc.get("efecte"):
            txt += f": {ph.humanize_keys(str(inc['efecte']))}"
        out.append(_S(txt.rstrip(".") + ".", f"qc.incidencies[{i}]", "limitacio"))
    for i, na in enumerate(qc.get("no_avaluat", [])):
        txt = f"Comprovació de qualitat no feta: {na.get('comprovacio')}"
        if na.get("motiu"):
            txt += f" ({na['motiu']})"
        out.append(_S(txt + ".", f"qc.no_avaluat[{i}]", "limitacio"))
    return out


def _region_sentence(fp, f: Finding, regions) -> tuple[ReportSentence, list[ReportSentence]]:
    """Frase d'un camp de regió i les limitacions que en depenen (calibratge local, referència adulta)."""
    camp = f.camps_suport[0]
    _, rid, rest = ph.parse_camp(camp)  # type: ignore[misc]
    bloc, clau = rest.split(".", 1)  # type: ignore[union-attr]
    entry = resolve_camp(fp, camp)
    if entry.get("estat") != "avaluable":
        raise ReportContractError([f"{f.id}: el camp {camp} ja no és avaluable; cal regenerar la troballa"])
    ev = evidence_of(regions[rid])
    deps: list[ReportSentence] = []
    if bloc in ("escales", "escales_expert"):
        text = ph.scale_sentence(rid, bloc, clau, entry)
        tipus = "observacio"
        desc = ph.describe_camp(camp)
        if entry.get("origen_llindars") == "calibrat_localment":
            deps.append(_S(f"{desc[:1].upper() + desc[1:]}: els llindars s'han calibrat localment, no surten d'un article.",
                           f"{camp}.origen_llindars", "limitacio", rid, ev, f.id))
        if entry.get("referencia_adulta") is True:
            deps.append(_S(f"{desc[:1].upper() + desc[1:]}: el criteri de referència és d'adults i pot no ser aplicable en edat pediàtrica.",
                           f"{camp}.referencia_adulta", "limitacio", rid, ev, f.id))
    else:
        text = ph.measure_sentence(rid, clau, entry)
        tipus = "mesura"
    return _S(text, camp, tipus, rid, ev, f.id), deps


_DECIDED = ("acceptada", "rebutjada", "no_avaluable")


def _check_current(fp: Mapping[str, Any], findings: list[Finding], current: Mapping[str, Finding],
                   records: Optional[Mapping[str, DecisionRecord]], extra: Optional[Mapping[str, Any]]) -> None:
    """JR-12: cap decisió presa sobre un contingut diferent de l'actual (``ReportNotReadyError``)."""
    stale = sorted(f.id for f in findings if f.id in current
                   and (f.afirmacio != current[f.id].afirmacio or list(f.evidencia) != list(current[f.id].evidencia)))
    if stale:
        raise ReportNotReadyError(f"el contingut ha canviat: troballes amb el mateix identificador però un resultat diferent de l'actual "
                                  f"(cal tornar-les a revisar): {stale}")
    if records is None:
        return
    bad = []
    for f in findings:
        if f.estat not in _DECIDED:
            continue
        r = records.get(f.id)
        if not isinstance(r, DecisionRecord) or r.estat != f.estat or r.versio != finding_version(fp, f, extra):
            bad.append(f.id)
    if bad:
        raise ReportNotReadyError(f"decisions desfasades o sense versió registrada (cal tornar-les a revisar): {sorted(bad)}")


def build_report(fp: dict, findings: Iterable[Finding], template: str = "informe.j2", *,
                 records: Optional[Mapping[str, DecisionRecord]] = None,
                 extra: Optional[Mapping[str, Any]] = None) -> Report:
    """Construeix l'informe. Llança excepció (i no hi ha informe) si alguna regla falla.

    Args:
        fp: fingerprint; es valida.
        findings: troballes revisades (totes les que proposa ``fp`` i, si n'hi ha, les del Motor 2).
        template: plantilla del paquet.
        records: registres de decisió (``ReviewStateMachine.records``). Si es donen, es comprova
            que cap decisió sigui desfasada (JR-12). ``None`` manté el comportament de JR-4.
        extra: el mateix ``extra`` que s'ha fet servir a ``version_fn`` (p. ex. versió de contorns).

    Raises:
        ReportNotReadyError: pendents, correccions sense recalcular, troballes que falten o sobren,
            o decisions d'un resultat anterior.
        ReportContractError, FingerprintValidationError: contracte o fingerprint invàlids.
    """
    validate_fingerprint(fp)
    if not template_exists(template):
        raise ValueError(f"plantilla desconeguda: {template!r}")
    findings = list(findings)
    if not all(isinstance(f, Finding) for f in findings):
        raise TypeError("findings ha de contenir Finding")
    dup = [k for k, n in Counter(f.id for f in findings).items() if n > 1]
    if dup:
        raise ValueError(f"troballes repetides: {sorted(dup)}")
    pend = sorted(f.id for f in findings if f.estat == "proposada")
    if pend:
        raise ReportNotReadyError(f"hi ha {len(pend)} troballes pendents de revisió: {pend}")
    corr = sorted(f.id for f in findings if f.estat == "corregida")
    if corr:
        raise ReportNotReadyError(f"hi ha {len(corr)} correccions sense recalcular (D14): {corr}")
    current = {f.id: f for f in findings_from_fingerprint(fp)}
    expected = set(current)
    given = {f.id for f in findings if not MOTOR2_CAMP.match(f.camps_suport[0])}
    if expected - given:
        raise ReportNotReadyError(f"troballes del fingerprint sense revisar: {sorted(expected - given)}")
    if given - expected:
        raise ReportNotReadyError(f"troballes que el fingerprint actual ja no proposa (cal tornar-les a generar): "
                                  f"{sorted(given - expected)}")
    _check_current(fp, findings, current, records, extra)
    # Camí actual de cada troballa atípica (la posició a la llista pot haver canviat).
    atypical_camp = {atypical_id(t): f"troballes_atipiques[{i}]" for i, t in enumerate(fp.get("troballes_atipiques") or [])}

    def camp_of(f: Finding) -> str:
        return atypical_camp.get(f.id, f.camps_suport[0])

    errors = []
    for f in findings:
        if not MOTOR2_CAMP.match(f.camps_suport[0]) and f.id not in atypical_camp:
            try:
                resolve_camp(fp, f.camps_suport[0])
            except KeyError:
                errors.append(f"{f.id}: el camp {f.camps_suport[0]!r} no existeix al fingerprint")
    if errors:
        raise ReportContractError(errors)

    regions = {r["id_regio"]: r for r in fp["regions"]}
    order = {rid: i for i, rid in enumerate(regions)}

    def key(f: Finding):
        return (order.get(f.id_regio, len(order)) if f.id_regio else len(order), f.id)

    shown = sorted((f for f in findings if f.estat == "acceptada"), key=key)
    marked_na = sorted((f for f in findings if f.estat == "no_avaluable"), key=key)

    troballes: list[ReportSentence] = []
    context: list[ReportSentence] = []
    hipotesis: list[ReportSentence] = []
    deps: list[ReportSentence] = []
    for f in shown:
        camp = camp_of(f)
        if camp.startswith("regions["):
            s, d = _region_sentence(fp, f, regions)
            troballes.append(s)
            deps.extend(d)
        elif camp.startswith("troballes_atipiques["):
            t = resolve_camp(fp, camp)
            ev = evidence_of(regions[f.id_regio]) if f.id_regio in regions else []
            troballes.append(_S(ph.atypical_sentence(t), camp, "observacio", f.id_regio, ev, f.id))
        elif camp.startswith("signes["):
            context.append(_S(ph.sign_sentence(resolve_camp(fp, camp)), camp, "context", None, (), f.id))
        elif MOTOR2_CAMP.match(camp):
            hipotesis.append(_S(f.afirmacio, camp, "hipotesi", None, (), f.id))
        else:
            raise ReportContractError([f"{f.id}: camp {camp!r} sense secció a l'informe"])
    if not troballes:
        troballes.append(_S("No hi ha cap troballa acceptada a la revisió.", CAMP_PLANTILLA, "observacio"))

    scored = bool(hipotesis)
    hipotesis.extend(_S(f"Hipòtesi {f.camps_suport[0][7:-1]}: marcada com a no avaluable a la revisió.",
                        f.camps_suport[0], "hipotesi", None, (), f.id)
                     for f in marked_na if MOTOR2_CAMP.match(f.camps_suport[0]))
    patrons = context + hipotesis
    if scored:
        patrons.append(_S("Les compatibilitats són un rànquing exploratori i no una probabilitat diagnòstica.",
                          CAMP_PLANTILLA, "context"))
    if not patrons:
        patrons.append(_S("Cap patró revisat no és prou informatiu en aquest estudi.", CAMP_PLANTILLA, "context"))
    patrons.append(_S("El catàleg de signes i patrons és incomplet: l'absència de concordança no exclou cap malaltia.",
                      CAMP_PLANTILLA, "context"))

    limitacions = _qc_and_capacity_limits(fp)
    for i, item in enumerate(fp.get("no_avaluable", [])):
        rid = item.get("id_regio")
        ev = evidence_of(regions[rid]) if rid in regions else []
        limitacions.append(_S(ph.not_evaluable_sentence(item), f"no_avaluable[{i}]", "limitacio", rid, ev))
    limitacions.extend(deps)
    for f in marked_na:
        camp = camp_of(f)
        if MOTOR2_CAMP.match(camp):
            continue  # ja és a «patrons»
        desc = ph.describe_camp(camp)
        ev = evidence_of(regions[f.id_regio]) if f.id_regio in regions else []
        limitacions.append(_S(f"{desc[:1].upper() + desc[1:]}: marcat com a no avaluable a la revisió.", camp, "limitacio",
                              f.id_regio, ev, f.id))
    if fp["proveniencia"].get("ruta") != "C" and any("fraccio_area_greix_t1" in s.camp for s in troballes):
        limitacions.append(_S("La proporció de l'àrea muscular amb senyal de greix en T1 és semiquantitativa i no equival a la PDFF.",
                              CAMP_PLANTILLA, "limitacio"))

    referencies = [_S(r["cita"], f"referencies[{r['id']}]", "referencia") for r in fp.get("referencies", [])]

    seccions = {"tecnica": tuple(_tecnica(fp)), "troballes": tuple(troballes), "patrons": tuple(patrons),
                "limitacions": tuple(limitacions), "referencies": tuple(referencies)}
    assert tuple(seccions) == SECTIONS
    capcalera = {"id_pseudonim": str(fp["estudi"].get("id_pseudonim", "")), "ruta": str(fp["proveniencia"].get("ruta", "")),
                 "esquema": str(fp["proveniencia"].get("esquema", "")),
                 "config_sha256": str(fp["proveniencia"].get("config_sha256", ""))[:12]}
    report = Report(seccions=seccions, capcalera=capcalera, plantilla=template)
    check_report(report, fp)
    return report
