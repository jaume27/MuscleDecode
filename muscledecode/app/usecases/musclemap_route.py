"""MuscleMap com a font de contorns per múscul (PO-14, ruta A) dins de l'anàlisi.

Quan l'estudi no porta contorns experts, el metge pot demanar «Segmentar músculs (MuscleMap)». L'anàlisi
fa llavors el pas ``segmentacio`` amb MuscleMap sobre la T1 fusionada, i la resta de la cadena (QC, Ĩ,
observacions, graus, fingerprint i troballes) continua igual que amb contorns experts. Les màscares
porten ``font="preentrenat"`` i ``revisio_requerida=True``; les troballes surten «proposades» i
l'informe continua bloquejat fins que el metge les revisa.

Configuració (secció ``musclemap`` de ``config/default.yaml``, claus = ``DEFAULTS_MUSCLEMAP``):

- ``model``: ruta local al ``.pth`` (el ``.json`` al costat). ``null`` → MuscleMap desactivat.
- ``sha256``: hash autoritzat dels pesos. Obligatori quan hi ha model.
- ``dispositiu``: ``auto`` (per defecte: GPU CUDA o Apple MPS si n'hi ha; si no, la CPU de la resposta de
  treball a Q3), ``cpu``, ``cuda`` o ``mps``.
- ``solapament``: solapament de la finestra lliscant a cada tall, com ``mm_segment -s``. PROPOSTA 0,5 (el
  valor habitual de nnU-Net). MuscleMap fa servir 0,9 per defecte: amb talls de 448 × 448 són unes 25
  passades de la xarxa per tall en lloc de 4, i a la CPU una cuixa sencera passa de minuts a més d'una hora.
  L'efecte sobre la qualitat s'ha de mesurar amb contorns experts (EQ-10).
- ``talls_per_bloc``: talls que s'infereixen alhora (8). Limita la memòria i dona el progrés per talls.
- ``volum_min_mm3``: volum mínim perquè una màscara compti com a múscul (PROPOSTA: 1000 mm³). Les
  més petites es descarten i el detall del pas en diu quantes.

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
    "dispositiu": "auto",       # auto: GPU (cuda o mps) si n'hi ha; si no, CPU
    "solapament": 0.5,          # PROPOSTA: com nnU-Net; MuscleMap fa servir 0,9 (unes 6 vegades més lent)
    "talls_per_bloc": 8,        # talls per bloc d'inferència: menys memòria i progrés per talls
    "volum_min_mm3": 1000.0,    # PROPOSTA: una màscara més petita (< 1 cm³) no compta com a múscul
}
# PROPOSTA: per sota d'aquests músculs trobats, s'avisa que potser la imatge no és una cuixa en T1
MUSCULS_AVIS = 6
DISPOSITIUS = ("auto", "cpu", "cuda", "mps")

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
    if isinstance(p["talls_per_bloc"], bool) or not isinstance(p["talls_per_bloc"], int) or p["talls_per_bloc"] < 1:
        raise ConfigError("musclemap.talls_per_bloc ha de ser un enter ≥ 1")
    if isinstance(p["volum_min_mm3"], bool) or not isinstance(p["volum_min_mm3"], (int, float)) \
            or float(p["volum_min_mm3"]) < 0:
        raise ConfigError("musclemap.volum_min_mm3 ha de ser un nombre ≥ 0")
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


def resol_dispositiu(dispositiu: str) -> str:
    """``auto`` → ``cuda`` o ``mps`` si torch hi té accés; si no, ``cpu``. La resta es retorna igual."""
    if dispositiu != "auto":
        return dispositiu
    try:
        import torch
    except ImportError:
        return "cpu"
    if torch.cuda.is_available():
        return "cuda"
    mps = getattr(torch.backends, "mps", None)
    return "mps" if mps is not None and mps.is_available() else "cpu"


def segmentador_musclemap(config: Config):
    """``LabelMapSegmenter`` de MuscleMap per a la cuixa. Es carrega una vegada per configuració."""
    from muscledecode.processing.segmentation import SegmentationError, crea_segmentador_musclemap

    try:
        p = parametres_musclemap(config)
    except ConfigError as exc:
        raise SegmentationError("CONFIG_MODEL", str(exc)) from exc
    if p is None:
        raise SegmentationError("MODEL_NO_DISPONIBLE", "MuscleMap no està configurat")
    clau = (p["model"], p["sha256"].lower().removeprefix("sha256:"), resol_dispositiu(p["dispositiu"]),
            float(p["solapament"]), int(p["talls_per_bloc"]))
    with _lock:
        seg = _cache.get(clau)
        if seg is None:
            seg = crea_segmentador_musclemap(p["model"], estacions=("cuixa",), hash_esperat=clau[1],
                                             dispositiu=clau[2], solapament=clau[3],
                                             talls_per_bloc=clau[4])
            _cache.clear()          # només un model a memòria
            _cache[clau] = seg
    return seg


def oblida_segmentador() -> None:
    """Allibera el model de la memòria (proves, o si canvia la configuració)."""
    with _lock:
        _cache.clear()
