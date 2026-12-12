"""Comprovacions de qualitat individuals [PS 2.5], secció 9.2 del document mestre.

Cada funció és pura (no escriu res, no modifica les entrades) i retorna mesures contínues; la decisió
(incidència, capacitat) la pren `report.run_qc`. Els llindars marcats com a PROPOSTA no surten de cap
font i estan pendents de calibrar (vegeu `docs/r2_fusio_estacions_qc.md`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

import numpy as np
from scipy import ndimage

_INPLANE = np.zeros((3, 3, 3), dtype=bool)
_INPLANE[1] = ndimage.generate_binary_structure(2, 1)
_RAYLEIGH_MEAN_FACTOR = float(np.sqrt(np.pi / 2))  # E[|n|] = σ·√(π/2) per a soroll Rician sense senyal


@dataclass(frozen=True)
class BackgroundStats:
    """Senyal al fons en les dues direccions del pla.

    ``ratio_y`` = mitjana del fons a la franja «sobre/sota» del cos (mateixes x que el cos, fora del
    rang y del cos) dividida per la mitjana a la franja «esquerra/dreta». Si la fase és en y, els
    fantasmes (ghosting) apareixen a la primera franja i ``ratio_y > 1``.
    """

    mean_stripe_y: float
    mean_stripe_x: float
    n_stripe_y: int
    n_stripe_x: int
    ratio_y: float
    sigma_rayleigh: Optional[float]  # σ del soroll estimat a la franja x (menys exposada a fantasmes en y)
    snr: Optional[float]  # mediana del cos / σ


def background_stats(data: np.ndarray, body: np.ndarray, margin_px: int = 3, min_voxels: int = 50) -> Optional[BackgroundStats]:
    """Estadístiques del fons per a ghosting i SNR. ``None`` si el cos és buit o si alguna franja
    té menys de ``min_voxels`` vòxels (cos que omple el FOV)."""
    data = np.asarray(data, dtype=np.float32)
    if body.shape != data.shape or not body.any():
        return None
    finite = np.isfinite(data)
    near_body = ndimage.binary_dilation(body, structure=_INPLANE, iterations=max(int(margin_px), 0)) if margin_px > 0 else body
    background = finite & ~near_body
    rows = body.any(axis=(0, 2))
    cols = body.any(axis=(0, 1))
    y_in = np.zeros_like(rows)
    x_in = np.zeros_like(cols)
    r, c = np.flatnonzero(rows), np.flatnonzero(cols)
    y_in[r[0] : r[-1] + 1] = True
    x_in[c[0] : c[-1] + 1] = True
    stripe_y = background & x_in[None, None, :] & ~y_in[None, :, None]
    stripe_x = background & y_in[None, :, None] & ~x_in[None, None, :]
    ny, nx = int(stripe_y.sum()), int(stripe_x.sum())
    if ny < min_voxels or nx < min_voxels:
        return None
    my, mx = float(data[stripe_y].mean()), float(data[stripe_x].mean())
    if mx > 0:
        ratio = my / mx
    else:
        ratio = 1.0 if my <= 0 else float("inf")
    sigma = mx / _RAYLEIGH_MEAN_FACTOR if mx > 0 else None
    signal = float(np.median(data[body & finite]))
    snr = signal / sigma if sigma else None
    return BackgroundStats(my, mx, ny, nx, float(ratio), sigma, snr)


def ghosting_score(
    stats: BackgroundStats, phase_axis: Optional[Literal["y", "x"]], ratio_saturation: float
) -> tuple[float, float]:
    """Puntuació 0–1 (1 = sense ghosting) i ràtio fase/freqüència usada.

    Si no se sap la direcció de fase, es pren la direcció amb més senyal al fons (``max(r, 1/r)``).
    Mapatge lineal (PROPOSTA, no calibrat): ràtio 1 → 1,0; ràtio ≥ ``ratio_saturation`` → 0,0.
    """
    r = stats.ratio_y
    if phase_axis == "y":
        ratio = r
    elif phase_axis == "x":
        ratio = 1.0 / r if r > 0 else float("inf")
    else:
        ratio = max(r, 1.0 / r) if r > 0 else float("inf")
    if not np.isfinite(ratio):
        return 0.0, float(ratio)
    score = 1.0 - (ratio - 1.0) / (ratio_saturation - 1.0)
    return float(np.clip(score, 0.0, 1.0)), float(ratio)


@dataclass(frozen=True)
class TruncationResult:
    buida: bool
    en_pla: bool  # toca la vora de l'array o una zona sense dades (NaN) dins del tall
    en_z: bool  # present al primer/últim tall o al costat d'un tall buit (buit de cobertura)
    talls: tuple[int, int] | None


def nodata_maps(image: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """``(sense_dades_en_pla, tall_buit)`` d'un volum fusionat. Es calcula un sol cop per volum."""
    nodata = ~np.isfinite(image)
    empty_slice = nodata.all(axis=(1, 2))  # buits de cobertura: compten com a vora en z, no en pla
    return nodata & ~empty_slice[:, None, None], empty_slice


