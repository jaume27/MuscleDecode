"""Contractes de dades de MuscleDecode (capa ``model``, secció 8 del document mestre).

Aquesta capa és la base de totes les altres: **no depèn de cap altre paquet del projecte**
(només de la biblioteca estàndard i de ``numpy``). Els noms de les classes són en anglès i
les claus del JSON de sortida, en català (convenció 0.1 del document mestre).

Principis que fan complir aquests tipus ("falla en tancat", secció 8.8):

- Una mesura ``avaluable`` sempre té ``valor`` finit i ``unitat``.
- Una mesura ``no_avaluable`` sempre té ``motiu_codi`` i ``motiu``, i **no té valor**:
  un valor absent mai és 0.
- Tota regió té almenys una ``EvidenciaVisual``, que viu en memòria (mai una ruta a fitxer).
- Un grau derivat (Motor 1) i un grau expert viuen en camps separats (``escales`` i
  ``escales_expert``): un mai substitueix l'altre.
- Ruta C: una regió pot venir només d'anotacions expertes, sense màscara del Motor 1.

Si una regla no es compleix, el constructor llança ``ValueError`` (o ``TypeError`` si el tipus
és incorrecte). No hi ha correccions silencioses.

Convenció de geometria (acordada amb R2 i R3, vegeu ``Geometry``): ``ImageVolume.data`` és
``(z, y, x)``; l'afí rep el vòxel ``(i, j, k) = (x, y, z)``; ``spacing_mm`` és ``(dx, dy, dz)``.

TODO(pendent): quan arribi ``esquema_sortida_musculdecode.schema.json`` de pol, l'esquema
mana i aquests tipus s'hi adapten (secció 8, capçalera).
"""

from __future__ import annotations

import math
import re
from dataclasses import KW_ONLY, dataclass, field
from enum import Enum
from typing import Any, Literal, Mapping, Optional, Union, get_args

import numpy as np

__all__ = [
    "Lateralitat", "Estacio", "Capa", "OrigenLlindar", "Origen", "FontMascara",
    "EstatMascara", "EstatTroballa", "OrigenTroballa", "Decisio", "COMPARTIMENTS",
    "SequenceClass", "Estat", "MotiuNoAvaluable", "MOTIUS_PROVISIONALS",
    "Geometry", "SeriesInfo", "ImageVolume", "Study",
    "MuscleId", "MuscleMask",
    "Mesura", "ValorEscala", "EvidenciaVisual", "RegionObservation",
    "Finding", "ReviewDecision", "AuditEntry", "SignResult", "DiseaseScore", "Suggestion",
    "ID_REGIO_PATTERN",
]

# ---------------------------------------------------------------------------------------------
# 8.1 Tipus bàsics
# ---------------------------------------------------------------------------------------------

Lateralitat = Literal["D", "E"]  # dreta, esquerra [PS]
Estacio = Literal["pelvis", "cuixa", "cama", "peu"]
Capa = Literal["quantitativa", "semiquantitativa"]
OrigenLlindar = Literal["publicat", "calibrat_localment", "incertesa_mesura"]
Origen = Literal["motor1", "expert"]
"""Qui ha produït una mesura o un grau. ``expert`` = anotació experta (Ruta C). [PROPOSTA D2]"""

FontMascara = Literal["preentrenat", "assistit", "compartiments", "expert", "corregit_metge"]
EstatMascara = Literal["ok", "no_identificable"]
EstatTroballa = Literal["proposada", "acceptada", "corregida", "rebutjada", "no_avaluable"]
OrigenTroballa = Literal["motor1", "motor2", "expert"]
Decisio = Literal["acceptar", "corregir", "rebutjar", "no_avaluable"]

COMPARTIMENTS: tuple[str, ...] = ("anterior", "medial", "posterior", "lateral", "profund")
"""Valors de ``MuscleId.compartiment`` que cita la secció 8.3."""

ID_REGIO_PATTERN = re.compile(r"^(pelvis|cuixa|cama|peu)\.[a-z][a-z0-9_]*\.(D|E)$")
"""Format de ``id_regio`` de [PS]: ``"<estacio>.<muscul>.<lateralitat>"``."""

_SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")


class SequenceClass(str, Enum):
    """Classe de seqüència de RM d'una sèrie (secció 3.2)."""

    T1 = "T1"
    STIR = "STIR"
    DIXON_W = "DIXON_W"
    DIXON_F = "DIXON_F"
    DIXON_IP = "DIXON_IP"
    DIXON_OP = "DIXON_OP"
    DIXON_FF = "DIXON_FF"
    T2_MAP = "T2_MAP"
    DTI = "DTI"
    DESCONEGUDA = "DESCONEGUDA"


class Estat(str, Enum):
    """Estat d'una mesura, d'un grau o d'un signe."""

    AVALUABLE = "avaluable"
    NO_AVALUABLE = "no_avaluable"


