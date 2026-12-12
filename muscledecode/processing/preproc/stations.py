"""Fusió d'estacions (blocs) en un únic volum [PS 2.2], secció 9.2 del document mestre.

Principis que es compleixen aquí:

- Ordre per posició física, mai pel nom o per l'ordre d'entrada. Sortida en ordre pelvis → peu.
- Graella comuna: resolució en pla de l'estació més fina; **gruix i espaiat originals en z**.
  Mai s'interpola entre talls separats per un buit: el buit queda com a talls NaN.
- Imatges ponderades (``weighted=True``): ajust lineal d'intensitat al solapament + pesos lineals.
- Mapes quantitatius (``weighted=False``): sense ajust ni barreja; al solapament mana l'estació més
  lluny de la vora del FOV, i en pla es fa servir el veí més proper (cap valor s'interpola).
- Es detecta el moviment entre estacions al solapament (> 1 vòxel). **No es corregeix**: el registre
  rígid amb ANTsPy (informació mútua) que demana [PS] està pendent (vegeu la documentació).
- Els volums d'entrada no es modifiquen mai i no s'escriu res al disc.

Aquest mòdul no importa `muscledecode.model` (encara no existeix a `main`): fa servir els camps
documentats a la secció 8 i construeix els objectes de sortida amb `dataclasses.replace` sobre els
d'entrada, de manera que retorna el mateix tipus que rep.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Optional, Sequence

import numpy as np
from skimage.filters import threshold_otsu, window
from skimage.registration import phase_cross_correlation

from ._geometry import QUANTITATIVE_SEQUENCES, AxisFrame, GeometryError, frame_of, seq_name

_EPS_IDX = 1e-6  # tolerància en unitats d'índex per decidir si un punt cau dins del FOV


class StationFusionError(ValueError):
    """La fusió no es pot fer de manera segura. ``codi`` identifica el motiu (codi intern de R2,
    no és un codi `no_avaluable` del JSON)."""

    def __init__(self, codi: str, missatge: str):
        super().__init__(f"[{codi}] {missatge}")
        self.codi = codi


@dataclass
class FusedVolume:
    """Resultat de `fuse_stations`. Els quatre primers camps són els de la PROPOSTA (secció 9.2);
    la resta són ampliacions de R2 amb valor per defecte (traçabilitat)."""

    volume: Any  # ImageVolume fusionat; NaN = sense dades (fora de FOV o buit de cobertura)
    estacions: list[tuple[Optional[str], str]]  # (estació, series_uid), ordre pelvis → peu
    buits_mm: list[tuple[float, float]]  # cobertura.buits_mm: (min, max) de coordenada S (RAS z)
    moviment_entre_estacions: bool
    talls_per_estacio: dict[str, tuple[int, int]] = field(default_factory=dict)  # uid → [k0, k1] inclusius
    residu_z_mm: dict[str, float] = field(default_factory=dict)  # uid → desalineació absorbida
    ajust_intensitat: dict[str, dict] = field(default_factory=dict)  # uid → {"a", "b", "n", "estat"}
    moviment_detall: list[dict] = field(default_factory=list)  # un element per parell solapat


@dataclass
class _Station:
    index: int  # posició a la llista d'entrada
    vol: Any
    data: np.ndarray  # còpia float32 (z, y, x)
    frame: AxisFrame
    uid: str
    estacio: Optional[str]
    centre_s: float  # coordenada S (RAS z) del centre del bloc
    k0: int = 0  # primer índex a la graella comuna


def fuse_stations(
    vols: Sequence[Any],
    weighted: bool,
    *,
    z_tol_frac: float = 0.25,
    spacing_rel_tol: float = 0.01,
    orient_tol: float = 1e-3,
    duplicate_overlap_frac: float = 0.9,
    motion_threshold_vox: float = 1.0,
    min_fit_voxels: int = 50,
    max_voxels: int = 200_000_000,
) -> FusedVolume:
    """Fusiona les estacions d'una mateixa seqüència en un volum sobre una graella comuna.

    Args:
        vols: `ImageVolume` d'una sola seqüència, ja llegits i orientats per `io` (R1).
        weighted: ``True`` per a imatges ponderades (T1, STIR, Dixon W/F/IP/OP); ``False`` per a
            mapes quantitatius (FF/PDFF, mapa T2).
        z_tol_frac: desalineació màxima dels talls respecte de la graella, en fracció de l'espaiat.
            Per sota s'absorbeix (i es registra a ``residu_z_mm``); per sobre, error ``DESALINEACIO_Z``.
        spacing_rel_tol: diferència relativa màxima de l'espaiat entre talls entre estacions.
        orient_tol: tolerància per considerar iguals les matrius de direcció.
        duplicate_overlap_frac: si dues estacions comparteixen més d'aquesta fracció dels talls de la
            més curta, es considera sèrie repetida (p. ex. «tibia» i «tibia-2»).
        motion_threshold_vox: desplaçament en pla, en píxels de la graella comuna, a partir del qual
            es marca ``moviment_entre_estacions`` (1 vòxel segons [PS]).
        min_fit_voxels: mínim de vòxels de cos al solapament per fer l'ajust lineal d'intensitat.
        max_voxels: límit de mida de la graella de sortida (protegeix la memòria).

    Raises:
        StationFusionError: amb ``codi`` ``LLISTA_BUIDA``, ``DIMENSIONS``, ``VALORS_NO_FINITS``,
            ``GEOMETRIA``, ``SEQUENCIA_MIXTA``, ``MAPA_PONDERAT``, ``Z_REINICIA``, ``ORIENTACIO``,
            ``ESPAIAT_Z``, ``DESALINEACIO_Z``, ``SERIE_REPETIDA`` o ``GRAELLA_MASSA_GRAN``.
    """
    vols = list(vols)
    if not vols:
        raise StationFusionError("LLISTA_BUIDA", "no hi ha cap estació per fusionar")

    stations = [_load_station(v, i) for i, v in enumerate(vols)]
    _check_compatible(stations, weighted, orient_tol, spacing_rel_tol)

    # Ordre pelvis → peu: de més superior (S gran) a més inferior. Empat → ordre d'entrada.
    stations.sort(key=lambda s: (-s.centre_s, s.index))
    rotation = stations[0].frame.rotation
    sz = float(np.mean([s.frame.spacing[2] for s in stations]))

    # --- Graella en z: ancorada a la primera estació, espaiat comú, talls originals (sense remostreig).
    uz0 = stations[0].frame.origin_frame[2]
    residus: dict[str, float] = {}
    for s in stations:
        offset = (s.frame.origin_frame[2] - uz0) / sz
        shift = int(np.rint(offset))
        residu = (offset - shift) * sz
        if abs(residu) > z_tol_frac * sz:
            raise StationFusionError(
                "DESALINEACIO_Z",
                f"els talls de {s.uid} estan desplaçats {residu:.2f} mm respecte de la graella "
                f"(tolerància {z_tol_frac * sz:.2f} mm); caldria remostrejar en z, que no es fa",
            )
        s.k0 = shift
        residus[s.uid] = float(residu)
    kmin = min(s.k0 for s in stations)
    for s in stations:
        s.k0 -= kmin
    nz_out = max(s.k0 + s.data.shape[0] for s in stations)
    _check_duplicates(stations, duplicate_overlap_frac)

    # --- Graella en pla: resolució de l'estació més fina, extensió = unió dels FOV.
    dx = float(min(s.frame.spacing[0] for s in stations))
    dy = float(min(s.frame.spacing[1] for s in stations))
    x_lo = min(s.frame.origin_frame[0] for s in stations)
    x_hi = max(s.frame.origin_frame[0] + (s.data.shape[2] - 1) * s.frame.spacing[0] for s in stations)
    y_lo = min(s.frame.origin_frame[1] for s in stations)
    y_hi = max(s.frame.origin_frame[1] + (s.data.shape[1] - 1) * s.frame.spacing[1] for s in stations)
    nx_out = int(np.floor((x_hi - x_lo) / dx + 1e-6)) + 1
    ny_out = int(np.floor((y_hi - y_lo) / dy + 1e-6)) + 1
    if nz_out * ny_out * nx_out > max_voxels:
        raise StationFusionError(
            "GRAELLA_MASSA_GRAN",
            f"la graella comuna seria {nz_out}×{ny_out}×{nx_out}; revisa l'espaiat de les estacions",
        )
    ux = x_lo + np.arange(nx_out) * dx
    uy = y_lo + np.arange(ny_out) * dy
    order = 1 if weighted else 0

    out_shape = (nz_out, ny_out, nx_out)
    if weighted:
        num = np.zeros(out_shape, dtype=np.float32)
        wsum = np.zeros(out_shape, dtype=np.float32)
    else:
        out = np.full(out_shape, np.nan, dtype=np.float32)
        best = np.zeros(out_shape, dtype=np.float32)

    ajust: dict[str, dict] = {}
    moviment: list[dict] = []
    covered = np.zeros(nz_out, dtype=bool)
    for idx, s in enumerate(stations):
        f = s.frame
        res = _resample_axis(s.data, 2, (ux - f.origin_frame[0]) / f.spacing[0], order)
        res = _resample_axis(res, 1, (uy - f.origin_frame[1]) / f.spacing[1], order)
        nz = res.shape[0]
        zsl = slice(s.k0, s.k0 + nz)
        overlap = covered[zsl]

        if idx > 0 and overlap.any():
            current = (num[zsl] / np.where(wsum[zsl] > 0, wsum[zsl], np.nan)) if weighted else out[zsl]
            moviment.append(
                _estimate_motion(current[overlap], res[overlap], stations[:idx], s, dx, dy, motion_threshold_vox)
            )
            if weighted:
                a, b, info = _fit_intensity(current[overlap], res[overlap], min_fit_voxels)
                res = a * res + b
                ajust[s.uid] = info
        elif weighted:
            motiu = "estació de referència" if idx == 0 else "sense solapament amb les estacions anteriors"
            ajust[s.uid] = {"a": 1.0, "b": 0.0, "n": 0, "estat": motiu}

        # Distància (en talls) a la vora del FOV en z de l'estació: rampa lineal al solapament.
        k = np.arange(nz, dtype=np.float32)
        dist = np.minimum(k + 1, nz - k)[:, None, None]
        valid = np.isfinite(res)
        if weighted:
            w = np.where(valid, dist, 0).astype(np.float32)
            num[zsl] += np.where(valid, res, 0) * w
            wsum[zsl] += w
        else:
            better = valid & (dist > best[zsl])
            out[zsl] = np.where(better, res, out[zsl])
            best[zsl] = np.where(better, dist, best[zsl])
        covered[zsl] = True

    if weighted:
        with np.errstate(invalid="ignore", divide="ignore"):
            out = np.where(wsum > 0, num / wsum, np.nan).astype(np.float32)
        del num, wsum

    # --- Geometria de sortida (mateixa orientació que les entrades).
    affine = np.eye(4)
    affine[:3, :3] = rotation * np.array([dx, dy, sz])
    affine[:3, 3] = rotation @ np.array([x_lo, y_lo, uz0 + kmin * sz])

    buits = _gaps(covered, affine, nx_out, ny_out)
    ref = stations[0]
    estacions_noms = {s.estacio for s in stations}
    uids = [s.uid for s in stations]
    geometry = _replace(ref.vol.geometry, affine_ras=affine, spacing_mm=(dx, dy, sz))
    series = _replace(
        ref.vol.series,
        series_uid="fusio(" + "+".join(uids) + ")",
        descripcio="Fusió d'estacions: " + ", ".join(f"{s.estacio or '?'}[{s.uid}]" for s in stations),
        estacio_estimada=estacions_noms.pop() if len(estacions_noms) == 1 else None,
        n_talls=nz_out,
        separacio_talls_mm=sz,
        z_reinicia=False,
    )
    traces = list(getattr(ref.vol, "transformacions", []) or [])
    traces.append(
        f"fuse_stations(weighted={weighted}, n_estacions={len(stations)}, "
        f"graella_mm=({dx:.4g}, {dy:.4g}, {sz:.4g}), interp_pla={'lineal' if weighted else 'vei_mes_proper'}, "
        f"z=sense_remostreig)"
    )
    for s in stations:
        prev = getattr(s.vol, "transformacions", []) or []
        if prev and s is not ref:
            traces.append(f"estacio[{s.uid}]: " + "; ".join(prev))
    volume = _replace(ref.vol, data=out, geometry=geometry, series=series, es_original=False, transformacions=traces)

    return FusedVolume(
        volume=volume,
        estacions=[(s.estacio, s.uid) for s in stations],
        buits_mm=buits,
        moviment_entre_estacions=any(m.get("moviment", False) for m in moviment),
        talls_per_estacio={s.uid: (s.k0, s.k0 + s.data.shape[0] - 1) for s in stations},
        residu_z_mm=residus,
        ajust_intensitat=ajust,
        moviment_detall=moviment,
    )


# ---------------------------------------------------------------------------------------------
# Validació
# ---------------------------------------------------------------------------------------------


def _load_station(vol: Any, index: int) -> _Station:
    series = getattr(vol, "series", None)
    uid = str(getattr(series, "series_uid", f"estacio_{index}"))
    raw = np.asarray(getattr(vol, "data", None))
    if raw.ndim != 3 or 0 in raw.shape:
        raise StationFusionError("DIMENSIONS", f"{uid}: s'espera un volum 3D (z, y, x) no buit, no {raw.shape}")
    if raw.dtype == bool or not np.issubdtype(raw.dtype, np.number) or np.issubdtype(raw.dtype, np.complexfloating):
        raise StationFusionError("DIMENSIONS", f"{uid}: tipus de dades no suportat {raw.dtype}")
    data = raw.astype(np.float32, copy=True)  # mai es modifica l'original (és read-only)
    if np.isinf(data).any():
        raise StationFusionError("VALORS_NO_FINITS", f"{uid}: conté valors infinits")
    if not np.isfinite(data).any():
        raise StationFusionError("VALORS_NO_FINITS", f"{uid}: no té cap vòxel finit")
    try:
        frame = frame_of(vol.geometry)
    except GeometryError as exc:
        raise StationFusionError("GEOMETRIA", f"{uid}: {exc}") from exc
    affine = np.asarray(vol.geometry.affine_ras, dtype=np.float64)
    nz, ny, nx = data.shape
    centre = affine @ np.array([(nx - 1) / 2, (ny - 1) / 2, (nz - 1) / 2, 1.0])
    return _Station(
        index=index,
        vol=vol,
        data=data,
        frame=frame,
        uid=uid,
        estacio=getattr(series, "estacio_estimada", None),
        centre_s=float(centre[2]),
    )


def _check_compatible(stations: list[_Station], weighted: bool, orient_tol: float, spacing_rel_tol: float) -> None:
    seqs = {seq_name(getattr(s.vol.series, "sequence", None)) for s in stations}
    if len(seqs) > 1:
        raise StationFusionError("SEQUENCIA_MIXTA", f"cal fusionar cada seqüència per separat: {sorted(seqs)}")
    seq = seqs.pop()
    if weighted and seq in QUANTITATIVE_SEQUENCES:
        raise StationFusionError(
            "MAPA_PONDERAT", f"{seq} és un mapa quantitatiu: s'ha de fusionar amb weighted=False (secció 5.3)"
        )
    for s in stations:
        if getattr(s.vol.series, "z_reinicia", False):
            raise StationFusionError(
                "Z_REINICIA",
                f"{s.uid} té la z reiniciada: la fusió no pot fer servir la z crua; cal que `io` encadeni "
                "els blocs per continuïtat anatòmica i en corregeixi la geometria",
            )
    ref = stations[0]
    for s in stations[1:]:
        if not np.allclose(s.frame.rotation, ref.frame.rotation, atol=orient_tol):
            raise StationFusionError(
                "ORIENTACIO", f"{s.uid} i {ref.uid} tenen orientacions diferents; cal reorientar-les abans (io)"
            )
        if abs(s.frame.spacing[2] - ref.frame.spacing[2]) > spacing_rel_tol * ref.frame.spacing[2]:
            raise StationFusionError(
                "ESPAIAT_Z",
                f"espaiat entre talls diferent: {ref.uid}={ref.frame.spacing[2]:.3f} mm, "
                f"{s.uid}={s.frame.spacing[2]:.3f} mm; no es remostreja en z",
            )


def _check_duplicates(stations: list[_Station], frac: float) -> None:
    for i, a in enumerate(stations):
        for b in stations[i + 1 :]:
            a1, b1 = a.k0 + a.data.shape[0], b.k0 + b.data.shape[0]
            shared = min(a1, b1) - max(a.k0, b.k0)
            shortest = min(a.data.shape[0], b.data.shape[0])
            if shared > 0 and shared / shortest > frac:
                raise StationFusionError(
                    "SERIE_REPETIDA",
                    f"{a.uid} i {b.uid} comparteixen {shared} de {shortest} talls: semblen la mateixa regió "
                    "adquirida dues vegades; cal triar-ne una abans de fusionar",
                )


# ---------------------------------------------------------------------------------------------
# Càlcul
# ---------------------------------------------------------------------------------------------


def _resample_axis(a: np.ndarray, axis: int, frac: np.ndarray, order: int) -> np.ndarray:
    """Remostreig separable al llarg d'un eix, vectoritzat. ``frac`` són índexs fraccionaris de
    l'entrada per a cada posició de sortida. Fora del rang → NaN (mai s'extrapola).
    ``order=1`` lineal; ``order=0`` veí més proper (no crea valors nous)."""
    n = a.shape[axis]
    inside = (frac >= -_EPS_IDX) & (frac <= n - 1 + _EPS_IDX)
    f = np.clip(frac, 0, n - 1)
    # Posicions que coincideixen amb un vòxel (error d'arrodoniment): còpia exacta, sense barreja.
    f = np.where(np.abs(f - np.rint(f)) < _EPS_IDX, np.rint(f), f)
    shape = [1] * a.ndim
    shape[axis] = -1
    if order == 0:
        out = np.take(a, np.rint(f).astype(np.intp), axis=axis)
    else:
        i0 = np.minimum(np.floor(f).astype(np.intp), n - 1)
        i1 = np.minimum(i0 + 1, n - 1)
        w = (f - i0).astype(np.float32).reshape(shape)
        a0 = np.take(a, i0, axis=axis)
        a1 = np.take(a, i1, axis=axis)
        # Si w == 0 el valor és exactament a0: evita que un NaN del veí es propagui sense motiu.
        out = np.where(w == 0, a0, a0 * (1 - w) + a1 * w)
    if not inside.all():
        out = np.where(inside.reshape(shape), out, np.nan)
    return out.astype(np.float32, copy=False)


def _fit_intensity(current: np.ndarray, moving: np.ndarray, min_voxels: int) -> tuple[float, float, dict]:
    """Ajust lineal ``current ≈ a · moving + b`` sobre els vòxels de cos comuns del solapament."""
    both = np.isfinite(current) & np.isfinite(moving)
    if both.sum() >= min_voxels:
        c, m = current[both].astype(np.float64), moving[both].astype(np.float64)
        if c.min() < c.max() and m.min() < m.max():
            body = (c > threshold_otsu(c)) & (m > threshold_otsu(m))
            if body.sum() >= min_voxels:
                a, b = np.polyfit(m[body], c[body], 1)
                if np.isfinite(a) and np.isfinite(b) and a > 0:
                    return float(a), float(b), {"a": float(a), "b": float(b), "n": int(body.sum()), "estat": "ajustat"}
                return 1.0, 0.0, {"a": 1.0, "b": 0.0, "n": int(body.sum()), "estat": "ajust_no_valid"}
    n = int(both.sum())
    return 1.0, 0.0, {"a": 1.0, "b": 0.0, "n": n, "estat": "massa_pocs_voxels"}


def _estimate_motion(
    current: np.ndarray,
    moving: np.ndarray,
    previous: list[_Station],
    station: _Station,
    dx: float,
    dy: float,
    threshold_vox: float,
) -> dict:
    """Desplaçament en pla entre el volum acumulat i la nova estació, per correlació de fase
    tall a tall al solapament (mediana dels talls amb prou superfície comuna)."""
    shifts = []
    for cur, mov in zip(current, moving):
        valid = np.isfinite(cur) & np.isfinite(mov)
        if valid.sum() < 64:
            continue
        rows, cols = np.nonzero(valid.any(axis=1))[0], np.nonzero(valid.any(axis=0))[0]
        box = (slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1))
        a, b, v = cur[box], mov[box], valid[box]
        if min(a.shape) < 8:
            continue
        a = np.where(v, a - a[v].mean(), 0.0)
        b = np.where(v, b - b[v].mean(), 0.0)
        if not a.any() or not b.any():
            continue
        win = window("hann", a.shape)
        shift, _, _ = phase_cross_correlation(a * win, b * win, upsample_factor=10)
        shifts.append(shift)
    detail: dict = {"estacio": station.uid, "respecte_de": [p.uid for p in previous]}
    if not shifts:
        detail.update({"estat": "no_avaluable", "motiu": "solapament sense prou superfície comuna", "moviment": False})
        return detail
    dyx = np.median(np.asarray(shifts), axis=0)
    mag_px = float(np.hypot(*dyx))
    detail.update(
        {
            "estat": "avaluat",
            "desplacament_px": (float(dyx[0]), float(dyx[1])),  # (y, x) en píxels de la graella comuna
            "desplacament_mm": (float(dyx[0] * dy), float(dyx[1] * dx)),
            "n_talls": len(shifts),
            "moviment": mag_px > threshold_vox,
        }
    )
    return detail


def _gaps(covered: np.ndarray, affine: np.ndarray, nx: int, ny: int) -> list[tuple[float, float]]:
    """Buits de cobertura entre estacions: interval (min, max) de coordenada S (RAS z, mm) entre
    els centres dels talls adquirits que limiten cada tirada de talls buits."""
    gaps = []
    idx = np.flatnonzero(covered)
    for prev, nxt in zip(idx[:-1], idx[1:]):
        if nxt - prev > 1:
            s = [float((affine @ np.array([(nx - 1) / 2, (ny - 1) / 2, k, 1.0]))[2]) for k in (prev, nxt)]
            gaps.append((min(s), max(s)))
    return gaps


def _replace(obj: Any, **changes: Any) -> Any:
    """`dataclasses.replace` que només toca els camps que el tipus té (tolerant amb la PROPOSTA)."""
    names = {f.name for f in dataclasses.fields(obj)}
    return dataclasses.replace(obj, **{k: v for k, v in changes.items() if k in names})
