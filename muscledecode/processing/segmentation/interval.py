"""Retallar un interval de talls i tornar el resultat a la graella completa (PO-9, C1).

Convenció comuna (pla de la segona ronda, 2.1): matrius ``(z, y, x)``, afí RAS+ sobre ``[x, y, z, 1]``,
talls des de 0 al codi i des d'1 al visor. **Interval inclusiu** ``(primer, últim)``. En retallar,
l'origen de l'afí es desplaça ``primer`` talls al llarg de la columna z de l'afí, de manera que el
vòxel ``(i, j, k)`` del retall i el ``(i, j, k + primer)`` del volum complet són el mateix punt RAS.

- ``retalla_interval(vol, primer, ultim)`` → ``ImageVolume`` retallat (vista de només lectura, sense
  còpia) amb l'afí ajustat i ``n_talls`` actualitzat.
- ``reinsereix_resultat(res, vol_complet, primer)`` → ``SegmentationResult`` a la graella completa:
  màscares, **referències** i omissions desplaçades; ``interval`` omplert. Fora de l'interval les
  màscares i les referències són ``False`` (no s'hi ha calculat res; no és absència de teixit).
"""

from __future__ import annotations

import dataclasses

import numpy as np

from muscledecode.model.types import ImageVolume

from .base import SegmentationError, SegmentationResult


def _comprova_interval(n: int, primer: object, ultim: object) -> tuple[int, int]:
    ok = all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in (primer, ultim))
    if not ok or not 0 <= int(primer) <= int(ultim) < n:  # type: ignore[arg-type]
        raise SegmentationError("INTERVAL_INVALID", f"interval ({primer!r}, {ultim!r}) fora de 0…{n - 1}")
    return int(primer), int(ultim)  # type: ignore[arg-type]


def afi_retall(affine_ras: np.ndarray, primer: int) -> np.ndarray:
    """Afí del retall que comença al tall ``primer``."""
    a = np.array(affine_ras, dtype=np.float64, copy=True)
    a[:3, 3] += primer * a[:3, 2]
    return a


def retalla_interval(vol: ImageVolume, primer: int, ultim: int) -> ImageVolume:
    """Talls ``primer``…``ultim`` (inclusius) de ``vol``, amb l'afí desplaçat."""
    data = np.asarray(vol.data)
    if data.ndim != 3:
        raise SegmentationError("VOLUM_INVALID", f"s'espera (z, y, x), no {data.shape}")
    primer, ultim = _comprova_interval(data.shape[0], primer, ultim)
    vista = data[primer:ultim + 1].view()
    vista.flags.writeable = False
    geo = dataclasses.replace(vol.geometry, affine_ras=afi_retall(vol.geometry.affine_ras, primer))
    series = dataclasses.replace(vol.series, n_talls=ultim - primer + 1)
    return dataclasses.replace(vol, data=vista, geometry=geo, series=series,
                               transformacions=[*vol.transformacions, f"retall_talls({primer}, {ultim})"])


def reinsereix_resultat(res: SegmentationResult, vol_complet: ImageVolume, primer: int) -> SegmentationResult:
    """Resultat d'un retall que comença a ``primer``, posat a la graella de ``vol_complet``."""
    forma = np.asarray(vol_complet.data).shape
    masks = list(res.masks.values())
    n_talls = (masks[0].data.shape[0] if masks else
               next(iter(res.referencies.values())).shape[0] if res.referencies else 0)
    primer, ultim = _comprova_interval(forma[0], primer, primer + max(n_talls, 1) - 1)
    if res.geometry is not None:
        esperat = afi_retall(vol_complet.geometry.affine_ras, primer)
        if not np.allclose(res.geometry.affine_ras, esperat, atol=1e-4):
            raise SegmentationError("GEOMETRIA_INCOMPATIBLE", "l'afí del resultat no correspon al retall indicat")
    sel = slice(primer, ultim + 1)

    def _gran(a: np.ndarray) -> np.ndarray:
        a = np.asarray(a, dtype=bool)
        if a.shape != (ultim - primer + 1, *forma[1:]):
            raise SegmentationError("GEOMETRIA_INCOMPATIBLE", f"màscara {a.shape} no encaixa a {forma}")
        out = np.zeros(forma, dtype=bool)
        out[sel] = a
        out.flags.writeable = False
        return out

    nou_masks = {rid: dataclasses.replace(m, data=_gran(m.data), geometry=vol_complet.geometry)
                 for rid, m in res.masks.items()}
    refs = {k: _gran(v) for k, v in res.referencies.items()}
    return dataclasses.replace(
        res, masks=nou_masks, referencies=refs, geometry=vol_complet.geometry, interval=(primer, ultim),
        omissions={rid: {k + primer: m for k, m in om.items()} for rid, om in res.omissions.items()},
        talls_sense_segmentacio={k + primer: m for k, m in res.talls_sense_segmentacio.items()},
    )
