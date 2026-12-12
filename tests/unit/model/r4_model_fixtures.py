"""Constructors de dades sintètiques per als tests de ``muscledecode.model`` (R4).

Tot és fictici i escrit a mà: cap valor ve d'un pacient. Les cites (``li_2015``, ``lawal_2021``)
són els ids curts que fa servir l'exemple de la secció 8.7; aquí només serveixen per comprovar
que cada ``criteri_ref`` es resol a ``referencies[]``.
"""

from __future__ import annotations

import copy
from typing import Any

import numpy as np

from muscledecode.model.types import (
    Estat,
    EvidenciaVisual,
    Geometry,
    Mesura,
    MotiuNoAvaluable,
    MuscleId,
    MuscleMask,
    RegionObservation,
    SequenceClass,
    SignResult,
    ValorEscala,
)
from muscledecode.model.validate import region_field_path, sign_path

SHA = "a" * 64


def geometry() -> Geometry:
    aff = np.diag([1.0, 1.0, 8.4, 1.0])
    return Geometry(affine_ras=aff, spacing_mm=(1.0, 1.0, 8.4), orientacio_original="LPS", patient_position="FFS")


def mask(muscle: MuscleId, etiqueta: int = 19) -> MuscleMask:
    data = np.zeros((4, 8, 8), dtype=bool)
    data[1:3, 2:5, 2:5] = True
    return MuscleMask(
        muscle=muscle, data=data, geometry=geometry(), font="preentrenat", etiqueta_mascara=etiqueta,
        estat="ok", confianca=0.91, dice_plecs=None, revisio_requerida=False, sequencia_base=SequenceClass.T1,
    )


def evidence(rid: str, etiqueta: int | None = 19) -> EvidenciaVisual:
    return EvidenciaVisual(id_regio=rid, tall_index=2, coordenada_ras_mm=(-62.1, -8.4, -318.0), etiqueta_mascara=etiqueta)


def motor1_region(muscul: str = "adductor_major", lat: str = "E", etiqueta: int = 19) -> RegionObservation:
    """Regió del Motor 1 inspirada en l'exemple de la secció 8.7 (T1 + STIR, sense Dixon)."""
    mid = MuscleId("cuixa", muscul, lat, "medial")  # type: ignore[arg-type]
    return RegionObservation(
        muscle=mid,
        segmentacio=mask(mid, etiqueta),
        mesures={
            "fraccio_area_greix_t1": Mesura(
                Estat.AVALUABLE, 48.5, "%", capa="semiquantitativa", sequencia=SequenceClass.T1,
                incertesa=3.1, metode="GMM 2 classes sobre T1 relatiu al greix subcutani del mateix tall",
                criteri_ref=["lawal_2021", "li_2015"], origen="motor1",
            ),
            "pdff": Mesura(
                Estat.NO_AVALUABLE, motiu_codi=MotiuNoAvaluable.SEQUENCIA_ABSENT,
                motiu="No hi ha cap sèrie Dixon; la PDFF no es pot inferir del T1.", origen="motor1",
            ),
        },
        escales={
            "mercuri_intern_0_5": ValorEscala(
                "mercuri_intern_0_5", Estat.AVALUABLE, 3, origen_llindars="publicat",
                derivat_de=["fraccio_area_greix_t1", "n_focus", "focus_max_mm2"], criteri_ref=["li_2015"],
                origen="motor1",
            ),
            "garches_atrofia": ValorEscala(
                "garches_atrofia", Estat.NO_AVALUABLE, motiu_codi=MotiuNoAvaluable.SENSE_NORMA_REFERENCIA,
                motiu="Sense volum esperat pediàtric per a aquesta edat i longitud de fèmur.", origen="motor1",
            ),
        },
        distribucio={},
        contralateral={},
        etiquetes_morfologiques=[],
        localitzacio={"tall_index": 2},
        evidencia_visual=[evidence(mid.id_regio, etiqueta)],
    )


def expert_region(muscul: str = "sartori", lat: str = "D") -> RegionObservation:
    """Regió de la Ruta C: només anotació experta, sense màscara del Motor 1."""
    mid = MuscleId("cuixa", muscul, lat)  # type: ignore[arg-type]
    return RegionObservation(
        muscle=mid,
        segmentacio=None,
        mesures={},
        escales={},
        escales_expert={"mercuri_intern_0_5": ValorEscala("mercuri_intern_0_5", Estat.AVALUABLE, 2, origen="expert")},
        distribucio={},
        contralateral={},
        etiquetes_morfologiques=[],
        localitzacio={},
        evidencia_visual=[evidence(mid.id_regio, None)],
    )


def no_avaluable_entries(regions: list[RegionObservation]) -> list[dict[str, Any]]:
    out = []
    for r in regions:
        for path, v in r.iter_no_avaluable():
            bloc, clau = path.split(".", 1)
            out.append({
                "camp": region_field_path(r.id_regio, bloc, clau),
                "id_regio": r.id_regio,
                "motiu_codi": v.motiu_codi.value,  # type: ignore[union-attr]
                "motiu": v.motiu,
            })
    return out


def fingerprint(regions: list[RegionObservation] | None = None, signes: list[SignResult] | None = None) -> dict[str, Any]:
    """Fingerprint sintètic complet i vàlid."""
    regions = [motor1_region(), expert_region()] if regions is None else regions
    signes = signes or []
    na = no_avaluable_entries(regions)
    for s in signes:
        if s.estat is Estat.NO_AVALUABLE:
            na.append({"camp": sign_path(s.signe), "motiu_codi": s.motiu_codi.value, "motiu": s.motiu})  # type: ignore[union-attr]
    return {
        "estudi": {"id_pseudonim": "SINT-0001", "edat_anys": 9.5},
        "proveniencia": {"config_sha256": SHA, "versions": {"muscledecode": "0.0.0", "numpy": np.__version__}},
        "adquisicio": {"series": [{"series_uid": "sint.1", "sequencia": "T1", "estacio": "cuixa", "gruix_tall_mm": 5.0}]},
        "qc": {"puntuacio_estacio": {"sint.1": 0.9}, "incidencies": [], "error_orientacio": False},
        "capacitats": {"grau_t1": True, "pdff": False, "edema": True, "grau_atrofia": False,
                       "volum": True, "topografia": True, "dti": False},
        "regions": [r.to_dict() for r in regions],
        "agregats": [],
        "signes": [s.to_dict() for s in signes],
        "troballes_atipiques": [],
        "no_avaluable": na,
        "referencies": [
            {"id": "lawal_2021", "cita": "Cita fictícia de prova (id de la secció 8.7)"},
            {"id": "li_2015", "cita": "Cita fictícia de prova (id de la secció 8.7)"},
        ],
    }


def clone(fp: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(fp)
