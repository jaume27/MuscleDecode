"""Presentació d'un tall en convenció radiològica, sense Qt (es prova sola).

Convenció radiològica: la **dreta del pacient a l'esquerra de la pantalla** i l'anterior a dalt.
L'orientació surt **sempre de l'afí** (secció 9.1), mai de l'índex de la matriu.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

import numpy as np

# Colors dels contorns (RGBA), en cicle
PALETTE: tuple[tuple[int, int, int, int], ...] = (
    (230, 25, 75, 255), (60, 180, 75, 255), (255, 225, 25, 255), (0, 130, 200, 255),
    (245, 130, 48, 255), (145, 30, 180, 255), (70, 240, 240, 255), (240, 50, 230, 255),
)


@dataclass(frozen=True)
class ScreenSlice:
    image: np.ndarray                    # (files de pantalla, columnes de pantalla) float32
    flip_x: bool                         # s'han invertit les columnes de l'array
    flip_y: bool                         # s'han invertit les files de l'array
    labels: dict[str, str]               # {"esquerra": "D", "dreta": "E", "dalt": "A", "baix": "P"}
    pixel_mm: tuple[float, float]        # (amplada, alçada) d'un píxel de pantalla en mm


def _flips(affine: np.ndarray) -> tuple[bool, bool]:
    a = np.asarray(affine, dtype=float)
    # columna 0 de l'afí: cap on avança l'eix x de l'array. Si apunta a +R (dreta del pacient),
    # cal invertir perquè la dreta quedi a l'esquerra. Fila 0 de pantalla = anterior (+A).
    return bool(a[0, 0] > 0), bool(a[1, 1] > 0)


_LETTER = {(0, 1): "D", (0, -1): "E", (1, 1): "A", (1, -1): "P", (2, 1): "S", (2, -1): "I"}


def _letter(direction: np.ndarray) -> str:
    w = int(np.argmax(np.abs(direction)))
    return _LETTER[(w, 1 if direction[w] >= 0 else -1)]


def orientation_labels(affine: np.ndarray) -> dict[str, str]:
    """Lletres dels quatre costats de la pantalla (D/E, A/P, S/I), calculades des de l'afí.

    Amb un volum axial en RAS+ dona {esquerra: D, dreta: E, dalt: A, baix: P}.
    """
    a = np.asarray(affine, dtype=float)
    fx, fy = _flips(a)
    right = a[:3, 0] * (-1.0 if fx else 1.0)      # direcció física de «cap a la dreta de la pantalla»
    down = a[:3, 1] * (-1.0 if fy else 1.0)       # direcció física de «cap avall»
    return {"esquerra": _letter(-right), "dreta": _letter(right), "dalt": _letter(-down), "baix": _letter(down)}


def screen_slice(data: np.ndarray, affine: np.ndarray, k: int) -> ScreenSlice:
    """Tall `k` de `data (z, y, x)` llest per pintar (fila 0 = dalt de la pantalla)."""
    vol = np.asarray(data)
    if vol.ndim != 3:
        raise ValueError("cal un volum (z, y, x)")
    if not 0 <= k < vol.shape[0]:
        raise IndexError(f"tall {k} fora de 0..{vol.shape[0] - 1}")
    fx, fy = _flips(affine)
    img = vol[k].astype(np.float32, copy=True)
    if fx:
        img = img[:, ::-1]
    if fy:
        img = img[::-1, :]
    a = np.asarray(affine, dtype=float)
    px = (float(np.linalg.norm(a[:3, 0])), float(np.linalg.norm(a[:3, 1])))
    return ScreenSlice(np.ascontiguousarray(img), fx, fy, orientation_labels(a), px)


def auto_levels(data: np.ndarray, lo: float = 1.0, hi: float = 99.5) -> tuple[float, float]:
    """Finestra inicial per percentils dels valors finits; (0, 1) si no n'hi ha."""
    v = np.asarray(data)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return 0.0, 1.0
    a, b = np.percentile(v, [lo, hi])
    return (float(a), float(b)) if b > a else (float(a), float(a) + 1.0)