def mask_truncation(
    mask: np.ndarray, image: np.ndarray, maps: Optional[tuple[np.ndarray, np.ndarray]] = None
) -> TruncationResult:
    """Comprova si una màscara de múscul toca la vora del FOV (en pla o en z).

    ``maps`` és el resultat de `nodata_maps(image)`, per no recalcular-lo per a cada màscara.
    """
    m = np.asarray(mask, dtype=bool)
    if m.shape != image.shape:
        raise ValueError(f"la màscara {m.shape} no té la geometria del volum {image.shape}")
    if not m.any():
        return TruncationResult(True, False, False, None)
    nodata_inplane, empty_slice = maps if maps is not None else nodata_maps(image)
    # Tot es calcula dins de la caixa de la màscara (+1 vòxel en pla): cost O(caixa), no O(volum).
    zs = np.flatnonzero(m.any(axis=(1, 2)))
    ys = np.flatnonzero(m.any(axis=(0, 2)))
    xs = np.flatnonzero(m.any(axis=(0, 1)))
    border = ys[0] == 0 or ys[-1] == m.shape[1] - 1 or xs[0] == 0 or xs[-1] == m.shape[2] - 1
    box = np.s_[zs[0] : zs[-1] + 1, max(ys[0] - 1, 0) : ys[-1] + 2, max(xs[0] - 1, 0) : xs[-1] + 2]
    touches_nodata = bool((ndimage.binary_dilation(m[box], structure=_INPLANE) & nodata_inplane[box]).any())
    k0, k1 = int(zs[0]), int(zs[-1])
    en_z = (
        k0 == 0
        or k1 == m.shape[0] - 1
        or bool(empty_slice[zs].any())  # la màscara travessa (o és dins d') un buit
        or bool(empty_slice[k0 - 1])
        or bool(empty_slice[k1 + 1])
    )
    return TruncationResult(False, bool(border or touches_nodata), bool(en_z), (k0, k1))


@dataclass(frozen=True)
class FFRangeResult:
    minim: float
    maxim: float
    fraccio_fora_rang: float
    n_finits: int


def ff_range(ff: np.ndarray, lo: float, hi: float) -> Optional[FFRangeResult]:
    """Rang físic d'un mapa FF ja escalat (RescaleSlope/Intercept aplicats per `io`)."""
    values = np.asarray(ff, dtype=np.float64)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return None
    outside = (values < lo) | (values > hi)
    return FFRangeResult(float(values.min()), float(values.max()), float(outside.mean()), int(values.size))


def ff_subcutaneous_median(ff: np.ndarray, subcutaneous: np.ndarray) -> Optional[float]:
    """Mediana del mapa FF dins del greix subcutani (ha de ser 80–100 % segons [PS])."""
    sel = np.asarray(subcutaneous, dtype=bool) & np.isfinite(ff)
    return float(np.median(ff[sel])) if sel.any() else None