class MotiuNoAvaluable(str, Enum):
    """Codis de ``no_avaluable`` que apareixen al text de [PS].

    L'esquema de pol en té 12; aquí només hi ha els 5 que coneixem.
    TODO(pendent): els 7 codis restants són a ``esquema_sortida_musculdecode.schema.json``.
    **No s'han d'inventar**: un codi desconegut fa fallar la validació (falla en tancat).

    Excepció acordada per l'equip (decisió D8, 12/12/2026): els 4 codis de ``MOTIUS_PROVISIONALS``
    els fa servir el greix T1 (R3) per a casos que cap dels 5 cobreix. Són **PROPOSTA**: quan
    arribi l'esquema de [PS], cada un se substitueix pel codi oficial que hi correspongui (o
    s'hi afegeix amb acord de l'equip). Mateixa llista a ``schema/fingerprint.schema.json``.
    """

    SEQUENCIA_ABSENT = "SEQUENCIA_ABSENT"
    QC_ARTEFACTE = "QC_ARTEFACTE"
    INTERCANVI_GREIX_AIGUA = "INTERCANVI_GREIX_AIGUA"
    SENSE_NORMA_REFERENCIA = "SENSE_NORMA_REFERENCIA"
    LLINDAR_NO_CALIBRAT = "LLINDAR_NO_CALIBRAT"
    # PROVISIONALS (D8) — greix T1:
    MASCARA_NO_IDENTIFICABLE = "MASCARA_NO_IDENTIFICABLE"  # MuscleMask.estat == "no_identificable"
    MASCARA_INSUFICIENT = "MASCARA_INSUFICIENT"            # màscara buida o amb < min_voxels vòxels
    VALORS_NO_FINITS = "VALORS_NO_FINITS"                  # < min_voxels vòxels amb Ĩ finita
    DISTRIBUCIO_UNIMODAL = "DISTRIBUCIO_UNIMODAL"          # la GMM no troba dues classes (BIC)

    @property
    def provisional(self) -> bool:
        """``True`` si el codi és una PROPOSTA de l'equip i no surt de [PS] (D8)."""
        return self.value in MOTIUS_PROVISIONALS


#: Codis de ``MotiuNoAvaluable`` que no surten de [PS] (D8, PROPOSTA). Vegeu el docstring.
MOTIUS_PROVISIONALS = frozenset({"MASCARA_NO_IDENTIFICABLE", "MASCARA_INSUFICIENT",
                                 "VALORS_NO_FINITS", "DISTRIBUCIO_UNIMODAL"})


# ---------------------------------------------------------------------------------------------
# Ajudes de validació (privades)
# ---------------------------------------------------------------------------------------------


def _check_literal(value: Any, lit: Any, name: str) -> None:
    allowed = get_args(lit)
    if value not in allowed:
        raise ValueError(f"{name}={value!r} no és vàlid; valors permesos: {allowed}")


def _check_enum(value: Any, enum_cls: type[Enum], name: str) -> None:
    if not isinstance(value, enum_cls):
        raise TypeError(f"{name} ha de ser {enum_cls.__name__}, no {type(value).__name__} ({value!r})")


def _is_real(x: Any) -> bool:
    """Nombre real (no ``bool``) i finit. ``NaN`` i ``inf`` no són valors vàlids."""
    return isinstance(x, (int, float, np.integer, np.floating)) and not isinstance(x, (bool, np.bool_)) \
        and math.isfinite(float(x))


def _is_int(x: Any) -> bool:
    return isinstance(x, (int, np.integer)) and not isinstance(x, (bool, np.bool_))


def _non_empty_str(x: Any) -> bool:
    return isinstance(x, str) and bool(x.strip())


def _check_str_list(values: Any, name: str) -> None:
    if not isinstance(values, list) or not all(_non_empty_str(v) for v in values):
        raise TypeError(f"{name} ha de ser una llista de cadenes no buides")


def _prune(d: Mapping[str, Any]) -> dict[str, Any]:
    """Treu les claus amb ``None`` i les col·leccions buides (JSON compacte i determinista)."""
    out: dict[str, Any] = {}
    for k, v in d.items():
        if v is None or (isinstance(v, (list, dict)) and not v):
            continue
        out[k] = v
    return out


def _check_state_rules(obj: Any, kind: str) -> None:
    """Regles comunes de ``Mesura`` i ``ValorEscala`` (secció 8.8)."""
    _check_enum(obj.estat, Estat, f"{kind}.estat")
    _check_literal(obj.origen, Origen, f"{kind}.origen")
    if obj.estat is Estat.AVALUABLE:
        if obj.motiu_codi is not None or obj.motiu is not None:
            raise ValueError(f"{kind} avaluable no pot portar motiu_codi ni motiu")
    else:
        if obj.motiu_codi is None or not _non_empty_str(obj.motiu):
            raise ValueError(f"{kind} no_avaluable sense codi o motiu")
        _check_enum(obj.motiu_codi, MotiuNoAvaluable, f"{kind}.motiu_codi")
        if obj.valor is not None:
            # Un valor absent no és zero: un no_avaluable no porta cap valor, ni tan sols 0.
            raise ValueError(f"{kind} no_avaluable no pot portar valor (valor absent ≠ 0)")