def _boundary(mask: np.ndarray) -> np.ndarray:
    m = np.asarray(mask, dtype=bool)
    inner = m.copy()
    inner[1:, :] &= m[:-1, :]
    inner[:-1, :] &= m[1:, :]
    inner[:, 1:] &= m[:, :-1]
    inner[:, :-1] &= m[:, 1:]
    inner[0, :] = inner[-1, :] = False
    inner[:, 0] = inner[:, -1] = False
    return m & ~inner


def contour_overlay(masks: Sequence[np.ndarray], shape: tuple[int, int],
                    colors: Optional[Iterable[tuple[int, int, int, int]]] = None) -> np.ndarray:
    """RGBA `uint8` amb només la vora de cada màscara 2D (ja orientada com la pantalla)."""
    out = np.zeros((*shape, 4), dtype=np.uint8)
    cols = list(colors) if colors is not None else []
    for n, m in enumerate(masks):
        if np.asarray(m).shape != shape:
            raise ValueError(f"màscara {np.asarray(m).shape} ≠ tall {shape}")
        color = cols[n] if n < len(cols) else PALETTE[n % len(PALETTE)]
        out[_boundary(m)] = color
    return out


# Heatmap de greix (probabilitat 0–1): 0 blau → 0,5 groc → 1 vermell. Sense dada (NaN): transparent.
HEAT_STOPS = ((0.0, (40, 110, 220)), (0.5, (245, 215, 60)), (1.0, (220, 40, 40)))


def heat_rgb(values: np.ndarray) -> np.ndarray:
    """Color RGB uint8 per a valors 0–1 (NaN → negre)."""
    v = np.clip(np.nan_to_num(np.asarray(values, dtype=np.float32), nan=0.0), 0.0, 1.0)
    out = np.zeros((*v.shape, 3), dtype=np.float32)
    for (a, ca), (b, cb) in zip(HEAT_STOPS[:-1], HEAT_STOPS[1:]):
        sel = (v >= a) & (v <= b)
        t = ((v - a) / (b - a))[sel][:, None]
        out[sel] = np.asarray(ca, np.float32) * (1 - t) + np.asarray(cb, np.float32) * t
    return out.astype(np.uint8)


def heat_overlay(values2d: np.ndarray, alpha: int = 150) -> np.ndarray:
    """RGBA uint8 del heatmap d'un tall ja orientat com la pantalla."""
    v = np.asarray(values2d, dtype=np.float32)
    out = np.zeros((*v.shape, 4), dtype=np.uint8)
    ok = np.isfinite(v)
    out[..., :3] = heat_rgb(v)
    out[..., 3] = np.where(ok, alpha, 0)
    return out


def view_to_index(x_mm: float, y_mm: float, shape_hw: tuple[int, int], pixel_mm: tuple[float, float],
                  flip_x: bool, flip_y: bool) -> tuple[float, float]:
    """JO-11: punt de la vista (mm, origen a la cantonada del píxel de dalt a l'esquerra) → índexs
    ``(fila, columna)`` de l'array ``data[k]``. El centre d'un píxel és un índex enter. Té en compte
    l'espaiat i les inversions dels eixos de ``screen_slice``; el zoom i el desplaçament ja els desfà
    el ViewBox en passar de l'escena a la vista."""
    h, w = shape_hw
    col = float(x_mm) / float(pixel_mm[0]) - 0.5
    row = float(y_mm) / float(pixel_mm[1]) - 0.5
    if flip_x:
        col = (w - 1) - col
    if flip_y:
        row = (h - 1) - row
    return row, col


def index_to_view(row: float, col: float, shape_hw: tuple[int, int], pixel_mm: tuple[float, float],
                  flip_x: bool, flip_y: bool) -> tuple[float, float]:
    """Inversa de ``view_to_index``."""
    h, w = shape_hw
    if flip_x:
        col = (w - 1) - col
    if flip_y:
        row = (h - 1) - row
    return (col + 0.5) * float(pixel_mm[0]), (row + 0.5) * float(pixel_mm[1])


