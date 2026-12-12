"""Pla B de cuixa. Les propostes per compartiment es mantenen fora de la ruta per múscul.

Ronda 2 (R1):

- **JO-12** · ``SegmentThighs`` conserva el resultat C1 a la graella completa del T1 (``seg``) i hi
  calcula les mesures C2 (``calcula_c2``, JA-15) al mateix worker. Cada canvi (nova segmentació,
  correcció, tancar l'estudi) incrementa ``Session.compartiments_rev``: una resposta d'un càlcul
  anterior es descarta (``RESULTAT_ANTIC``) i no substitueix mai les mesures vigents (C4).
- **JO-11** · ``CorrectThighContour`` aplica un polígon (o l'esborra) amb ``aplica_correccio`` (PO-11):
  l'original no es toca, un solapament es rebutja sense canviar res i ``undo`` torna a la versió
  anterior.
- **JO-14** · ``ReviewCompartments``: decisió del metge per regió (acceptar, rebutjar, no avaluable).
  Una decisió val per a una versió de contorns: si una correcció afecta la regió (o la seva parella
  o el seu greix), la decisió s'invalida i torna a estar pendent.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field, replace
from typing import Any, Optional

import numpy as np

from muscledecode.app.session import AuditEntry, Session
from muscledecode.model.types import MuscleMask
from muscledecode.processing.segmentation import CompartmentSegmenter, SegmentationError
from muscledecode.processing.segmentation.base import SegmentationResult

DECISIONS_COMPARTIMENT = ("acceptada", "rebutjada", "no_avaluable")


@dataclass(frozen=True)
class CompartmentDecision:
    decisio: str
    versio: int
    usuari: Optional[str] = None
    motiu: Optional[str] = None


@dataclass(frozen=True)
class ThighPreview:
    first: int
    last: int
    source: str
    masks: dict[str, MuscleMask]
    area_mm2: dict[str, np.ndarray]
    omissions: dict[int, str]
    slices: tuple[int, ...]
    seg: Optional[SegmentationResult] = None   # C1 a la graella completa del T1 (JO-12)
    c2: Any = None                              # processing.quantification.resultat_c2.ResultatC2
    c2_error: Optional[str] = None
    avisos: tuple[str, ...] = ()
    mapes: dict = field(default_factory=dict)   # id_regio → ResultatGreixT1 (heatmap de la pantalla «Estudi»)

    @property
    def versio(self) -> int:
        return self.seg.versio if self.seg is not None else 1

    @property
    def summary(self) -> str:
        return (f"{self.source} · talls {self.first + 1}–{self.last + 1} · "
                f"{len(self.slices)} amb contorns · {len(self.omissions)} amb omissions")


def _readonly(a: np.ndarray) -> np.ndarray:
    a.flags.writeable = False
    return a


def _preview(seg: SegmentationResult, source: str, vol, c2=None, c2_error=None, avisos=(),
             mapes=None) -> ThighPreview:
    first, last = seg.interval
    aff = vol.geometry.affine_ras
    pixel_mm2 = float(np.linalg.norm(np.cross(aff[:3, 0], aff[:3, 1])))
    areas, active = {}, np.zeros(vol.data.shape[0], dtype=bool)
    for rid, mask in seg.masks.items():
        areas[rid] = _readonly(np.asarray(mask.data, bool).sum(axis=(1, 2)) * pixel_mm2)
        active |= areas[rid] > 0
    omissions: dict[int, str] = {}
    for om in seg.omissions.values():
        for k, reason in om.items():
            omissions.setdefault(int(k), reason)
    if not seg.omissions:
        omissions = {int(k): r for k, r in seg.talls_sense_segmentacio.items()}
    return ThighPreview(first, last, source, dict(seg.masks), areas, dict(sorted(omissions.items())),
                        tuple(int(k) for k in np.flatnonzero(active)), seg, c2, c2_error, tuple(avisos),
                        dict(mapes or {}))


def _mapes_greix(vol, seg: SegmentationResult) -> dict:
    """Heatmap dels compartiments: probabilitat de greix per vòxel amb el mateix model que les mesures
    (Ĩ amb fons i greix subcutani, GMM de 2 components amb ajust conjunt). Només per mostrar-lo: si
    falla, no hi ha heatmap i les mesures no canvien."""
    try:
        from muscledecode.processing.preproc import relative_intensity_t1_detallat
        from muscledecode.processing.quantification.fat_t1 import fat_t1_tots
        forma = vol.data.shape
        refs = {}
        for nom in ("fons", "greix_subcutani"):
            r = seg.referencies.get(nom)
            refs[nom] = np.asarray(r, bool) if r is not None and np.shape(r) == forma else np.zeros(forma, bool)
        rel, _ = relative_intensity_t1_detallat(vol, refs)
        res = fat_t1_tots(rel, seg.masks, metode="gmm2", abast="conjunt", focus_min_mm2="pendent",
                          ancorar_greix=True, variancia_comuna=True)
        return {rid: r for rid, r in res.items() if getattr(r, "prob_greix", None) is not None}
    except Exception:  # noqa: BLE001
        return {}


def _mesura(s: Session, vol, seg: SegmentationResult):
    """Mesures C2 (JA-15) amb els efectes del QC de compartiments (PO-12). Mai aixeca: l'error es
    mostra al metge i els contorns continuen revisables (JO-12)."""
    from muscledecode.processing.quantification.resultat_c2 import ConfiguracioC2, calcula_c2
    first, last = seg.interval
    efectes, volum_permes, avisos = None, False, []
    try:
        from muscledecode.processing.qc.compartments import (efectes_compartiments, interval_continu,
                                                             qc_compartiments)
        fused = s.fused.get("T1")
        qcc = qc_compartiments(s.qc, [v.series for v in s.volumes.values()], s.volumes, fused,
                               seg.masks, seg.referencies)
        volum_permes, motius = interval_continu(qcc, first, last)
        volum_permes = bool(volum_permes)
        avisos += [str(m) for m in motius]
        efectes = {rid: efectes_compartiments(qcc, rid, first, last) for rid in seg.masks}
    except Exception as e:                                  # QC no disponible: sense volum ni efectes
        avisos.append(f"QC de compartiments no disponible ({type(e).__name__})")
    try:
        c2 = calcula_c2(vol, seg, interval=(first, last), versio_contorns=seg.versio,
                        config=ConfiguracioC2(volum_permes=volum_permes, unions_estimades=()),
                        exclusions_qc={}, efectes_qc=efectes,
                        transformacions=tuple(str(t) for t in (getattr(vol, "transformacions", None) or ())))
        return c2, None, tuple(avisos)
    except Exception as e:
        return None, f"No s'han pogut calcular les mesures ({type(e).__name__}: {e})", tuple(avisos)


def _check_fresh(s: Session, rev: int) -> None:
    if s.compartiments_rev != rev or not s.is_open:
        raise SegmentationError("RESULTAT_ANTIC", "el resultat correspon a una versió anterior i es descarta")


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
        s.reset_compartiments()
        rev = s.compartiments_rev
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

        def full(a) -> np.ndarray:
            a = np.asarray(a)
            out = np.zeros(vol.data.shape, dtype=a.dtype)
            out[selection] = a
            return _readonly(out)

        seg = dataclasses.replace(
            result,
            masks={rid: replace(m, data=full(m.data), geometry=vol.geometry) for rid, m in result.masks.items()},
            referencies={n: full(r) for n, r in result.referencies.items() if np.shape(r) == crop.data.shape},
            omissions={rid: {int(k) + first: r for k, r in om.items()} for rid, om in result.omissions.items()},
            talls_sense_segmentacio={int(k) + first: r for k, r in result.talls_sense_segmentacio.items()},
            geometry=vol.geometry, interval=(first, last), versio=1)
        c2, err, avisos = _mesura(s, vol, seg)
        _check_fresh(s, rev)
        preview = _preview(seg, source, vol, c2, err, avisos, _mapes_greix(vol, seg))
        s.compartiments = preview
        s.compartiments_rev += 1
        s.audit.append(AuditEntry("compartiments", preview.summary, usuari=s.usuari))
        return preview


class CorrectThighContour:
    """JO-11/JO-12: correcció d'un contorn de compartiment en un tall, i desfer."""

    def __init__(self, session: Session):
        self.session = session

    def execute(self, id_regio: str, tall: int, poligon_rc) -> Any:
        """``poligon_rc``: vèrtexs ``(fila, columna)`` del tall; buit (``(0, 2)``) esborra la regió."""
        from muscledecode.processing.segmentation.correction import aplica_correccio
        from muscledecode.processing.segmentation.edit import ContourEditError
        s = self.session
        p = s.compartiments
        if p is None or p.seg is None:
            raise ContourEditError("SENSE_CONTORNS", "cal segmentar les cuixes abans de corregir")
        rev = s.compartiments_rev
        vol = s.derived[p.source]
        pol = np.asarray(poligon_rc, dtype=float).reshape(-1, 2)
        corr = aplica_correccio(p.seg, vol, id_regio, {int(tall): pol})
        if not corr.acceptada:
            s.audit.append(AuditEntry("correccio_rebutjada", f"{id_regio} · tall {int(tall) + 1} · {corr.motiu}",
                                      usuari=s.usuari))
            return corr
        c2, err, avisos = _mesura(s, vol, corr.resultat)
        _check_fresh(s, rev)
        nova = _preview(corr.resultat, p.source, vol, c2, err, avisos, _mapes_greix(vol, corr.resultat))
        afectades = set()
        for regs in corr.dependencies.values():
            afectades |= {r for r in regs if r in p.seg.masks}
        decisions = {}
        for rid, d in s.compartiments_decisions.items():
            if rid in afectades:
                s.audit.append(AuditEntry("decisio_invalidada", f"{rid} · versió {d.versio}", usuari=s.usuari))
            elif d.versio == p.versio:                       # no afectada: continua vàlida
                decisions[rid] = replace(d, versio=nova.versio)
        s.compartiments_historial.append((p, dict(s.compartiments_decisions)))
        s.compartiments_decisions = decisions
        s.compartiments = nova
        s.compartiments_rev += 1
        accio = "esborra" if len(pol) == 0 else "redibuixa"
        s.audit.append(AuditEntry("correccio_contorn", f"{id_regio} · tall {int(tall) + 1} · {accio} · "
                                  f"versió {nova.versio}", usuari=s.usuari))
        return corr

    def can_undo(self) -> bool:
        return bool(self.session.compartiments_historial)

    def undo(self) -> Optional[ThighPreview]:
        s = self.session
        if not s.compartiments_historial:
            return None
        s.compartiments, s.compartiments_decisions = s.compartiments_historial.pop()
        s.compartiments_rev += 1
        s.audit.append(AuditEntry("desfer_correccio", f"versió {s.compartiments.versio}", usuari=s.usuari))
        return s.compartiments


