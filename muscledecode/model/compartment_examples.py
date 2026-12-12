"""Exemples sintètics del contracte C2 per compartiments (JR-10), per a Joan (JO-13) i Jaume (JA-15).

Tots els valors són **inventats** per provar el format: no surten de cap pacient ni tenen cap
significat clínic. Les xifres derivades es calculen a partir de les àrees per tall amb les
fórmules de JA-12 i JA-14, perquè l'exemple sigui coherent:

- ``area_mitjana`` = mitjana aritmètica de les àrees dels talls vàlids (mm²);
- ``area_maxima`` i ``tall_area_maxima`` = màxim i índex del primer màxim;
- ``volum_interval`` = ``suma(àrea_mm² × pas_mm) / 1000`` (cm³), només si els talls vàlids són
  continus (sense criteri per unir trams, el total es bloqueja);
- comparació de volum ``100 × (D − E) / ((D + E) / 2)`` (%) i de greix ``D − E`` (punts percentuals).

Interval: talls 4–9 del visor = índexs 3–8 (convenció 1 i prova de C1). Pas sintètic 5 mm.

Els fitxers ``schema/exemple_compartiments_*.json`` són exactament ``to_dict()`` d'aquests
constructors (un test ho comprova); no s'escriuen mai en temps d'execució.
"""

from __future__ import annotations

import hashlib
from typing import Mapping, Optional

from .compartments import (
    COMPARTMENTS_THIGH,
    AbsenceReason,
    BilateralComparison,
    CompartmentMeasure,
    CompartmentProvenance,
    CompartmentRegionResult,
    CompartmentResult,
    MeasureCoverage,
    MeasureState,
    SliceArea,
    compartment_id,
)

__all__ = ["SELECTED_SLICES", "STEP_MM", "example_six_regions", "example_one_side", "EXAMPLES"]

SELECTED_SLICES: tuple[int, ...] = (3, 4, 5, 6, 7, 8)
STEP_MM = 5.0
_AVIS = "Exemple sintètic: valors inventats per provar el format, sense significat clínic."

# Àrees sintètiques per tall (mm²), índex 3 → 8. ``None`` = sense contorn en aquell tall.
_AREAS: Mapping[str, tuple[Optional[float], ...]] = {
    "cuixa.compartiment_anterior.D": (3800.0, 4100.0, 4300.0, 4300.0, 4000.0, 3600.0),
    "cuixa.compartiment_anterior.E": (3700.0, 3900.0, 4200.0, 4150.0, 3900.0, 3500.0),
    "cuixa.compartiment_medial.D": (2100.0, 2250.0, 2300.0, 2200.0, 2050.0, 1900.0),
    "cuixa.compartiment_medial.E": (2000.0, 2150.0, None, 2100.0, 1950.0, 1800.0),
    "cuixa.compartiment_posterior.D": (2900.0, 3050.0, 3100.0, 3000.0, 2800.0, 2600.0),
    "cuixa.compartiment_posterior.E": (2850.0, 3000.0, 3050.0, 2950.0, 2750.0, 2550.0),
}
# Greix T1 sintètic (%). El 0,0 és un zero mesurat (fantoma sense greix) i es conserva.
_FAT: Mapping[str, float] = {
    "cuixa.compartiment_anterior.D": 12.5,
    "cuixa.compartiment_anterior.E": 10.0,
    "cuixa.compartiment_medial.D": 18.0,
    "cuixa.compartiment_posterior.D": 0.0,
    "cuixa.compartiment_posterior.E": 4.5,
}


def _provenance() -> CompartmentProvenance:
    return CompartmentProvenance(
        hash_configuracio=hashlib.sha256(b"muscledecode-jr10-exemple-sintetic").hexdigest(),
        versions={"muscledecode": "0.1.0", "contracte_compartiments": "0.1.0", "segmentacio": "po5-sintetic"},
        font_volum="n4_T1",
        transformacions=("fusio_estacions", "n4", "seleccio_interval_3_8"),
        avisos=(_AVIS,),
    )


def _contiguous(slices: tuple[int, ...]) -> bool:
    return all(b == a + 1 for a, b in zip(slices, slices[1:]))