# ---------------------------------------------------------------------------------------------
# 8.2 Imatge i geometria
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Geometry:
    """Geometria d'un volum en l'espai de l'escàner (RAS+, mil·límetres).

    Convenció d'eixos [PROPOSTA acordada amb R2 i R3]:

    - ``ImageVolume.data`` té forma ``(z, y, x)`` (tall, fila, columna).
    - ``affine_ras`` (4×4) transforma el vòxel ``[i, j, k, 1]`` amb ``i = x`` (columna, eix 2 de
      l'array), ``j = y`` (fila, eix 1) i ``k = z`` (tall, eix 0) a mm RAS+.
      La columna 0 de l'afí és, per tant, l'eix x.
    - ``spacing_mm`` és ``(dx, dy, dz)``, en el mateix ordre que les columnes de l'afí.
    - La lateralitat es deriva sempre de l'afí, mai del nom de la sèrie.

    Aquí només es comprova l'estructura (forma 4×4, valors finits, espaiat positiu). La
    coherència fina entre afí i espaiat (cisallament, singularitat) la comprova ``processing``
    (p. ex. ``preproc._geometry.frame_of`` de R2).
    """

    affine_ras: np.ndarray
    spacing_mm: tuple[float, float, float]
    orientacio_original: str
    patient_position: str

    def __post_init__(self) -> None:
        a = self.affine_ras
        if not isinstance(a, np.ndarray) or a.shape != (4, 4) or not np.all(np.isfinite(a)):
            raise ValueError("affine_ras ha de ser un np.ndarray 4×4 de valors finits")
        sp = self.spacing_mm
        if not isinstance(sp, tuple) or len(sp) != 3 or not all(_is_real(s) and s > 0 for s in sp):
            raise ValueError("spacing_mm ha de ser una tupla (dx, dy, dz) de 3 valors finits > 0")
        if not isinstance(self.orientacio_original, str) or not isinstance(self.patient_position, str):
            raise TypeError("orientacio_original i patient_position han de ser cadenes")


@dataclass(frozen=True)
class SeriesInfo:
    """Metadades d'una sèrie (només les de la llista blanca de ``io``; mai identificadors)."""

    series_uid: str
    descripcio: str
    sequence: SequenceClass
    estacio_estimada: Optional[Estacio]
    n_talls: int
    camp_T: Optional[float]
    fabricant: Optional[str]
    gruix_tall_mm: float
    separacio_talls_mm: float
    rescale: tuple[float, float]  # (slope, intercept)
    z_reinicia: bool  # bloc amb z reiniciada (col6, sma)
    # TODO(pendent): R2 demana la direcció de codificació de fase (InPlanePhaseEncodingDirection)
    # per al QC de ghosting. És un canvi de contracte: cal acord dels quatre rols abans d'afegir-la.


@dataclass
class ImageVolume:
    """Volum d'imatge en memòria. L'original es marca de només lectura (``io``, R1)."""

    data: np.ndarray  # (z, y, x), float32
    geometry: Geometry
    series: SeriesInfo
    es_original: bool  # False si és una versió transformada
    transformacions: list[str] = field(default_factory=list)  # traçabilitat: ["n4(...)", ...]


@dataclass
class Study:
    """Estudi pseudonimitzat. Els volums viuen a ``app.session`` (memòria), no aquí."""

    id_pseudonim: str  # mai un identificador real
    edat_anys: Optional[float]
    series: list[SeriesInfo]

    def __post_init__(self) -> None:
        if not _non_empty_str(self.id_pseudonim):
            raise ValueError("Study.id_pseudonim no pot ser buit")
        if self.edat_anys is not None and not (_is_real(self.edat_anys) and self.edat_anys >= 0):
            raise ValueError("Study.edat_anys ha de ser None o un nombre finit ≥ 0")


# ---------------------------------------------------------------------------------------------
# 8.3 Músculs, màscares i identificadors
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MuscleId:
    """Identificador d'un múscul i costat.

    ``muscul`` és un identificador ``snake_case``. Que sigui un dels identificadors coneguts
    (``labels.py``) ho comprova ``validate_fingerprint``, no aquest constructor, perquè la llista
    és provisional (secció 8.3).
    """

    estacio: Estacio
    muscul: str
    lateralitat: Lateralitat
    compartiment: Optional[str] = None

    def __post_init__(self) -> None:
        _check_literal(self.estacio, Estacio, "MuscleId.estacio")
        _check_literal(self.lateralitat, Lateralitat, "MuscleId.lateralitat")
        if not isinstance(self.muscul, str) or not _SNAKE.match(self.muscul):
            raise ValueError(f"MuscleId.muscul={self.muscul!r} ha de ser snake_case")
        if self.compartiment is not None and self.compartiment not in COMPARTIMENTS:
            raise ValueError(f"MuscleId.compartiment={self.compartiment!r} no és a {COMPARTIMENTS}")

    @property
    def id_regio(self) -> str:
        """Format de [PS]: ``"cuixa.adductor_major.E"``."""
        return f"{self.estacio}.{self.muscul}.{self.lateralitat}"


