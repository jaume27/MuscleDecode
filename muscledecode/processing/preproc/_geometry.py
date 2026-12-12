"""Helpers de geometria compartits per `preproc` i `qc` (R2).

Convenció d'eixos (PROPOSTA R2, cal confirmar-la amb R4 quan existeixi `muscledecode.model`):

- `ImageVolume.data` té forma ``(z, y, x)`` (secció 8.2 del document mestre).
- `Geometry.affine_ras` és 4×4 i porta el vòxel ``(i, j, k) = (x, y, z)`` a mm RAS+:
  la columna 0 és la direcció de l'eix ``x`` (eix 2 de l'array), la 1 la de ``y`` (eix 1)
  i la 2 la de ``z`` (eix 0, el tall).
- `Geometry.spacing_mm` és ``(sx, sy, sz)`` en el mateix ordre ``(i, j, k)``.

Tota la lectura de la geometria passa per `frame_of`, de manera que si l'equip fixa una altra
convenció només cal canviar aquest fitxer.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


class GeometryError(ValueError):
    """Geometria inconsistent (afí no finit, singular, amb cisallament o incoherent amb `spacing_mm`)."""


@dataclass(frozen=True)
class AxisFrame:
    """Descomposició d'un afí sense cisallament: ``affine[:3, :3] = R · diag(spacing)``.

    En el marc de l'escàner definit per ``R`` (coordenades ``u = Rᵀ · p``) els tres eixos de
    l'array són separables: ``u = origin_frame + spacing · (x, y, z)``.
    """

    rotation: np.ndarray  # (3, 3), columnes ortonormals: direcció de x, y, z en RAS
    spacing: np.ndarray  # (3,) mm: (sx, sy, sz), sempre positius
    origin_frame: np.ndarray  # (3,) Rᵀ · origen

    @property
    def slice_normal(self) -> np.ndarray:
        return self.rotation[:, 2]


def frame_of(geometry: Any, *, orth_tol: float = 1e-3, spacing_rel_tol: float = 1e-3) -> AxisFrame:
    """Llegeix `geometry.affine_ras` i `geometry.spacing_mm` i en valida la coherència.

    Llança `GeometryError` si l'afí no és 4×4 finit, si té cisallament (columnes no ortogonals),
    si és singular o si `spacing_mm` no coincideix amb la norma de les columnes en l'ordre ``(x, y, z)``.
    """
    affine = np.asarray(getattr(geometry, "affine_ras", None), dtype=np.float64)
    if affine.shape != (4, 4) or not np.all(np.isfinite(affine)):
        raise GeometryError("affine_ras ha de ser una matriu 4×4 finita")
    lin = affine[:3, :3]
    spacing = np.linalg.norm(lin, axis=0)
    if np.any(spacing <= 0):
        raise GeometryError("affine_ras singular (alguna columna és zero)")
    rotation = lin / spacing
    if not np.allclose(rotation.T @ rotation, np.eye(3), atol=orth_tol):
        raise GeometryError("affine_ras amb cisallament: les columnes no són ortogonals")
    declared = getattr(geometry, "spacing_mm", None)
    if declared is not None:
        declared = np.asarray(declared, dtype=np.float64)
        if declared.shape != (3,) or not np.allclose(declared, spacing, rtol=spacing_rel_tol, atol=1e-6):
            raise GeometryError(
                f"spacing_mm={tuple(np.round(declared, 4))} no coincideix amb les columnes de l'afí "
                f"{tuple(np.round(spacing, 4))}; la convenció esperada és (x, y, z) = (i, j, k)"
            )
    return AxisFrame(rotation=rotation, spacing=spacing, origin_frame=rotation.T @ affine[:3, 3])


def seq_name(sequence: Any) -> str:
    """Nom textual d'una `SequenceClass` (enum o cadena)."""
    return str(getattr(sequence, "value", sequence))


QUANTITATIVE_SEQUENCES = frozenset({"DIXON_FF", "T2_MAP"})
"""Mapes quantitatius: no es corregeixen, no es filtren, no es reescalen ni s'interpolen (secció 5.3)."""
