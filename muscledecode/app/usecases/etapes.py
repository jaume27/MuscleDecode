"""Peces dels altres rols que `RunAnalysis` endolla a la cadena (JO-1, contractes H1–H3).

Cada peça es busca pel nom que fixa `docs/tasques_equip.md` (secció 3). Si encara no és a `main`,
el camp queda `None` i `RunAnalysis` marca el pas com a «pendent»: mai s'inventa un resultat.
Quan el Pol o el Jaume fusionin la seva funció amb aquest nom, la cadena la fa servir sense tocar
`app`.

Els tests poden passar un `Etapes` amb funcions falses (secció 1.4 del document de tasques): així
es prova la integració abans que existeixin les funcions reals.
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, Callable, Optional

from muscledecode.processing.segmentation import ExpertImportSegmenter


@dataclass(frozen=True)
class Etapes:
    """Funcions de R2 i R3 que fa servir l'anàlisi. `None` = encara no és a `main`.

    - `segmentador`: objecte amb `segment(vol, context) -> SegmentationResult` (R2, 9.2).
    - `n4_correct(vol, mask, **params) -> ImageVolume` (R2, PO-4).
    - `intensitat_relativa(vol, referencies) -> ImageVolume`: H1, `relative_intensity_t1` (R2, PO-3).
    - `observacions_regions(rel, masks, *, focus_min_mm2, **opcions) -> dict[id_regio, RegionObservation]`:
      H2 (R3, JA-2).
    - `escales_t1(mesures, llindars) -> dict[str, ValorEscala]`: H2 (R3, JA-3).
    """

    segmentador: Optional[Any] = None
    n4_correct: Optional[Callable[..., Any]] = None
    intensitat_relativa: Optional[Callable[..., Any]] = None
    observacions_regions: Optional[Callable[..., Any]] = None
    escales_t1: Optional[Callable[..., Any]] = None


def _opcional(modul: str, nom: str) -> Optional[Callable[..., Any]]:
    """`modul.nom` si existeix; `None` si el mòdul o el nom encara no hi són.

    Només s'ignora l'absència del mòdul demanat: un error d'importació dins d'un mòdul que sí que
    existeix (un bug) es propaga, perquè no quedi amagat com a «pendent».
    """
    try:
        mod = importlib.import_module(modul)
    except ModuleNotFoundError as exc:
        if exc.name is not None and (modul == exc.name or modul.startswith(exc.name + ".")):
            return None
        raise
    fn = getattr(mod, nom, None)
    return fn if callable(fn) else None


def etapes_de_main() -> Etapes:
    """Les peces que hi ha ara mateix al codi, amb els noms de la secció 3 de `docs/tasques_equip.md`."""
    return Etapes(
        segmentador=ExpertImportSegmenter(),
        n4_correct=_opcional("muscledecode.processing.preproc", "n4_correct"),
        intensitat_relativa=_opcional("muscledecode.processing.preproc", "relative_intensity_t1"),
        observacions_regions=_opcional("muscledecode.processing.quantification.regions", "observacions_regions"),
        escales_t1=_opcional("muscledecode.domain.grading", "escales_t1"),
    )
