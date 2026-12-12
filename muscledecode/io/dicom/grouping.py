"""Agrupació de talls en sèries (secció 9.1): carpeta + SeriesInstanceUID.

Dins d'una mateixa sèrie DICOM hi pot haver més d'un volum: un localitzador de tres plans,
les imatges W/F/IP/OP d'un Dixon de Philips o els ecos d'un mapa T2. Per això cada grup es
divideix per geometria (orientació, matriu, píxel), `ImageType`, temps d'eco i valor b.
Cada subgrup és un volum.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Hashable, Optional

from muscledecode.io.dicom.reader import SliceRecord

_GEOMETRY_TAGS = ("ImagePositionPatient", "ImageOrientationPatient", "PixelSpacing", "Rows", "Columns")


@dataclass
class SliceGroup:
    """Talls d'un sol volum. `motiu_rebuig` no és `None` si el volum no es pot construir."""

    clau_serie: tuple[str, str]            # (carpeta, SeriesInstanceUID): intern d'`io`
    talls: list[SliceRecord] = field(default_factory=list)
    echo_times_serie: tuple[float, ...] = ()
    motiu_rebuig: Optional[str] = None
    detall_rebuig: str = ""


def _rounded(value: Any, nd: int) -> Hashable:
    if isinstance(value, (list, tuple)):
        return tuple(_rounded(v, nd) for v in value)
    try:
        return round(float(value), nd)
    except (TypeError, ValueError):
        return str(value)


def _volume_key(h: dict[str, Any]) -> Hashable:
    return (
        _rounded(h.get("ImageOrientationPatient"), 4),
        int(h.get("Rows", -1)),
        int(h.get("Columns", -1)),
        _rounded(h.get("PixelSpacing"), 4),
        tuple(str(t).upper() for t in (h.get("ImageType") or [])),
        _rounded(h.get("EchoTime"), 3),
        _rounded(h.get("DiffusionBValue"), 1),
    )


def group_slices(records: list[SliceRecord]) -> list[SliceGroup]:
    """Agrupa per (carpeta, SeriesInstanceUID) i divideix en volums homogenis.

    L'ordre del resultat és determinista (per carpeta, després per ordre d'aparició).
    """
    by_series: dict[tuple[str, str], list[SliceRecord]] = defaultdict(list)
    for rec in records:
        by_series[(str(rec.path.parent), rec.series_key)].append(rec)

    groups: list[SliceGroup] = []
    for skey in sorted(by_series):
        recs = by_series[skey]
        tes = sorted({round(float(r.header["EchoTime"]), 3) for r in recs
                      if isinstance(r.header.get("EchoTime"), (int, float))})
        sub: dict[Hashable, SliceGroup] = {}
        missing = SliceGroup(clau_serie=skey, echo_times_serie=tuple(tes))
        for rec in sorted(recs, key=lambda r: r.path.name):
            if any(t not in rec.header for t in _GEOMETRY_TAGS):
                missing.talls.append(rec)
                continue
            vk = _volume_key(rec.header)
            if vk not in sub:
                sub[vk] = SliceGroup(clau_serie=skey, echo_times_serie=tuple(tes))
            sub[vk].talls.append(rec)
        if missing.talls:
            missing.motiu_rebuig = "GEOMETRIA_ABSENT"
            missing.detall_rebuig = "talls sense ImagePositionPatient/ImageOrientationPatient/PixelSpacing"
            groups.append(missing)
        for g in sub.values():
            err = next((r.error for r in g.talls if r.error is not None), None)
            if err is not None:
                g.motiu_rebuig, g.detall_rebuig = err.codi, str(err)
            groups.append(g)
    return groups
