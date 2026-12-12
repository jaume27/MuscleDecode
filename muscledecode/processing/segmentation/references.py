"""Referències automàtiques de la segmentació: ``greix_subcutani``, ``fons`` i ``cos`` (PO-2, H1).

Ĩ (secció 5.6) necessita, a cada tall, la mediana del greix subcutani i el nivell del fons. Si el
segmentador no les porta (p. ex. contorns experts sense referències), es deriven de la imatge i de
les màscares musculars:

- ``cos``: `preproc.body_mask` (Otsu + omplert de forats, secció 5.4).
- ``fons``: fora del cos dilatat ``marge_cos_px`` vòxels en el pla (lluny del volum parcial de la
  pell). Només vòxels finits.
- ``greix_subcutani``: el greix és **fora de l'envolupant muscular**. Per tall i per component del
  cos (cada cuixa), l'envolupant és l'envolupant convexa de les màscares musculars. Dins el cos i
  fora de l'envolupant, és greix el vòxel per sobre del llindar d'Otsu del cos del tall (separa
  greix de múscul, os i pell). Després s'erosiona ``erosio_greix_px`` vòxels en el pla per treure
  el volum parcial amb la pell i la fàscia.

Un tall sense cap màscara muscular no té envolupant, i no es pot separar el greix subcutani de
l'intermuscular: la referència hi queda buida (Ĩ hi serà NaN amb el motiu). Mai s'inventa.

Limitació: a l'envolupant convexa hi pot quedar greix subcutani de les concavitats (es perd, no
contamina), i fora hi pot quedar greix intermuscular si les màscares no cobreixen tots els músculs.
Per a Ĩ només compta la mediana del greix, que és el mateix teixit.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

import numpy as np
from scipy import ndimage
from skimage.filters import threshold_otsu
from skimage.morphology import convex_hull_image

from ..preproc.bias import body_mask

DEFAULT_REFERENCE_PARAMS: dict[str, Any] = {
    "marge_cos_px": 3,         # PROPOSTA (el mateix marge que el QC per mesurar el fons)
    "erosio_greix_px": 1,      # PROPOSTA, per analogia amb l'erosió d'1 vòxel de la PDFF (5.8)
    "min_voxels_tall": 20,     # PROPOSTA: per sota, el tall no té referència (mediana inestable)
}

REFERENCIES_REQUERIDES: tuple[str, ...] = ("greix_subcutani", "fons")
"""Referències que tot segmentador ha de lliurar (H1 de `docs/tasques_equip.md`)."""

_DISC = ndimage.generate_binary_structure(2, 1)


def _readonly(a: np.ndarray) -> np.ndarray:
    a.flags.writeable = False
    return a


def _envolupant(cos_k: np.ndarray, musc_k: np.ndarray) -> np.ndarray:
    """Envolupant convexa de les màscares musculars dins de cada component del cos."""
    out = np.zeros_like(cos_k)
    lab, n = ndimage.label(cos_k)
    for c in range(1, n + 1):
        m = musc_k & (lab == c)
        if m.sum() >= 3:
            out |= convex_hull_image(m)
    return out


def referencies_automatiques(
    vol: Any,
    masks: Mapping[str, Any],
    params: Optional[Mapping[str, Any]] = None,
) -> dict[str, np.ndarray]:
    """``{"cos", "fons", "greix_subcutani"}`` (bool, (z, y, x), només lectura) a la graella de ``vol``.

    ``masks`` són `MuscleMask` a la mateixa graella (``mask.data.shape == vol.data.shape``). Les
    màscares buides o ``no_identificable`` no compten per a l'envolupant.
    """
    p = {**DEFAULT_REFERENCE_PARAMS, **(params or {})}
    data = np.asarray(getattr(vol, "data", vol), dtype=np.float64)
    if data.ndim != 3:
        raise ValueError(f"s'espera un volum (z, y, x), no {data.shape}")
    finite = np.isfinite(data)
    musc = np.zeros(data.shape, dtype=bool)
    for rid, m in masks.items():
        md = np.asarray(m.data, dtype=bool)
        if md.shape != data.shape:
            raise ValueError(f"la màscara {rid} no és a la graella del volum ({md.shape} ≠ {data.shape})")
        if getattr(m, "estat", "ok") == "ok":
            musc |= md

    cos = body_mask(data)
    inplane = np.zeros((3, 3, 3), dtype=bool)
    inplane[1] = _DISC
    marge = int(p["marge_cos_px"])
    fora = ~ndimage.binary_dilation(cos, structure=inplane, iterations=marge) if marge > 0 else ~cos
    fons = fora & finite

    greix = np.zeros(data.shape, dtype=bool)
    min_vox = int(p["min_voxels_tall"])
    ero = int(p["erosio_greix_px"])
    for k in range(data.shape[0]):
        valors_cos = data[k][cos[k] & finite[k]]
        if valors_cos.size < min_vox or not musc[k].any() or valors_cos.min() == valors_cos.max():
            continue
        cand = cos[k] & finite[k] & ~_envolupant(cos[k], musc[k])
        g = cand & (data[k] > threshold_otsu(valors_cos))
        if ero > 0:
            g = ndimage.binary_erosion(g, structure=_DISC, iterations=ero)
        if g.sum() >= min_vox:
            greix[k] = g
    for k in range(data.shape[0]):
        if fons[k].sum() < min_vox:
            fons[k] = False
    return {"cos": _readonly(cos), "fons": _readonly(fons), "greix_subcutani": _readonly(greix)}