def _region(rid: str, areas: tuple[Optional[float], ...], fat: Optional[float], *,
            fat_reason: Optional[AbsenceReason] = None, versio: int = 1) -> CompartmentRegionResult:
    """Regió a partir de les àrees per tall; el greix és ``fat`` (%), o absent amb ``fat_reason``."""
    sel = SELECTED_SLICES
    valid = tuple(t for t, a in zip(sel, areas) if a is not None)
    no_contour = tuple(t for t in sel if t not in valid)
    per_slice = tuple(SliceArea(t, a, None if a is not None else AbsenceReason.SENSE_CONTORN.value)
                      for t, a in zip(sel, areas))
    cov = MeasureCoverage(sense_contorn=no_contour)
    mesures: dict[str, CompartmentMeasure] = {}
    if not valid:
        def absent(unit: str, method: str) -> CompartmentMeasure:
            return CompartmentMeasure(MeasureState.NO_AVALUABLE, None, unit, method, (),
                                      AbsenceReason.SENSE_CONTORN.value, cov,
                                      "Cap tall de l'interval té contorn d'aquest costat.")
        mesures = {"area_mitjana": absent("mm2", "mitjana_talls_valids"),
                   "area_maxima": absent("mm2", "maxim_talls_valids"),
                   "tall_area_maxima": absent("tall", "primer_maxim"),
                   "volum_interval": absent("cm3", "suma_area_per_pas"),
                   "greix_t1": absent("%", "gmm2")}
    else:
        vals = [a for a in areas if a is not None]
        amax = max(vals)
        mesures["area_mitjana"] = CompartmentMeasure(MeasureState.AVALUABLE, round(sum(vals) / len(vals), 4),
                                                     "mm2", "mitjana_talls_valids", valid, None, cov)
        mesures["area_maxima"] = CompartmentMeasure(MeasureState.AVALUABLE, amax, "mm2", "maxim_talls_valids",
                                                    valid, None, cov)
        mesures["tall_area_maxima"] = CompartmentMeasure(MeasureState.AVALUABLE, valid[vals.index(amax)], "tall",
                                                         "primer_maxim", valid, None, cov)
        if _contiguous(valid) and not no_contour:
            mesures["volum_interval"] = CompartmentMeasure(
                MeasureState.AVALUABLE, round(sum(vals) * STEP_MM / 1000.0, 4), "cm3", "suma_area_per_pas",
                valid, None, cov)
        else:
            mesures["volum_interval"] = CompartmentMeasure(
                MeasureState.NO_AVALUABLE, None, "cm3", "suma_area_per_pas", valid,
                AbsenceReason.SENSE_CONTORN.value, cov,
                f"Talls sense contorn {list(no_contour)}: sense criteri per unir trams, el volum continu es bloqueja.")
        if fat is not None:
            mesures["greix_t1"] = CompartmentMeasure(MeasureState.AVALUABLE, fat, "%", "gmm2", valid, None, cov)
        elif fat_reason is AbsenceReason.PENDENT:
            mesures["greix_t1"] = CompartmentMeasure(MeasureState.PENDENT, None, "%", "gmm2", (),
                                                     AbsenceReason.PENDENT.value)
        else:
            # Sense referència de fons (l'exemple C2 del pla deia «SENSE_FONS»): SENSE_REFERENCIES.
            mesures["greix_t1"] = CompartmentMeasure(
                MeasureState.NO_AVALUABLE, None, "%", "gmm2", (), AbsenceReason.SENSE_REFERENCIES.value,
                MeasureCoverage(sense_contorn=no_contour,
                                sense_referencies=tuple(t for t in sel if t not in no_contour)),
                "Falta la referència de fons a la mateixa graella.")
    return CompartmentRegionResult(rid, versio, sel, valid, mesures, per_slice)


def _comparisons(regions: Mapping[str, CompartmentRegionResult]) -> tuple[BilateralComparison, ...]:
    out = []
    for comp in COMPARTMENTS_THIGH:
        d, e = regions[compartment_id(comp, "D")], regions[compartment_id(comp, "E")]
        for name, unit, method in (("volum_interval", "%", "diferencia_relativa_mitjana"),
                                   ("greix_t1", "pp", "diferencia_punts_percentuals")):
            md, me = d.mesures[name], e.mesures[name]
            common = tuple(t for t in md.talls_valids if t in me.talls_valids)
            if md.estat is MeasureState.AVALUABLE and me.estat is MeasureState.AVALUABLE and common:
                dv, ev = float(md.valor), float(me.valor)  # type: ignore[arg-type]
                valor = round(100.0 * (dv - ev) / ((dv + ev) / 2.0), 4) if unit == "%" else round(dv - ev, 4)
                out.append(BilateralComparison(comp, name, MeasureState.AVALUABLE, valor, unit, method, common))
            elif MeasureState.PENDENT in (md.estat, me.estat):
                out.append(BilateralComparison(comp, name, MeasureState.PENDENT, None, unit, method, (),
                                               AbsenceReason.PENDENT.value))
            else:
                bad = md if md.estat is not MeasureState.AVALUABLE else me
                side = "D" if bad is md else "E"
                out.append(BilateralComparison(comp, name, MeasureState.NO_AVALUABLE, None, unit, method, (),
                                               bad.motiu, f"La mesura no és avaluable al costat {side}."))
    return tuple(out)


def example_six_regions() -> CompartmentResult:
    """Sis regions; ``cuixa.compartiment_medial.E`` és incompleta.

    A la regió medial E falta el contorn del tall 5: les àrees es calculen amb 5 talls, el volum
    continu queda ``no_avaluable`` i el greix T1, sense referència de fons. ``posterior.D`` té un
    greix mesurat de 0,0 % (zero conservat). La comparació medial del greix queda no avaluable.
    """
    regs = {rid: _region(rid, _AREAS[rid], _FAT.get(rid),
                         fat_reason=AbsenceReason.SENSE_REFERENCIES if rid not in _FAT else None,
                         versio=2 if rid == "cuixa.compartiment_medial.E" else 1)
            for rid in _AREAS}
    return CompartmentResult(_provenance(), tuple(regs.values()), _comparisons(regs))


def example_one_side() -> CompartmentResult:
    """Només el costat dret és avaluable: el costat E no té cap contorn a l'interval.

    Les tres regions E hi són, amb totes les mesures ``no_avaluable`` (``SENSE_CONTORN``) i
    cobertura explícita. Les comparacions D/E es bloquegen amb el motiu. El greix T1 de la dreta
    és ``pendent`` al compartiment posterior.
    """
    regs: dict[str, CompartmentRegionResult] = {}
    for rid, areas in _AREAS.items():
        if rid.endswith(".E"):
            regs[rid] = _region(rid, (None,) * len(SELECTED_SLICES), None)
        else:
            fat = _FAT.get(rid) if rid != "cuixa.compartiment_posterior.D" else None
            regs[rid] = _region(rid, areas, fat, fat_reason=AbsenceReason.PENDENT if fat is None else None)
    return CompartmentResult(_provenance(), tuple(regs.values()), _comparisons(regs))


EXAMPLES = {"sis_regions": example_six_regions, "un_costat": example_one_side}
"""Nom de l'exemple → constructor (mateixos noms que ``validate_compartments.EXAMPLE_NAMES``)."""