def mask_slice(mask3d: np.ndarray, k: int, flip_x: bool, flip_y: bool) -> np.ndarray:
    m = np.asarray(mask3d)[k]
    if flip_x:
        m = m[:, ::-1]
    if flip_y:
        m = m[::-1, :]
    return m


def same_grid(a_affine, a_shape, b_affine, b_shape, atol: float = 1e-4) -> bool:
    """Dues graelles són la mateixa (forma i afí): només llavors es pinta una màscara a sobre."""
    return tuple(a_shape) == tuple(b_shape) and np.allclose(np.asarray(a_affine), np.asarray(b_affine), atol=atol)


# --- Empremta (JO-5): taula múscul × costat, sense Qt ----------------------------------------------

# Colors del grau 0–5 (fons, text). Mateixa escala de llum creixent que el mockup; el text es llegeix
# sobre cada fons (contrast ≥ 4,5:1).
GRAU_COLORS: dict[int, tuple[str, str]] = {
    0: ("#2a3846", "#e6e8ea"), 1: ("#2f5a70", "#ffffff"), 2: ("#3d8a8c", "#ffffff"),
    3: ("#a7b23f", "#16191c"), 4: ("#e2b331", "#16191c"), 5: ("#f7e7a6", "#16191c"),
}


@dataclass(frozen=True)
class CellaEmpremta:
    text: str                      # el que es veu a la cel·la
    estat: str                     # "avaluable" | "no_avaluable" | "sense_dada"
    grau: Optional[int]            # per al color; None si no n'hi ha
    detall: str                    # explicació (tooltip): valor, origen i motiu
    tall_index: Optional[int]      # on es veu, per portar-hi el visor


@dataclass(frozen=True)
class FilaEmpremta:
    estacio: str
    muscul: str
    d: CellaEmpremta
    e: CellaEmpremta


def _cella(reg: Optional[dict]) -> CellaEmpremta:
    if reg is None:
        return CellaEmpremta("—", "sense_dada", None, "Sense dada per a aquest costat (no mesurat)", None)
    tall = next((ev.get("tall_index") for ev in reg.get("evidencia_visual", [])), None)
    fr = (reg.get("mesures") or {}).get("fraccio_area_greix_t1")
    g, origen = (reg.get("escales") or {}).get("mercuri_intern_0_5"), "derivat"
    if g is None:
        g, origen = (reg.get("escales_expert") or {}).get("mercuri_intern_0_5"), "expert"
    parts, detall = [], []
    grau: Optional[int] = None
    no_aval = [m for m in (g, fr) if m is not None and m.get("estat") == "no_avaluable"]
    if g is not None and g.get("estat") == "avaluable" and isinstance(g.get("valor"), int):
        grau = int(g["valor"])
        parts.append(f"{grau}" + (" (expert)" if origen == "expert" else ""))
        detall.append(f"Grau Mercuri-equivalent {grau} ({'expert' if origen == 'expert' else 'derivat de la mesura'})")
    elif g is not None and g.get("estat") == "avaluable" and isinstance(g.get("valor"), str):
        parts.append(g["valor"])
        detall.append(f"Rang Mercuri-equivalent {g['valor']} ({origen})")
    if fr is not None and fr.get("estat") == "avaluable":
        val = float(fr["valor"])
        parts.append(f"{val:.0f} %".replace(".", ","))
        detall.append(f"Proporció de l'àrea muscular amb senyal de greix en T1: {val:.1f} %".replace(".", ","))
    if no_aval:
        motius = "; ".join(f"{m.get('motiu_codi', '')}: {m.get('motiu', '')}" for m in no_aval)
        detall.append(f"No avaluable — {motius}")
        if not parts:
            return CellaEmpremta("n/a", "no_avaluable", None, detall[-1], tall)
        if g in no_aval:
            parts.insert(0, "n/a")
        else:
            parts.append("n/a")
    if not parts:
        return CellaEmpremta("—", "sense_dada", None, "Mesurat, però sense grau ni fracció", tall)
    return CellaEmpremta(" · ".join(parts), "avaluable", grau, "\n".join(detall), tall)