@dataclass
class MuscleMask:
    """Màscara d'un múscul en la geometria del volum de referència (en memòria)."""

    muscle: MuscleId
    data: np.ndarray  # bool, mateixa geometria que el volum de referència
    geometry: Geometry
    font: FontMascara
    etiqueta_mascara: int
    estat: EstatMascara
    confianca: Optional[float]  # 0–1
    dice_plecs: Optional[float]
    revisio_requerida: bool  # True si confianca < 0,7 [PS]
    sequencia_base: SequenceClass

    def __post_init__(self) -> None:
        if not isinstance(self.muscle, MuscleId):
            raise TypeError("MuscleMask.muscle ha de ser un MuscleId")
        _check_literal(self.font, FontMascara, "MuscleMask.font")
        _check_literal(self.estat, EstatMascara, "MuscleMask.estat")
        _check_enum(self.sequencia_base, SequenceClass, "MuscleMask.sequencia_base")
        if not _is_int(self.etiqueta_mascara) or self.etiqueta_mascara < 0:
            raise ValueError("MuscleMask.etiqueta_mascara ha de ser un enter ≥ 0")
        for nom in ("confianca", "dice_plecs"):
            v = getattr(self, nom)
            if v is not None and not (_is_real(v) and 0.0 <= float(v) <= 1.0):
                raise ValueError(f"MuscleMask.{nom} ha de ser None o un valor de [0, 1]")

    def summary(self) -> dict[str, Any]:
        """Resum serialitzable al bloc ``segmentacio`` (la màscara mai surt al JSON)."""
        return _prune({
            "estat": self.estat,
            "font": self.font,
            "etiqueta_mascara": int(self.etiqueta_mascara),
            "confianca": None if self.confianca is None else float(self.confianca),
            "dice_plecs": None if self.dice_plecs is None else float(self.dice_plecs),
            "revisio_requerida": bool(self.revisio_requerida),
            "sequencia_base": self.sequencia_base.value,
        })


# ---------------------------------------------------------------------------------------------
# 8.4 Mesures, escales i evidència
# ---------------------------------------------------------------------------------------------


@dataclass
class Mesura:
    """Una mesura del Motor 1 o d'un expert.

    Entrades:
        estat: ``avaluable`` o ``no_avaluable``.
        valor, unitat: obligatoris i finits si és avaluable (``"%"``, ``"cm3"``, ``"mm2/s"``…);
            absents si no ho és (un valor absent **no** és zero).
        motiu_codi, motiu: obligatoris si és ``no_avaluable``; prohibits si és avaluable.
        origen: ``"motor1"`` o ``"expert"`` (paraula clau obligatòria) [PROPOSTA D2].
        incertesa: ≥ 0, en la mateixa unitat que ``valor``.
        criteri_ref: ids de ``referencies[]`` del fingerprint (p. ex. ``"lawal_2021"``).

    Llança ``ValueError``/``TypeError`` si es trenca alguna regla de la secció 8.8.
    """

    estat: Estat
    valor: Optional[float] = None
    unitat: Optional[str] = None
    capa: Optional[Capa] = None
    sequencia: Optional[SequenceClass] = None
    incertesa: Optional[float] = None
    metode: Optional[str] = None
    parametres: dict[str, Any] = field(default_factory=dict)
    criteri_ref: list[str] = field(default_factory=list)
    motiu_codi: Optional[MotiuNoAvaluable] = None
    motiu: Optional[str] = None
    _: KW_ONLY
    origen: Origen

    def __post_init__(self) -> None:
        _check_state_rules(self, "Mesura")
        if self.estat is Estat.AVALUABLE:
            if self.valor is None or not _non_empty_str(self.unitat):
                raise ValueError("mesura avaluable sense valor o unitat")
            if not _is_real(self.valor):
                raise ValueError(f"Mesura.valor={self.valor!r} ha de ser un nombre finit (no bool, NaN ni inf)")
        if self.capa is not None:
            _check_literal(self.capa, Capa, "Mesura.capa")
        if self.sequencia is not None:
            _check_enum(self.sequencia, SequenceClass, "Mesura.sequencia")
        if self.incertesa is not None and not (_is_real(self.incertesa) and self.incertesa >= 0):
            raise ValueError("Mesura.incertesa ha de ser None o un nombre finit ≥ 0")
        if not isinstance(self.parametres, dict):
            raise TypeError("Mesura.parametres ha de ser un dict")
        _check_str_list(self.criteri_ref, "Mesura.criteri_ref")

    def to_dict(self) -> dict[str, Any]:
        """Serialització JSON (claus en català; sense claus buides)."""
        return _prune({
            "estat": self.estat.value,
            "origen": self.origen,
            "valor": None if self.valor is None else float(self.valor),
            "unitat": self.unitat,
            "capa": self.capa,
            "sequencia": None if self.sequencia is None else self.sequencia.value,
            "incertesa": None if self.incertesa is None else float(self.incertesa),
            "metode": self.metode,
            "parametres": dict(self.parametres),
            "criteri_ref": list(self.criteri_ref),
            "motiu_codi": None if self.motiu_codi is None else self.motiu_codi.value,
            "motiu": self.motiu,
        })


