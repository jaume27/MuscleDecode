"""JA-18 · Senyal STIR relatiu per múscul. Sense graus ni llindars implícits."""
from __future__ import annotations

import math
from typing import Iterable

import numpy as np

from muscledecode.model.types import Estat, ImageVolume, Mesura, MotiuNoAvaluable, MuscleMask, SequenceClass

from ._mapes import absent, comprova_mapa

_STIR = SequenceClass.STIR


def mediana_stir_estacio(stir: ImageVolume, masks: Iterable[MuscleMask], *, qc_validat: bool) -> float | None:
    """Mediana sobre la unió dels contorns musculars vàlids d'una sola estació."""
    unio = np.zeros(stir.data.shape, dtype=bool)
    estacions = set()
    for mask in masks:
        if comprova_mapa(stir, mask, _STIR, qc_validat) is not None:
            return None
        estacions.add(mask.muscle.estacio)
        unio |= mask.data
    if len(estacions) != 1:
        return None
    x = stir.data[unio]
    if not np.isfinite(x).all() or (x < 0).any():
        return None
    mediana = float(np.median(x.astype(np.float64)))
    return mediana if mediana > 0 else None


def edema_stir(stir: ImageVolume | None, mask: MuscleMask, mediana_estacio: float | None, *,
               qc_validat: bool, llindar_relatiu: float | None = None) -> dict[str, Mesura]:
    """Mediana muscular relativa a l'estació i percentatge estrictament per damunt del llindar."""
    error = comprova_mapa(stir, mask, _STIR, qc_validat)
    if error is None and (mediana_estacio is None or isinstance(mediana_estacio, bool)
                          or not math.isfinite(mediana_estacio) or mediana_estacio <= 0):
        error = absent(_STIR, MotiuNoAvaluable.SENSE_NORMA_REFERENCIA, "Falta una mediana STIR vàlida de l'estació")
    if error is None:
        x = np.asarray(stir.data[mask.data], dtype=np.float64)
        if not np.isfinite(x).all():
            error = absent(_STIR, MotiuNoAvaluable.VALORS_NO_FINITS, "Senyal STIR no finit")
        elif (x < 0).any():
            error = absent(_STIR, MotiuNoAvaluable.QC_ARTEFACTE, "Senyal STIR negatiu")
    if error is not None:
        return {k: absent(_STIR, error.motiu_codi, error.motiu) for k in ("stir_ratio", "stir_hiperintens_pct")}
    rel = x / mediana_estacio
    base = {"mediana_estacio": float(mediana_estacio), "n_voxels": int(x.size)}
    ratio = Mesura(Estat.AVALUABLE, float(np.median(rel)), "1", sequencia=_STIR, origen="motor1",
                   capa="semiquantitativa", metode="Mediana muscular STIR dividida per la mediana de l'estació",
                   parametres=base)
    if llindar_relatiu is None:
        pct = absent(_STIR, MotiuNoAvaluable.LLINDAR_NO_CALIBRAT, "Falta el llindar relatiu STIR calibrat")
    else:
        if isinstance(llindar_relatiu, bool) or not math.isfinite(llindar_relatiu) or llindar_relatiu <= 0:
            raise ValueError("cal un llindar relatiu positiu i finit")
        pct = Mesura(Estat.AVALUABLE, float(100 * np.mean(rel > llindar_relatiu)), "%", sequencia=_STIR,
                     origen="motor1", capa="semiquantitativa", metode="Senyal STIR relatiu superior al llindar",
                     parametres={**base, "llindar_relatiu": float(llindar_relatiu)})
    return {"stir_ratio": ratio, "stir_hiperintens_pct": pct}