def fingerprint_rows(fp: Optional[dict]) -> list[FilaEmpremta]:
    """Una fila per múscul present al fingerprint, en l'ordre de `model.labels` (pelvis → peu).

    «n/a» (no avaluable, amb motiu) i «—» (sense dada) es distingeixen sempre d'un 0.
    """
    from muscledecode.model import labels   # import tardà: la ui no en depèn per res més

    if not fp:
        return []
    per = {r["id_regio"]: r for r in fp.get("regions", []) if "id_regio" in r}
    musculs = {(r.get("estacio"), r.get("muscul")) for r in per.values()}
    ordre = [m for m in labels.all_muscles() if m in musculs]
    ordre += sorted(musculs - set(ordre), key=lambda m: (str(m[0]), str(m[1])))
    return [FilaEmpremta(est, mus, _cella(per.get(f"{est}.{mus}.D")), _cella(per.get(f"{est}.{mus}.E")))
            for est, mus in ordre]


# --- Visor tipus Starviewer: càlculs sense Qt ------------------------------------------------------

# Preajustos de finestra/nivell. En RM la intensitat no té unitats fixes (no és TC): els preajustos
# són percentils del volum, no valors absoluts.
WL_PRESETS: dict[str, tuple[float, float]] = {
    "Automàtic (1–99,5 %)": (1.0, 99.5),
    "Contrast alt (5–95 %)": (5.0, 95.0),
    "Rang complet (0–100 %)": (0.0, 100.0),
    "Greix brillant (50–99,5 %)": (50.0, 99.5),
}
LAYOUTS: dict[str, tuple[int, int]] = {"1×1": (1, 1), "1×2": (1, 2), "2×2": (2, 2)}


def levels_from_preset(data: np.ndarray, preset: str) -> tuple[float, float]:
    lo_p, hi_p = WL_PRESETS[preset]
    v = np.asarray(data, dtype=float)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return 0.0, 1.0
    lo, hi = (float(x) for x in np.percentile(v, [lo_p, hi_p]))
    return (lo, hi) if hi > lo else (lo, lo + 1.0)


def to_window_level(lo: float, hi: float) -> tuple[float, float]:
    """(mínim, màxim) → (amplada W, nivell L), com els mostra un visor DICOM."""
    return float(hi - lo), float((hi + lo) / 2.0)


def from_window_level(w: float, l: float) -> tuple[float, float]:
    w = max(float(w), 1e-6)
    return float(l - w / 2.0), float(l + w / 2.0)


def drag_window_level(w: float, l: float, dx: float, dy: float, rang: float) -> tuple[float, float]:
    """Arrossegar com a Starviewer: horitzontal = amplada (contrast), vertical = nivell (brillantor).

    `rang` és el rang d'intensitats del volum; 1 píxel = 0,5 % del rang. Cap amunt = més brillant.
    """
    pas = max(float(rang), 1e-6) * 0.005
    return max(w + dx * pas, pas), l - dy * pas


def distance_mm(p1: Sequence[float], p2: Sequence[float]) -> float:
    """Distància entre dos punts de la pantalla, que ja estan en mm (la imatge es pinta en mm)."""
    return float(np.hypot(float(p2[0]) - float(p1[0]), float(p2[1]) - float(p1[1])))


def _coma(x: float, dec: int) -> str:
    return f"{x:.{dec}f}".replace(".", ",")


