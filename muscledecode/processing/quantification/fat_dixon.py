"""JA-18 · Estadístics sobre un mapa Dixon FF en percentatge, sense modificar-lo."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from muscledecode.model.types import Estat, ImageVolume, Mesura, MotiuNoAvaluable, MuscleMask, SequenceClass

from ._mapes import absent, comprova_mapa

_FF = SequenceClass.DIXON_FF


def fat_dixon(ff: ImageVolume | None, mask: MuscleMask, dos_punts: bool, *,
              qc_validat: bool, unitat: str, intercanvi: bool) -> dict[str, Mesura]:
    """dos_punts=False exigeix un mapa PDFF confirmat. No s'infereix el tipus del nom de la sèrie."""
    if not isinstance(dos_punts, bool) or not isinstance(intercanvi, bool):
        raise TypeError("dos_punts i intercanvi requereixen confirmació explícita")
    prefix = "ff_dixon_2p" if dos_punts else "pdff"
    claus = (prefix, prefix + "_mediana", prefix + "_p10", prefix + "_p90")

    def bloqueja(codi, detall):
        return {k: absent(_FF, codi, detall) for k in claus}

    error = comprova_mapa(ff, mask, _FF, qc_validat)
    if error is not None:
        return bloqueja(error.motiu_codi, error.motiu)
    if intercanvi:
        return bloqueja(MotiuNoAvaluable.INTERCANVI_GREIX_AIGUA, "Regió amb intercanvi greix-aigua")
    if unitat != "%":
        return bloqueja(MotiuNoAvaluable.QC_ARTEFACTE, "Cal un mapa FF validat en percentatge")
    interior = ndimage.binary_erosion(mask.data, structure=ndimage.generate_binary_structure(3, 1))
    valors = np.asarray(ff.data[interior], dtype=np.float64)
    if valors.size < 10:
        return bloqueja(MotiuNoAvaluable.MASCARA_INSUFICIENT, "Menys de 10 vòxels després de l'erosió 3D")
    if not np.isfinite(valors).all():
        return bloqueja(MotiuNoAvaluable.VALORS_NO_FINITS, "Valors no finits dins la regió erosionada")
    if (valors < 0).any() or (valors > 100).any():
        return bloqueja(MotiuNoAvaluable.QC_ARTEFACTE, "Mapa FF fora del rang 0–100 % dins la regió")
    mediana, p10, p90 = np.percentile(valors, (50, 10, 90), method="linear")
    estadistics = (("mitjana", valors.mean()), ("mediana", mediana), ("p10", p10), ("p90", p90))
    return {
        k: Mesura(Estat.AVALUABLE, float(v), "%", sequencia=_FF, origen="motor1", capa="quantitativa",
                  metode=f"{prefix} · {nom} dins la màscara erosionada",
                  parametres={"tipus": prefix, "estadistic": nom, "erosio_voxels": 1,
                              "connectivitat_3d": 6, "n_voxels": int(valors.size)})
        for k, (nom, v) in zip(claus, estadistics)
    }


def contractile_volume(volum: Mesura, pdff: Mesura, *, mateixa_regio_i_interval: bool) -> Mesura:
    """Només per al volum i la PDFF mitjana del mateix múscul i interval validat."""
    for m in (volum, pdff):
        if m.estat is not Estat.AVALUABLE:
            return absent(_FF, m.motiu_codi, m.motiu)
    if mateixa_regio_i_interval is not True:
        return absent(_FF, MotiuNoAvaluable.QC_ARTEFACTE, "Cal confirmar el mateix múscul, costat i interval")
    if (volum.unitat != "cm3" or volum.valor <= 0 or pdff.unitat != "%" or not 0 <= pdff.valor <= 100
            or pdff.sequencia != _FF or pdff.parametres.get("tipus") != "pdff"
            or pdff.parametres.get("estadistic") != "mitjana"):
        return absent(_FF, MotiuNoAvaluable.QC_ARTEFACTE, "Cal volum en cm³ i PDFF mitjana en %")
    return Mesura(Estat.AVALUABLE, volum.valor * (1 - pdff.valor / 100), "cm3", sequencia=_FF,
                  metode="Volum × (1 − PDFF mitjana / 100)", origen="motor1", capa="quantitativa")