class ReviewCompartments:
    """JO-14: revisió de les sis regions per part del metge."""

    def __init__(self, session: Session):
        self.session = session

    def regions(self) -> list[str]:
        p = self.session.compartiments
        return sorted(p.masks) if p else []

    def status(self, rid: str) -> str:
        s, p = self.session, self.session.compartiments
        d = s.compartiments_decisions.get(rid)
        if p is None or d is None or d.versio != p.versio:
            return "pendent"
        return d.decisio

    def pending(self) -> list[str]:
        return [r for r in self.regions() if self.status(r) == "pendent"]

    def complete(self) -> bool:
        p = self.session.compartiments
        return bool(p and p.c2 is not None and self.regions() and not self.pending())

    def decide(self, ids, decisio: str, motiu: Optional[str] = None) -> None:
        from muscledecode.app.session import valida_usuari
        s, p = self.session, self.session.compartiments
        if decisio not in DECISIONS_COMPARTIMENT:
            raise ValueError(f"decisió desconeguda: {decisio}")
        if p is None:
            raise ValueError("no hi ha compartiments per revisar")
        usuari = valida_usuari(s.usuari or "")
        for rid in ids:
            if rid not in p.masks:
                raise ValueError(f"regió desconeguda: {rid}")
            s.compartiments_decisions[rid] = CompartmentDecision(decisio, p.versio, usuari, motiu)
            s.audit.append(AuditEntry("decisio_compartiment", f"{rid} · {decisio} · versió {p.versio}",
                                      usuari=usuari))

    def reopen(self, ids) -> None:
        s = self.session
        for rid in ids:
            if s.compartiments_decisions.pop(rid, None) is not None:
                s.audit.append(AuditEntry("reobrir_compartiment", rid, usuari=s.usuari))
