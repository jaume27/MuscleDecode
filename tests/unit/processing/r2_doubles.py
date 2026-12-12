"""Dobles de prova per als tests de R2.

- Tipus mínims que reprodueixen els camps de la PROPOSTA de la secció 8 del document mestre.
  Quan R4 publiqui `muscledecode.model`, aquests dobles s'han de substituir pels tipus reals.
- Un fantoma analític de cuixa (no és el generador de R3 de `tools/synthetic`, que encara no existeix):
  la intensitat és una funció contínua de la posició física, de manera que estacions amb FOV,
  espaiat i origen diferents mostregen la mateixa anatomia i hi ha una veritat coneguda.

Només dades sintètiques. Res s'escriu al disc.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Literal, Optional

import numpy as np


class SequenceClass(str, Enum):
    T1 = "T1"
    STIR = "STIR"
    DIXON_W = "DIXON_W"
    DIXON_F = "DIXON_F"
    DIXON_IP = "DIXON_IP"
    DIXON_OP = "DIXON_OP"
    DIXON_FF = "DIXON_FF"
    T2_MAP = "T2_MAP"
    DTI = "DTI"
    DESCONEGUDA = "DESCONEGUDA"


@dataclass(frozen=True)
class Geometry:
    affine_ras: np.ndarray
    spacing_mm: tuple[float, float, float]
    orientacio_original: str = "RAS"
    patient_position: str = "FFS"


@dataclass(frozen=True)
class SeriesInfo:
    series_uid: str
    descripcio: str
    sequence: SequenceClass
    estacio_estimada: Optional[str]
    n_talls: int
    camp_T: Optional[float]
    fabricant: Optional[str]
    gruix_tall_mm: float
    separacio_talls_mm: float
    rescale: tuple[float, float]
    z_reinicia: bool


@dataclass
class ImageVolume:
    data: np.ndarray
    geometry: Geometry
    series: SeriesInfo
    es_original: bool
    transformacions: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MuscleId:
    estacio: str
    muscul: str
    lateralitat: Literal["D", "E"]

    @property
    def id_regio(self) -> str:
        return f"{self.estacio}.{self.muscul}.{self.lateralitat}"


@dataclass
class MuscleMask:
    muscle: MuscleId
    data: np.ndarray
    estat: Literal["ok", "no_identificable"] = "ok"


# ---------------------------------------------------------------------------------------------
# Fantoma analític
# ---------------------------------------------------------------------------------------------


def _smooth_inside(d: np.ndarray, width_mm: float = 1.5) -> np.ndarray:
    """1 a dins (d < 0), 0 a fora, amb una vora logística suau (volum parcial, i interpolable)."""
    return 1.0 / (1.0 + np.exp(np.clip(d / width_mm, -50, 50)))


def thigh_intensity(x: np.ndarray, y: np.ndarray, z: np.ndarray, shift_xy: tuple[float, float] = (0.0, 0.0)) -> np.ndarray:
    """Intensitat T1 sintètica (unitats arbitràries) en mm RAS. Dues cuixes, greix subcutani brillant,
    múscul fosc i fèmur amb cortical fosca i medul·la brillant. Varia suaument amb z."""
    x = x - shift_xy[0]
    y = y - shift_xy[1]
    scale = 1.0 + 0.15 * np.sin(z / 60.0)
    out = np.zeros(np.broadcast(x, y, z).shape, dtype=np.float64)
    for cx in (-55.0, 55.0):
        r_body = np.hypot((x - cx) / (45 * scale), (y - 0.0) / (50 * scale))
        r_muscle = np.hypot((x - cx) / (37 * scale), y / (42 * scale))
        r_bone = np.hypot(x - cx - 5, y + 5) / (11 * scale)
        r_marrow = np.hypot(x - cx - 5, y + 5) / (7 * scale)
        body = _smooth_inside((r_body - 1) * 45)
        muscle = _smooth_inside((r_muscle - 1) * 37)
        bone = _smooth_inside((r_bone - 1) * 11)
        marrow = _smooth_inside((r_marrow - 1) * 7)
        out += 1000 * body - 700 * muscle - 300 * bone + 900 * marrow
    return out


def axial_affine(origin: tuple[float, float, float], spacing: tuple[float, float, float], flip_x: bool = False) -> np.ndarray:
    """Afí axial alineat amb RAS: x → R (o L si ``flip_x``), y → A, z (tall) → S."""
    a = np.eye(4)
    a[0, 0] = -spacing[0] if flip_x else spacing[0]
    a[1, 1] = spacing[1]
    a[2, 2] = spacing[2]
    a[:3, 3] = origin
    return a


def make_station(
    uid: str,
    *,
    z_top_mm: float,
    n_slices: int,
    spacing: tuple[float, float, float] = (1.0, 1.0, 8.4),
    shape_yx: tuple[int, int] = (128, 224),
    origin_xy: tuple[float, float] = (-112.0, -64.0),
    sequence: SequenceClass = SequenceClass.T1,
    estacio: Optional[str] = "cuixa",
    gain: float = 1.0,
    offset: float = 0.0,
    sigma: float = 0.0,
    seed: int = 0,
    shift_xy: tuple[float, float] = (0.0, 0.0),
    flip_x: bool = False,
    gruix_tall_mm: float = 8.4,
    z_reinicia: bool = False,
    dtype: type = np.float32,
    intensity: Callable[..., np.ndarray] = thigh_intensity,
) -> ImageVolume:
    """Estació axial: talls de ``z_top_mm`` cap avall (k creixent = S creixent, així que el primer
    tall és el més inferior i ``z_top_mm`` és el del darrer)."""
    sx, sy, sz = spacing
    z0 = z_top_mm - (n_slices - 1) * sz
    ny, nx = shape_yx
    if flip_x:
        origin = (origin_xy[0] + (nx - 1) * sx, origin_xy[1], z0)
    else:
        origin = (origin_xy[0], origin_xy[1], z0)
    affine = axial_affine(origin, spacing, flip_x=flip_x)
    k, j, i = np.meshgrid(np.arange(n_slices), np.arange(ny), np.arange(nx), indexing="ij")
    ras = np.einsum("ab,bzyx->azyx", affine, np.stack([i, j, k, np.ones_like(i)]).astype(np.float64))
    clean = gain * intensity(ras[0], ras[1], ras[2], shift_xy=shift_xy) + offset
    if sigma > 0:
        rng = np.random.default_rng(seed)
        clean = np.hypot(clean + rng.normal(0, sigma, clean.shape), rng.normal(0, sigma, clean.shape))
    data = clean.astype(dtype)
    data.flags.writeable = False  # com els originals que lliura `io`
    series = SeriesInfo(
        series_uid=uid,
        descripcio=f"sintètic {uid}",
        sequence=sequence,
        estacio_estimada=estacio,
        n_talls=n_slices,
        camp_T=1.5,
        fabricant=None,
        gruix_tall_mm=gruix_tall_mm,
        separacio_talls_mm=sz,
        rescale=(1.0, 0.0),
        z_reinicia=z_reinicia,
    )
    return ImageVolume(data=data, geometry=Geometry(affine, (sx, sy, sz)), series=series, es_original=True)


def ras_grid(vol) -> np.ndarray:
    """Coordenades RAS (3, z, y, x) de cada vòxel d'un volum."""
    nz, ny, nx = vol.data.shape
    k, j, i = np.meshgrid(np.arange(nz), np.arange(ny), np.arange(nx), indexing="ij")
    hom = np.stack([i, j, k, np.ones_like(i)]).astype(np.float64)
    return np.einsum("ab,bzyx->azyx", np.asarray(vol.geometry.affine_ras), hom)[:3]
