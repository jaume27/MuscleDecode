"""Graus experts per a la Ruta C (JO-6): lectura i validació, en memòria.

⚠ **Format PROVISIONAL** fins que els mentors diguin com arriben les anotacions (pregunta Q9 de
`docs/tasques_equip.md`). Ara s'accepta una taula (llista de diccionaris o text CSV) amb una fila per
grau i aquestes columnes:

| Columna | Exemple | Per què |
|---|---|---|
| `id_regio` | `cuixa.semitendinos.D` | múscul i costat, format [PS]; el múscul ha de ser a `model.labels` |
| `escala` | `mercuri_intern_0_5` | l'única escala que admet ara la Ruta C (0–5, enter) |
| `valor` | `3` | grau de l'expert |
| `tall_index` | `24` | tall on l'expert l'ha vist: traçabilitat (cada grau apunta a on es veu) |
| `x_mm`, `y_mm`, `z_mm` | `-62.1` | coordenada RAS del punt, en mm |

Cada fila incompleta o incoherent **es rebutja amb el número de fila i el motiu**; les altres
continuen. No s'inventa cap valor: un grau sense tall o sense coordenada no és traçable i no entra.
Els graus «no avaluable» de l'expert encara no s'admeten (no hi ha cap codi de motiu per a ells a
l'esquema provisional: no s'inventa).

Aquest mòdul no escriu res. `llegeix_fitxer_graus` només llegeix el fitxer que li donen.
"""
from __future__ import annotations

import csv
import io as _io
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Union

from muscledecode.model.types import Estat, EvidenciaVisual, RegionObservation, ValorEscala
from muscledecode.model import labels

FORMAT_PROVISIONAL = True
COLUMNES = ("id_regio", "escala", "valor", "tall_index", "x_mm", "y_mm", "z_mm")
ESCALES_EXPERT: dict[str, range] = {"mercuri_intern_0_5": range(0, 6)}


@dataclass(frozen=True)
class GrauExpert:
    id_regio: str
    escala: str
    valor: int
    tall_index: int
    coordenada_ras_mm: tuple[float, float, float]
    fila: int                      # número de fila d'origen (1 = primera fila de dades)


@dataclass(frozen=True)
class FilaRebutjada:
    fila: int
    motiu: str


@dataclass
class AnotacionsExpertes:
    graus: list[GrauExpert] = field(default_factory=list)
    rebutjades: list[FilaRebutjada] = field(default_factory=list)


def _enter(v: Any, nom: str) -> int:
    if isinstance(v, bool):
        raise ValueError(f"{nom} ha de ser un enter")
    if isinstance(v, int):
        return v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, str) and v.strip().lstrip("-").isdigit():
        return int(v.strip())
    raise ValueError(f"{nom}={v!r} no és un enter")