def fat_water_swap_clusters(ff: np.ndarray, subcutaneous: np.ndarray, threshold: float, min_voxels: int) -> list[dict]:
    """Clústers connexos (3D, connectivitat 6) de greix subcutani amb FF < ``threshold``.

    Retorna, per clúster, el rang de talls i el nombre de vòxels. Quins músculs queden afectats
    no es decideix aquí (no està definit a cap font).
    """
    low = np.asarray(subcutaneous, dtype=bool) & np.isfinite(ff) & (ff < threshold)
    if not low.any():
        return []
    labels, n = ndimage.label(low)
    sizes = np.bincount(labels.ravel(), minlength=n + 1)
    clusters = []
    for lab, sl in enumerate(ndimage.find_objects(labels), start=1):
        if sl is None or sizes[lab] < min_voxels:
            continue
        clusters.append({"talls": (int(sl[0].start), int(sl[0].stop - 1)), "n_voxels": int(sizes[lab])})
    return clusters


def bone_axis_angles(
    bone: np.ndarray, affine: np.ndarray, min_area_voxels: int = 10, min_slices: int = 3
) -> list[dict]:
    """Angle entre l'eix llarg d'un os (fèmur o tíbia) i la normal del tall, per costat.

    Per a cada tall i cada costat (signe de la coordenada RAS x, mai l'índex de columna) es pren el
    centroide en mm del component connex més gran de la màscara d'os. L'eix és la direcció principal
    (PCA) dels centroides. Retorna ``{"lateralitat", "angle_graus", "n_talls"}`` per a cada costat amb
    almenys ``min_slices`` talls; si en té menys, ``angle_graus`` és ``None``.
    """
    bone = np.asarray(bone, dtype=bool)
    affine = np.asarray(affine, dtype=np.float64)
    normal = affine[:3, 2] / np.linalg.norm(affine[:3, 2])
    centroids: dict[str, list[np.ndarray]] = {"D": [], "E": []}
    for k in np.flatnonzero(bone.any(axis=(1, 2))):
        labels, n = ndimage.label(bone[k])
        if n == 0:
            continue
        sizes = np.bincount(labels.ravel(), minlength=n + 1)
        best: dict[str, tuple[int, np.ndarray]] = {}
        for lab in range(1, n + 1):
            if sizes[lab] < min_area_voxels:
                continue
            j, i = np.nonzero(labels == lab)
            ras = affine @ np.array([i.mean(), j.mean(), float(k), 1.0])
            side = "D" if ras[0] > 0 else "E"
            if side not in best or sizes[lab] > best[side][0]:
                best[side] = (int(sizes[lab]), ras[:3])
        for side, (_, c) in best.items():
            centroids[side].append(c)
    out = []
    for side, pts in centroids.items():
        if not pts:
            continue
        if len(pts) < min_slices:
            out.append({"lateralitat": side, "angle_graus": None, "n_talls": len(pts)})
            continue
        p = np.asarray(pts)
        axis = np.linalg.svd(p - p.mean(axis=0), full_matrices=False)[2][0]
        cosang = abs(float(axis @ normal))
        out.append({"lateralitat": side, "angle_graus": float(np.degrees(np.arccos(min(cosang, 1.0)))), "n_talls": len(pts)})
    return out


def nodata_slice_runs(image: np.ndarray) -> list[tuple[int, int]]:
    """Trams ``(k0, k1)`` inclusius de talls sense cap dada (tot NaN) d'un volum fusionat (PO-12)."""
    data = np.asarray(image)
    if data.ndim != 3 or not np.issubdtype(data.dtype, np.floating):
        return []
    buit = ~np.isfinite(data).any(axis=(1, 2))
    runs, k = [], 0
    while k < buit.size:
        if buit[k]:
            k1 = k
            while k1 + 1 < buit.size and buit[k1 + 1]:
                k1 += 1
            runs.append((k, k1))
            k = k1 + 1
        else:
            k += 1
    return runs
