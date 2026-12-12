"""Contracte JR-11 entre QC i revisió. Cap identificador de fitxer."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .compartments import CompartmentResult


@dataclass(frozen=True)
class Incident:
    tipus: str
    abast: str                  # global, D, E o id_regio
    motiu: str
    mesura: Optional[str] = None
    tall: Optional[int] = None

    def __post_init__(self):
        if not all(isinstance(s, str) and s.strip() for s in (self.tipus, self.abast, self.motiu)):
            raise ValueError("incidència sense tipus, abast o motiu")
        if self.tall is not None and (type(self.tall) is not int or self.tall < 0):
            raise ValueError("tall d'incidència no vàlid")


@dataclass(frozen=True)
class Effect:
    incident: Incident
    efecte: str
    talls: tuple[int, ...] = ()
    sense_regla: bool = False


@dataclass(frozen=True)
class Source:
    volum: str
    id_regio: str
    versio_contorns: int
    talls: tuple[int, ...]


@dataclass(frozen=True)
class Item:
    key: str
    mesura: str
    estat: str
    valor: Optional[float]
    unitat: str
    motiu: Optional[str]
    metode: str
    talls_seleccionats: tuple[int, ...]
    talls_valids: tuple[int, ...]
    evidencia: tuple[Source, ...]
    efectes: tuple[Effect, ...]
    dependencies: tuple[str, ...] = ()


@dataclass(frozen=True)
class Assessment:
    result: CompartmentResult
    items: tuple[Item, ...]
    incidents: tuple[Incident, ...]
    no_avaluat: tuple[str, ...] = ()