@dataclass
class ValorEscala:
    """Un grau en una escala (``"mercuri_intern_0_5"``, ``"fischer"``, ``"garches_atrofia"``…).

    Mateixes regles d'estat que ``Mesura``. A més:

    - ``origen="motor1"``: grau **derivat** de mesures (``derivat_de`` hi pot apuntar).
    - ``origen="expert"``: grau llegit per un expert; no pot tenir ``derivat_de`` ni
      ``origen_llindars`` (no surt de cap llindar del Motor 1).
    - ``referencia_adulta=True`` i ``origen_llindars="calibrat_localment"`` són limitacions que
      l'informe ha de dir quan una frase en depèn (secció 9.4, contracte 4.3).
    """

    escala: str
    estat: Estat
    valor: Optional[Union[int, str]] = None
    origen_llindars: Optional[OrigenLlindar] = None
    derivat_de: list[str] = field(default_factory=list)
    criteri_ref: list[str] = field(default_factory=list)
    referencia_adulta: bool = False
    motiu_codi: Optional[MotiuNoAvaluable] = None
    motiu: Optional[str] = None
    _: KW_ONLY
    origen: Origen

    def __post_init__(self) -> None:
        if not isinstance(self.escala, str) or not _SNAKE.match(self.escala):
            raise ValueError(f"ValorEscala.escala={self.escala!r} ha de ser snake_case")
        _check_state_rules(self, "ValorEscala")
        if self.estat is Estat.AVALUABLE:
            if self.valor is None:
                raise ValueError("grau avaluable sense valor")
            if not (_is_int(self.valor) or _non_empty_str(self.valor)):
                raise ValueError(f"ValorEscala.valor={self.valor!r} ha de ser un enter o una cadena")
        if self.origen_llindars is not None:
            _check_literal(self.origen_llindars, OrigenLlindar, "ValorEscala.origen_llindars")
        _check_str_list(self.derivat_de, "ValorEscala.derivat_de")
        _check_str_list(self.criteri_ref, "ValorEscala.criteri_ref")
        if not isinstance(self.referencia_adulta, bool):
            raise TypeError("ValorEscala.referencia_adulta ha de ser bool")
        if self.origen == "expert" and (self.derivat_de or self.origen_llindars is not None):
            raise ValueError("un grau expert no és derivat: sense derivat_de ni origen_llindars")

    def to_dict(self) -> dict[str, Any]:
        """Serialització JSON. ``referencia_adulta`` només surt si és ``True``."""
        return _prune({
            "escala": self.escala,
            "estat": self.estat.value,
            "origen": self.origen,
            "valor": int(self.valor) if _is_int(self.valor) else self.valor,
            "origen_llindars": self.origen_llindars,
            "derivat_de": list(self.derivat_de),
            "criteri_ref": list(self.criteri_ref),
            "referencia_adulta": True if self.referencia_adulta else None,
            "motiu_codi": None if self.motiu_codi is None else self.motiu_codi.value,
            "motiu": self.motiu,
        })


@dataclass(frozen=True)
class EvidenciaVisual:
    """On és, a la imatge, el suport d'una regió: el visor genera la superposició en memòria.

    [PS] hi posava ``tipus`` i ``fitxer`` (NIfTI/PNG). Aquí **no** hi ha cap ruta: res s'escriu
    al disc (secció 13). TODO(pendent): si el mentor autoritza fitxers intermedis.

    ``etiqueta_mascara`` és ``None`` només a la Ruta C (anotació experta sense màscara)
    [PROPOSTA D4]; si la regió té màscara, ha de coincidir amb la seva etiqueta.
    """

    id_regio: str
    tall_index: int
    coordenada_ras_mm: tuple[float, float, float]
    etiqueta_mascara: Optional[int]

    def __post_init__(self) -> None:
        if not isinstance(self.id_regio, str) or not ID_REGIO_PATTERN.match(self.id_regio):
            raise ValueError(f"EvidenciaVisual.id_regio={self.id_regio!r} no té el format estacio.muscul.D|E")
        if not _is_int(self.tall_index) or self.tall_index < 0:
            raise ValueError("EvidenciaVisual.tall_index ha de ser un enter ≥ 0")
        c = self.coordenada_ras_mm
        if not isinstance(c, tuple) or len(c) != 3 or not all(_is_real(v) for v in c):
            raise ValueError("EvidenciaVisual.coordenada_ras_mm ha de ser una tupla de 3 valors finits")
        if self.etiqueta_mascara is not None and (not _is_int(self.etiqueta_mascara) or self.etiqueta_mascara < 0):
            raise ValueError("EvidenciaVisual.etiqueta_mascara ha de ser None o un enter ≥ 0")

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id_regio": self.id_regio,
            "tall_index": int(self.tall_index),
            "coordenada_ras_mm": [float(v) for v in self.coordenada_ras_mm],
        }
        if self.etiqueta_mascara is not None:
            out["etiqueta_mascara"] = int(self.etiqueta_mascara)
        return out


