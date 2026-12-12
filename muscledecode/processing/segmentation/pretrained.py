"""Adaptador per a un model preentrenat que corre en local (ruta A, PO-14).

``LabelMapSegmenter(inferencia, taula_etiquetes, metadades).segment(vol, context)`` és el contracte comú.
El primer model concret és MuscleMap (`musclemap.py`), triat com a resposta de treball a Q3/Q4
(`docs/r2_viabilitat_segmentacio.md`, secció 7).

- ``inferencia(data_zyx, geometry) -> mapa d'etiquetes enter`` a la mateixa graella. S'executa en
  memòria. Qui l'aporti n'ha de garantir l'execució sense xarxa i sense escriptures (proves de
  `tests/security`, PO-8, secció 5).
- ``taula_etiquetes``: ``{etiqueta_model: "cuixa.recte_femoral.D", ...}``. Cada destí ha de ser un
  múscul de `model/labels.py`. **Es rebutgen els identificadors de compartiment** (``compartiment_*``):
  els músculs individuals no es dedueixen dels sectors del pla B.
- ``taula_referencies`` (opcional): ``{etiqueta_model: "femur", ...}``. Estructures no musculars del model
  que es tornen com a referència (``origen_referencies[nom] = "model"``).
- ``etiquetes_ignorades`` (opcional): estructures del model fora de les estacions demanades (un model de
  cos sencer també segmenta el tronc). Es posen a fons i se'n deixa constància a la traça. Qualsevol
  altra etiqueta és ``SORTIDA_MODEL``.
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

from typing import Any, Callable, Iterable, Mapping, Optional

import numpy as np

from muscledecode.model.labels import parse_id_regio
from muscledecode.model.types import ImageVolume, MuscleMask

from ..preproc.landmarks import Landmarks
from .base import SegmentationError, SegmentationResult
from .references import referencies_automatiques

METADADES_OBLIGATORIES = ("nom", "versio", "llicencia", "hash_pesos")


class LabelMapSegmenter:
    def __init__(self, inferencia: Callable[[np.ndarray, Any], np.ndarray], taula_etiquetes: Mapping[int, str],
                 metadades: Mapping[str, str], *, taula_referencies: Optional[Mapping[int, str]] = None,
                 etiquetes_ignorades: Iterable[int] = ()):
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
        self.referencies = {int(k): str(v) for k, v in (taula_referencies or {}).items()}
        self.ignorades = frozenset(int(e) for e in etiquetes_ignorades)
        solapades = (set(self.ids) & set(self.referencies)) | ((set(self.ids) | set(self.referencies)) & self.ignorades)
        if solapades:
            raise SegmentationError("TAULA_ETIQUETES", f"etiquetes a més d'una taula: {sorted(solapades)}")
        self.inferencia = inferencia
        self.metadades = dict(metadades)

    def segment(self, vol: ImageVolume, context: Mapping[str, Any]) -> SegmentationResult:
        data = np.asarray(vol.data)
        if data.ndim != 3:
            raise SegmentationError("VOLUM_INVALID", f"s'espera (z, y, x), no {data.shape}")
        progres = context.get("progres")
        if progres is not None and getattr(self.inferencia, "accepta_progres", False):
            lab = np.asarray(self.inferencia(data, vol.geometry, progres=progres))
        else:
            lab = np.asarray(self.inferencia(data, vol.geometry))
        if lab.shape != data.shape or not np.issubdtype(lab.dtype, np.integer):
            raise SegmentationError("SORTIDA_MODEL", f"cal un mapa d'etiquetes enter {data.shape}, no {lab.shape} {lab.dtype}")
        presents = set(np.unique(lab).tolist())
        desconegudes = sorted(presents - set(self.ids) - set(self.referencies) - self.ignorades - {0})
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
        origen = {k: "automatica" for k in refs}
        for nom in sorted(set(self.referencies.values())):  # p. ex. el fèmur segmentat pel model
            m = np.isin(lab, [e for e, n in self.referencies.items() if n == nom])
            m.flags.writeable = False
            refs[nom] = m
            origen[nom] = "model"
        traca = ["preentrenat(" + ", ".join(f"{k}={self.metadades[k]}" for k in METADADES_OBLIGATORIES) + ")"]
        ign = sorted(presents & self.ignorades)
        if ign:
            traca.append(f"etiquetes_ignorades={len(ign)} (estructures fora de les estacions demanades)")
        return SegmentationResult(masks=masks, referencies=refs, landmarks=Landmarks(),
                                  origen_referencies=origen,
                                  omissions={rid: {} for rid in masks}, geometry=vol.geometry, traca=tuple(traca))
