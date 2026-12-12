"""JA-18 · Comprovacions comunes a les mesures musculars de Dixon i STIR."""
from __future__ import annotations

import numpy as np

from muscledecode.model.types import Estat, ImageVolume, Mesura, MotiuNoAvaluable, MuscleMask, SequenceClass
from muscledecode.processing.preproc._geometry import GeometryError, frame_of


def absent(seq: SequenceClass, codi: MotiuNoAvaluable, motiu: str) -> Mesura:
    return Mesura(estat=Estat.NO_AVALUABLE, sequencia=seq, origen="motor1", motiu_codi=codi, motiu=motiu)


def comprova_mapa(vol: ImageVolume | None, mask: MuscleMask, seq: SequenceClass,
                  qc_validat: bool) -> Mesura | None:
    """Retorna el motiu del bloqueig o None. La màscara ha d'estar a la graella del mapa."""
    if vol is None:
        return absent(seq, MotiuNoAvaluable.SEQUENCIA_ABSENT, f"Falta la seqüència {seq.value}")
    if vol.series.sequence != seq:
        return absent(seq, MotiuNoAvaluable.SEQUENCIA_ABSENT, f"El volum rebut no és {seq.value}")
    if qc_validat is not True:
        return absent(seq, MotiuNoAvaluable.QC_ARTEFACTE, "Cal validar el QC i la correspondència espacial")
    if mask.muscle.muscul.startswith("compartiment_") or mask.estat != "ok":
        return absent(seq, MotiuNoAvaluable.MASCARA_NO_IDENTIFICABLE, "Cal un contorn muscular individual vàlid")
    if vol.series.estacio_estimada is not None and vol.series.estacio_estimada != mask.muscle.estacio:
        return absent(seq, MotiuNoAvaluable.QC_ARTEFACTE, "El mapa i la màscara són d'estacions diferents")
    if vol.data.ndim != 3 or mask.data.shape != vol.data.shape or mask.data.dtype != np.bool_:
        return absent(seq, MotiuNoAvaluable.QC_ARTEFACTE, "Cal una màscara booleana 3D de la mida del mapa")
    try:
        frame_of(vol.geometry)
        frame_of(mask.geometry)
    except GeometryError:
        return absent(seq, MotiuNoAvaluable.QC_ARTEFACTE, "Geometria incompatible amb l'afí")
    if (not np.allclose(vol.geometry.affine_ras, mask.geometry.affine_ras, rtol=0, atol=1e-4)
            or not np.allclose(vol.geometry.spacing_mm, mask.geometry.spacing_mm, rtol=1e-5, atol=1e-6)):
        return absent(seq, MotiuNoAvaluable.QC_ARTEFACTE, "La màscara i el mapa tenen afins diferents")
    if not mask.data.any():
        return absent(seq, MotiuNoAvaluable.MASCARA_INSUFICIENT, "Màscara buida")
    return None