# ---------------------------------------------------------------------------------------------
# 8.5 Regió (objecte central del fingerprint)
# ---------------------------------------------------------------------------------------------


def _check_measure_map(m: Any, name: str) -> None:
    if not isinstance(m, dict):
        raise TypeError(f"{name} ha de ser un dict")
    for k, v in m.items():
        if not isinstance(k, str) or not _SNAKE.match(k):
            raise ValueError(f"clau {k!r} de {name} ha de ser snake_case")
        if not isinstance(v, Mesura):
            raise TypeError(f"{name}[{k!r}] ha de ser una Mesura")


def _check_scale_map(m: Any, name: str, origen: str) -> None:
    if not isinstance(m, dict):
        raise TypeError(f"{name} ha de ser un dict")
    for k, v in m.items():
        if not isinstance(v, ValorEscala):
            raise TypeError(f"{name}[{k!r}] ha de ser un ValorEscala")
        if k != v.escala:
            raise ValueError(f"{name}: la clau {k!r} no coincideix amb escala={v.escala!r}")
        if v.origen != origen:
            raise ValueError(f"{name}[{k!r}] té origen={v.origen!r}; aquest bloc només admet {origen!r} "
                             "(un grau derivat mai substitueix un grau expert)")


@dataclass
class RegionObservation:
    """Un element de ``regions[]`` [PS 4.2]: un múscul i un costat.

    Camps:
        muscle: identificador del múscul.
        segmentacio: màscara del Motor 1, o ``None`` a la Ruta C (només anotacions expertes)
            [PROPOSTA D4]. Sense màscara, cap mesura ni grau pot tenir ``origen="motor1"``.
        mesures: claus com ``pdff``, ``fraccio_area_greix_t1``, ``volum``, ``csa_max``…
        escales: graus **derivats** pel Motor 1 (``origen="motor1"``).
        escales_expert: graus **experts** (``origen="expert"``), mai barrejats amb els derivats
            [PROPOSTA D3].
        distribucio, contralateral: mesures de distribució espacial i d'asimetria.
        evidencia_visual: almenys una; totes amb el ``id_regio`` d'aquesta regió.
    """

    muscle: MuscleId
    segmentacio: Optional[MuscleMask]
    mesures: dict[str, Mesura]
    escales: dict[str, ValorEscala]
    distribucio: dict[str, Mesura]
    contralateral: dict[str, Mesura]
    etiquetes_morfologiques: list[dict[str, Any]]
    localitzacio: dict[str, Any]
    criteri_referencia: Optional[str] = None  # "cap" per al peu
    evidencia_visual: list[EvidenciaVisual] = field(default_factory=list)
    escales_expert: dict[str, ValorEscala] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.muscle, MuscleId):
            raise TypeError("RegionObservation.muscle ha de ser un MuscleId")
        rid = self.muscle.id_regio
        if self.segmentacio is not None:
            if not isinstance(self.segmentacio, MuscleMask):
                raise TypeError("RegionObservation.segmentacio ha de ser MuscleMask o None")
            if self.segmentacio.muscle.id_regio != rid:
                raise ValueError(f"la màscara és de {self.segmentacio.muscle.id_regio}, no de {rid}")
        for nom in ("mesures", "distribucio", "contralateral"):
            _check_measure_map(getattr(self, nom), f"{rid}.{nom}")
        _check_scale_map(self.escales, f"{rid}.escales", "motor1")
        _check_scale_map(self.escales_expert, f"{rid}.escales_expert", "expert")
        if not isinstance(self.etiquetes_morfologiques, list) or not all(isinstance(e, dict) for e in self.etiquetes_morfologiques):
            raise TypeError("etiquetes_morfologiques ha de ser una llista de dicts")
        if not isinstance(self.localitzacio, dict):
            raise TypeError("localitzacio ha de ser un dict")

        if not self.evidencia_visual:
            raise ValueError(f"regió {rid} sense evidencia_visual")
        for ev in self.evidencia_visual:
            if not isinstance(ev, EvidenciaVisual):
                raise TypeError("evidencia_visual ha de contenir EvidenciaVisual")
            if ev.id_regio != rid:
                raise ValueError(f"evidència de {ev.id_regio} dins la regió {rid}")
            if self.segmentacio is not None and ev.etiqueta_mascara != self.segmentacio.etiqueta_mascara:
                raise ValueError(f"{rid}: l'evidència apunta a l'etiqueta {ev.etiqueta_mascara}, "
                                 f"no a la de la màscara ({self.segmentacio.etiqueta_mascara})")

        if self.segmentacio is None:
            # Ruta C: sense màscara el Motor 1 no ha pogut mesurar res d'aquesta regió.
            for nom in ("mesures", "distribucio", "contralateral"):
                for k, v in getattr(self, nom).items():
                    if v.origen != "expert":
                        raise ValueError(f"{rid}.{nom}[{k!r}] és del motor1 però la regió no té màscara")
            if self.escales:
                raise ValueError(f"{rid}: escales derivades sense màscara; a la Ruta C van a escales_expert")

    @property
    def id_regio(self) -> str:
        return self.muscle.id_regio

    def iter_no_avaluable(self) -> list[tuple[str, Union[Mesura, ValorEscala]]]:
        """Camins relatius (``"mesures.pdff"``…) de tot el que és ``no_avaluable`` a la regió."""
        out: list[tuple[str, Union[Mesura, ValorEscala]]] = []
        for nom in ("mesures", "escales", "escales_expert", "distribucio", "contralateral"):
            for k in sorted(getattr(self, nom)):
                v = getattr(self, nom)[k]
                if v.estat is Estat.NO_AVALUABLE:
                    out.append((f"{nom}.{k}", v))
        return out

    def to_dict(self) -> dict[str, Any]:
        """Serialització JSON d'un element de ``regions[]`` (secció 8.7, evidència en memòria)."""
        m = self.muscle
        out: dict[str, Any] = {
            "id_regio": m.id_regio,
            "estacio": m.estacio,
            "muscul": m.muscul,
            "lateralitat": m.lateralitat,
        }
        if m.compartiment is not None:
            out["compartiment"] = m.compartiment
        if self.segmentacio is not None:
            out["segmentacio"] = self.segmentacio.summary()
        out["mesures"] = {k: self.mesures[k].to_dict() for k in sorted(self.mesures)}
        out["escales"] = {k: self.escales[k].to_dict() for k in sorted(self.escales)}
        out["escales_expert"] = {k: self.escales_expert[k].to_dict() for k in sorted(self.escales_expert)}
        out["distribucio"] = {k: self.distribucio[k].to_dict() for k in sorted(self.distribucio)}
        out["contralateral"] = {k: self.contralateral[k].to_dict() for k in sorted(self.contralateral)}
        out["etiquetes_morfologiques"] = [dict(e) for e in self.etiquetes_morfologiques]
        out["localitzacio"] = dict(self.localitzacio)
        if self.criteri_referencia is not None:
            out["criteri_referencia"] = self.criteri_referencia
        out["evidencia_visual"] = [ev.to_dict() for ev in self.evidencia_visual]
        return out


