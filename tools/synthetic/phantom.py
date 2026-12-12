"""Generador de fantomes sintètics de cuixa en T1 (R3 · Jaume).

Serveix per provar TOT el pipeline fora de l'hospital amb veritat coneguda
(secció 9.3 del document mestre). No llegeix ni escriu cap fitxer: tot és en memòria.

Què genera
----------
Un volum T1 axial amb les dues cuixes (dreta i esquerra), amb:
- fons, greix subcutani, greix intermuscular, fèmur (cortical + medul·la grassa);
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
fons 0 · múscul sa 0,30 · greix (subcutani, intermuscular, infiltrat, medul·la) 1,0 · cortical 0,05.
Són valors PROPOSATS per a proves, no mesures de cap protocol real.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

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

Patro = Literal["homogeni", "periferic", "central", "estriat", "focal"]

# Intensitats relatives (PROPOSTA per a proves)
I_FONS = 0.0
I_MUSCUL = 0.30
I_GREIX = 1.0
I_CORTICAL = 0.05

# Etiquetes internes del mapa de teixits (no són les etiquetes musculars de l'esquema)
_FONS, _SUBCUT, _INTERM, _CORTICAL, _MEDUL = 0, 1, 2, 3, 4
_PRIMERA_ETIQUETA_MUSCUL = 10


@dataclass
class PhantomMuscle:
    """Un múscul del fantoma.

    centre_mm i semieixos_mm són en pla axial, en mm RAS (x, y).
    fraccio_greix és la fracció d'àrea de greix dins el múscul (0–1) a mitja cuixa.
    pendent_z (extensió per provar gradients): canvi de fracció entre el tall més
    proximal i el més distal; la fracció de cada tall és fraccio_greix + pendent_z·(z_norm − 0,5),
    retallada a [0, 1].
    """
    muscle: MuscleId
    centre_mm: tuple[float, float]
    semieixos_mm: tuple[float, float]
    fraccio_greix: float
    patro: Patro = "homogeni"
    pendent_z: float = 0.0


# ---------------------------------------------------------------------------
# Disposició per defecte d'una cuixa (coordenades locals: u = lateral +, v = anterior +)
# Aproximació esquemàtica, NO anatòmicament exacta.
# ---------------------------------------------------------------------------
_CUIXA_SEMIEIXOS = (45.0, 42.0)      # mm (x, y) de la cuixa sencera
_GRUIX_SUBCUTANI = 6.0               # mm
_FEMUR_CENTRE = (0.0, -2.0)          # (u, v)
_FEMUR_RADI = 9.0
_CORTICAL_GRUIX = 2.5

_LAYOUT_CUIXA: dict[str, tuple[tuple[float, float], tuple[float, float], str]] = {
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

_FRACCIONS_DEFECTE: dict[str, tuple[float, Patro]] = {
    "recte_femoral": (0.05, "homogeni"),
    "vast_lateral": (0.45, "periferic"),
    "vast_medial": (0.30, "homogeni"),
    "sartori": (0.0, "homogeni"),
    "gracil": (0.0, "homogeni"),
    "adductor_major": (0.65, "homogeni"),
    "semitendinos": (0.20, "central"),
    "biceps_femoral_cap_llarg": (0.35, "estriat"),
}

_CENTRE_CUIXA_X = 55.0  # mm des de la línia mitjana


def thigh_centre_mm(lateralitat: str) -> tuple[float, float]:
    """Centre (x, y) RAS de la cuixa. Dreta = +x."""
    return (_CENTRE_CUIXA_X if lateralitat == "D" else -_CENTRE_CUIXA_X, 0.0)


def _local_to_ras(u: float, v: float, lateralitat: str) -> tuple[float, float]:
    cx, cy = thigh_centre_mm(lateralitat)
    signe = 1.0 if lateralitat == "D" else -1.0   # lateral = cap a fora de la línia mitjana
    return (cx + signe * u, cy + v)


def default_thigh_muscles(
    fraccions: Optional[dict[str, tuple[float, Patro]]] = None,
    costats: tuple[str, ...] = ("D", "E"),
    per_costat: Optional[dict[str, dict[str, tuple[float, Patro]]]] = None,
) -> list[PhantomMuscle]:
    """Músculs per defecte de les dues cuixes.

    fraccions: substitueix (fracció, patró) per nom de múscul als dos costats.
    per_costat: {"D": {...}, "E": {...}} per fer asimetries.
    """
    base = dict(_FRACCIONS_DEFECTE)
    if fraccions:
        base.update(fraccions)
    out: list[PhantomMuscle] = []
    for costat in costats:
        valors = dict(base)
        if per_costat and costat in per_costat:
            valors.update(per_costat[costat])
        for nom, ((u, v), semieixos, compartiment) in _LAYOUT_CUIXA.items():
            f, patro = valors[nom]
            out.append(PhantomMuscle(
                muscle=MuscleId("cuixa", nom, costat, compartiment),  # type: ignore[arg-type]
                centre_mm=_local_to_ras(u, v, costat),
                semieixos_mm=semieixos,
                fraccio_greix=float(f),
                patro=patro,
            ))
    return out


# ---------------------------------------------------------------------------
# Utilitats internes
# ---------------------------------------------------------------------------
def _ellipse(x: np.ndarray, y: np.ndarray, c: tuple[float, float], a: tuple[float, float]) -> np.ndarray:
    return ((x - c[0]) / a[0]) ** 2 + ((y - c[1]) / a[1]) ** 2 <= 1.0


def _block_mean(img: np.ndarray, f: int) -> np.ndarray:
    if f == 1:
        return img
    h, w = img.shape
    return img.reshape(h // f, f, w // f, f).mean(axis=(1, 3))


def _pattern_score(patro: str, mask: np.ndarray, x: np.ndarray, y: np.ndarray,
                   px_mm: float, rng: np.random.Generator) -> np.ndarray:
    """Puntuació per vòxel: es converteixen en greix els n vòxels amb puntuació més alta."""
    jitter = rng.random(mask.shape) * 1e-6           # desempat determinista
    if patro == "homogeni":
        camp = ndimage.gaussian_filter(rng.standard_normal(mask.shape), sigma=1.0 / px_mm)
        return camp + jitter
    if patro in ("periferic", "central"):
        edt = ndimage.distance_transform_edt(mask) * px_mm
        return (-edt if patro == "periferic" else edt) + jitter
    if patro == "estriat":
        angle = np.deg2rad(30.0)
        periode_mm = 6.0
        s = np.sin(2 * np.pi * (x * np.cos(angle) + y * np.sin(angle)) / periode_mm)
        return s + 0.05 * rng.standard_normal(mask.shape) + jitter
    if patro == "focal":
        idx = np.argwhere(mask)
        cy, cx = idx[rng.integers(len(idx))]
        d = np.hypot(x - x[cy, cx], y - y[cy, cx])
        return -d + jitter
    raise ValueError(f"patró desconegut: {patro}")


def _bias_field(spec: Optional[dict], xg: np.ndarray, yg: np.ndarray, nz: int) -> np.ndarray:
    """Camp multiplicatiu (nz, ny, nx). spec = {"amplitud": 0.3, "tipus": "lineal"|"radial"}."""
    ny, nx = xg.shape
    if not spec:
        return np.ones((nz, ny, nx), dtype=np.float64)
    a = float(spec.get("amplitud", 0.3))
    tipus = spec.get("tipus", "lineal")
    xn = (xg - xg.min()) / max(np.ptp(xg), 1e-9) - 0.5    # −0,5 … 0,5
    yn = (yg - yg.min()) / max(np.ptp(yg), 1e-9) - 0.5
    zn = (np.arange(nz) / max(nz - 1, 1) - 0.5)[:, None, None]
    if tipus == "lineal":
        camp = 1.0 + a * (0.6 * yn[None] + 0.4 * xn[None] + zn)
    elif tipus == "radial":
        camp = 1.0 + a * (0.5 - (xn ** 2 + yn ** 2))[None] * np.ones((nz, 1, 1))
    else:
        raise ValueError(f"tipus de biaix desconegut: {tipus}")
    if camp.min() <= 0:
        raise ValueError("l'amplitud del biaix fa el camp no positiu")
    return camp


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
) -> tuple[ImageVolume, dict[str, MuscleMask], dict]:
    """Genera un fantoma T1 de cuixa.

    Paràmetres
    ----------
    seed: llavor (mateixa llavor → mateix fantoma).
    shape: (nz, ny, nx) del volum de sortida.
    spacing_mm: (dz, dy, dx) en mm, en el mateix ordre que `shape`.
        Per defecte 8,4 mm entre talls, com les dades de desenvolupament.
    muscles: llista de PhantomMuscle; per defecte `default_thigh_muscles()`.
    biaix: None o {"amplitud": float, "tipus": "lineal" | "radial"}.
    sigma_soroll: desviació del soroll relativa a la intensitat del greix (1,0).
    rician: True → magnitud Rician; False → gaussià additiu.
    volum_parcial: True → supermostreig en pla i mitjana per blocs.
    supermostreig: factor de supermostreig en pla (només si volum_parcial).
    escala: factor final d'intensitat (unitats arbitràries tipus 12 bits).

    Retorna
    -------
    (imatge, mascares, veritat)
    - imatge: ImageVolume T1, original, de només lectura (data.flags.writeable = False).
    - mascares: {id_regio: MuscleMask} amb la veritat de terreny del contorn (font="expert").
    - veritat: diccionari amb les fraccions reals, mapes de referència, biaix, soroll, etc.
    """
    rng = np.random.default_rng(seed)
    nz, ny, nx = shape
    dz, dy, dx = spacing_mm
    if abs(dx - dy) > 1e-9:
        raise ValueError("de moment el fantoma assumeix píxel quadrat (dx == dy)")
    ss = supermostreig if volum_parcial else 1
    px_hr = dx / ss
    if muscles is None:
        muscles = default_thigh_muscles()

    # --- graella d'alta resolució en mm RAS (orientació radiològica) ---
    nyh, nxh = ny * ss, nx * ss
    i_hr = (np.arange(nxh) + 0.5) / ss - 0.5          # índex de columna en baixa resolució
    j_hr = (np.arange(nyh) + 0.5) / ss - 0.5
    cx_idx, cy_idx = (nx - 1) / 2.0, (ny - 1) / 2.0
    x_mm_1d = -(i_hr - cx_idx) * dx                   # columna 0 → dreta del pacient (+x)
    y_mm_1d = -(j_hr - cy_idx) * dy                   # fila 0 → anterior (+y)
    X, Y = np.meshgrid(x_mm_1d, y_mm_1d)

    # --- mapa de teixits d'alta resolució (igual a tots els talls) ---
    teixit = np.full((nyh, nxh), _FONS, dtype=np.int32)
    semi_int = (_CUIXA_SEMIEIXOS[0] - _GRUIX_SUBCUTANI, _CUIXA_SEMIEIXOS[1] - _GRUIX_SUBCUTANI)
    for costat in ("D", "E"):
        c = thigh_centre_mm(costat)
        teixit[_ellipse(X, Y, c, _CUIXA_SEMIEIXOS)] = _SUBCUT
        teixit[_ellipse(X, Y, c, semi_int)] = _INTERM
        fc = _local_to_ras(*_FEMUR_CENTRE, costat)
        teixit[_ellipse(X, Y, fc, (_FEMUR_RADI, _FEMUR_RADI))] = _CORTICAL
        r_med = _FEMUR_RADI - _CORTICAL_GRUIX
        teixit[_ellipse(X, Y, fc, (r_med, r_med))] = _MEDUL

    masks_hr: dict[str, np.ndarray] = {}
    etiquetes: dict[str, int] = {}
    for n, m in enumerate(muscles):
        rid = m.muscle.id_regio
        if rid in masks_hr:
            raise ValueError(f"múscul repetit: {rid}")
        mk = _ellipse(X, Y, m.centre_mm, m.semieixos_mm) & (teixit == _INTERM)
        if not mk.any():
            raise ValueError(f"{rid} queda buit (fora de la cuixa o tapat)")
        etiq = _PRIMERA_ETIQUETA_MUSCUL + n
        teixit[mk] = etiq
        etiquetes[rid] = etiq
    for rid, etiq in etiquetes.items():               # màscares exclusives finals
        masks_hr[rid] = teixit == etiq

    # --- intensitat base d'alta resolució sense greix infiltrat ---
    base_hr = np.full((nyh, nxh), I_FONS, dtype=np.float64)
    base_hr[teixit == _SUBCUT] = I_GREIX
    base_hr[teixit == _INTERM] = I_GREIX
    base_hr[teixit == _CORTICAL] = I_CORTICAL
    base_hr[teixit == _MEDUL] = I_GREIX
    base_hr[teixit >= _PRIMERA_ETIQUETA_MUSCUL] = I_MUSCUL

    # --- màscares de baixa resolució (majoria del bloc) ---
    def lowres_mask(m_hr: np.ndarray) -> np.ndarray:
        return _block_mean(m_hr.astype(np.float64), ss) > 0.5

    masks_lr2d = {rid: lowres_mask(mk) for rid, mk in masks_hr.items()}

    z_norm = np.arange(nz) / max(nz - 1, 1)           # 0 proximal … 1 distal
    senyal = np.empty((nz, ny, nx), dtype=np.float64)
    fraccio_tall: dict[str, list[float]] = {rid: [] for rid in masks_hr}
    mapa_greix: dict[str, np.ndarray] = {rid: np.zeros((nz, ny, nx), dtype=np.float32) for rid in masks_hr}
    greix_total = {rid: 0 for rid in masks_hr}
    area_total = {rid: 0 for rid in masks_hr}

    for k in range(nz):
        img_hr = base_hr.copy()
        for m in muscles:
            rid = m.muscle.id_regio
            mk = masks_hr[rid]
            f_k = float(np.clip(m.fraccio_greix + m.pendent_z * (z_norm[k] - 0.5), 0.0, 1.0))
            n_vox = int(mk.sum())
            n_greix = int(round(f_k * n_vox))
            greix = np.zeros_like(mk)
            if n_greix > 0:
                score = _pattern_score(m.patro, mk, X, Y, px_hr, rng)
                idx = np.flatnonzero(mk)
                ordre = np.argsort(score.ravel()[idx])[::-1][:n_greix]
                greix.ravel()[idx[ordre]] = True
            img_hr[greix] = I_GREIX
            fraccio_tall[rid].append(n_greix / n_vox)
            greix_total[rid] += n_greix
            area_total[rid] += n_vox
            mapa_greix[rid][k] = _block_mean(greix.astype(np.float64), ss).astype(np.float32) * masks_lr2d[rid]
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
    data = (s * escala).astype(np.float32)
    data.flags.writeable = False

    # --- geometria ---
    affine = np.array([
        [-dx, 0.0, 0.0, cx_idx * dx],
        [0.0, -dy, 0.0, cy_idx * dy],
        [0.0, 0.0, -dz, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ])
    geom = Geometry(affine_ras=affine, spacing_mm=(dx, dy, dz),
                    orientacio_original="SINTETIC", patient_position="SINTETIC")
    serie = SeriesInfo(
        series_uid=f"sintetic-{seed}", descripcio="Fantoma sintètic de cuixa T1",
        sequence=SequenceClass.T1, estacio_estimada="cuixa", n_talls=nz, camp_T=None,
        fabricant="sintetic", gruix_tall_mm=dz, separacio_talls_mm=dz,
        rescale=(1.0, 0.0), z_reinicia=False,
    )
    imatge = ImageVolume(data=data, geometry=geom, series=serie, es_original=True)

    mascares: dict[str, MuscleMask] = {}
    for m in muscles:
        rid = m.muscle.id_regio
        m3d = np.repeat(masks_lr2d[rid][None], nz, axis=0)
        mascares[rid] = MuscleMask(
            muscle=m.muscle, data=m3d, geometry=geom, font="expert",   # veritat de terreny del fantoma
            etiqueta_mascara=etiquetes[rid], estat="ok", confianca=1.0, dice_plecs=None,
            revisio_requerida=False, sequencia_base=SequenceClass.T1,
        )

    def ref3d(sel: np.ndarray, estricte: bool = False) -> np.ndarray:
        """estricte=True: només vòxels coberts al 100 % pel teixit (sense volum parcial)."""
        cob = _block_mean(sel.astype(np.float64), ss)
        m2d = cob >= 1.0 - 1e-9 if estricte else cob > 0.5
        return np.repeat(m2d[None], nz, axis=0)

    veritat = {
        "fraccio_area_greix": {rid: greix_total[rid] / area_total[rid] for rid in masks_hr},
        "fraccio_per_tall": {rid: np.array(v) for rid, v in fraccio_tall.items()},
        "patro": {m.muscle.id_regio: m.patro for m in muscles},
        "mapa_greix": mapa_greix,                    # fracció de greix per vòxel (volum parcial inclòs)
        "referencies": {
            "fons": ref3d(teixit == _FONS, estricte=True),
            "greix_subcutani": ref3d(teixit == _SUBCUT, estricte=True),
            "greix_intermuscular": ref3d(teixit == _INTERM),
            "femur": ref3d((teixit == _CORTICAL) | (teixit == _MEDUL)),
            "cos": ref3d(teixit != _FONS),
        },
        "biaix": camp,
        "sigma_soroll": sigma_soroll * escala,
        "intensitats": {"fons": I_FONS * escala, "muscul": I_MUSCUL * escala,
                        "greix": I_GREIX * escala, "cortical": I_CORTICAL * escala},
        "parametres": {"seed": seed, "shape": shape, "spacing_mm_zyx": spacing_mm,
                       "biaix": biaix, "rician": rician, "volum_parcial": volum_parcial,
                       "supermostreig": ss, "escala": escala},
    }
    return imatge, mascares, veritat
