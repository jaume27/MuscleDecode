"""Generador de fantomes sintètics de cuixa en T1 (R3 · Jaume).

Serveix per provar TOT el pipeline fora de l'hospital amb veritat coneguda
(secció 9.3 del document mestre). No llegeix ni escriu cap fitxer: tot és en memòria.

Què genera
----------
Un volum T1 axial amb les dues cuixes (dreta i esquerra), amb:
- fons, greix subcutani, teixit intermuscular, fèmur (cortical + medul·la grassa);
- músculs el·líptics amb una fracció d'àrea de greix CONEGUDA i un patró espacial
  (homogeni, perifèric, central, estriat o focal), opcionalment amb gradient proximal–distal;
- volum parcial (supermostreig en pla i mitjana per blocs);
- camp de biaix multiplicatiu de baixa freqüència;
- soroll Rician (o gaussià).

Convencions de geometria (llegiu-les abans de fer servir l'afí)
---------------------------------------------------------------
- `ImageVolume.data` té forma (z, y, x) = (tall, fila, columna).
- L'afí (4×4) transforma el vector columna [i, j, k, 1] amb i = columna (x), j = fila (y),
  k = tall (z) a mm RAS+ (+x = dreta del pacient, +y = anterior, +z = superior).
- Orientació radiològica: la columna 0 és el costat DRET del pacient; la fila 0 és anterior;
  el tall 0 és el més proximal (superior).
- `Geometry.spacing_mm` està en l'ordre de l'afí: (dx, dy, dz).
  ⚠ El contracte de la secció 8 no fixa aquest ordre: cal acordar-ho amb R4 (Jordi).
- La lateralitat es dedueix SEMPRE de l'afí, mai de l'índex de columna.

Intensitats (abans del biaix i del soroll, en unitats relatives × `escala`)
--------------------------------------------------------------------------
fons 0 · múscul sa 0,30 · greix (subcutani, infiltrat, medul·la) 1,0 · cortical 0,05 ·
teixit intermuscular configurable (per defecte greix, 1,0).
Són valors PROPOSATS per a proves, no mesures de cap protocol real.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Optional, get_args

import numpy as np
from scipy import ndimage

try:  # contracte definitiu (r4/model-types)
    from muscledecode.model.types import (  # type: ignore
        Geometry, ImageVolume, MuscleId, MuscleMask, SequenceClass, SeriesInfo,
    )
except ImportError:  # còpia provisional fins que existeixi
    from ._model_stub import (
        Geometry, ImageVolume, MuscleId, MuscleMask, SequenceClass, SeriesInfo,
    )

VERSIO = "0.3.0"

Patro = Literal["homogeni", "periferic", "central", "estriat", "focal"]
PATRONS: tuple[str, ...] = get_args(Patro)
TIPUS_BIAIX: tuple[str, ...] = ("lineal", "radial")

# Intensitats relatives (PROPOSTA per a proves)
I_FONS = 0.0
I_MUSCUL = 0.30
I_GREIX = 1.0
I_CORTICAL = 0.05

# Patró estriat
PERIODE_ESTRIES_MM = 6.0
ANGLE_ESTRIES_GRAUS = 30.0
# Patró homogeni: mida del gra (mm) del camp aleatori suavitzat
GRA_HOMOGENI_MM = 1.0

# Etiquetes internes del mapa de teixits (no són les etiquetes musculars de l'esquema)
_FONS, _SUBCUT, _INTERM, _CORTICAL, _MEDUL = 0, 1, 2, 3, 4
_PRIMERA_ETIQUETA_MUSCUL = 10


# ---------------------------------------------------------------------------
# Tipus d'entrada
# ---------------------------------------------------------------------------
@dataclass
class PhantomMuscle:
    """Un múscul del fantoma.

    centre_mm i semieixos_mm són en pla axial, en mm RAS (x, y).
    fraccio_greix: fracció d'àrea de greix dins el múscul (0–1) a mitja cuixa.
    pendent_z (extensió per provar gradients): canvi de fracció entre el tall més
    proximal i el més distal; la fracció de cada tall és fraccio_greix + pendent_z·(z_norm − 0,5),
    retallada a [0, 1].
    talls: None → el múscul ocupa tots els talls. (k0, k1) → només els talls k0 ≤ k < k1
    (com un rang de Python); fora d'aquests talls, el lloc del múscul és teixit intermuscular.
    Serveix perquè el múscul comenci i acabi dins del volum (el QC de truncament en z de R2
    marca els músculs que toquen el primer o el darrer tall).
    """
    muscle: MuscleId
    centre_mm: tuple[float, float]
    semieixos_mm: tuple[float, float]
    fraccio_greix: float
    patro: Patro = "homogeni"
    pendent_z: float = 0.0
    talls: Optional[tuple[int, int]] = None

    def __post_init__(self) -> None:
        rid = getattr(self.muscle, "id_regio", repr(self.muscle))
        if not (0.0 <= float(self.fraccio_greix) <= 1.0) or not math.isfinite(self.fraccio_greix):
            raise ValueError(f"{rid}: fraccio_greix ha d'estar entre 0 i 1 (és {self.fraccio_greix})")
        if self.patro not in PATRONS:
            raise ValueError(f"{rid}: patró desconegut {self.patro!r}; vàlids: {PATRONS}")
        if len(self.semieixos_mm) != 2 or min(self.semieixos_mm) <= 0:
            raise ValueError(f"{rid}: semieixos_mm han de ser dos valors positius")
        if len(self.centre_mm) != 2 or not all(math.isfinite(c) for c in self.centre_mm):
            raise ValueError(f"{rid}: centre_mm ha de ser (x, y) finit")
        if not math.isfinite(self.pendent_z):
            raise ValueError(f"{rid}: pendent_z ha de ser finit")
        if self.talls is not None:
            t = tuple(self.talls)
            if (len(t) != 2 or any(isinstance(k, bool) or int(k) != k for k in t)
                    or not (0 <= t[0] < t[1])):
                raise ValueError(f"{rid}: talls ha de ser (k0, k1) enters amb 0 ≤ k0 < k1 (és {self.talls})")
            self.talls = (int(t[0]), int(t[1]))


# ---------------------------------------------------------------------------
# Disposició per defecte d'una cuixa (coordenades locals: u = lateral +, v = anterior +)
# Aproximació esquemàtica, NO anatòmicament exacta.
# ---------------------------------------------------------------------------
CUIXA_SEMIEIXOS_MM = (45.0, 42.0)    # (x, y) de la cuixa sencera
GRUIX_SUBCUTANI_MM = 6.0
FEMUR_CENTRE_LOCAL = (0.0, -2.0)     # (u, v)
FEMUR_RADI_MM = 9.0
CORTICAL_GRUIX_MM = 2.5
CENTRE_CUIXA_X_MM = 55.0             # distància de la línia mitjana

LAYOUT_CUIXA: dict[str, tuple[tuple[float, float], tuple[float, float], str]] = {
    # nom: ((u, v), (semieix u, semieix v), compartiment)
    "recte_femoral": ((0.0, 25.0), (8.0, 6.5), "anterior"),
    "vast_lateral": ((22.0, 8.0), (8.0, 12.0), "anterior"),
    "vast_medial": ((-18.0, 14.0), (7.0, 8.0), "anterior"),
    "sartori": ((-28.0, 4.0), (4.0, 5.0), "anterior"),
    "gracil": ((-27.0, -12.0), (4.0, 5.0), "medial"),
    "adductor_major": ((-12.0, -17.0), (8.0, 7.0), "medial"),
    "semitendinos": ((-1.0, -27.0), (6.0, 4.5), "posterior"),
    "biceps_femoral_cap_llarg": ((14.0, -20.0), (6.0, 6.0), "posterior"),
}

FRACCIONS_DEFECTE: dict[str, tuple[float, Patro]] = {
    "recte_femoral": (0.05, "homogeni"),
    "vast_lateral": (0.45, "periferic"),
    "vast_medial": (0.30, "homogeni"),
    "sartori": (0.0, "homogeni"),
    "gracil": (0.0, "homogeni"),
    "adductor_major": (0.65, "homogeni"),
    "semitendinos": (0.20, "central"),
    "biceps_femoral_cap_llarg": (0.35, "estriat"),
}

_COSTATS = ("D", "E")


def thigh_centre_mm(lateralitat: str) -> tuple[float, float]:
    """Centre (x, y) RAS de la cuixa. Dreta = +x."""
    if lateralitat not in _COSTATS:
        raise ValueError(f"lateralitat ha de ser 'D' o 'E' (és {lateralitat!r})")
    return (CENTRE_CUIXA_X_MM if lateralitat == "D" else -CENTRE_CUIXA_X_MM, 0.0)


def local_to_ras(u: float, v: float, lateralitat: str) -> tuple[float, float]:
    """Coordenades locals de la cuixa (u lateral, v anterior) → (x, y) RAS."""
    cx, cy = thigh_centre_mm(lateralitat)
    signe = 1.0 if lateralitat == "D" else -1.0   # lateral = cap a fora de la línia mitjana
    return (cx + signe * u, cy + v)


def default_thigh_muscles(
    fraccions: Optional[dict[str, tuple[float, Patro]]] = None,
    costats: tuple[str, ...] = _COSTATS,
    per_costat: Optional[dict[str, dict[str, tuple[float, Patro]]]] = None,
    talls: Optional[tuple[int, int]] = None,
) -> list[PhantomMuscle]:
    """Músculs per defecte de les cuixes indicades.

    fraccions: substitueix (fracció, patró) per nom de múscul als costats indicats.
    per_costat: {"D": {...}, "E": {...}} per fer asimetries.
    talls: (k0, k1) per a tots els músculs (vegeu PhantomMuscle.talls); None = tots els talls.
    Un nom de múscul o de costat desconegut dona ValueError (no s'ignora en silenci).
    """
    for c in costats:
        thigh_centre_mm(c)                            # valida
    if len(set(costats)) != len(costats):
        raise ValueError("costats repetits")

    def _check(noms) -> None:
        desconeguts = set(noms) - set(LAYOUT_CUIXA)
        if desconeguts:
            raise ValueError(f"músculs desconeguts: {sorted(desconeguts)}; vàlids: {sorted(LAYOUT_CUIXA)}")

    base = dict(FRACCIONS_DEFECTE)
    if fraccions:
        _check(fraccions)
        base.update(fraccions)
    if per_costat:
        extra = set(per_costat) - set(costats)
        if extra:
            raise ValueError(f"per_costat té costats que no es generen: {sorted(extra)}")
        for v in per_costat.values():
            _check(v)

    out: list[PhantomMuscle] = []
    for costat in costats:
        valors = dict(base)
        if per_costat and costat in per_costat:
            valors.update(per_costat[costat])
        for nom, ((u, v), semieixos, compartiment) in LAYOUT_CUIXA.items():
            f, patro = valors[nom]
            out.append(PhantomMuscle(
                muscle=MuscleId("cuixa", nom, costat, compartiment),  # type: ignore[arg-type]
                centre_mm=local_to_ras(u, v, costat),
                semieixos_mm=semieixos,
                fraccio_greix=float(f),
                patro=patro,
                talls=talls,
            ))
    return out


# ---------------------------------------------------------------------------
# Utilitats internes
# ---------------------------------------------------------------------------
def _ellipse(x: np.ndarray, y: np.ndarray, c: tuple[float, float], a: tuple[float, float]) -> np.ndarray:
    return ((x - c[0]) / a[0]) ** 2 + ((y - c[1]) / a[1]) ** 2 <= 1.0


def _block_mean(img: np.ndarray, f: int) -> np.ndarray:
    if f == 1:
        return img.astype(np.float64, copy=False)
    h, w = img.shape
    return img.reshape(h // f, f, w // f, f).mean(axis=(1, 3))


def _bbox(mask: np.ndarray, marge: int) -> tuple[slice, slice]:
    ys, xs = np.nonzero(mask)
    return (slice(max(ys.min() - marge, 0), min(ys.max() + marge + 1, mask.shape[0])),
            slice(max(xs.min() - marge, 0), min(xs.max() + marge + 1, mask.shape[1])))


def _pattern_score(patro: str, mask: np.ndarray, x: np.ndarray, y: np.ndarray,
                   px_mm: float, rng: np.random.Generator,
                   edt_mm: Optional[np.ndarray]) -> np.ndarray:
    """Puntuació per vòxel (dins un retall): es fan greix els n vòxels amb puntuació més alta."""
    jitter = rng.random(mask.shape) * 1e-6           # desempat determinista
    if patro == "homogeni":
        camp = ndimage.gaussian_filter(rng.standard_normal(mask.shape), sigma=GRA_HOMOGENI_MM / px_mm)
        return camp + jitter
    if patro == "periferic":
        return -edt_mm + jitter
    if patro == "central":
        return edt_mm + jitter
    if patro == "estriat":
        angle = np.deg2rad(ANGLE_ESTRIES_GRAUS)
        s = np.sin(2 * np.pi * (x * np.cos(angle) + y * np.sin(angle)) / PERIODE_ESTRIES_MM)
        return s + 0.05 * rng.standard_normal(mask.shape) + jitter
    if patro == "focal":
        idx = np.argwhere(mask)
        cy, cx = idx[rng.integers(len(idx))]
        return -np.hypot(x - x[cy, cx], y - y[cy, cx]) + jitter
    raise ValueError(f"patró desconegut: {patro}")    # pragma: no cover (validat abans)


def _bias_field(spec: Optional[dict], xg: np.ndarray, yg: np.ndarray, nz: int) -> np.ndarray:
    """Camp multiplicatiu (nz, ny, nx). spec = {"amplitud": 0.3, "tipus": "lineal"|"radial"}."""
    ny, nx = xg.shape
    if not spec:
        return np.ones((nz, ny, nx), dtype=np.float64)
    desconegudes = set(spec) - {"amplitud", "tipus"}
    if desconegudes:
        raise ValueError(f"claus de biaix desconegudes: {sorted(desconegudes)}")
    a = float(spec.get("amplitud", 0.3))
    tipus = spec.get("tipus", "lineal")
    if not math.isfinite(a) or a < 0:
        raise ValueError("l'amplitud del biaix ha de ser ≥ 0")
    if tipus not in TIPUS_BIAIX:
        raise ValueError(f"tipus de biaix desconegut: {tipus!r}; vàlids: {TIPUS_BIAIX}")
    xn = (xg - xg.min()) / max(np.ptp(xg), 1e-9) - 0.5    # −0,5 … 0,5
    yn = (yg - yg.min()) / max(np.ptp(yg), 1e-9) - 0.5
    zn = (np.arange(nz) / max(nz - 1, 1) - 0.5)[:, None, None]
    if tipus == "lineal":
        camp = 1.0 + a * (0.6 * yn[None] + 0.4 * xn[None] + zn)
    else:  # radial
        camp = 1.0 + a * (0.5 - (xn ** 2 + yn ** 2))[None] * np.ones((nz, 1, 1))
    if camp.min() <= 0:
        raise ValueError("l'amplitud del biaix fa el camp no positiu")
    return camp


def _validar_parametres(shape, spacing_mm, sigma_soroll, supermostreig, escala, intensitat_intermuscular) -> None:
    if len(shape) != 3 or any(int(n) != n or n < 1 for n in shape):
        raise ValueError(f"shape ha de ser (nz, ny, nx) enters ≥ 1 (és {shape})")
    if len(spacing_mm) != 3 or any(not math.isfinite(s) or s <= 0 for s in spacing_mm):
        raise ValueError(f"spacing_mm ha de ser (dz, dy, dx) positius (és {spacing_mm})")
    if abs(spacing_mm[1] - spacing_mm[2]) > 1e-9:
        raise ValueError("de moment el fantoma assumeix píxel quadrat (dx == dy)")
    if not math.isfinite(sigma_soroll) or sigma_soroll < 0:
        raise ValueError("sigma_soroll ha de ser ≥ 0")
    if int(supermostreig) != supermostreig or supermostreig < 1:
        raise ValueError("supermostreig ha de ser un enter ≥ 1")
    if not math.isfinite(escala) or escala <= 0:
        raise ValueError("escala ha de ser > 0")
    if not math.isfinite(intensitat_intermuscular) or intensitat_intermuscular < 0:
        raise ValueError("intensitat_intermuscular ha de ser ≥ 0")


def _readonly(a: np.ndarray) -> np.ndarray:
    a.flags.writeable = False
    return a


# ---------------------------------------------------------------------------
# Funció principal
# ---------------------------------------------------------------------------
def make_phantom(
    seed: int = 0,
    shape: tuple[int, int, int] = (8, 128, 224),
    spacing_mm: tuple[float, float, float] = (8.4, 1.0, 1.0),
    muscles: Optional[list[PhantomMuscle]] = None,
    biaix: Optional[dict] = None,
    sigma_soroll: float = 0.02,
    rician: bool = True,
    volum_parcial: bool = True,
    supermostreig: int = 4,
    escala: float = 1000.0,
    intensitat_intermuscular: float = I_GREIX,
    permetre_truncament: bool = False,
) -> tuple[ImageVolume, dict[str, MuscleMask], dict]:
    """Genera un fantoma T1 de cuixa.

    Paràmetres
    ----------
    seed: llavor (mateixa llavor i paràmetres → mateix fantoma).
    shape: (nz, ny, nx) del volum de sortida.
    spacing_mm: (dz, dy, dx) en mm, en el mateix ordre que `shape`.
        Per defecte 8,4 mm entre talls, com les dades de desenvolupament.
    muscles: llista de PhantomMuscle; per defecte `default_thigh_muscles()`.
    biaix: None o {"amplitud": float ≥ 0, "tipus": "lineal" | "radial"}.
    sigma_soroll: desviació del soroll relativa a la intensitat del greix (1,0).
    rician: True → magnitud Rician; False → gaussià additiu (pot donar valors negatius).
    volum_parcial: True → supermostreig en pla i mitjana per blocs.
    supermostreig: factor de supermostreig en pla (només si volum_parcial).
    escala: factor final d'intensitat (unitats arbitràries tipus 12 bits).
    intensitat_intermuscular: intensitat relativa del teixit entre músculs (per defecte greix, 1,0).
        Posar-hi I_MUSCUL elimina el volum parcial amb greix a la vora dels músculs.
    permetre_truncament: False → error si alguna cuixa surt del FOV. True → es retalla
        (útil per provar el QC de truncament; veritat["truncat"] indica quins músculs toquen la vora).

    Retorna
    -------
    (imatge, mascares, veritat)
    - imatge: ImageVolume T1, original, de només lectura (data.flags.writeable = False).
    - mascares: {id_regio: MuscleMask} amb la veritat de terreny del contorn (font="expert"),
      de només lectura.
    - veritat: diccionari (vegeu README) amb fraccions reals, mapes de referència, biaix, etc.
    """
    _validar_parametres(shape, spacing_mm, sigma_soroll, supermostreig, escala, intensitat_intermuscular)
    rng = np.random.default_rng(seed)
    nz, ny, nx = (int(n) for n in shape)
    dz, dy, dx = (float(s) for s in spacing_mm)
    ss = int(supermostreig) if volum_parcial else 1
    px_hr = dx / ss
    if muscles is None:
        muscles = default_thigh_muscles()
    if len(muscles) == 0:
        raise ValueError("cal com a mínim un múscul")
    rang_talls: dict[str, range] = {}
    for m in muscles:
        k0, k1 = m.talls if m.talls is not None else (0, nz)
        if k1 > nz:
            raise ValueError(f"{m.muscle.id_regio}: talls={m.talls} surt del volum (nz = {nz})")
        rang_talls[m.muscle.id_regio] = range(k0, k1)

    # --- graella d'alta resolució en mm RAS (orientació radiològica) ---
    nyh, nxh = ny * ss, nx * ss
    i_hr = (np.arange(nxh) + 0.5) / ss - 0.5          # índex de columna en baixa resolució
    j_hr = (np.arange(nyh) + 0.5) / ss - 0.5
    cx_idx, cy_idx = (nx - 1) / 2.0, (ny - 1) / 2.0
    x_mm_1d = -(i_hr - cx_idx) * dx                   # columna 0 → dreta del pacient (+x)
    y_mm_1d = -(j_hr - cy_idx) * dy                   # fila 0 → anterior (+y)
    X, Y = np.meshgrid(x_mm_1d, y_mm_1d)

    # --- comprovació del FOV ---
    x_lim = (x_mm_1d.min() - dx / 2, x_mm_1d.max() + dx / 2)
    y_lim = (y_mm_1d.min() - dy / 2, y_mm_1d.max() + dy / 2)
    for costat in _COSTATS:
        cx, cy = thigh_centre_mm(costat)
        fora = (cx - CUIXA_SEMIEIXOS_MM[0] < x_lim[0] or cx + CUIXA_SEMIEIXOS_MM[0] > x_lim[1]
                or cy - CUIXA_SEMIEIXOS_MM[1] < y_lim[0] or cy + CUIXA_SEMIEIXOS_MM[1] > y_lim[1])
        if fora and not permetre_truncament:
            raise ValueError(
                f"la cuixa {costat} surt del FOV (cal com a mínim ~{2 * (CENTRE_CUIXA_X_MM + CUIXA_SEMIEIXOS_MM[0]):.0f}"
                f" × {2 * CUIXA_SEMIEIXOS_MM[1]:.0f} mm); amplia `shape` o passa permetre_truncament=True")

    # --- mapa de teixits d'alta resolució (igual a tots els talls) ---
    teixit = np.full((nyh, nxh), _FONS, dtype=np.int32)
    semi_int = (CUIXA_SEMIEIXOS_MM[0] - GRUIX_SUBCUTANI_MM, CUIXA_SEMIEIXOS_MM[1] - GRUIX_SUBCUTANI_MM)
    for costat in _COSTATS:
        c = thigh_centre_mm(costat)
        teixit[_ellipse(X, Y, c, CUIXA_SEMIEIXOS_MM)] = _SUBCUT
        teixit[_ellipse(X, Y, c, semi_int)] = _INTERM
        fc = local_to_ras(*FEMUR_CENTRE_LOCAL, costat)
        teixit[_ellipse(X, Y, fc, (FEMUR_RADI_MM, FEMUR_RADI_MM))] = _CORTICAL
        r_med = FEMUR_RADI_MM - CORTICAL_GRUIX_MM
        teixit[_ellipse(X, Y, fc, (r_med, r_med))] = _MEDUL

    etiquetes: dict[str, int] = {}
    for n, m in enumerate(muscles):
        rid = m.muscle.id_regio
        if rid in etiquetes:
            raise ValueError(f"múscul repetit: {rid}")
        mk = _ellipse(X, Y, m.centre_mm, m.semieixos_mm) & (teixit == _INTERM)
        if not mk.any():
            raise ValueError(f"{rid} queda buit (fora de la cuixa, fora del FOV o tapat per un altre múscul)")
        etiq = _PRIMERA_ETIQUETA_MUSCUL + n
        teixit[mk] = etiq
        etiquetes[rid] = etiq
    masks_hr = {rid: teixit == etiq for rid, etiq in etiquetes.items()}   # exclusives

    # --- intensitat base d'alta resolució sense greix infiltrat ---
    base_hr = np.full((nyh, nxh), I_FONS, dtype=np.float64)
    base_hr[teixit == _SUBCUT] = I_GREIX
    base_hr[teixit == _INTERM] = float(intensitat_intermuscular)
    base_hr[teixit == _CORTICAL] = I_CORTICAL
    base_hr[teixit == _MEDUL] = I_GREIX
    base_hr[teixit >= _PRIMERA_ETIQUETA_MUSCUL] = I_MUSCUL

    def lowres_mask(m_hr: np.ndarray) -> np.ndarray:
        return _block_mean(m_hr.astype(np.float64), ss) > 0.5

    masks_lr2d = {rid: lowres_mask(mk) for rid, mk in masks_hr.items()}
    for rid, mk in masks_lr2d.items():
        if not mk.any():
            raise ValueError(f"{rid} és massa petit per a la resolució de sortida (màscara buida)")

    # retalls per múscul (accelera molt el càlcul dels patrons)
    marge = 2 * ss
    retalls = {rid: _bbox(mk, marge) for rid, mk in masks_hr.items()}
    edt_retall = {}
    for m in muscles:
        rid = m.muscle.id_regio
        if m.patro in ("periferic", "central"):
            sl = retalls[rid]
            edt_retall[rid] = ndimage.distance_transform_edt(masks_hr[rid][sl]) * px_hr

    z_norm = np.arange(nz) / max(nz - 1, 1)           # 0 proximal … 1 distal
    senyal = np.empty((nz, ny, nx), dtype=np.float64)
    fraccio_tall: dict[str, list[float]] = {rid: [] for rid in masks_hr}
    mapa_greix = {rid: np.zeros((nz, ny, nx), dtype=np.float32) for rid in masks_hr}
    greix_total = dict.fromkeys(masks_hr, 0)
    area_total = dict.fromkeys(masks_hr, 0)

    for k in range(nz):
        img_hr = base_hr.copy()
        for m in muscles:
            rid = m.muscle.id_regio
            if k not in rang_talls[rid]:
                img_hr[masks_hr[rid]] = float(intensitat_intermuscular)   # el múscul no hi és
                fraccio_tall[rid].append(math.nan)
                continue
            sl = retalls[rid]
            mk = masks_hr[rid][sl]
            f_k = float(np.clip(m.fraccio_greix + m.pendent_z * (z_norm[k] - 0.5), 0.0, 1.0))
            n_vox = int(mk.sum())
            n_greix = int(round(f_k * n_vox))
            greix = np.zeros_like(masks_hr[rid])
            if n_greix > 0:
                score = _pattern_score(m.patro, mk, X[sl], Y[sl], px_hr, rng, edt_retall.get(rid))
                idx = np.flatnonzero(mk)
                tria = idx[np.argsort(score.ravel()[idx])[::-1][:n_greix]]
                g = np.zeros_like(mk)
                g.ravel()[tria] = True
                greix[sl] = g
            img_hr[greix] = I_GREIX
            fraccio_tall[rid].append(n_greix / n_vox)
            greix_total[rid] += n_greix
            area_total[rid] += n_vox
            mapa_greix[rid][k] = _block_mean(greix.astype(np.float64), ss) * masks_lr2d[rid]
        senyal[k] = _block_mean(img_hr, ss)

    # --- biaix i soroll (en baixa resolució) ---
    x_lr = -(np.arange(nx) - cx_idx) * dx
    y_lr = -(np.arange(ny) - cy_idx) * dy
    XL, YL = np.meshgrid(x_lr, y_lr)
    camp = _bias_field(biaix, XL, YL, nz)
    s = senyal * camp
    if sigma_soroll > 0:
        n1 = rng.normal(0.0, sigma_soroll, s.shape)
        if rician:
            n2 = rng.normal(0.0, sigma_soroll, s.shape)
            s = np.sqrt((s + n1) ** 2 + n2 ** 2)
        else:
            s = s + n1
    data = _readonly((s * escala).astype(np.float32))

    # --- geometria ---
    affine = np.array([
        [-dx, 0.0, 0.0, cx_idx * dx],
        [0.0, -dy, 0.0, cy_idx * dy],
        [0.0, 0.0, -dz, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ])
    _readonly(affine)
    geom = Geometry(affine_ras=affine, spacing_mm=(dx, dy, dz),
                    orientacio_original="SINTETIC", patient_position="SINTETIC")
    serie = SeriesInfo(
        series_uid=f"sintetic-{seed}", descripcio="Fantoma sintètic de cuixa T1",
        sequence=SequenceClass.T1, estacio_estimada="cuixa", n_talls=nz, camp_T=None,
        fabricant="sintetic", gruix_tall_mm=dz, separacio_talls_mm=dz,
        rescale=(1.0, 0.0), z_reinicia=False,
    )
    imatge = ImageVolume(data=data, geometry=geom, series=serie, es_original=True,
                         transformacions=[])

    mascares: dict[str, MuscleMask] = {}
    truncat: dict[str, bool] = {}
    truncat_z: dict[str, bool] = {}
    for m in muscles:
        rid = m.muscle.id_regio
        m2d = masks_lr2d[rid]
        truncat[rid] = bool(m2d[0].any() or m2d[-1].any() or m2d[:, 0].any() or m2d[:, -1].any())
        rk = rang_talls[rid]
        truncat_z[rid] = bool(rk.start == 0 or rk.stop == nz)
        m3d = np.zeros((nz, ny, nx), dtype=bool)
        m3d[rk.start:rk.stop] = m2d
        mascares[rid] = MuscleMask(
            muscle=m.muscle, data=_readonly(m3d), geometry=geom,
            font="expert",                             # veritat de terreny del fantoma
            etiqueta_mascara=etiquetes[rid], estat="ok", confianca=1.0, dice_plecs=None,
            revisio_requerida=False, sequencia_base=SequenceClass.T1,
        )

    def ref3d(sel: np.ndarray, estricte: bool = False) -> np.ndarray:
        """estricte=True: només vòxels coberts al 100 % pel teixit (sense volum parcial)."""
        cob = _block_mean(sel.astype(np.float64), ss)
        m2d = cob >= 1.0 - 1e-9 if estricte else cob > 0.5
        return _readonly(np.repeat(m2d[None], nz, axis=0))

    fraccio_mascara = {}
    for rid in masks_hr:
        mk3 = mascares[rid].data
        fraccio_mascara[rid] = float(mapa_greix[rid][mk3].mean())
        _readonly(mapa_greix[rid])

    veritat = {
        "versio": VERSIO,
        # fracció d'àrea de greix exacta (alta resolució, dins l'el·lipse real)
        "fraccio_area_greix": {rid: greix_total[rid] / area_total[rid] for rid in masks_hr},
        # fracció vista des de la màscara de baixa resolució (inclou l'efecte de mostreig)
        "fraccio_mascara": fraccio_mascara,
        # NaN als talls on el múscul no hi és (PhantomMuscle.talls)
        "fraccio_per_tall": {rid: _readonly(np.array(v)) for rid, v in fraccio_tall.items()},
        "patro": {m.muscle.id_regio: m.patro for m in muscles},
        "pendent_z": {m.muscle.id_regio: m.pendent_z for m in muscles},
        "centre_ras_mm": {m.muscle.id_regio: tuple(m.centre_mm) for m in muscles},
        "etiquetes": dict(etiquetes),
        "truncat": truncat,                          # toca la vora en pla
        "truncat_z": truncat_z,                      # és al primer o al darrer tall
        "talls": {rid: (r.start, r.stop) for rid, r in rang_talls.items()},
        "mapa_greix": mapa_greix,                    # fracció de greix per vòxel (volum parcial inclòs)
        "senyal_ideal": _readonly((senyal * escala).astype(np.float32)),   # sense biaix ni soroll
        "referencies": {
            "fons": ref3d(teixit == _FONS, estricte=True),
            "greix_subcutani": ref3d(teixit == _SUBCUT, estricte=True),
            "greix_intermuscular": ref3d(teixit == _INTERM),
            "femur": ref3d((teixit == _CORTICAL) | (teixit == _MEDUL)),
            "cos": ref3d(teixit != _FONS),
        },
        "biaix": _readonly(camp),
        "sigma_soroll": sigma_soroll * escala,
        "intensitats": {"fons": I_FONS * escala, "muscul": I_MUSCUL * escala,
                        "greix": I_GREIX * escala, "cortical": I_CORTICAL * escala,
                        "intermuscular": float(intensitat_intermuscular) * escala},
        "parametres": {"seed": seed, "shape": (nz, ny, nx), "spacing_mm_zyx": (dz, dy, dx),
                       "biaix": biaix, "sigma_soroll_relatiu": sigma_soroll, "rician": rician,
                       "volum_parcial": volum_parcial, "supermostreig": ss, "escala": escala,
                       "intensitat_intermuscular_relativa": float(intensitat_intermuscular),
                       "permetre_truncament": permetre_truncament},
    }
    return imatge, mascares, veritat
