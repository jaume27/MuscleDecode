"""JA-12 · Morfometria dels compartiments de cuixa dins d'un interval del T1 fusionat."""
from __future__ import annotations

from dataclasses import dataclass
from math import fsum
from numbers import Integral
from typing import Iterable, Mapping

import numpy as np

from muscledecode.model.types import Estat, Mesura, MotiuNoAvaluable, MuscleMask, SequenceClass
from muscledecode.processing.preproc._geometry import frame_of
from muscledecode.processing.segmentation import COMPARTIMENTS_CUIXA

from .morphometry import area_per_tall_mm2


@dataclass(frozen=True)
class MorfometriaCompartiment:
    """Índexs absoluts de la graella, des de zero. Els extrems dels trams són inclusius."""

    id_regio: str
    arees_mm2: dict[int, float | None]  # fora de l'interval no hi ha clau, dins sense dada hi ha None
    omissions: dict[int, str]
    talls_valids: tuple[int, ...]
    trams: tuple[tuple[int, int], ...]
    tall_max: int | None
    area_mitjana: Mesura
    area_maxima: Mesura
    volum: Mesura

    @property
    def cobertura(self) -> float:
        """Fracció de talls seleccionats amb àrea mesurable, entre 0 i 1."""
        return len(self.talls_valids) / len(self.arees_mm2)


def _index(k: int, nz: int) -> int:
    if isinstance(k, bool) or not isinstance(k, Integral) or not 0 <= k < nz:
        raise ValueError(f"índex de tall invàlid per a una graella de {nz} talls")
    return int(k)


def _trams(valids: tuple[int, ...], unions: set[int]) -> tuple[tuple[int, int], ...]:
    trams = []
    for k in valids:
        if not trams or k != trams[-1][1] + 1 or k in unions:
            trams.append((k, k))
        else:
            trams[-1] = (trams[-1][0], k)
    return tuple(trams)


def morfometria_compartiment(
    mask: MuscleMask,
    primer_tall: int,
    ultim_tall: int,
    *,
    volum_permes: bool,
    unions_estimades: Iterable[int],
    exclusions_qc: Mapping[int, str] | None = None,
) -> MorfometriaCompartiment:
    """Mesura una regió de cuixa T1 sense modificar la màscara ni crear troballes musculars.

    L'interval és inclusiu. Cada unió k separa k-1 de k. El consumidor ha de passar
    les unions estimades de la fusió (buit si no n'hi ha) i l'autorització del QC
    per al volum. Si la continuïtat és desconeguda, cal passar volum_permes=False.
    Les exclusions d'àrea són específiques d'aquesta regió, en índexs del T1 complet.
    """
    mid = mask.muscle
    if (mid.estacio != "cuixa" or mid.compartiment not in COMPARTIMENTS_CUIXA
            or mid.muscul != f"compartiment_{mid.compartiment}" or mask.sequencia_base != SequenceClass.T1):
        raise ValueError("cal un compartiment de cuixa T1")
    if (not isinstance(mask.data, np.ndarray) or mask.data.ndim != 3
            or mask.data.dtype != np.bool_ or not all(mask.data.shape)):
        raise ValueError("cal una màscara booleana 3D amb dimensions positives")
    frame_of(mask.geometry)
    nz = mask.data.shape[0]
    inici, fi = _index(primer_tall, nz), _index(ultim_tall, nz)
    if inici > fi:
        raise ValueError("interval de talls invertit")
    if not isinstance(volum_permes, bool):
        raise TypeError("volum_permes ha de ser booleà")
    unions = {_index(k, nz) for k in unions_estimades}
    if 0 in unions:
        raise ValueError("una unió estimada ha de separar dos talls de la graella")
    if exclusions_qc is not None and not isinstance(exclusions_qc, Mapping):
        raise TypeError("exclusions_qc ha de relacionar índexs de tall amb motius")
    exclusions = {}
    for k, motiu in (exclusions_qc or {}).items():
        if not isinstance(motiu, str) or not motiu.strip():
            raise ValueError("cal indicar el motiu de cada exclusió del QC")
        exclusions[_index(k, nz)] = motiu

    area = area_per_tall_mm2(mask)
    arees: dict[int, float | None] = {}
    omissions = {}
    identificable = mask.estat == "ok"
    for k in range(inici, fi + 1):
        if not identificable:
            omissions[k] = "MASCARA_NO_IDENTIFICABLE"
        elif k in exclusions:
            omissions[k] = exclusions[k]
        elif area[k] == 0:
            omissions[k] = "SENSE_CONTORN"
        arees[k] = None if k in omissions else float(area[k])

    valids = tuple(k for k in arees if k not in omissions)
    trams = _trams(valids, unions)
    tall_max = max(valids, key=area.__getitem__, default=None)
    suma = fsum(float(area[k]) for k in valids)
    dx, dy, pas = map(float, mask.geometry.spacing_mm)
    param = {"primer_tall": inici, "ultim_tall": fi, "area_pixel_mm2": dx * dy, "n_talls_valids": len(valids),
             "n_talls_seleccionats": len(arees)}
    param_volum = {**param, "afi_ras": mask.geometry.affine_ras.tolist(),
                   "pas_mm": pas, "volum_permes": volum_permes,
                   "unions_estimades": sorted(k for k in unions if inici < k <= fi)}

    def absent(codi: MotiuNoAvaluable, motiu: str, params: dict) -> Mesura:
        return Mesura(estat=Estat.NO_AVALUABLE, motiu_codi=codi, motiu=motiu,
                      parametres=dict(params), origen="motor1")

    def mesura(valor: float, unitat: str, metode: str, params: dict) -> Mesura:
        return Mesura(estat=Estat.AVALUABLE, valor=valor, unitat=unitat, metode=metode,
                      sequencia=mask.sequencia_base, parametres=dict(params), origen="motor1")

    if tall_max is None:
        if not identificable:
            causa = MotiuNoAvaluable.MASCARA_NO_IDENTIFICABLE, "compartiment no identificable"
        elif any(k in exclusions for k in arees):
            causa = MotiuNoAvaluable.QC_ARTEFACTE, "cap contorn avaluable després de les exclusions del QC"
        else:
            causa = MotiuNoAvaluable.MASCARA_INSUFICIENT, "cap contorn a l'interval seleccionat"
        mitjana, maxima = absent(*causa, param), absent(*causa, param)
        volum = absent(*causa, param_volum)
    else:
        mitjana = mesura(suma / len(valids), "mm2", "Mitjana aritmètica dels talls vàlids", param)
        maxima = mesura(float(area[tall_max]), "mm2", "Màxim dels talls vàlids",
                        {**param, "tall_index": tall_max})
        motius = []
        if not volum_permes:
            motius.append("el QC no permet estimar el volum")
        if omissions:
            motius.append("cobertura incompleta de l'interval")
        if param_volum["unions_estimades"]:
            motius.append("unió estimada entre blocs")
        if motius:
            bloqueig_qc = not volum_permes or param_volum["unions_estimades"] or omissions.keys() & exclusions.keys()
            codi = MotiuNoAvaluable.QC_ARTEFACTE if bloqueig_qc else MotiuNoAvaluable.MASCARA_INSUFICIENT
            volum = absent(codi, ", ".join(motius), param_volum)
        else:
            volum = mesura(suma * pas / 1000, "cm3", "Cavalieri sobre l'interval (àrees × pas de graella)",
                           param_volum)
    return MorfometriaCompartiment(mid.id_regio, arees, omissions, valids, trams, tall_max,
                                   mitjana, maxima, volum)
