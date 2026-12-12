"""Ajudes per als tests de R2 a partir del fantoma de R3 (`tools/synthetic`).

- Tipus: els de `muscledecode.model.types` quan R4 els publiqui; mentrestant, la còpia provisional de
  R3 (`tools/synthetic/_model_stub.py`). Així hi ha una sola còpia del contracte al repositori.
- Estacions: es generen tallant **un sol fantoma llarg** en blocs. Totes les estacions mostregen la
  mateixa anatomia (`veritat["senyal_ideal"]`), i cada bloc rep el seu guany, biaix, moviment i soroll
  Rician independents. Així la veritat del volum fusionat és coneguda vòxel a vòxel.

Només dades sintètiques. Res s'escriu al disc.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

import numpy as np

from tools.synthetic import make_phantom

try:  # contracte definitiu (r4/model-types)
    from muscledecode.model.types import SequenceClass  # type: ignore
except ImportError:  # còpia provisional de R3
    from tools.synthetic._model_stub import SequenceClass

SZ = 8.4
ESCALA = 1000.0


@lru_cache(maxsize=4)
def long_phantom(nz: int = 24, seed: int = 0, ny: int = 128, nx: int = 224):
    """Fantoma de R3 sense biaix ni soroll (la veritat). Resultats de només lectura: es poden compartir."""
    return make_phantom(seed=seed, shape=(nz, ny, nx), spacing_mm=(SZ, 1.0, 1.0), biaix=None, sigma_soroll=0.0)


@dataclass(frozen=True)
class Block:
    """Un bloc del fantoma llarg convertit en estació."""

    k0: int  # primer tall del fantoma llarg
    n: int  # nombre de talls
    gain: float = 1.0  # guany de l'estació (bobina)
    offset: float = 0.0
    bias_z: float = 0.0  # caiguda lineal de senyal al llarg del bloc: 1 + bias_z·(−0,5 … 0,5)
    shift_px: tuple[int, int] = (0, 0)  # moviment del pacient entre estacions (dy, dx), en píxels
    z_offset_mm: float = 0.0  # error de posició del bloc al llarg de la normal del tall
    crop: Optional[tuple[slice, slice]] = None  # FOV en pla més petit (files, columnes)
    downsample: int = 1  # píxel més gros (mitjana per blocs f×f)
    uid: Optional[str] = None


def make_stations(
    blocks: list[Block],
    *,
    sigma: float = 0.0,
    sequence=SequenceClass.T1,
    gruix_tall_mm: float = SZ,
    source: Optional[np.ndarray] = None,
    nz: int = 24,
    seed: int = 0,
):
    """Retorna ``(estacions, (imatge_llarga, mascares_llargues, veritat))``.

    ``source`` substitueix el senyal ideal (p. ex. un mapa FF derivat), amb la mateixa geometria.
    ``sigma`` és relativa al greix (1,0), com a `make_phantom`.
    """
    img, masks, truth = long_phantom(nz=nz, seed=seed)
    src = np.asarray(truth["senyal_ideal"] if source is None else source, dtype=np.float64)
    affine = np.asarray(img.geometry.affine_ras, dtype=np.float64)
    normal = affine[:3, 2] / np.linalg.norm(affine[:3, 2])
    stations = []
    for idx, b in enumerate(blocks):
        uid = b.uid or f"E{idx}"
        data = src[b.k0 : b.k0 + b.n]
        if b.shift_px != (0, 0):
            data = np.roll(data, b.shift_px, axis=(1, 2))
        rows, cols = b.crop or (slice(0, data.shape[1]), slice(0, data.shape[2]))
        data = data[:, rows, cols]
        y0, x0 = rows.start or 0, cols.start or 0
        f = b.downsample
        a = affine.copy()
        if f > 1:
            nzb, h, w = data.shape
            data = data[:, : h - h % f, : w - w % f].reshape(nzb, h // f, f, w // f, f).mean(axis=(2, 4))
            a[:3, :2] *= f
            origin = affine @ np.array([x0 + (f - 1) / 2, y0 + (f - 1) / 2, b.k0, 1.0])
        else:
            origin = affine @ np.array([x0, y0, b.k0, 1.0])
        a[:3, 3] = origin[:3] + b.z_offset_mm * normal
        ramp = 1.0 + b.bias_z * (np.linspace(-0.5, 0.5, b.n) if b.n > 1 else np.zeros(1))
        data = data * b.gain * ramp[:, None, None] + b.offset
        if sigma > 0:
            rng = np.random.default_rng(1000 * seed + idx)
            s = sigma * ESCALA
            data = np.hypot(data + rng.normal(0, s, data.shape), rng.normal(0, s, data.shape))
        data = data.astype(np.float32)
        data.flags.writeable = False
        sp = img.geometry.spacing_mm
        geometry = dataclasses.replace(img.geometry, affine_ras=a, spacing_mm=(sp[0] * f, sp[1] * f, sp[2]))
        series = dataclasses.replace(
            img.series, series_uid=uid, n_talls=b.n, sequence=sequence, gruix_tall_mm=gruix_tall_mm
        )
        stations.append(dataclasses.replace(img, data=data, geometry=geometry, series=series))
    return stations, (img, masks, truth)


def ff_map_from_truth(truth) -> np.ndarray:
    """Mapa FF sintètic (%) per provar el QC: greix 100, múscul segons la veritat de R3, la resta 0.

    No és cap model de senyal (el T1 no és PDFF): és una veritat construïda per als tests.
    """
    refs = truth["referencies"]
    ff = np.zeros(np.shape(truth["senyal_ideal"]), dtype=np.float64)
    ff[np.asarray(refs["greix_intermuscular"])] = 100.0
    ff[np.asarray(refs["greix_subcutani"])] = 100.0
    for rid, mapa in truth["mapa_greix"].items():
        sel = np.asarray(mapa) > 0
        ff[sel] = 100.0 * np.asarray(mapa)[sel]
    return ff


def ras_of_index(affine: np.ndarray, k, j, i) -> np.ndarray:
    return (np.asarray(affine, float) @ np.array([i, j, k, 1.0]))[:3]