def _real(v: Any, nom: str) -> float:
    try:
        x = float(str(v).strip().replace(",", ".")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{nom}={v!r} no és un número") from None
    if isinstance(v, bool) or not math.isfinite(x):
        raise ValueError(f"{nom}={v!r} no és un número finit")
    return x


def _fila(raw: Mapping[str, Any]) -> GrauExpert:
    if None in raw:
        raise ValueError("la fila té més valors que columnes")
    falten = [c for c in COLUMNES if raw.get(c) in (None, "")]
    if falten:
        raise ValueError(f"falten columnes: {', '.join(falten)}")
    rid = str(raw["id_regio"]).strip()
    labels.parse_id_regio(rid)                                   # format i múscul conegut
    escala = str(raw["escala"]).strip()
    if escala not in ESCALES_EXPERT:
        raise ValueError(f"escala {escala!r} no admesa (ara només {', '.join(ESCALES_EXPERT)})")
    if str(raw["valor"]).strip().lower() in ("n/a", "na", "no_avaluable"):
        raise ValueError("grau «no avaluable» de l'expert: encara no admès (sense codi de motiu, Q9)")
    valor = _enter(raw["valor"], "valor")
    if valor not in ESCALES_EXPERT[escala]:
        r = ESCALES_EXPERT[escala]
        raise ValueError(f"valor {valor} fora de l'escala ({r.start}–{r.stop - 1})")
    tall = _enter(raw["tall_index"], "tall_index")
    if tall < 0:
        raise ValueError("tall_index ha de ser ≥ 0")
    if tall > 2**31 - 1:
        raise ValueError("tall_index fora del rang del visor")
    coord = (_real(raw["x_mm"], "x_mm"), _real(raw["y_mm"], "y_mm"), _real(raw["z_mm"], "z_mm"))
    return GrauExpert(rid, escala, valor, tall, coord, fila=0)


def parse_graus_experts(files: Iterable[Mapping[str, Any]]) -> AnotacionsExpertes:
    """Valida cada fila. Les invàlides i els duplicats (mateix múscul, costat i escala) es rebutgen."""
    out = AnotacionsExpertes()
    vistos: dict[tuple[str, str], int] = {}
    for n, raw in enumerate(files, start=1):
        if not isinstance(raw, Mapping):
            out.rebutjades.append(FilaRebutjada(n, "la fila no és una taula de columnes"))
            continue
        try:
            g = _fila(raw)
        except ValueError as exc:
            out.rebutjades.append(FilaRebutjada(n, str(exc)))
            continue
        clau = (g.id_regio, g.escala)
        if clau in vistos:
            out.rebutjades.append(FilaRebutjada(n, f"duplicat de la fila {vistos[clau]} ({g.id_regio})"))
            continue
        vistos[clau] = n
        out.graus.append(GrauExpert(g.id_regio, g.escala, g.valor, g.tall_index, g.coordenada_ras_mm, fila=n))
    return out


def llegeix_csv_graus(text: str) -> AnotacionsExpertes:
    """Text CSV (separador `,` o `;`, primera fila amb els noms de columna), llegit en memòria."""
    mostra = text.partition("\n")[0]
    sep = ";" if mostra.count(";") > mostra.count(",") else ","
    lector = csv.DictReader(_io.StringIO(text), delimiter=sep, strict=True)
    noms = [k.strip() for k in lector.fieldnames or []]
    if len(set(noms)) != len(noms):
        raise ValueError("capçalera CSV amb columnes duplicades")
    lector.fieldnames = noms
    return parse_graus_experts(lector)


def llegeix_fitxer_graus(path: Union[str, Path]) -> AnotacionsExpertes:
    """Llegeix (només lectura) un CSV de graus experts en el format provisional."""
    return llegeix_csv_graus(Path(path).read_text(encoding="utf-8-sig"))


def regions_expertes(graus: Iterable[GrauExpert]) -> list[RegionObservation]:
    """Una `RegionObservation` de la Ruta C per múscul i costat: sense màscara ni mesures del Motor 1.

    El grau va a `escales_expert` (`origen="expert"`) i l'evidència apunta al tall i al punt que ha
    donat l'expert (`etiqueta_mascara=None`: no hi ha màscara, PROPOSTA D4 de R4).
    """
    per_regio: dict[str, list[GrauExpert]] = {}
    for g in graus:
        per_regio.setdefault(g.id_regio, []).append(g)
    out = []
    for rid in sorted(per_regio):
        gs = per_regio[rid]
        mid = labels.parse_id_regio(rid)
        out.append(RegionObservation(
            muscle=mid, segmentacio=None, mesures={}, escales={},
            escales_expert={g.escala: ValorEscala(g.escala, Estat.AVALUABLE, g.valor, origen="expert") for g in gs},
            distribucio={}, contralateral={}, etiquetes_morfologiques=[],
            localitzacio={"tall_index": gs[0].tall_index},
            evidencia_visual=[EvidenciaVisual(rid, g.tall_index, g.coordenada_ras_mm, None) for g in gs[:1]],
        ))
    return out
