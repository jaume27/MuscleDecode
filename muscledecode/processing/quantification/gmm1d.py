"""Mescla de gaussianes 1D ajustada per EM (R3).

Implementació pròpia (NumPy) en lloc de `sklearn.mixture.GaussianMixture` per dues raons:
1. La variant [RD §8.1] necessita **fixar la mitjana** d'un component (el greix a Ĩ = 1),
   cosa que scikit-learn no permet.
2. És determinista sense llavor (inicialització per quantils) i no afegeix dependències.
Els tests la comparen amb scikit-learn quan està instal·lat.

Decisions declarades (no surten de cap document; són detalls d'implementació):
- Inicialització: mitjanes als quantils (i+½)/K de les dades; desviació = std/K; pesos iguals.
- Mínim de variància: (1e-3 · rang de les dades)² per evitar components degenerats.
- Convergència: canvi relatiu de la log-versemblança < `tol` (per defecte 1e-8) o `max_iter`.
- Els components es retornen ordenats per mitjana creixent.
- `variancia_comuna=True` (GMM «tied»): una sola variància per a tots els components.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np

_LOG_2PI = math.log(2.0 * math.pi)


@dataclass(frozen=True)
class Gmm1D:
    mitjanes: tuple[float, ...]
    desviacions: tuple[float, ...]
    pesos: tuple[float, ...]
    log_versemblanca: float
    n: int
    iteracions: int
    convergit: bool
    mitjanes_fixes: tuple[bool, ...]
    variancia_comuna: bool = False

    @property
    def k(self) -> int:
        return len(self.mitjanes)

    @property
    def n_parametres(self) -> int:
        """Pesos (K−1) + desviacions (K, o 1 si és comuna) + mitjanes lliures."""
        n_sd = 1 if self.variancia_comuna else self.k
        return (self.k - 1) + n_sd + sum(not f for f in self.mitjanes_fixes)

    @property
    def bic(self) -> float:
        return -2.0 * self.log_versemblanca + self.n_parametres * math.log(self.n)

    def log_densitats(self, x: np.ndarray) -> np.ndarray:
        """log(π_k · N(x | μ_k, σ_k)) amb forma (n, K)."""
        x = np.asarray(x, dtype=np.float64).reshape(-1, 1)
        mu = np.asarray(self.mitjanes)[None]
        sd = np.asarray(self.desviacions)[None]
        w = np.asarray(self.pesos)[None]
        with np.errstate(divide="ignore"):
            return np.log(w) - 0.5 * _LOG_2PI - np.log(sd) - 0.5 * ((x - mu) / sd) ** 2

    def posteriors(self, x: np.ndarray) -> np.ndarray:
        """P(component k | x), forma (n, K)."""
        ld = self.log_densitats(x)
        ld -= ld.max(axis=1, keepdims=True)
        p = np.exp(ld)
        return p / p.sum(axis=1, keepdims=True)

    def resum(self) -> dict:
        return {"mitjanes": list(self.mitjanes), "desviacions": list(self.desviacions),
                "pesos": list(self.pesos), "log_versemblanca": self.log_versemblanca,
                "bic": self.bic, "n": self.n, "iteracions": self.iteracions,
                "convergit": self.convergit, "mitjanes_fixes": list(self.mitjanes_fixes),
                "variancia_comuna": self.variancia_comuna}


def ajusta_gmm1d(x: np.ndarray, k: int, mitjanes_fixes: Optional[Sequence[Optional[float]]] = None,
                 max_iter: int = 500, tol: float = 1e-8, variancia_comuna: bool = False) -> Gmm1D:
    """Ajusta una GMM de `k` components a les dades 1D `x` (valors finits).

    mitjanes_fixes: llista de longitud k amb None (mitjana lliure) o un valor (mitjana fixa).
    """
    x = np.asarray(x, dtype=np.float64).ravel()
    if int(k) != k or k < 1:
        raise ValueError("k ha de ser un enter ≥ 1")
    k = int(k)
    if x.size == 0 or not np.all(np.isfinite(x)):
        raise ValueError("cal un vector no buit de valors finits")
    if x.size < 2 * k:
        raise ValueError(f"massa poques dades ({x.size}) per a {k} components")
    fixes = list(mitjanes_fixes) if mitjanes_fixes is not None else [None] * k
    if len(fixes) != k:
        raise ValueError("mitjanes_fixes ha de tenir k elements")
    if any(f is not None and not math.isfinite(f) for f in fixes):
        raise ValueError("les mitjanes fixes han de ser finites")
    if not (int(max_iter) == max_iter and max_iter >= 1) or not tol > 0:
        raise ValueError("max_iter ≥ 1 i tol > 0")

    n = x.size
    rang = float(np.ptp(x))
    var_min = (1e-3 * rang) ** 2 if rang > 0 else 1e-12
    q = np.quantile(x, (np.arange(k) + 0.5) / k)
    mu = np.array([q[i] if fixes[i] is None else float(fixes[i]) for i in range(k)])
    fixa = np.array([f is not None for f in fixes])
    var = np.full(k, max(float(np.var(x)) / k ** 2, var_min))
    w = np.full(k, 1.0 / k)

    ll_ant = -np.inf
    convergit = False
    it = 0
    for it in range(1, int(max_iter) + 1):
        # E
        ld = np.log(w)[None] - 0.5 * _LOG_2PI - 0.5 * np.log(var)[None] - 0.5 * (x[:, None] - mu[None]) ** 2 / var[None]
        m = ld.max(axis=1, keepdims=True)
        lse = m[:, 0] + np.log(np.exp(ld - m).sum(axis=1))
        ll = float(lse.sum())
        r = np.exp(ld - lse[:, None])
        # M
        nk = r.sum(axis=0) + 1e-300
        w = nk / n
        mu_nou = (r * x[:, None]).sum(axis=0) / nk
        mu = np.where(fixa, mu, mu_nou)
        if variancia_comuna:
            var = np.full(k, max(float((r * (x[:, None] - mu[None]) ** 2).sum()) / n, var_min))
        else:
            var = np.maximum((r * (x[:, None] - mu[None]) ** 2).sum(axis=0) / nk, var_min)
        if math.isfinite(ll_ant) and abs(ll - ll_ant) <= tol * max(abs(ll), 1.0):
            convergit = True
            break
        ll_ant = ll

    # log-versemblança final amb els paràmetres finals
    ld = np.log(np.maximum(w, 1e-300))[None] - 0.5 * _LOG_2PI - 0.5 * np.log(var)[None] \
        - 0.5 * (x[:, None] - mu[None]) ** 2 / var[None]
    m = ld.max(axis=1, keepdims=True)
    ll = float((m[:, 0] + np.log(np.exp(ld - m).sum(axis=1))).sum())

    ordre = np.argsort(mu, kind="stable")
    return Gmm1D(
        mitjanes=tuple(float(v) for v in mu[ordre]),
        desviacions=tuple(float(math.sqrt(v)) for v in var[ordre]),
        pesos=tuple(float(v) for v in w[ordre]),
        log_versemblanca=ll, n=n, iteracions=it, convergit=convergit,
        mitjanes_fixes=tuple(bool(v) for v in fixa[ordre]),
        variancia_comuna=bool(variancia_comuna),
    )
