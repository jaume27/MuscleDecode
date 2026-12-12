"""JA-15 · Recàlcul complet de C2 sobre una única revisió, sense estat de sessió ni UI."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Mapping

import numpy as np

from muscledecode.model.compartments import (
    COMPARTMENT_REGION_IDS, COMPARTMENT_SCHEMA_VERSION, COMPARTMENTS_THIGH,
    BilateralComparison, CompartmentMeasure, CompartmentProvenance, CompartmentRegionResult,
    CompartmentResult, MeasureCoverage, MeasureState, SliceArea,
)
from muscledecode.model.types import ImageVolume, Mesura
from muscledecode.processing.segmentation import SegmentationResult

from .asymmetry import asimetria_compartiment
from .compartment_fat import LIMITACIO, GreixCompartiment, _talls, greix_t1_compartiments
from .compartments import MorfometriaCompartiment, morfometria_compartiment
from .fat_t1 import MIN_VOXELS_DEFECTE


@dataclass(frozen=True)
class ConfiguracioC2:
    volum_permes: bool
    unions_estimades: tuple[int, ...]
    min_voxels: int = MIN_VOXELS_DEFECTE
    ancorar_greix: bool = True
    variancia_comuna: bool = True


@dataclass(frozen=True)
class ResultatC2:
    """Només c2 és el contracte serialitzable. La resta són evidències locals per a la revisió."""

    c2: CompartmentResult
    morfometria: dict[str, MorfometriaCompartiment]
    greix: dict[str, GreixCompartiment]
    bilateral: dict[str, dict[str, Mesura]]


_METODES = {
    "area_mitjana": ("mm2", "mitjana_talls_valids"),
    "area_maxima": ("mm2", "maxim_talls_valids"),
    "tall_area_maxima": ("tall", "primer_maxim"),
    "volum_interval": ("cm3", "suma_area_per_pas"),
    "greix_t1": ("%", "gmm2"),
}
_REFERENCIES = {"SENSE_FONS", "SENSE_GREIX_SUBCUTANI", "CONTRAST_INVALID"}
_EFECTES = ("area_tall", "area_resum", "volum_interval", "greix_t1", "asimetria")


def _regio(rid: str, versio: int, talls: tuple[int, ...], contorns: tuple[int, ...],
           fora: tuple[int, ...], morfo: MorfometriaCompartiment | None,
           greix: GreixCompartiment | None) -> CompartmentRegionResult:
    sense = tuple(k for k in talls if k not in contorns)
    mesures = {}
    arees = []
    for k in talls:
        valor = morfo.arees_mm2[k] if morfo else None
        motiu = None if valor is not None else ("SENSE_CONTORN" if k in sense else "EXCLUSIO_QC")
        arees.append(SliceArea(k, valor, motiu))

    for nom, (unitat, metode) in _METODES.items():
        font = None
        valids, refs, qc = (), (), ()
        if morfo is not None and greix is not None:
            if nom == "greix_t1":
                font = greix.fraccio_area_greix_t1
                valids = greix.talls_valids
                refs = tuple(k for k in contorns if greix.omissions.get(k) in _REFERENCIES)
                qc = tuple(k for k in contorns if greix.omissions.get(k) in ("EXCLUSIO_QC", "VALORS_NO_FINITS"))
            else:
                font = {"area_mitjana": morfo.area_mitjana, "area_maxima": morfo.area_maxima,
                        "tall_area_maxima": morfo.area_maxima, "volum_interval": morfo.volum}[nom]
                valids = morfo.talls_valids
                qc = tuple(k for k in contorns if k not in valids)
        cobertura = MeasureCoverage(fora, sense, qc, refs)
        if font is not None and font.valor is not None:
            valor = morfo.tall_max if nom == "tall_area_maxima" else font.valor
            mesura = CompartmentMeasure(MeasureState.AVALUABLE, valor, unitat, metode, valids,
                                        cobertura=cobertura)
        else:
            if not contorns:
                motiu, detall = "SENSE_CONTORN", "Cap contorn vàlid a l'interval seleccionat."
            elif refs and len(refs) == len(contorns):
                motiu, detall = "SENSE_REFERENCIES", "Sense referències T1 vàlides."
            elif (nom == "volum_interval" and sense and not qc and font.parametres["volum_permes"]
                  and not font.parametres["unions_estimades"]):
                motiu, detall = "SENSE_CONTORN", "Interval incomplet per manca de contorn."
            elif nom == "greix_t1" and all(greix.omissions.get(k) == "VALORS_NO_FINITS" for k in contorns):
                motiu, detall = "VALORS_NO_FINITS", "Cap vòxel amb senyal finit."
            elif qc and len(qc) == len(contorns):
                motiu, detall = "EXCLUSIO_QC", "Sense dades aptes després del control de qualitat."
            else:
                motiu, detall = font.motiu_codi.value, font.motiu
            mesura = CompartmentMeasure(MeasureState.NO_AVALUABLE, None, unitat, metode, valids,
                                        motiu, cobertura, detall)
        mesures[nom] = mesura
    return CompartmentRegionResult(rid, versio, talls, contorns, mesures, tuple(arees))


def _comparacions(nom: str, bloc: dict[str, Mesura]) -> list[BilateralComparison]:
    parella = []
    for clau, font, unitat, metode in (
        ("index_asimetria_volum", "volum_interval", "%", "diferencia_relativa_mitjana"),
        ("delta_greix_pp", "greix_t1", "pp", "diferencia_punts_percentuals"),
    ):
        m = bloc[clau]
        parella.append(BilateralComparison(
            nom, font, MeasureState(m.estat.value), m.valor, unitat, metode,
            tuple(m.parametres["talls_emprats"]), m.motiu_codi.value if m.motiu_codi else None, m.motiu))
    return parella


def calcula_c2(
    t1: ImageVolume, segmentacio: SegmentationResult, *, interval: tuple[int, int],
    versio_contorns: int, config: ConfiguracioC2, exclusions_qc: Mapping[str, np.ndarray],
    exclusions_per_regio: Mapping[str, Mapping[int, str]] | None = None,
    efectes_qc: Mapping[str, Mapping[str, dict]] | None = None,
    transformacions: tuple[str, ...] = (),
) -> ResultatC2:
    """Calcula o recalcula l'interval inclusiu en índexs del T1 complet.

    Les exclusions per regió afecten àrea i greix. Les màscares de senyal
    afecten les referències i el greix. Cal renovar el QC després d'editar.
    El resultat anterior no és una entrada, ni tan sols si canvia un sol tall.
    """
    if isinstance(versio_contorns, bool) or not isinstance(versio_contorns, int) or versio_contorns < 0:
        raise ValueError("versió de contorns invàlida")
    if getattr(segmentacio, "versio", versio_contorns) != versio_contorns:
        raise ValueError("la versió no correspon als contorns actuals")
    if not isinstance(interval, tuple) or len(interval) != 2:
        raise ValueError("cal un interval inclusiu de dos índexs")
    if not isinstance(config.volum_permes, bool):
        raise TypeError("volum_permes ha de ser booleà")
    nz = t1.data.shape[0]
    talls = tuple(_talls(interval, nz))
    primer, ultim = talls[0], talls[-1]
    masks = segmentacio.masks
    locals_qc = exclusions_per_regio if exclusions_per_regio is not None else {}
    if set(masks) - set(COMPARTMENT_REGION_IDS) or set(locals_qc) - set(masks):
        raise ValueError("identificador de compartiment desconegut")
    omissions = getattr(segmentacio, "omissions", {})
    avisos = [LIMITACIO]
    qc_parelles = {} if efectes_qc is not None else None
    if efectes_qc is None:
        avisos.append("Sense matriu regional de QC. Només s'apliquen les exclusions explícites.")
    per_area, per_greix, permet = {}, {}, {}
    for rid in sorted(masks):
        exclosos = dict(locals_qc.get(rid, {}))
        for k, motiu in exclosos.items():
            _talls((k, k), nz)
            if not isinstance(motiu, str) or not motiu.strip():
                raise ValueError("cal un motiu d'exclusió")
        bloquejos = set()
        if efectes_qc is not None:
            files = efectes_qc.get(rid, {})
            for nom in _EFECTES:
                efecte = files.get(nom, {}).get("efecte")
                if efecte not in ("cap", "revisar", "parcial", "bloqueja"):
                    raise ValueError(f"QC incomplet a {rid} per a {nom}")
                if efecte != "cap":
                    avisos.append(f"{rid} · {nom} · {efecte}")
                if (efecte == "parcial" and "truncament" in files[nom].get("incidencies", ())
                        and not any(k in exclosos for k in talls)):
                    # La fila resumida de PO-12 no identifica els talls truncats.
                    bloquejos.add(nom)
                    avisos.append(f"{rid} · {nom} · truncament sense talls localitzats")
                if efecte == "bloqueja":
                    bloquejos.add(nom)
            qc_parelles[rid] = files["asimetria"]
        permet[rid] = config.volum_permes and "volum_interval" not in bloquejos
        per_area[rid] = {**omissions.get(rid, {}), **exclosos}
        per_greix[rid] = dict.fromkeys(exclosos, "EXCLUSIO_QC")
        if bloquejos & {"area_tall", "area_resum"}:
            per_area[rid].update(dict.fromkeys(talls, "EXCLUSIO_QC"))
        if "greix_t1" in bloquejos:
            per_greix[rid].update(dict.fromkeys(talls, "EXCLUSIO_QC"))

    greix = greix_t1_compartiments(
        t1, segmentacio, interval=interval, exclusions_qc=exclusions_qc, exclusions_per_regio=per_greix,
        min_voxels=config.min_voxels, ancorar_greix=config.ancorar_greix, variancia_comuna=config.variancia_comuna)
    morfo, regions = {}, []
    for rid in COMPARTMENT_REGION_IDS:
        contorns, fora = (), ()
        if rid in masks:
            mask = masks[rid]
            morfo[rid] = morfometria_compartiment(
                mask, primer, ultim, volum_permes=permet[rid], unions_estimades=config.unions_estimades,
                exclusions_qc=per_area[rid])
            if mask.estat == "ok":
                presents = [int(k) for k in np.flatnonzero(mask.data.any(axis=(1, 2)))
                            if k not in omissions.get(rid, {})]
                contorns = tuple(k for k in presents if primer <= k <= ultim)
                fora = tuple(k for k in presents if k < primer or k > ultim)
        regions.append(_regio(rid, versio_contorns, talls, contorns, fora, morfo.get(rid), greix.get(rid)))

    bilateral = {nom: asimetria_compartiment(nom, morfo, greix, qc_asimetria=qc_parelles)
                 for nom in COMPARTMENTS_THIGH}
    comparacions = tuple(c for nom, bloc in bilateral.items() for c in _comparacions(nom, bloc))
    configuracio = json.dumps(asdict(config), sort_keys=True, allow_nan=False, separators=(",", ":"))
    prov = CompartmentProvenance(
        hashlib.sha256(configuracio.encode()).hexdigest(),
        {"contracte_compartiments": COMPARTMENT_SCHEMA_VERSION, "quantificacio": "ja15.1"},
        font_volum="T1", transformacions=transformacions, avisos=tuple(avisos))
    return ResultatC2(CompartmentResult(prov, tuple(regions), comparacions), morfo, greix, bilateral)