def corner_texts(pseudonim: str, serie: str, k: int, nz: int, w: Optional[float], l: Optional[float],
                 pixel_mm: Optional[tuple[float, float]] = None, zoom: float = 1.0,
                 fora_de_rang: bool = False) -> dict[str, str]:
    """Text de les quatre cantonades. Només pseudònim: mai nom, data de naixement ni identificadors.

    `fora_de_rang`: la vista està sincronitzada a una posició que aquesta sèrie no cobreix.
    """
    wl = f"W {w:.0f}  L {l:.0f}" if w is not None and l is not None else "W —  L —"
    px = f"píxel {_coma(pixel_mm[0], 2)}×{_coma(pixel_mm[1], 2)} mm" if pixel_mm else ""
    tall = f"Tall {k + 1}/{nz}" + ("\nfora del volum (sinc.)" if fora_de_rang else "")
    return {"sup_esq": f"{pseudonim}\n{serie}", "sup_dreta": tall,
            "inf_esq": wl, "inf_dreta": f"Zoom {_coma(zoom, 1)}×" + (f"\n{px}" if px else "")}


def world_z(affine: np.ndarray, shape: Sequence[int], k: int) -> np.ndarray:
    """Punt físic (mm) del centre del tall `k` d'un volum `(z, y, x)`."""
    a = np.asarray(affine, dtype=float)
    nz, ny, nx = shape
    return (a @ np.array([(nx - 1) / 2.0, (ny - 1) / 2.0, float(k), 1.0]))[:3]


def sync_position(src_affine, src_shape, k: int, dst_affine, dst_shape) -> tuple[int, bool]:
    """(tall del destí més proper a la mateixa posició física, si aquesta posició és dins del destí).

    Es fa amb l'afí de cada volum, no amb el número de tall: T1 i STIR poden tenir gruixos diferents.
    «Dins» admet mig tall de marge a cada extrem.
    """
    p = world_z(src_affine, src_shape, k)
    inv = np.linalg.inv(np.asarray(dst_affine, dtype=float))
    kz = float((inv @ np.append(p, 1.0))[2])
    nz = int(dst_shape[0])
    return int(np.clip(int(round(kz)), 0, nz - 1)), bool(-0.5 <= kz <= nz - 0.5)


def sync_slice(src_affine, src_shape, k: int, dst_affine, dst_shape) -> int:
    """Només el tall de `sync_position` (el més proper, encara que quedi fora)."""
    return sync_position(src_affine, src_shape, k, dst_affine, dst_shape)[0]


def thumbnail(data: np.ndarray, affine: np.ndarray, max_px: int = 96) -> np.ndarray:
    """Tall central en uint8 (fila 0 = dalt), reduït a `max_px` píxels de costat, per a la tira de sèries."""
    vol = np.asarray(data)
    ss = screen_slice(vol, affine, vol.shape[0] // 2)
    img = np.nan_to_num(ss.image.astype(float))
    step = max(1, int(np.ceil(max(img.shape) / max_px)))
    img = img[::step, ::step]
    lo, hi = auto_levels(vol)
    out = np.clip((img - lo) / max(hi - lo, 1e-6), 0, 1) * 255
    return np.ascontiguousarray(out.astype(np.uint8))


@dataclass(frozen=True)
class FilaTroballa:
    id: str
    text: str                     # el que es veu a la llista
    detall: str                   # tooltip: afirmació completa, origen, camps de suport
    estat: str
    tall_index: Optional[int]
    id_regio: Optional[str] = None
    afirmacio: str = ""


def finding_rows(findings) -> list[FilaTroballa]:
    """Troballes ordenades per regió (alfabètic); les globals, sense regió, al final."""
    def clau(f):
        return (f.id_regio is None, f.id_regio or "", f.id)
    out = []
    for f in sorted(findings.values() if hasattr(findings, "values") else findings, key=clau):
        tall = next((e.tall_index for e in f.evidencia if e.tall_index is not None), None)
        regio = (f.id_regio or "global").replace("_", " ")
        txt = f"[{f.estat}] {regio}: {f.afirmacio}" + (f"  · tall {tall + 1}" if tall is not None else "")
        det = f"{f.afirmacio}\nOrigen: {f.origen}\nSuport: " + ", ".join(f.camps_suport)
        out.append(FilaTroballa(f.id, txt, det, f.estat, tall, f.id_regio, f.afirmacio))
    return out
