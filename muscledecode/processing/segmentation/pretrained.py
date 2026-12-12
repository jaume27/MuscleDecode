"""Adaptador per a un model preentrenat que corre en local (ruta A, PO-14). Cap model integrat.

**Estat:** Q3 i Q4 sense resposta, i no hi ha cap pes aprovat. Aquest mòdul **no** descarrega ni
porta cap model. Fixa el contracte perquè, quan n'hi hagi un d'autoritzat, integrar-lo sigui
injectar-hi una funció d'inferència local:

``LabelMapSegmenter(inferencia, taula_etiquetes, metadades).segment(vol, context)``

- ``inferencia(data_zyx, geometry) -> mapa d'etiquetes enter`` a la mateixa graella. S'executa en
  memòria. Qui l'aporti n'ha de garantir l'execució sense xarxa i sense escriptures (proves de
  `tests/security`, PO-8, secció 5).
- ``taula_etiquetes``: ``{etiqueta_model: "cuixa.recte_femoral.D", ...}``. Cada destí ha de ser un
  múscul de `model/labels.py`. **Es rebutgen els identificadors de compartiment** (``compartiment_*``):
  els músculs individuals no es dedueixen dels sectors del pla B.
- ``metadades``: ``nom``, ``versio``, ``llicencia`` i ``hash_pesos`` són obligatoris (PO-14: «documentar
  llicència, versió, hash»). Es copien a ``SegmentationResult.traca``.
- **Lateralitat:** el costat de la taula ha de concordar amb l'afí. Per a cada parell D/E, la màscara D
  ha de quedar a x RAS més gran que la E. Si no, ``SegmentationError("LATERALITAT_INCONSISTENT")``:
  pot ser un model entrenat en convenció radiològica o una taula girada.
- Sortida: ``MuscleMask`` amb ``font="preentrenat"``, ``revisio_requerida=True`` i ``confianca=None``
  (``segmentation_confidence`` necessita els mapes de probabilitat dels plecs). Referències
  automàtiques (PO-2).
"""

from __future__ import annotations

from typing import Any, Callable, Mapping

import numpy as np

from muscledecode.model.labels import parse_id_regio
from muscledecode.model.types import ImageVolume, MuscleMask

from ..preproc.landmarks import Landmarks
from .base import SegmentationError, SegmentationResult
from .references import referencies_automatiques

METADADES_OBLIGATORIES = ("nom", "versio", "llicencia", "hash_pesos")


class LabelMapSegmenter:
    def __init__(self, inferencia: Callable[[np.ndarray, Any], np.ndarray], taula_etiquetes: Mapping[int, str],
                 metadades: Mapping[str, str]):
        falten = [k for k in METADADES_OBLIGATORIES if not str(metadades.get(k, "")).strip()]
        if falten:
            raise SegmentationError("METADADES_MODEL", f"falten {falten}")
        self.ids = {}
        for et, rid in taula_etiquetes.items():
            if isinstance(et, bool) or not isinstance(et, (int, np.integer)) or int(et) <= 0:
                raise SegmentationError("TAULA_ETIQUETES", f"etiqueta {et!r}: ha de ser un enter > 0")
            if "compartiment_" in rid:
                raise SegmentationError("TAULA_ETIQUETES", f"{rid}: no es dedueixen músculs dels compartiments")
            try:
                self.ids[int(et)] = parse_id_regio(rid)  # strict: només músculs de labels.py
            except ValueError as exc:
                raise SegmentationError("TAULA_ETIQUETES", str(exc)) from exc
        if len({m.id_regio for m in self.ids.values()}) != len(self.ids):
            raise SegmentationError("TAULA_ETIQUETES", "dues etiquetes van a la mateixa regió")
        self.inferencia = inferencia
        self.metadades = dict(metadades)

    def segment(self, vol: ImageVolume, context: Mapping[str, Any]) -> SegmentationResult:
        data = np.asarray(vol.data)
        if data.ndim != 3:
            raise SegmentationError("VOLUM_INVALID", f"s'espera (z, y, x), no {data.shape}")
        lab = np.asarray(self.inferencia(data, vol.geometry))
        if lab.shape != data.shape or not np.issubdtype(lab.dtype, np.integer):
            raise SegmentationError("SORTIDA_MODEL", f"cal un mapa d'etiquetes enter {data.shape}, no {lab.shape} {lab.dtype}")
        desconegudes = sorted(set(np.unique(lab).tolist()) - set(self.ids) - {0})
        if desconegudes:
            raise SegmentationError("SORTIDA_MODEL", f"etiquetes sense correspondència: {desconegudes}")
        a = np.asarray(vol.geometry.affine_ras, float)
        masks: dict[str, MuscleMask] = {}
        for et, mid in sorted(self.ids.items()):
            m = lab == et
            m.flags.writeable = False
            masks[mid.id_regio] = MuscleMask(
                muscle=mid, data=m, geometry=vol.geometry, font="preentrenat", etiqueta_mascara=et,
                estat="ok" if m.any() else "no_identificable", confianca=None, dice_plecs=None,
                revisio_requerida=True, sequencia_base=vol.series.sequence)
        # Lateralitat: per a cada parell present, la D ha de ser a la dreta del pacient (+x RAS)
        for rid, mk in masks.items():
            if not rid.endswith(".D") or not mk.data.any():
                continue
            altra = masks.get(rid[:-1] + "E")
            if altra is None or not altra.data.any():
                continue
            xd = (a @ np.r_[np.argwhere(mk.data).mean(axis=0)[::-1], 1.0])[0]
            xe = (a @ np.r_[np.argwhere(altra.data).mean(axis=0)[::-1], 1.0])[0]
            if not xd > xe:
                raise SegmentationError("LATERALITAT_INCONSISTENT",
                                        f"{rid} no és a la dreta del pacient respecte de {altra.muscle.id_regio}")
        refs = referencies_automatiques(vol, masks, context.get("params_referencies"))
        traca = "preentrenat(" + ", ".join(f"{k}={self.metadades[k]}" for k in METADADES_OBLIGATORIES) + ")"
        return SegmentationResult(masks=masks, referencies=refs, landmarks=Landmarks(),
                                  origen_referencies={k: "automatica" for k in refs},
                                  omissions={rid: {} for rid in masks}, geometry=vol.geometry, traca=(traca,))
