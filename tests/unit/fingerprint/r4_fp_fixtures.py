"""Dades sintètiques per als tests de ``processing.fingerprint`` (R4).

- ``FakeFused`` i ``FakeQC`` reprodueixen només els camps de la PROPOSTA de la secció 9.2 que
  exposen ``FusedVolume`` i ``QCReport`` de R2 (branca ``r2/fuse-qc``), amb el mateix format.
- Tots els valors són ficticis i escrits a mà.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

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
    SeriesInfo,
    Study,
    ValorEscala,
)

SHA = "0123456789abcdef" * 4
VERSIONS = {"muscledecode": "0.0.0", "numpy": "2.4.1"}
REFS = {"li_2015": "Cita fictícia de prova", "lawal_2021": {"cita": "Cita fictícia de prova"}}

ALL_TRUE = {"grau_t1": True, "pdff": False, "edema": True, "grau_atrofia": False,
            "volum": True, "topografia": True, "dti": False}


@dataclass
class FakeFused:
    estacions: list = field(default_factory=lambda: [("cuixa", "sint.t1.1")])
    buits_mm: list = field(default_factory=list)
    moviment_entre_estacions: bool = False


@dataclass
class FakeQC:
    puntuacio_estacio: dict = field(default_factory=lambda: {"sint.t1.1": 0.95})
    incidencies: list = field(default_factory=list)
    capacitats: dict = field(default_factory=lambda: dict(ALL_TRUE))
    error_orientacio: bool = False
    no_avaluat: list = field(default_factory=lambda: [{"comprovacio": "talls_oblics", "motiu": "pendent"}])


def study() -> Study:
    return Study(id_pseudonim="SINT-0001", edat_anys=9.5, series=[])


def series(*seqs: SequenceClass) -> list[SeriesInfo]:
    seqs = seqs or (SequenceClass.T1, SequenceClass.STIR)
    return [
        SeriesInfo(series_uid=f"sint.{s.value.lower()}.1", descripcio=f"{s.value} sintètica", sequence=s,
                   estacio_estimada="cuixa", n_talls=8, camp_T=1.5, fabricant=None, gruix_tall_mm=5.0,
                   separacio_talls_mm=8.4, rescale=(1.0, 0.0), z_reinicia=False)
        for s in seqs
    ]


def _geometry() -> Geometry:
    return Geometry(affine_ras=np.diag([1.0, 1.0, 8.4, 1.0]), spacing_mm=(1.0, 1.0, 8.4),
                    orientacio_original="RAS", patient_position="FFS")


def mask(mid: MuscleId, etiqueta: int) -> MuscleMask:
    data = np.zeros((2, 4, 4), dtype=bool)
    data[0, 1:3, 1:3] = True
    return MuscleMask(muscle=mid, data=data, geometry=_geometry(), font="preentrenat", etiqueta_mascara=etiqueta,
                      estat="ok", confianca=0.9, dice_plecs=0.85, revisio_requerida=False,
                      sequencia_base=SequenceClass.T1)


def fat(valor: float, incertesa: Optional[float] = 1.0, origen: str = "motor1") -> Mesura:
    return Mesura(Estat.AVALUABLE, valor, "%", capa="semiquantitativa", sequencia=SequenceClass.T1,
                  incertesa=incertesa, criteri_ref=["li_2015"], origen=origen)  # type: ignore[arg-type]


def vol(valor: float, origen: str = "motor1") -> Mesura:
    return Mesura(Estat.AVALUABLE, valor, "cm3", capa="quantitativa", origen=origen)  # type: ignore[arg-type]


def na(codi: MotiuNoAvaluable = MotiuNoAvaluable.SEQUENCIA_ABSENT, motiu: str = "Sense Dixon", origen: str = "motor1") -> Mesura:
    return Mesura(Estat.NO_AVALUABLE, motiu_codi=codi, motiu=motiu, origen=origen)  # type: ignore[arg-type]


def mercuri(valor: int) -> ValorEscala:
    return ValorEscala("mercuri_intern_0_5", Estat.AVALUABLE, valor, origen_llindars="publicat",
                       derivat_de=["fraccio_area_greix_t1"], criteri_ref=["li_2015"], origen="motor1")


def region(muscul: str, lat: str, etiqueta: int, *, compartiment: Optional[str] = None,
           mesures: Optional[dict[str, Mesura]] = None, escales: Optional[dict[str, ValorEscala]] = None) -> RegionObservation:
    mid = MuscleId("cuixa", muscul, lat, compartiment)  # type: ignore[arg-type]
    return RegionObservation(
        muscle=mid, segmentacio=mask(mid, etiqueta),
        mesures=mesures if mesures is not None else {"fraccio_area_greix_t1": fat(20.0), "volum": vol(100.0), "pdff": na()},
        escales=escales if escales is not None else {"mercuri_intern_0_5": mercuri(1)},
        distribucio={}, contralateral={}, etiquetes_morfologiques=[], localitzacio={"tall_index": 1},
        evidencia_visual=[EvidenciaVisual(mid.id_regio, 1, (0.0, 0.0, 0.0), etiqueta)],
    )


def expert_region(muscul: str = "sartori", lat: str = "D", grau: int = 2) -> RegionObservation:
    mid = MuscleId("cuixa", muscul, lat)  # type: ignore[arg-type]
    return RegionObservation(
        muscle=mid, segmentacio=None, mesures={}, escales={},
        escales_expert={"mercuri_intern_0_5": ValorEscala("mercuri_intern_0_5", Estat.AVALUABLE, grau, origen="expert")},
        distribucio={}, contralateral={}, etiquetes_morfologiques=[], localitzacio={},
        evidencia_visual=[EvidenciaVisual(mid.id_regio, 3, (1.0, 2.0, 3.0), None)],
    )


def default_regions() -> list[RegionObservation]:
    return [
        region("gracil", "E", 12, compartiment="medial"),
        region("adductor_major", "E", 11, compartiment="medial",
               mesures={"fraccio_area_greix_t1": fat(40.0), "volum": vol(300.0), "pdff": na()}),
        region("sartori", "D", 10, compartiment="anterior"),
    ]


def build_kwargs(**over: Any) -> dict[str, Any]:
    kw: dict[str, Any] = dict(study=study(), series=series(), fused=FakeFused(), qc=FakeQC(),
                              regions=default_regions(), signes=None, config_sha256=SHA,
                              versions=dict(VERSIONS), referencies=REFS)
    kw.update(over)
    return kw
