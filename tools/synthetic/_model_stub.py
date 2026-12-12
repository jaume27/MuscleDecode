"""Còpia PROVISIONAL dels tipus de `muscledecode.model` (secció 8 del document mestre).

Existeix només perquè R3 pugui treballar abans que la branca `r4/model-types` (Jordi)
arribi a `main`. Ningú l'ha d'importar directament: tothom passa per `tools/synthetic/tipus.py`,
que agafa `muscledecode.model.types` quan existeixi. Llavors aquest fitxer s'ha d'esborrar.

No hi afegiu camps nous: qualsevol canvi de contracte va a `r4/model-…`.
Conté una còpia literal dels tipus de les seccions 8.1, 8.2, 8.3 i 8.4 (Mesura) que fa servir R3.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal, Optional

import numpy as np

Lateralitat = Literal["D", "E"]
Estacio = Literal["pelvis", "cuixa", "cama", "peu"]
FontMascara = Literal["preentrenat", "assistit", "compartiments", "expert", "corregit_metge"]
Capa = Literal["quantitativa", "semiquantitativa"]
OrigenLlindar = Literal["publicat", "calibrat_localment", "incertesa_mesura"]


class SequenceClass(str, Enum):
    T1 = "T1"; STIR = "STIR"
    DIXON_W = "DIXON_W"; DIXON_F = "DIXON_F"; DIXON_IP = "DIXON_IP"; DIXON_OP = "DIXON_OP"; DIXON_FF = "DIXON_FF"
    T2_MAP = "T2_MAP"; DTI = "DTI"; DESCONEGUDA = "DESCONEGUDA"


class Estat(str, Enum):
    AVALUABLE = "avaluable"
    NO_AVALUABLE = "no_avaluable"


class MotiuNoAvaluable(str, Enum):
    # Codis que apareixen al text de [PS]. L'esquema en té 12: els altres 7 són al fitxer
    # d'esquema (PENDENT). No inventar codis nous sense acord.
    SEQUENCIA_ABSENT = "SEQUENCIA_ABSENT"
    QC_ARTEFACTE = "QC_ARTEFACTE"
    INTERCANVI_GREIX_AIGUA = "INTERCANVI_GREIX_AIGUA"
    SENSE_NORMA_REFERENCIA = "SENSE_NORMA_REFERENCIA"
    LLINDAR_NO_CALIBRAT = "LLINDAR_NO_CALIBRAT"
    # PROVISIONALS (D8), mateixos que `muscledecode.model.types`:
    MASCARA_NO_IDENTIFICABLE = "MASCARA_NO_IDENTIFICABLE"
    MASCARA_INSUFICIENT = "MASCARA_INSUFICIENT"
    VALORS_NO_FINITS = "VALORS_NO_FINITS"
    DISTRIBUCIO_UNIMODAL = "DISTRIBUCIO_UNIMODAL"


@dataclass(frozen=True)
class Geometry:
    affine_ras: np.ndarray
    spacing_mm: tuple[float, float, float]
    orientacio_original: str
    patient_position: str


@dataclass(frozen=True)
class SeriesInfo:
    series_uid: str
    descripcio: str
    sequence: SequenceClass
    estacio_estimada: Optional[Estacio]
    n_talls: int
    camp_T: Optional[float]
    fabricant: Optional[str]
    gruix_tall_mm: float
    separacio_talls_mm: float
    rescale: tuple[float, float]
    z_reinicia: bool


@dataclass
class ImageVolume:
    data: np.ndarray
    geometry: Geometry
    series: SeriesInfo
    es_original: bool
    transformacions: list[str] = field(default_factory=list)


@dataclass
class Study:
    id_pseudonim: str               # mai un identificador real
    edat_anys: Optional[float]
    series: list[SeriesInfo]


@dataclass(frozen=True)
class MuscleId:
    estacio: Estacio
    muscul: str
    lateralitat: Lateralitat
    compartiment: Optional[str] = None

    @property
    def id_regio(self) -> str:
        return f"{self.estacio}.{self.muscul}.{self.lateralitat}"


@dataclass
class MuscleMask:
    muscle: MuscleId
    data: np.ndarray
    geometry: Geometry
    font: FontMascara
    etiqueta_mascara: int
    estat: Literal["ok", "no_identificable"]
    confianca: Optional[float]
    dice_plecs: Optional[float]
    revisio_requerida: bool
    sequencia_base: SequenceClass


@dataclass
class Mesura:
    estat: Estat
    valor: Optional[float] = None
    unitat: Optional[str] = None
    capa: Optional[Capa] = None
    sequencia: Optional[SequenceClass] = None
    incertesa: Optional[float] = None
    metode: Optional[str] = None
    parametres: dict = field(default_factory=dict)
    criteri_ref: list[str] = field(default_factory=list)
    motiu_codi: Optional[MotiuNoAvaluable] = None
    motiu: Optional[str] = None
    origen: Literal["motor1", "expert"] = "motor1"  # obligatori (keyword-only) al model real (D2)

    def __post_init__(self):
        if self.estat is Estat.AVALUABLE and (self.valor is None or self.unitat is None):
            raise ValueError("mesura avaluable sense valor o unitat")
        if self.estat is Estat.NO_AVALUABLE and (self.motiu_codi is None or not self.motiu):
            raise ValueError("no_avaluable sense codi o motiu")
