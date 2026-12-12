"""Agregació per pacient de mètriques per múscul o per cas (secció 12.3).

Regles:

- La unitat independent és el **pacient**: primer es fa la mitjana dins de cada pacient i després
  entre pacients. Els músculs d'un mateix pacient no són observacions independents.
- Amb un sol pacient, es diu explícitament (avís i ``un_sol_pacient=True``): demostra
  funcionalitat, no exactitud generalitzable.
- Els ``nan`` (p. ex. Dice amb màscares buides) es compten a part i no entren a la mitjana.
- ``min_pacients`` és **obligatori i sense valor per defecte**: per sota, les estadístiques es
  suprimeixen (``None``) perquè un agregat de pocs casos pot revelar dades individuals.
  TODO(pendent): el mínim l'han de fixar els responsables de l'entorn de l'hospital.

Res s'escriu al disc: el resultat és un ``dict`` en memòria.
"""

from __future__ import annotations

import math
import warnings
from typing import Any, Mapping, Sequence

import numpy as np

__all__ = ["summarize_by_patient"]


def summarize_by_patient(values: Mapping[str, Sequence[float]], *, min_pacients: int) -> dict[str, Any]:
    """Resum d'una mètrica: ``{pacient: [valors per múscul o tall]}`` → estadístiques entre pacients."""
    if isinstance(min_pacients, bool) or not isinstance(min_pacients, int) or min_pacients < 1:
        raise ValueError("min_pacients ha de ser un enter ≥ 1 (no té valor per defecte)")
    if not values:
        raise ValueError("cal almenys un pacient")
    means = []
    n_obs = n_nan = 0
    for pid, vals in sorted(values.items()):
        arr = np.asarray(list(vals), dtype=float)
        if arr.ndim != 1:
            raise ValueError(f"{pid}: s'esperava una llista de valors")
        n_obs += arr.size
        nan = ~np.isfinite(arr)
        n_nan += int(nan.sum())
        if (~nan).any():
            means.append(float(arr[~nan].mean()))
    n_pac = len(values)
    out: dict[str, Any] = {"n_pacients": n_pac, "n_pacients_amb_valor": len(means), "n_observacions": n_obs,
                           "n_nan": n_nan, "un_sol_pacient": n_pac == 1, "suprimit": False}
    if n_pac == 1:
        warnings.warn("Un sol pacient: els músculs no són independents; només demostra funcionalitat.",
                      UserWarning, stacklevel=2)
    if len(means) < min_pacients:
        out.update(suprimit=True, mitjana=None, desviacio=None, mediana=None, minim=None, maxim=None,
                   motiu=f"menys de {min_pacients} pacients amb valor")
        return out
    m = np.asarray(means)
    out.update(mitjana=float(m.mean()), desviacio=float(m.std(ddof=1)) if m.size > 1 else math.nan,
               mediana=float(np.median(m)), minim=float(m.min()), maxim=float(m.max()))
    return out
