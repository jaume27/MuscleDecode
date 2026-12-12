"""MuscleMap com a font de contorns per múscul (PO-14, ruta A) dins de l'anàlisi.

Quan l'estudi no porta contorns experts, el metge pot demanar «Segmentar músculs (MuscleMap)». L'anàlisi
fa llavors el pas ``segmentacio`` amb MuscleMap sobre la T1 fusionada, i la resta de la cadena (QC, Ĩ,
observacions, graus, fingerprint i troballes) continua igual que amb contorns experts. Les màscares
porten ``font="preentrenat"`` i ``revisio_requerida=True``; les troballes surten «proposades» i
l'informe continua bloquejat fins que el metge les revisa.

Configuració (secció ``musclemap`` de ``config/default.yaml``, claus = ``DEFAULTS_MUSCLEMAP``):

- ``model``: ruta local al ``.pth`` (el ``.json`` al costat). ``null`` → MuscleMap desactivat.
- ``sha256``: hash autoritzat dels pesos. Obligatori quan hi ha model.
- ``dispositiu``: ``cpu`` (resposta de treball a Q3), ``cuda`` o ``mps``.
- ``solapament``: solapament de la inferència tall a tall, com ``mm_segment -s`` (0,9).

Mai es descarrega res. ``estat_musclemap`` diu si es pot fer servir sense carregar els pesos (per
habilitar el botó). El segmentador es carrega una vegada i es reutilitza mentre la configuració no canviï.
"""
from __future__ import annotations

import importlib.util
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from muscledecode.app.config import Config, ConfigError

DEFAULTS_MUSCLEMAP: dict[str, Any] = {
    "model": None,
    "sha256": None,
    "dispositiu": "cpu",
    "solapament": 0.9,
}
DISPOSITIUS = ("cpu", "cuda", "mps")

_cache: dict[tuple, Any] = {}
_lock = threading.Lock()


@dataclass(frozen=True)
class EstatMuscleMap:
    configurat: bool        # hi ha una ruta de model a la configuració
    disponible: bool        # fitxers i dependències presents: el botó es pot fer servir
    motiu: str              # per què no està disponible (o el model que es farà servir)


def parametres_musclemap(config: Config) -> Optional[dict[str, Any]]:
    """Secció validada, o ``None`` si MuscleMap no està configurat. ``ConfigError`` si és incorrecta."""
    sec = config.section("musclemap")
    desconegudes = set(sec) - set(DEFAULTS_MUSCLEMAP)
    if desconegudes:
        raise ConfigError(f"musclemap: claus desconegudes {sorted(desconegudes)}")
    p = {**DEFAULTS_MUSCLEMAP, **sec}
    if not p["model"]:
        return None
    if not isinstance(p["model"], str):
        raise ConfigError("musclemap.model ha de ser una ruta")
    if not isinstance(p["sha256"], str) or len(p["sha256"].removeprefix("sha256:")) != 64:
        raise ConfigError("musclemap.sha256: cal el SHA-256 autoritzat dels pesos (64 xifres hexadecimals)")
    if p["dispositiu"] not in DISPOSITIUS:
        raise ConfigError(f"musclemap.dispositiu ha de ser un de {DISPOSITIUS}")
    if isinstance(p["solapament"], bool) or not isinstance(p["solapament"], (int, float)) \
            or not 0.0 <= float(p["solapament"]) < 1.0:
        raise ConfigError("musclemap.solapament ha de ser un nombre a [0, 1)")
    p["model"] = str(Path(p["model"]).expanduser())
    return p


def estat_musclemap(config: Config) -> EstatMuscleMap:
    """Comprovació barata (sense carregar els pesos ni importar torch)."""
    try:
        p = parametres_musclemap(config)
    except ConfigError as exc:
        return EstatMuscleMap(True, False, f"configuració incorrecta: {exc}")
    if p is None:
        return EstatMuscleMap(False, False, "MuscleMap no està configurat (secció musclemap del fitxer de configuració)")
    pth = Path(p["model"])
    falten = [f.name for f in (pth, pth.with_suffix(".json")) if not f.is_file()]
    if falten:
        return EstatMuscleMap(True, False, f"falten els fitxers del model: {', '.join(falten)}")
    deps = [m for m in ("torch", "monai") if importlib.util.find_spec(m) is None]
    if deps:
        return EstatMuscleMap(True, False, f"cal instal·lar {' i '.join(deps)} (dependències opcionals)")
    return EstatMuscleMap(True, True, f"MuscleMap · {pth.name} · {p['dispositiu']}")


def segmentador_musclemap(config: Config):
    """``LabelMapSegmenter`` de MuscleMap per a la cuixa. Es carrega una vegada per configuració."""
    from muscledecode.processing.segmentation import SegmentationError, crea_segmentador_musclemap

    try:
        p = parametres_musclemap(config)
    except ConfigError as exc:
        raise SegmentationError("CONFIG_MODEL", str(exc)) from exc
    if p is None:
        raise SegmentationError("MODEL_NO_DISPONIBLE", "MuscleMap no està configurat")
    clau = (p["model"], p["sha256"].lower().removeprefix("sha256:"), p["dispositiu"], float(p["solapament"]))
    with _lock:
        seg = _cache.get(clau)
        if seg is None:
            seg = crea_segmentador_musclemap(p["model"], estacions=("cuixa",), hash_esperat=clau[1],
                                             dispositiu=p["dispositiu"], solapament=clau[3])
            _cache.clear()          # només un model a memòria
            _cache[clau] = seg
    return seg


def oblida_segmentador() -> None:
    """Allibera el model de la memòria (proves, o si canvia la configuració)."""
    with _lock:
        _cache.clear()