# ---------------------------------------------------------------------------------------------
# 8.6 Troballes, revisió i Motor 2
# ---------------------------------------------------------------------------------------------


@dataclass
class Finding:
    """Una troballa que el metge ha de revisar. ``camps_suport`` són camins dins del JSON."""

    id: str
    id_regio: Optional[str]
    afirmacio: str
    camps_suport: list[str]
    evidencia: list[EvidenciaVisual]
    origen: OrigenTroballa
    estat: EstatTroballa = "proposada"

    def __post_init__(self) -> None:
        if not _non_empty_str(self.id) or not _non_empty_str(self.afirmacio):
            raise ValueError("Finding necessita id i afirmacio no buits")
        if self.id_regio is not None and not ID_REGIO_PATTERN.match(self.id_regio):
            raise ValueError(f"Finding.id_regio={self.id_regio!r} no té el format estacio.muscul.D|E")
        _check_str_list(self.camps_suport, "Finding.camps_suport")
        if not self.camps_suport:
            raise ValueError("una troballa sense camps_suport no es pot ancorar")
        if not all(isinstance(e, EvidenciaVisual) for e in self.evidencia):
            raise TypeError("Finding.evidencia ha de contenir EvidenciaVisual")
        _check_literal(self.origen, OrigenTroballa, "Finding.origen")
        _check_literal(self.estat, EstatTroballa, "Finding.estat")


@dataclass(frozen=True)
class ReviewDecision:
    """Decisió del metge sobre una troballa."""

    finding_id: str
    decisio: Decisio
    motiu: Optional[str] = None
    correccio: Optional[dict[str, Any]] = None  # contorn nou (polígon per tall) o grau nou

    def __post_init__(self) -> None:
        _check_literal(self.decisio, Decisio, "ReviewDecision.decisio")
        if self.decisio == "corregir" and not self.correccio:
            raise ValueError("una correcció necessita el camp correccio")
        if self.decisio == "no_avaluable" and not _non_empty_str(self.motiu):
            raise ValueError("marcar no_avaluable necessita un motiu")


@dataclass(frozen=True)
class AuditEntry:
    """Entrada del registre d'auditoria (qui, quan, què canvia)."""

    moment: str  # ISO 8601
    usuari: str  # identificador del metge a la sessió
    finding_id: str
    abans: EstatTroballa
    despres: EstatTroballa
    detall: Optional[str] = None

    def __post_init__(self) -> None:
        if not _non_empty_str(self.moment) or not _non_empty_str(self.usuari) or not _non_empty_str(self.finding_id):
            raise ValueError("AuditEntry necessita moment, usuari i finding_id")
        _check_literal(self.abans, EstatTroballa, "AuditEntry.abans")
        _check_literal(self.despres, EstatTroballa, "AuditEntry.despres")


