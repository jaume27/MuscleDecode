"""Segmentador d'importació experta: ``ExpertImportSegmenter`` (secció 9.2, rutes A i C).

No segmenta res: porta a la graella del volum els contorns que ja ha dibuixat un expert (els
mentors, o el fantoma de R3 a les proves) i comprova que es poden fer servir. És el primer
``Segmenter`` de 11.1: amb ell la cadena sencera (QC, quantificació, fingerprint) funciona sense
esperar el segmentador automàtic.

Entrada, al ``context`` de ``segment``:

- ``"anotacions"``: ``{id_regio: MuscleMask}`` amb ``font="expert"``, en qualsevol geometria;
- ``"referencies"`` (opcional): ``{nom: array bool (z, y, x)}``;
- ``"geometria_referencies"``: la ``Geometry`` de les referències (obligatòria si n'hi ha);
- ``"params_referencies"`` (opcional): substitueix `DEFAULT_REFERENCE_PARAMS`.

Les referències que falten de ``cos``, ``fons`` i ``greix_subcutani`` es deriven de la imatge
(`referencies_automatiques`, PO-2). ``origen_referencies`` diu d'on surt cadascuna.

Regles (fallen en tancat amb ``SegmentationError``):

- Les màscares viatgen cap al volum pel **veí més proper** (`preproc.mask_to_geometry`): el
  resultat només conté vòxels que l'expert va marcar. No es neteja res morfològicament: un
  múscul greixós continua sent múscul (9.2, precaucions).
- La clau ha de ser ``mask.muscle.id_regio``, i l'``etiqueta_mascara`` única: la troballa
  apunta a l'etiqueta (``EvidenciaVisual``).
- Només s'accepta ``font="expert"``. Una màscara de model o corregida pel metge no és una
  anotació experta, i barrejar-les falsejaria la Ruta C i l'avaluació (Dice).
- **Lateralitat** des de l'afí: si hi ha els dos costats d'un múscul, el centre de ``.D`` ha
  de ser a la dreta del pacient (x RAS+ més gran) que el de ``.E``. Si no, el cas s'atura
  (``LATERALITAT_INCOHERENT``): mai s'intercanvien les etiquetes en silenci.
- ``estat="no_identificable"`` es conserva tal com l'ha posat l'expert (és una troballa).
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

import numpy as np

from muscledecode.model.types import Geometry, ImageVolume, MuscleMask

from ..preproc.landmarks import Landmarks
from ..preproc.registration import mask_to_geometry, resample_nearest
from .base import SegmentationError, SegmentationResult
from .references import referencies_automatiques

FONTS_ACCEPTADES: tuple[str, ...] = ("expert",)


def _centre_x_ras(data: np.ndarray, geometry: Geometry) -> Optional[float]:
    """Coordenada x RAS+ (mm) del centre de la màscara, o ``None`` si és buida."""
    idx = np.argwhere(data)  # (n, 3) en ordre (z, y, x)
    if idx.size == 0:
        return None
    k, j, i = idx.mean(axis=0)
    return float(np.asarray(geometry.affine_ras, float)[0] @ np.array([i, j, k, 1.0]))


def _comprova_lateralitat(masks: Mapping[str, MuscleMask]) -> None:
    for rid, m in masks.items():
        if m.muscle.lateralitat != "D":
            continue
        parella = masks.get(f"{m.muscle.estacio}.{m.muscle.muscul}.E")
        if parella is None:
            continue
        xd = _centre_x_ras(np.asarray(m.data), m.geometry)
        xe = _centre_x_ras(np.asarray(parella.data), parella.geometry)
        if xd is not None and xe is not None and not xd > xe:
            raise SegmentationError(
                "LATERALITAT_INCOHERENT",
                f"{rid} (x={xd:.1f} mm) no és a la dreta del pacient respecte de "
                f"{parella.muscle.id_regio} (x={xe:.1f} mm)",
            )


def _valida_anotacio(rid: str, m: Any) -> None:
    if not isinstance(m, MuscleMask):
        raise SegmentationError("MASCARA_INVALIDA", f"{rid}: no és una MuscleMask")
    if m.muscle.id_regio != rid:
        raise SegmentationError("CLAU_INCOHERENT", f"clau {rid} per a la màscara de {m.muscle.id_regio}")
    if m.font not in FONTS_ACCEPTADES:
        raise SegmentationError("FONT_NO_EXPERTA", f"{rid}: font={m.font!r}")
    if np.ndim(m.data) != 3:
        raise SegmentationError("MASCARA_INVALIDA", f"{rid}: s'espera (z, y, x), no {np.shape(m.data)}")


class ExpertImportSegmenter:
    """``Segmenter`` que importa contorns experts (vegeu el docstring del mòdul)."""

    def segment(self, vol: ImageVolume, context: Mapping[str, Any]) -> SegmentationResult:
        data = np.asarray(vol.data)
        if data.ndim != 3:
            raise SegmentationError("VOLUM_INVALID", f"s'espera (z, y, x), no {data.shape}")
        shape = tuple(int(n) for n in data.shape)
        anotacions = dict(context.get("anotacions") or {})
        if not anotacions:
            raise SegmentationError("SENSE_ANOTACIONS", "no hi ha contorns experts per importar")

        etiquetes: dict[int, str] = {}
        for rid, m in anotacions.items():
            _valida_anotacio(rid, m)
            altra = etiquetes.setdefault(int(m.etiqueta_mascara), rid)
            if altra != rid:
                raise SegmentationError("ETIQUETA_DUPLICADA",
                                        f"{rid} i {altra} tenen l'etiqueta {m.etiqueta_mascara}")
        # A la geometria de l'expert. El pas al volum és per coordenades físiques i conserva la x.
        _comprova_lateralitat(anotacions)

        masks = {rid: mask_to_geometry(m, vol.geometry, shape) for rid, m in sorted(anotacions.items())}

        referencies: dict[str, np.ndarray] = {}
        refs = dict(context.get("referencies") or {})
        if refs:
            g_ref = context.get("geometria_referencies")
            if not isinstance(g_ref, Geometry):
                raise SegmentationError("REFERENCIA_INVALIDA", "cal 'geometria_referencies' (Geometry)")
            for nom, arr in sorted(refs.items()):
                if np.ndim(arr) != 3:
                    raise SegmentationError("REFERENCIA_INVALIDA", f"{nom}: s'espera (z, y, x)")
                r = resample_nearest(np.asarray(arr, dtype=bool), g_ref, vol.geometry, shape, fill=False)
                r.flags.writeable = False
                referencies[nom] = r
        origen = {nom: "context" for nom in referencies}

        falten = [n for n in ("cos", "fons", "greix_subcutani") if n not in referencies]
        if falten:
            auto = referencies_automatiques(vol, masks, context.get("params_referencies"))
            for nom in falten:
                referencies[nom] = auto[nom]
                origen[nom] = "automatica"

        return SegmentationResult(masks=masks, referencies=referencies, landmarks=Landmarks(),
                                  origen_referencies=origen, geometry=vol.geometry)
