"""Corregir un contorn: ``edit_contour`` (secció 9.2; flux 10.4; PO-6).

El metge redibuixa el contorn d'un múscul en un tall i se'n fa una ``MuscleMask`` **nova**: l'original
no es toca (la revisió i l'auditoria en conserven les dues versions).

- ``poligon_px``: array ``(n, 2)`` de vèrtexs en **índexs de l'array** ``(fila, columna)`` del tall
  ``tall_index`` (``data[tall_index, fila, columna]``). Els vèrtexs poden ser fraccionaris. La vora
  del polígon compta com a dins. Convertir clics de pantalla a índexs és feina de la UI (R1).
- El tall es **substitueix** pel polígon omplert (no se suma al contorn anterior).
- Un polígon buit (``shape (0, 2)``) **esborra** el múscul d'aquell tall (p. ex. «aquí no hi és»).
- La màscara nova té ``font="corregit_metge"``, ``confianca=None``, ``dice_plecs=None`` i
  ``revisio_requerida=False`` (l'ha revisada el metge). Conserva el múscul, l'etiqueta, la geometria
  i la seqüència base. Si queda buida del tot, l'estat passa a ``"no_identificable"``.
- No es comprova si el polígon trepitja un altre múscul: és decisió del metge.

``apply_contour_correction`` aplica una correcció de diversos talls (``ReviewDecision.correccio``:
«polígon per tall»).
"""

from __future__ import annotations

import dataclasses
from typing import Any, Mapping

import numpy as np
from skimage.draw import polygon2mask

from muscledecode.model.types import MuscleMask


class ContourEditError(ValueError):
    """La correcció no es pot aplicar. ``codi`` és estable per a la UI."""

    def __init__(self, codi: str, detall: str = "") -> None:
        super().__init__(f"{codi}: {detall}" if detall else codi)
        self.codi = codi


def _poligon(poligon_px: Any, forma: tuple[int, int]) -> np.ndarray:
    try:
        p = np.asarray(poligon_px, dtype=np.float64)
    except (ValueError, TypeError) as exc:
        raise ContourEditError("POLIGON_INVALID", "calen parelles de coordenades numèriques") from exc
    if p.shape == (0, 2):
        return p
    if p.ndim != 2 or p.shape[1] != 2:
        raise ContourEditError("POLIGON_INVALID", f"s'espera (n, 2) en (fila, columna), no {p.shape}")
    if len(p) < 3:
        raise ContourEditError("POLIGON_INVALID", f"calen almenys 3 vèrtexs, no {len(p)}")
    if not np.isfinite(p).all():
        raise ContourEditError("POLIGON_INVALID", "vèrtexs no finits")
    lim = np.array(forma, dtype=np.float64) - 0.5
    if (p < -0.5).any() or (p > lim).any():
        raise ContourEditError("POLIGON_FORA_DEL_TALL", f"vèrtexs fora del tall {forma}")
    return p


def _nova(mask: MuscleMask, data: np.ndarray) -> MuscleMask:
    data.flags.writeable = False
    return dataclasses.replace(
        mask, data=data, font="corregit_metge", confianca=None, dice_plecs=None,
        revisio_requerida=False, estat="ok" if data.any() else "no_identificable",
    )


def _aplica(data: np.ndarray, tall_index: int, poligon_px: Any) -> None:
    if not isinstance(tall_index, (int, np.integer)) or isinstance(tall_index, bool) \
            or not 0 <= int(tall_index) < data.shape[0]:
        raise ContourEditError("TALL_FORA_DE_RANG", f"tall {tall_index!r} fora de 0…{data.shape[0] - 1}")
    forma = data.shape[1:]
    p = _poligon(poligon_px, forma)
    if len(p) == 0:
        data[int(tall_index)] = False
        return
    nou = polygon2mask(forma, p)
    if not nou.any():
        raise ContourEditError("POLIGON_BUIT", "el polígon no conté cap vòxel (vèrtexs alineats?)")
    data[int(tall_index)] = nou


def _comprova(mask: Any) -> np.ndarray:
    if not isinstance(mask, MuscleMask):
        raise ContourEditError("MASCARA_INVALIDA", "s'espera una MuscleMask")
    data = np.array(mask.data, dtype=bool, copy=True)
    if data.ndim != 3:
        raise ContourEditError("MASCARA_INVALIDA", f"s'espera (z, y, x), no {data.shape}")
    return data


def edit_contour(mask: MuscleMask, tall_index: int, poligon_px: np.ndarray) -> MuscleMask:
    """Màscara nova amb el tall ``tall_index`` substituït pel polígon (vegeu el docstring del mòdul)."""
    data = _comprova(mask)
    _aplica(data, tall_index, poligon_px)
    return _nova(mask, data)


def apply_contour_correction(mask: MuscleMask, poligons: Mapping[int, Any]) -> MuscleMask:
    """``{tall_index: poligon_px}`` en una sola màscara nova. Tot o res: si un tall falla, no se'n
    aplica cap."""
    if not poligons:
        raise ContourEditError("CORRECCIO_BUIDA", "cap tall a corregir")
    data = _comprova(mask)
    for k, p in sorted(poligons.items()):
        _aplica(data, k, p)
    return _nova(mask, data)
