"""Pla B de cuixa. Les propostes per compartiment es mantenen fora de la ruta per múscul."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from muscledecode.app.session import AuditEntry, Session
from muscledecode.model.types import MuscleMask
from muscledecode.processing.segmentation import CompartmentSegmenter, SegmentationError


@dataclass(frozen=True)
class ThighPreview:
    first: int
    last: int
    source: str
    masks: dict[str, MuscleMask]
    area_mm2: dict[str, np.ndarray]
    omissions: dict[int, str]
    slices: tuple[int, ...]

    @property
    def summary(self) -> str:
        return (f"{self.source} · talls {self.first + 1}–{self.last + 1} · "
                f"{len(self.slices)} amb contorns · {len(self.omissions)} amb omissions")


class SegmentThighs:
    """Interval inclusiu, índexs de la graella fusionada començant a zero."""

    def __init__(self, session: Session):
        self.session = session

    def available(self) -> bool:
        s = self.session
        base = s.fused.get("T1")
        return bool(s.is_open and base is not None and not s.anotacions and not s.masks
                    and not s.fingerprint and (s.resultat or {}).get("estat") == "parcial"
                    and s.qc and not s.qc.error_orientacio and s.qc.capacitats.get("grau_t1")
                    and base.volume.series.estacio_estimada in (None, "cuixa"))

    def execute(self, first: int, last: int) -> ThighPreview:
        s = self.session
        s.compartiments = None
        if not self.available():
            raise SegmentationError("PLA_B_NO_DISPONIBLE", "cal una T1 avaluable sense contorns experts")
        source = "n4_T1" if "n4_T1" in s.derived else "fusio_T1"
        vol = s.derived[source]
        if type(first) is not int or type(last) is not int or not 0 <= first <= last < vol.data.shape[0]:
            raise SegmentationError("INTERVAL_INVALID", "selecciona els límits de la cuixa dins del T1")
        for station, uid in s.fused["T1"].estacions:
            a, b = s.fused["T1"].talls_per_estacio[uid]
            if station not in (None, "cuixa") and a <= last and first <= b:
                raise SegmentationError("ESTACIO_NO_SUPORTADA", "l’interval inclou una altra estació")

        selection = slice(first, last + 1)
        affine = vol.geometry.affine_ras.astype(float, copy=True)
        affine[:3, 3] += first * affine[:3, 2]
        crop = replace(vol, data=vol.data[selection],
                       geometry=replace(vol.geometry, affine_ras=affine),
                       series=replace(vol.series, estacio_estimada="cuixa", n_talls=last - first + 1))
        result = CompartmentSegmenter().segment(crop, {})
        pixel_mm2 = float(np.linalg.norm(np.cross(affine[:3, 0], affine[:3, 1])))
        masks, areas = {}, {}
        active = np.zeros(vol.data.shape[0], dtype=bool)
        for rid, mask in result.masks.items():
            full = np.zeros(vol.data.shape, dtype=bool)
            full[selection] = mask.data
            full.flags.writeable = False
            masks[rid] = replace(mask, data=full, geometry=vol.geometry)
            areas[rid] = np.zeros(len(active), dtype=float)
            areas[rid][selection] = mask.data.sum(axis=(1, 2)) * pixel_mm2
            areas[rid].flags.writeable = False
            active |= areas[rid] > 0
        omissions = {k + first: reason for k, reason in result.talls_sense_segmentacio.items()}
        preview = ThighPreview(first, last, source, masks, areas, omissions,
                               tuple(int(k) for k in np.flatnonzero(active)))
        s.compartiments = preview
        s.audit.append(AuditEntry("compartiments", preview.summary, usuari=s.usuari))
        return preview
