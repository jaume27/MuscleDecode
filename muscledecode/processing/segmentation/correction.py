"""Correcció segura d'un contorn sobre un resultat de segmentació (PO-11, protocol amb JO-11).

``aplica_correccio(res, vol, id_regio, poligons)`` envolta ``apply_contour_correction`` (PO-6) i hi
afegeix el que cal per integrar-lo a la sessió:

1. **Validació:** regió coneguda, mateixa graella que el volum, talls dins de ``res.interval``
   (cap contorn fora de l'interval, C1) i polígons vàlids. Als errors de PO-6 s'afegeix
   ``POLIGON_AUTOINTERSECAT`` (un polígon en forma de 8 no té interior ben definit). Una entrada
   invàlida aixeca ``ContourEditError`` i no canvia res.
2. **Solapaments:** si la màscara nova trepitja una altra regió als talls corregits, la correcció
   es **rebutja** (``acceptada=False``, ``motiu="SOLAPAMENT"``). ``solapaments`` diu quines
   regions i quants vòxels. El resultat que es retorna és **el mateix objecte**: ni versió ni
   referències canvien. La UI ho ensenya i el metge redibuixa (o primer corregeix l'altra regió).
3. **Acceptada:** resultat nou amb ``versio + 1``. L'original no es toca. Als talls corregits:
   - Les omissions de la regió desapareixen: el metge l'ha avaluat. Esborrar-la no és una omissió,
     és un zero mesurat.
   - Les referències **automàtiques** que depenen de l'envolupant dels músculs (``greix_subcutani``)
     es recalculen. Les del context (dibuixades o lliurades) i les que no en depenen (``cos``,
     ``fons``, ``femur``) es conserven.
4. **Dependències** per al recàlcul (C4): la regió (àrea i volum), la parella contralateral
   (asimetria) i, si ha canviat ``greix_subcutani`` en algun tall, totes les regions amb contorn en
   aquests talls (la intensitat relativa en depèn).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

import numpy as np

from muscledecode.model.types import ImageVolume

from .base import SegmentationResult
from .edit import ContourEditError, apply_contour_correction
from .references import referencies_automatiques

# Referències que es deriven de l'envolupant dels músculs i s'han de recalcular quan canvia
REFERENCIES_DEPENENTS = ("greix_subcutani",)


@dataclass(frozen=True)
class CorrectionResult:
    acceptada: bool
    resultat: SegmentationResult
    regio: str
    talls: tuple[int, ...]
    motiu: Optional[str] = None
    solapaments: dict[str, int] = field(default_factory=dict)       # id_regio → vòxels compartits
    referencies_recalculades: tuple[str, ...] = ()
    dependencies: dict[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def versio(self) -> int:
        return self.resultat.versio


def _orient(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _talla(p1, p2, q1, q2) -> bool:
    d1, d2 = _orient(q1, q2, p1), _orient(q1, q2, p2)
    d3, d4 = _orient(p1, p2, q1), _orient(p1, p2, q2)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and 0 not in (d1, d2, d3, d4)


def es_autointersecat(poligon: Any) -> bool:
    """``True`` si dues arestes no consecutives del polígon tancat es creuen."""
    p = np.asarray(poligon, dtype=np.float64)
    n = len(p)
    if n < 4:
        return False
    for i in range(n):
        a1, a2 = p[i], p[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue  # arestes contigües pel tancament
            if _talla(a1, a2, p[j], p[(j + 1) % n]):
                return True
    return False


def _parella(rid: str) -> Optional[str]:
    for a, b in ((".D", ".E"), (".E", ".D")):
        if rid.endswith(a):
            return rid[: -len(a)] + b
    return None


def aplica_correccio(res: SegmentationResult, vol: ImageVolume, id_regio: str,
                     poligons: Mapping[int, Any],
                     params_referencies: Optional[Mapping[str, Any]] = None) -> CorrectionResult:
    """Vegeu el docstring del mòdul."""
    if id_regio not in res.masks:
        raise ContourEditError("REGIO_DESCONEGUDA", f"{id_regio} no és al resultat")
    if not poligons:
        raise ContourEditError("CORRECCIO_BUIDA", "cap tall a corregir")
    data_vol = np.asarray(vol.data)
    mask = res.masks[id_regio]
    if data_vol.shape != np.asarray(mask.data).shape or (
            res.geometry is not None
            and not np.allclose(vol.geometry.affine_ras, res.geometry.affine_ras, atol=1e-4)):
        raise ContourEditError("GEOMETRIA_INCOMPATIBLE", "el volum i el resultat no són a la mateixa graella")
    talls = tuple(sorted(int(k) for k in poligons))
    if res.interval is not None:
        a, b = res.interval
        fora = [k for k in talls if not a <= k <= b]
        if fora:
            raise ContourEditError("TALL_FORA_INTERVAL", f"talls {fora} fora de l'interval {a}–{b}")
    for k, pol in poligons.items():
        if np.size(pol) and es_autointersecat(pol):
            raise ContourEditError("POLIGON_AUTOINTERSECAT", f"tall {k}: el polígon es creua amb ell mateix")

    nova = apply_contour_correction(mask, poligons)  # valida forma, rang i vèrtexs (PO-6)
    nd = np.asarray(nova.data)
    solap = {}
    for rid, m in res.masks.items():
        if rid == id_regio:
            continue
        n = int((nd[list(talls)] & np.asarray(m.data, bool)[list(talls)]).sum())
        if n:
            solap[rid] = n
    if solap:
        return CorrectionResult(False, res, id_regio, talls, "SOLAPAMENT", dict(sorted(solap.items())))

    masks = dict(res.masks)
    masks[id_regio] = nova
    omissions = {rid: dict(om) for rid, om in res.omissions.items()}
    for k in talls:
        omissions.get(id_regio, {}).pop(k, None)

    refs = dict(res.referencies)
    recalc: list[str] = []
    canviats: set[int] = set()
    auto = [n for n in REFERENCIES_DEPENENTS if n in refs and res.origen_referencies.get(n) == "automatica"]
    if auto:
        noves = referencies_automatiques(vol, masks, params_referencies)
        for nom in auto:
            arr = np.array(refs[nom], dtype=bool, copy=True)
            antic = arr[list(talls)].copy()
            arr[list(talls)] = noves[nom][list(talls)]
            for i, k in enumerate(talls):
                if not np.array_equal(antic[i], arr[k]):
                    canviats.add(k)
            arr.flags.writeable = False
            refs[nom] = arr
            recalc.append(nom)

    nou = dataclasses.replace(res, masks=masks, referencies=refs, omissions=omissions, versio=res.versio + 1)
    deps: dict[str, tuple[str, ...]] = {"area": (id_regio,)}
    par = _parella(id_regio)
    if par in res.masks:
        deps["asimetria"] = tuple(sorted({id_regio, par}))
    if canviats:
        ks = sorted(canviats)
        deps["greix_t1"] = tuple(sorted(rid for rid, m in masks.items() if np.asarray(m.data)[ks].any()
                                        or rid == id_regio))
        deps["talls_referencies"] = tuple(str(k) for k in ks)
    else:
        deps["greix_t1"] = (id_regio,)
    return CorrectionResult(True, nou, id_regio, talls, None, {}, tuple(recalc), deps)
