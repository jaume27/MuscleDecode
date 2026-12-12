"""Intensitat relativa del T1, Ĩ (secció 5.6 [PS 2.6]; contracte H1 de `docs/tasques_equip.md`; PO-3).

    Ĩ(x) = (I(x) − I_fons) / (I_greix_subcutani − I_fons)        per tall

- **I_greix_subcutani = mediana** del greix subcutani del tall ([PS]; [RD] feia servir la mitjana:
  mana [PS]).
- **I_fons = mediana** del fons del tall. Decisió C5 (el document no ho diu): en magnitud el fons
  segueix una distribució de Rayleigh/Rician, asimètrica, i amb el ghosting té cues llargues. La
  mediana és robusta a totes dues coses, i és el que fa l'eina de proves de R3 (`relativa.py`).
- 0 ≈ fons, 1 ≈ greix subcutani. La referència del mateix tall cancel·la el biaix residual en z i
  no depèn de trobar múscul sa (5.6).

Regles:

- Es conserven els NaN (C12): fora del FOV i als buits de cobertura Ĩ és NaN, mai 0.
- Un tall sense fons, sense greix subcutani o amb I_greix ≤ I_fons queda tot NaN, i el motiu surt
  a l'informe (`relative_intensity_t1_detallat`) i a ``transformacions``.
- Només T1, i **mai sobre una imatge amb NLM** (5.5, C6): les mesures es fan amb N4 i sense NLM.
  Si ``transformacions`` declara un filtre NLM, es rebutja. Ĩ declara si porta N4 i que no porta NLM.
"""

from __future__ import annotations

import dataclasses
from typing import Any, Mapping, Optional

import numpy as np

from muscledecode.model.types import ImageVolume
from ._geometry import seq_name

ESTADISTIC_FONS = "mediana"           # C5 (decisió de R2)
ESTADISTIC_GREIX = "mediana"          # [PS 2.6]
_MARQUES_NLM = ("nlm", "non_local", "non-local", "denoise")


class RelativeIntensityError(ValueError):
    """Ĩ no es pot calcular (entrada no vàlida). ``codi`` és estable."""

    def __init__(self, codi: str, detall: str = "") -> None:
        super().__init__(f"{codi}: {detall}" if detall else codi)
        self.codi = codi


def _porta(transformacions: list[str], marques: tuple[str, ...]) -> bool:
    return any(any(m in str(t).lower() for m in marques) for t in transformacions)


def _mascara(referencies: Mapping[str, Any], nom: str, shape: tuple[int, ...]) -> np.ndarray:
    if nom not in referencies or referencies[nom] is None:
        raise RelativeIntensityError("REFERENCIA_ABSENT", f"cal referencies['{nom}'] de la segmentació")
    m = np.asarray(referencies[nom], dtype=bool)
    if m.shape != shape:
        raise RelativeIntensityError("REFERENCIA_INVALIDA", f"referencies['{nom}'] {m.shape} ≠ volum {shape}")
    return m


def relative_intensity_t1_detallat(vol: ImageVolume, referencies: Mapping[str, Any]) -> tuple[ImageVolume, list[dict]]:
    """Com `relative_intensity_t1`, i a més un informe per tall:
    ``{"tall", "i_fons", "i_greix", "n_fons", "n_greix", "motiu"}`` (``motiu`` és ``None`` si el tall
    té Ĩ; si no, ``SENSE_FONS``, ``SENSE_GREIX_SUBCUTANI`` o ``CONTRAST_INVALID``).
    """
    seq = seq_name(getattr(getattr(vol, "series", None), "sequence", None))
    if seq != "T1":
        raise RelativeIntensityError("SEQUENCIA_NO_T1", f"Ĩ només es defineix per a T1, no per a {seq}")
    trans = [str(t) for t in getattr(vol, "transformacions", [])]
    if _porta(trans, _MARQUES_NLM):
        raise RelativeIntensityError("ENTRADA_AMB_NLM", "les mesures es fan sense NLM (5.5, C6)")
    d = np.asarray(vol.data, dtype=np.float64)
    if d.ndim != 3:
        raise RelativeIntensityError("VOLUM_INVALID", f"s'espera (z, y, x), no {d.shape}")
    fons = _mascara(referencies, "fons", d.shape)
    greix = _mascara(referencies, "greix_subcutani", d.shape)
    finite = np.isfinite(d)

    out = np.full(d.shape, np.nan, dtype=np.float64)
    informe: list[dict] = []
    for k in range(d.shape[0]):
        vf = d[k][fons[k] & finite[k]]
        vg = d[k][greix[k] & finite[k]]
        fila: dict[str, Any] = {"tall": k, "i_fons": None, "i_greix": None,
                                "n_fons": int(vf.size), "n_greix": int(vg.size), "motiu": None}
        if vf.size == 0:
            fila["motiu"] = "SENSE_FONS"
        elif vg.size == 0:
            fila["motiu"] = "SENSE_GREIX_SUBCUTANI"
        else:
            i_fons, i_greix = float(np.median(vf)), float(np.median(vg))
            fila.update(i_fons=i_fons, i_greix=i_greix)
            if not i_greix > i_fons:
                fila["motiu"] = "CONTRAST_INVALID"
            else:
                out[k] = (d[k] - i_fons) / (i_greix - i_fons)  # els NaN de l'entrada es conserven
        informe.append(fila)

    data = out.astype(np.float32)
    data.flags.writeable = False
    n4 = _porta(trans, ("n4",))
    talls_nan = [f["tall"] for f in informe if f["motiu"]]
    traca = (f"t1_relatiu(fons={ESTADISTIC_FONS}, greix_subcutani={ESTADISTIC_GREIX}, "
             f"n4={'si' if n4 else 'no'}, nlm=no, talls_sense_referencia={talls_nan})")
    nou = dataclasses.replace(vol, data=data, es_original=False, transformacions=trans + [traca])
    return nou, informe


def relative_intensity_t1(vol: ImageVolume, referencies: Mapping[str, Any]) -> ImageVolume:
    """Ĩ per tall (H1). ``referencies`` ve de `SegmentationResult.referencies` (``"greix_subcutani"``
    i ``"fons"``, a la graella de ``vol``). Retorna un `ImageVolume` nou (float32, només lectura)."""
    return relative_intensity_t1_detallat(vol, referencies)[0]


def motius_per_tall(informe: list[dict]) -> Optional[dict[int, str]]:
    """``{tall: motiu}`` dels talls sense Ĩ, o ``None`` si tots en tenen."""
    m = {f["tall"]: f["motiu"] for f in informe if f["motiu"]}
    return m or None
