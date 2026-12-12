"""Classificació de la seqüència d'una sèrie (secció 9.1, taula de [PS 2.1]).

Regles sobre etiquetes, en aquest ordre (de més a menys específica):

1. **DTI**: `DiffusionBValue` > 0.
2. **Dixon**: algun element d'`ImageType` és exactament `W`, `F`, `IP`, `OP` o `FF`.
3. **STIR**: `InversionTime` present i > 0, i `IR` a `ScanningSequence`/`SequenceVariant`
   o a la descripció.
4. **Mapa T2**: eco d'espín (`SE`) amb més d'un temps d'eco a la sèrie.
5. **T1-TSE**: TR < 800 ms, TE < 30 ms, sense inversió i (si hi és) `SE` a `ScanningSequence`.

Si cap regla decideix: `DESCONEGUDA`.

Valors a 0 o negatius de TR, TE i TI es tracten com a **absents**: l'anonimització de les dades de
desenvolupament els posa a 0, i un TR de 0 ms no existeix (abans una sèrie amb zeros passava per T1
per casualitat). Quan cap regla decideix, `study.py` pot fer servir la descripció i la comprovació
de contrast de reserva (`contrast.py`), amb una incidència.
"""
from __future__ import annotations

import math
import re
from typing import Any, Iterable, Mapping

from muscledecode.io._model import SequenceClass

T1_TR_MAX_MS = 800.0     # [PS 2.1]
T1_TE_MAX_MS = 30.0      # [PS 2.1]
_DIXON_TOKENS = {"W": "DIXON_W", "F": "DIXON_F", "IP": "DIXON_IP", "OP": "DIXON_OP", "FF": "DIXON_FF"}


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [t for t in re.split(r"[\\\s]+", value.upper()) if t]
    if isinstance(value, Iterable):
        return [str(v).strip().upper() for v in value if str(v).strip()]
    return [str(value).strip().upper()]


def _num(value: Any) -> float | None:
    try:
        v = float(value[0] if isinstance(value, (list, tuple)) else value)
    except (TypeError, ValueError, IndexError):
        return None
    return v if math.isfinite(v) else None


def _positiu(value: Any) -> float | None:
    """Com `_num`, però 0 o negatiu → None (camp buidat per l'anonimització)."""
    v = _num(value)
    return v if v is not None and v > 0 else None


def admet_reserva_t1(header: Mapping[str, Any]) -> bool:
    """Només si falta TR o TE i cap temps disponible contradiu les regles T1."""
    tr, te = _positiu(header.get("RepetitionTime")), _positiu(header.get("EchoTime"))
    scanning = _as_list(header.get("ScanningSequence"))
    return (
        (tr is None or te is None)
        and (not scanning or "SE" in scanning or "IR" in scanning)
        and (tr is None or tr < T1_TR_MAX_MS)
        and (te is None or te < T1_TE_MAX_MS)
        and _positiu(header.get("InversionTime")) is None
        and len({t for t in header.get("EchoTimes", []) if _positiu(t) is not None}) <= 1
    )


def classify_sequence(header: Mapping[str, Any]) -> SequenceClass:
    """Classe de seqüència a partir d'una capçalera segura (`safe_header`).

    Clau opcional de sèrie: `"EchoTimes"` (llista dels TE diferents de tota la sèrie).
    """
    image_type = _as_list(header.get("ImageType"))
    scanning = _as_list(header.get("ScanningSequence")) + _as_list(header.get("SequenceVariant"))
    desc = _as_list(header.get("SeriesDescription"))
    desc_tokens = {t for d in desc for t in re.split(r"[^A-Z0-9]+", d) if t}

    b = _num(header.get("DiffusionBValue"))
    if b is not None and b > 0:
        return SequenceClass.DTI

    for tok in image_type:
        if tok in _DIXON_TOKENS:
            return SequenceClass(_DIXON_TOKENS[tok])

    ti = _positiu(header.get("InversionTime"))
    has_ir = "IR" in scanning or bool({"IR", "STIR"} & desc_tokens)
    if ti is not None and ti > 0 and has_ir:
        return SequenceClass.STIR

    echo_times = {round(float(t), 3) for t in header.get("EchoTimes", []) if _positiu(t) is not None}
    is_se = "SE" in scanning
    if is_se and len(echo_times) > 1:
        return SequenceClass.T2_MAP

    tr, te = _positiu(header.get("RepetitionTime")), _positiu(header.get("EchoTime"))
    inversion = ti is not None or has_ir
    se_ok = is_se or not scanning
    if tr is not None and te is not None and tr < T1_TR_MAX_MS and te < T1_TE_MAX_MS and not inversion and se_ok:
        return SequenceClass.T1
    return SequenceClass.DESCONEGUDA