@dataclass
class SignResult:
    """Element de ``signes[]``: concordança amb un signe publicat, condició per condició.

    Mai és un diagnòstic. Sense llindar calibrat: ``estat=no_avaluable`` amb
    ``motiu_codi=LLINDAR_NO_CALIBRAT``. ``motiu_codi`` i ``motiu`` no són a la secció 8.6:
    s'hi afegeixen perquè un ``no_avaluable`` sempre porta codi i motiu [PROPOSTA].
    """

    signe: str
    font: str
    condicions_complertes: list[str]
    condicions_no_complertes: list[str]
    condicions_no_avaluables: list[str]
    rendiment_publicat: Optional[dict[str, float]]
    avis: Optional[str]
    estat: Estat
    motiu_codi: Optional[MotiuNoAvaluable] = None
    motiu: Optional[str] = None

    def __post_init__(self) -> None:
        if not _non_empty_str(self.signe) or not _non_empty_str(self.font):
            raise ValueError("SignResult necessita signe i font")
        for nom in ("condicions_complertes", "condicions_no_complertes", "condicions_no_avaluables"):
            _check_str_list(getattr(self, nom), f"SignResult.{nom}")
        _check_enum(self.estat, Estat, "SignResult.estat")
        if self.estat is Estat.NO_AVALUABLE:
            if self.motiu_codi is None or not _non_empty_str(self.motiu):
                raise ValueError("signe no_avaluable sense codi o motiu")
            _check_enum(self.motiu_codi, MotiuNoAvaluable, "SignResult.motiu_codi")
        elif self.motiu_codi is not None or self.motiu is not None:
            raise ValueError("signe avaluable no pot portar motiu_codi ni motiu")
        if self.rendiment_publicat is not None:
            if not isinstance(self.rendiment_publicat, dict) or not all(
                _is_real(v) and 0.0 <= float(v) <= 1.0 for v in self.rendiment_publicat.values()
            ):
                raise ValueError("rendiment_publicat ha de ser un dict de proporcions de [0, 1]")

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "signe": self.signe,
            "font": self.font,
            "estat": self.estat.value,
            "condicions_complertes": list(self.condicions_complertes),
            "condicions_no_complertes": list(self.condicions_no_complertes),
            "condicions_no_avaluables": list(self.condicions_no_avaluables),
        }
        if self.rendiment_publicat is not None:
            out["rendiment_publicat"] = {k: float(v) for k, v in sorted(self.rendiment_publicat.items())}
        if self.avis is not None:
            out["avis"] = self.avis
        if self.motiu_codi is not None:
            out["motiu_codi"] = self.motiu_codi.value
            out["motiu"] = self.motiu
        return out


@dataclass
class DiseaseScore:
    """Compatibilitat radiològica 0–100 amb una hipòtesi (Motor 2). **No** és una probabilitat.

    ``S is None`` si i només si ``abstencio``; tota abstenció porta ``motiu_abstencio``.
    ``cobertura`` ∈ [0, 1] = pes avaluable / pes bibliogràfic pertinent (secció 6.4).
    """

    hipotesi: str
    S: Optional[float]
    cobertura: float
    a_favor: list[str]
    en_contra: list[str]
    desconeguts: list[str]
    abstencio: bool
    motiu_abstencio: Optional[str] = None

    def __post_init__(self) -> None:
        if not _non_empty_str(self.hipotesi):
            raise ValueError("DiseaseScore.hipotesi no pot ser buida")
        if not (_is_real(self.cobertura) and 0.0 <= float(self.cobertura) <= 1.0):
            raise ValueError("DiseaseScore.cobertura ha de ser a [0, 1]")
        for nom in ("a_favor", "en_contra", "desconeguts"):
            _check_str_list(getattr(self, nom), f"DiseaseScore.{nom}")
        if self.abstencio:
            if self.S is not None:
                raise ValueError("una abstenció no té puntuació S")
            if not _non_empty_str(self.motiu_abstencio):
                raise ValueError("una abstenció necessita motiu_abstencio")
        else:
            if self.S is None or not (_is_real(self.S) and 0.0 <= float(self.S) <= 100.0):
                raise ValueError("sense abstenció, S ha de ser un valor de [0, 100]")


@dataclass
class Suggestion:
    """El que el Motor 2 envia a la revisió. ``conjunt_conformal`` només si el calibratge és vàlid."""

    text: str
    referencies: list[str]
    scores: list[DiseaseScore]
    conjunt_conformal: Optional[list[str]] = None

    def __post_init__(self) -> None:
        if not _non_empty_str(self.text):
            raise ValueError("Suggestion.text no pot ser buit")
        _check_str_list(self.referencies, "Suggestion.referencies")
        if not all(isinstance(s, DiseaseScore) for s in self.scores):
            raise TypeError("Suggestion.scores ha de contenir DiseaseScore")
        if self.conjunt_conformal is not None:
            _check_str_list(self.conjunt_conformal, "Suggestion.conjunt_conformal")
