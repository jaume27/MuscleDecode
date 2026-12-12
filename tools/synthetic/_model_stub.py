"""Còpia PROVISIONAL dels tipus de `muscledecode.model` (secció 8 del document mestre).

Existeix només perquè R3 pugui treballar abans que la branca `r4/model-types` (Jordi)
arribi a `main`. Quan existeixi `muscledecode.model.types`, `phantom.py` l'importa
automàticament i aquest fitxer s'ha d'esborrar.

No hi afegiu camps nous: qualsevol canvi de contracte va a `r4/model-…`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal, Optional

import numpy as np

Lateralitat = Literal["D", "E"]
Estacio = Literal["pelvis", "cuixa", "cama", "peu"]
FontMascara = Literal["preentrenat", "assistit", "compartiments", "expert", "corregit_metge"]


class SequenceClass(str, Enum):
    T1 = "T1"; STIR = "STIR"
    DIXON_W = "DIXON_W"; DIXON_F = "DIXON_F"; DIXON_IP = "DIXON_IP"; DIXON_OP = "DIXON_OP"; DIXON_FF = "DIXON_FF"
    T2_MAP = "T2_MAP"; DTI = "DTI"; DESCONEGUDA = "DESCONEGUDA"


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
