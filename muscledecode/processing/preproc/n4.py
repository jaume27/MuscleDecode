"""Correcció de biaix N4 en memòria (secció 5.4 [PS 2.3]; contracte H1; PO-4).

Implementació pròpia, només amb NumPy, de l'algorisme N4 (Tustison et al., 2010, IEEE TMI 29(6),
«N4ITK: Improved N3 Bias Correction»), perquè encara no se sap si a l'hospital hi haurà SimpleITK o
ANTsPy (Q3). Si s'autoritzen, es pot substituir per ``ants.n4_bias_field_correction`` sense canviar
la signatura.

Model: la imatge observada és ``v = u · f`` (``f`` llis, multiplicatiu). En logaritmes,
``log v = log u + log f``. Cada iteració:

1. **Esmolat de l'histograma** de ``log v − log f̂`` dins la màscara: es deconvoluciona amb una
   gaussiana d'amplada ``fwhm`` (filtre de Wiener amb soroll ``soroll_wiener``), i cada vòxel pren
   el valor esperat ``E[u | v]`` (Sled et al., 1998, N3).
2. **Residu** ``r = (log v − log f̂) − E[u | v]``.
3. **Ajust B-spline** cúbic de ``r`` amb aproximació multinivell (MBA; Lee et al., 1997), el mètode
   que fa servir ITK, i ``log f̂ += ajust``.
4. **Convergència** (criteri d'ITK): coeficient de variació de ``exp(Δ log f̂)`` dins la màscara.

Cada nivell dobla el nombre de trams del B-spline. L'ajust MBA es fa amb contraccions separables
(el producte tensorial del B-spline sobre una graella regular), sense recórrer punt a punt.

Paràmetres (`DEFAULT_N4_PARAMS`):

- de [PS 5.4]: factor de reducció 4, 4 nivells, 50 iteracions per nivell, B-spline de 200 mm;
- valors per defecte del filtre N4 d'ITK (no els fixa [PS]): FWHM 0,15, soroll de Wiener 0,01,
  200 intervals d'histograma, B-spline d'ordre 3, llindar de convergència 0,001.

Desviacions declarades:

- **Reducció anisòtropa:** el factor 4 s'aplica en el pla. En z només es redueix si el tall és
  prou prim (factor ``round(4 · espaiat_pla / espaiat_z)``, mínim 1). Amb 8,4 mm entre talls no es
  redueix (ANTs reduiria 4 també en z i deixaria un o dos talls).
- **Normalització del camp:** la mitjana geomètrica del camp dins la màscara és 1. Així la imatge
  corregida conserva l'escala d'intensitat (a Ĩ no li afecta: és relativa per tall).

No s'aplica a mapes FF/PDFF (5.4): es rebutgen. Tot en memòria.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Any, Mapping, Optional

import numpy as np

from ._geometry import seq_name

DEFAULT_N4_PARAMS: dict[str, Any] = {
    "factor_reduccio": 4,           # [PS 5.4]
    "nivells": 4,                   # [PS 5.4]
    "iteracions": 50,               # [PS 5.4] per nivell
    "distancia_spline_mm": 200.0,   # [PS 5.4]
    "fwhm": 0.15,                   # valor per defecte d'ITK
    "soroll_wiener": 0.01,          # valor per defecte d'ITK
    "n_bins": 200,                  # valor per defecte d'ITK
    "llindar_convergencia": 0.001,  # valor per defecte d'ITK
    "min_voxels": 100,              # PROPOSTA: per sota, la màscara no permet estimar el biaix
}

SEQUENCIES_SENSE_N4 = frozenset({"DIXON_FF", "T2_MAP"})  # mapes quantitatius: el biaix es cancel·la


class N4Error(ValueError):
    """N4 no es pot aplicar. ``codi`` és estable."""

    def __init__(self, codi: str, detall: str = "") -> None:
        super().__init__(f"{codi}: {detall}" if detall else codi)
        self.codi = codi


# --- B-spline cúbic -------------------------------------------------------------------------------

def _bspline3(t: np.ndarray) -> np.ndarray:
    """Pesos dels 4 punts de control afectats per a la posició fraccionària ``t`` ∈ [0, 1]."""
    t = t[:, None]
    return np.hstack([
        (1 - t) ** 3 / 6.0,
        (3 * t ** 3 - 6 * t ** 2 + 4) / 6.0,
        (-3 * t ** 3 + 3 * t ** 2 + 3 * t + 1) / 6.0,
        t ** 3 / 6.0,
    ])


def _basis(pos_mm: np.ndarray, extent_mm: float, spans: int) -> np.ndarray:
    """Matriu densa ``(n_punts, spans + 3)`` amb els pesos B-spline de cada punt."""
    n_ctrl = spans + 3
    if extent_mm <= 0:
        u = np.zeros_like(pos_mm, dtype=np.float64)
    else:
        u = np.clip(pos_mm / extent_mm, 0.0, 1.0) * spans
    i = np.minimum(np.floor(u).astype(np.intp), spans - 1)
    w = _bspline3(u - i)
    out = np.zeros((pos_mm.size, n_ctrl))
    rows = np.arange(pos_mm.size)
    for a in range(4):
        out[rows, i + a] = w[:, a]
    return out


def _mba_fit(r: np.ndarray, m: np.ndarray, bz: np.ndarray, by: np.ndarray, bx: np.ndarray) -> np.ndarray:
    """Aproximació B-spline (Lee et al., 1997) de ``r`` als punts ``m`` de la graella.

    φ_c = Σ_p w_c(p)² φ_c(p) / Σ_p w_c(p)², amb φ_c(p) = w_c(p) r_p / Σ_l w_l(p)². Com que
    w_c(p) = wz·wy·wx, totes les sumes són contraccions separables.
    """
    s = np.einsum("za,yb,xc->zyx", (bz ** 2).sum(1, keepdims=True), (by ** 2).sum(1, keepdims=True),
                  (bx ** 2).sum(1, keepdims=True))
    pes = np.where(m, r / s, 0.0)
    num = np.einsum("zyx,za,yb,xc->abc", pes, bz ** 3, by ** 3, bx ** 3, optimize=True)
    den = np.einsum("zyx,za,yb,xc->abc", m.astype(np.float64), bz ** 2, by ** 2, bx ** 2, optimize=True)
    return np.divide(num, den, out=np.zeros_like(num), where=den > 0)


def _eval(phi: np.ndarray, bz: np.ndarray, by: np.ndarray, bx: np.ndarray) -> np.ndarray:
    return np.einsum("abc,za,yb,xc->zyx", phi, bz, by, bx, optimize=True)


# --- Esmolat de l'histograma (N3/N4) ----------------------------------------------------------------

def _sharpen(v: np.ndarray, n_bins: int, fwhm: float, wiener: float) -> np.ndarray:
    """``E[u | v]`` per a cada valor ``v`` (log-intensitats dins la màscara)."""
    vmin, vmax = float(v.min()), float(v.max())
    if not vmax > vmin:
        return v.copy()
    slope = (vmax - vmin) / (n_bins - 1)
    c = (v - vmin) / slope
    lo = np.minimum(np.floor(c).astype(np.intp), n_bins - 2)
    frac = c - lo
    hist = np.bincount(lo, weights=1 - frac, minlength=n_bins) + np.bincount(lo + 1, weights=frac, minlength=n_bins)

    size = 2 ** (int(math.ceil(math.log2(n_bins))) + 1)
    off = (size - n_bins) // 2
    vpad = np.zeros(size)
    vpad[off:off + n_bins] = hist
    vf = np.fft.fft(vpad)

    sfwhm = fwhm / slope
    expf = 4.0 * math.log(2.0) / sfwhm ** 2
    scale = 2.0 * math.sqrt(math.log(2.0) / math.pi) / sfwhm
    n = np.arange(size)
    dist = np.minimum(n, size - n).astype(np.float64)
    ff = np.fft.fft(scale * np.exp(-expf * dist ** 2))

    gf = np.conj(ff) / (np.abs(ff) ** 2 + wiener)
    u = np.maximum(np.real(np.fft.ifft(vf * gf)), 0.0)
    centres = vmin + (n - off) * slope
    num = np.real(np.fft.ifft(np.fft.fft(centres * u) * ff))
    den = np.real(np.fft.ifft(np.fft.fft(u) * ff))
    e = np.divide(num, den, out=np.zeros(size), where=np.abs(den) > 1e-12)
    e_bins = e[off:off + n_bins]
    return e_bins[lo] * (1 - frac) + e_bins[lo + 1] * frac


# --- API --------------------------------------------------------------------------------------------

def _spacing(vol: Any) -> tuple[float, float, float]:
    sx, sy, sz = (float(s) for s in vol.geometry.spacing_mm)
    return sx, sy, sz


def n4_bias_field(vol: Any, mask: np.ndarray, params: Optional[Mapping[str, Any]] = None
                  ) -> tuple[Any, np.ndarray, dict]:
    """``(volum corregit, camp de biaix, informe)``.

    ``camp`` és multiplicatiu (float32, (z, y, x), mitjana geomètrica 1 dins la màscara):
    ``corregit = original / camp``. ``informe`` porta les iteracions i la convergència per nivell.
    """
    p = {**DEFAULT_N4_PARAMS, **(params or {})}
    seq = seq_name(getattr(getattr(vol, "series", None), "sequence", None))
    if seq in SEQUENCIES_SENSE_N4:
        raise N4Error("SEQUENCIA_SENSE_N4", f"{seq} és un mapa: el biaix de recepció ja es cancel·la (5.4)")
    d = np.asarray(vol.data, dtype=np.float64)
    m = np.asarray(mask, dtype=bool)
    if d.ndim != 3:
        raise N4Error("VOLUM_INVALID", f"s'espera (z, y, x), no {d.shape}")
    if m.shape != d.shape:
        raise N4Error("MASCARA_INVALIDA", f"màscara {m.shape} ≠ volum {d.shape}")
    with np.errstate(invalid="ignore"):
        valid = m & np.isfinite(d) & (d > 0)
    if valid.sum() < int(p["min_voxels"]):
        raise N4Error("MASCARA_INSUFICIENT", f"{int(valid.sum())} vòxels vàlids a la màscara")

    sx, sy, sz = _spacing(vol)
    nz, ny, nx = d.shape
    s_pla = max(1, int(p["factor_reduccio"]))
    s_z = max(1, int(round(s_pla * min(sx, sy) / sz)))
    iz, iy, ix = np.arange(0, nz, s_z), np.arange(0, ny, s_pla), np.arange(0, nx, s_pla)
    ext = ((nz - 1) * sz, (ny - 1) * sy, (nx - 1) * sx)
    base = [max(1, int(math.ceil(e / float(p["distancia_spline_mm"])))) for e in ext]

    vsub = valid[np.ix_(iz, iy, ix)]
    if not vsub.any():
        raise N4Error("MASCARA_INSUFICIENT", "cap vòxel vàlid després de reduir la graella de N4")
    logv = np.zeros(vsub.shape)
    logv[vsub] = np.log(d[np.ix_(iz, iy, ix)][vsub])
    logf = np.zeros(vsub.shape)
    lattices: list[tuple[list[int], np.ndarray]] = []
    informe: dict[str, Any] = {"reduccio": (s_z, s_pla, s_pla), "nivells": []}

    for nivell in range(int(p["nivells"])):
        spans = [b * 2 ** nivell for b in base]
        bz = _basis(iz * sz, ext[0], spans[0])
        by = _basis(iy * sy, ext[1], spans[1])
        bx = _basis(ix * sx, ext[2], spans[2])
        phi_nivell = np.zeros((spans[0] + 3, spans[1] + 3, spans[2] + 3))
        conv, it = float("inf"), 0
        for it in range(1, int(p["iteracions"]) + 1):
            corr = logv[vsub] - logf[vsub]
            r = np.zeros(vsub.shape)
            r[vsub] = corr - _sharpen(corr, int(p["n_bins"]), float(p["fwhm"]), float(p["soroll_wiener"]))
            phi = _mba_fit(r, vsub, bz, by, bx)
            delta = _eval(phi, bz, by, bx)
            ratio = np.exp(delta[vsub])
            conv = float(ratio.std() / ratio.mean())
            logf += delta
            phi_nivell += phi
            if conv < float(p["llindar_convergencia"]):
                break
        lattices.append((spans, phi_nivell))
        informe["nivells"].append({"trams": tuple(spans), "iteracions": it, "convergencia": conv})

    # Camp a resolució completa: suma de les retícules de cada nivell avaluades a tots els vòxels.
    logf_full = np.zeros(d.shape)
    pz, py, px = np.arange(nz) * sz, np.arange(ny) * sy, np.arange(nx) * sx
    for spans, phi in lattices:
        logf_full += _eval(phi, _basis(pz, ext[0], spans[0]), _basis(py, ext[1], spans[1]),
                           _basis(px, ext[2], spans[2]))
    logf_full -= logf_full[valid].mean()
    camp = np.exp(logf_full)

    with np.errstate(invalid="ignore"):
        corregit = (d / camp).astype(np.float32)  # els NaN es conserven
    corregit.flags.writeable = False
    camp32 = camp.astype(np.float32)
    camp32.flags.writeable = False
    traca = (f"n4(impl=muscledecode_numpy, reduccio={s_z}x{s_pla}x{s_pla}, nivells={p['nivells']}, "
             f"iteracions={p['iteracions']}, spline_mm={p['distancia_spline_mm']}, fwhm={p['fwhm']}, "
             f"wiener={p['soroll_wiener']}, bins={p['n_bins']}, tol={p['llindar_convergencia']})")
    nou = dataclasses.replace(vol, data=corregit, es_original=False,
                              transformacions=list(getattr(vol, "transformacions", [])) + [traca])
    return nou, camp32, informe


def n4_correct(vol: Any, mask: np.ndarray, **params: Any) -> Any:
    """Contracte H1: `ImageVolume` corregit (nou, float32, només lectura). Vegeu `n4_bias_field`."""
    return n4_bias_field(vol, mask, params)[0]


def bias_range(camp: np.ndarray, mask: np.ndarray) -> Optional[float]:
    """Amplitud robusta del camp dins la màscara: ``p99 / p1 − 1`` (PROPOSTA per al QC «biaix > 30 %»),
    o ``None`` si la màscara és buida."""
    v = np.asarray(camp, dtype=np.float64)[np.asarray(mask, dtype=bool) & np.isfinite(camp)]
    if v.size == 0:
        return None
    lo, hi = np.percentile(v, [1, 99])
    return float(hi / lo - 1.0) if lo > 0 else None
