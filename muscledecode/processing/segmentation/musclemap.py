"""MuscleMap (model de cos sencer) executat en local i en memòria (PO-14, ruta A).

Resposta de treball a Q3/Q4 (`docs/r2_viabilitat_segmentacio.md`, secció 7): MuscleMap, llicència MIT,
pesos instal·lats a l'ordinador de l'hospital per un canal autoritzat i **mai descarregats en
execució**. Aquest mòdul **no** fa servir el paquet `scripts` de MuscleMap ni l'ordre ``mm_segment``,
perquè llegeixen i escriuen NIfTI al disc. Reprodueix en memòria la mateixa cadena d'inferència de
`scripts/mm_segment.py` (MuscleMap 2.0):

1. ``Orientation(RAS)`` → ``Spacing(pix_dim, bilinear)`` → ``NormalizeIntensity(nonzero=True)`` →
   ``CropForeground(margin=20)`` → ``SpatialPad((256, 256, 1), method="end")``.
2. ``monai.networks.nets.UNet`` amb els arguments del JSON del model; ``SliceInferer`` 2D
   (``mode="gaussian"``, solapament 0,9 per defecte, com ``-s 90``).
3. ``argmax`` per blocs de talls i inversa de les transformacions sobre el mapa d'etiquetes (veí més
   proper; MuscleMap inverteix els logits amb interpolació lineal, però guardar-los de tot el volum costa
   diversos GB), índex de classe → valor d'etiqueta (k-è valor ordenat del JSON, com ``RemapLabels``) i
   component connex més gran per etiqueta (connectivitat 1, com ``connected_chunks``).

Fitxers: ``<model>.pth`` i ``<model>.json`` al mateix directori, com espera ``mm_segment -m``. El hash
SHA-256 dels pesos es calcula en carregar-los i va a la traça; si se'n dona un d'esperat, ha de
coincidir.

**Dependències opcionals:** ``torch`` i ``monai``. S'importen només en crear la inferència; sense
elles, ``DEPENDENCIA_ABSENT`` i l'aplicació continua amb el pla B i els contorns experts.

Etiquetes ([MM-doc], https://musclemap.github.io/MuscleMap/muscle-anatomy): els valors de cuixa (71xx–72xx)
i de cama (81xx–82xx) acaben en 1 per a l'esquerra i en 2 per a la dreta. Si el JSON del model porta
``anatomy``/``side``, es contrasten amb aquesta taula, i una discrepància és ``CONFIG_MODEL``: protegeix
d'un canvi d'etiquetes en una versió futura.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional

import numpy as np
from scipy import ndimage

from .base import SegmentationError
from .pretrained import LabelMapSegmenter

# [MM-doc] nom anatòmic de MuscleMap → (estació, múscul de labels.py). Base del valor; +1 esquerra, +2 dreta.
MUSCULS_MUSCLEMAP: dict[int, tuple[str, str, str]] = {
    7100: ("vastus lateralis", "cuixa", "vast_lateral"),
    7110: ("vastus intermedius", "cuixa", "vast_intermedi"),
    7120: ("vastus medialis", "cuixa", "vast_medial"),
    7130: ("rectus femoris", "cuixa", "recte_femoral"),
    7140: ("sartorius", "cuixa", "sartori"),
    7150: ("gracilis", "cuixa", "gracil"),
    7160: ("semimembranosus", "cuixa", "semimembranos"),
    7170: ("semitendinosus", "cuixa", "semitendinos"),
    7180: ("biceps femoris long head", "cuixa", "biceps_femoral_cap_llarg"),
    7190: ("biceps femoris short head", "cuixa", "biceps_femoral_cap_curt"),
    7200: ("adductor magnus", "cuixa", "adductor_major"),
    7210: ("adductor longus", "cuixa", "adductor_llarg"),
    7220: ("adductor brevis", "cuixa", "adductor_curt"),
    8100: ("tibialis anterior", "cama", "tibial_anterior"),
    8110: ("tibialis posterior", "cama", "tibial_posterior"),
    8120: ("peroneus longus", "cama", "peroneus_llarg"),
    8130: ("soleus", "cama", "soli"),
    8140: ("medial gastrocnemius", "cama", "besso_medial"),
    8150: ("lateral gastrocnemius", "cama", "besso_lateral"),
    8180: ("flexor hallucis longus", "cama", "flexor_llarg_dit_gros"),
    8190: ("extensor digitorum longus", "cama", "extensor_llarg_dits"),
    8200: ("flexor digitorum longus", "cama", "flexor_llarg_dits"),
    8210: ("popliteus", "cama", "popliti"),
}
# [MM-doc] estructures no musculars útils com a referència (el fèmur és a la regió «pelvis» de MuscleMap)
REFERENCIES_MUSCLEMAP: dict[int, tuple[str, str, str]] = {
    6170: ("femur", "cuixa", "femur"),
    7230: ("patella", "cuixa", "rotula"),
    8160: ("tibia", "cama", "tibia"),
    8170: ("fibula", "cama", "perone"),
}
COSTATS = {1: ("left", "E"), 2: ("right", "D")}
LLICENCIA = "MIT"  # LICENSE del repositori MuscleMap/MuscleMap
SOLAPAMENT_PER_DEFECTE = 0.9  # mm_segment -s 90
CLAUS_MODEL = ("spatial_dims", "in_channels", "out_channels", "channels", "strides", "num_res_units", "act", "norm")
CLAUS_PARAMETRES = ("pix_dim", "roi_size", "spatial_window_batch_size")


def _norm(nom: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[_\-]", " ", str(nom))).strip().lower()


def sha256_fitxer(path: Path, bloc: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for tros in iter(lambda: f.read(bloc), b""):
            h.update(tros)
    return h.hexdigest()


def fitxers_model(model_pth: str | Path) -> tuple[Path, Path]:
    """``(pth, json)`` locals. Mai es descarrega res: si falten, ``MODEL_NO_DISPONIBLE``."""
    pth = Path(model_pth)
    js = pth.with_suffix(".json")
    falten = [str(p.name) for p in (pth, js) if not p.is_file()]
    if falten:
        raise SegmentationError("MODEL_NO_DISPONIBLE", f"falten els fitxers del model: {falten}")
    return pth, js


def carrega_config(json_path: str | Path) -> dict[str, Any]:
    try:
        cfg = json.loads(Path(json_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SegmentationError("CONFIG_MODEL", f"JSON del model il·legible: {exc}") from exc
    model, par = cfg.get("model"), cfg.get("parameters")
    if not isinstance(model, dict) or not isinstance(par, dict):
        raise SegmentationError("CONFIG_MODEL", "cal 'model' i 'parameters'")
    falten = [k for k in CLAUS_MODEL if k not in model] + [k for k in CLAUS_PARAMETRES if k not in par]
    if falten:
        raise SegmentationError("CONFIG_MODEL", f"falten claus: {falten}")
    if str(model["norm"]).lower() != "instance":  # mm_segment només admet 'instance'
        raise SegmentationError("CONFIG_MODEL", f"normalització desconeguda: {model['norm']!r}")
    if len(par["pix_dim"]) != 3:
        raise SegmentationError("CONFIG_MODEL", "pix_dim ha de tenir 3 valors")
    valors = valors_etiquetes(cfg)
    if not valors:
        raise SegmentationError("CONFIG_MODEL", "el JSON no porta 'labels' amb 'value'")
    if int(model["out_channels"]) != len(valors) + 1:
        raise SegmentationError("CONFIG_MODEL", f"out_channels={model['out_channels']} però hi ha {len(valors)} etiquetes + fons")
    return cfg


def valors_etiquetes(cfg: Mapping[str, Any]) -> list[int]:
    """Valors d'etiqueta ordenats: l'índex de classe k ≥ 1 de la xarxa és ``valors[k - 1]`` (RemapLabels)."""
    return sorted({int(e["value"]) for e in cfg.get("labels", []) if "value" in e and int(e["value"]) != 0})


def taules_musclemap(cfg: Mapping[str, Any], estacions: Iterable[str] = ("cuixa",)):
    """``(taula_etiquetes, taula_referencies, etiquetes_ignorades)`` per a ``LabelMapSegmenter``."""
    estacions = set(estacions)
    desc = {int(e["value"]): e for e in cfg.get("labels", []) if "value" in e}
    musc, refs, ign = {}, {}, []
    for v in valors_etiquetes(cfg):
        base, costat = v - v % 10, v % 10
        fila = MUSCULS_MUSCLEMAP.get(base) or REFERENCIES_MUSCLEMAP.get(base)
        if fila is None or costat not in COSTATS or fila[1] not in estacions:
            ign.append(v)
            continue
        nom_mm, est, nom = fila
        e = desc.get(v, {})
        if "anatomy" in e and _norm(e["anatomy"]) != nom_mm:
            raise SegmentationError("CONFIG_MODEL", f"etiqueta {v}: '{e['anatomy']}' ≠ '{nom_mm}' (taula de MuscleMap canviada?)")
        if "side" in e and _norm(e["side"]) != COSTATS[costat][0]:
            raise SegmentationError("CONFIG_MODEL", f"etiqueta {v}: costat '{e['side']}' ≠ '{COSTATS[costat][0]}'")
        if base in MUSCULS_MUSCLEMAP:
            musc[v] = f"{est}.{nom}.{COSTATS[costat][1]}"
        else:
            refs[v] = nom
    return musc, refs, ign


def _importa_torch_monai():
    try:
        import torch
        from monai.data import MetaTensor
        from monai.inferers import SliceInferer
        from monai.networks.layers import Norm
        from monai.networks.nets import UNet
        from monai.transforms import Compose, CropForeground, NormalizeIntensity, Orientation, Spacing, SpatialPad
        from monai.transforms.utils import convert_applied_interp_mode
    except ImportError as exc:
        raise SegmentationError("DEPENDENCIA_ABSENT", f"cal torch i monai per a MuscleMap: {exc}") from exc
    return dict(torch=torch, MetaTensor=MetaTensor, SliceInferer=SliceInferer, Norm=Norm, UNet=UNet,
                Compose=Compose, CropForeground=CropForeground, NormalizeIntensity=NormalizeIntensity,
                Orientation=Orientation, Spacing=Spacing, SpatialPad=SpatialPad,
                convert_applied_interp_mode=convert_applied_interp_mode)


def component_mes_gran_per_etiqueta(lab: np.ndarray) -> np.ndarray:
    """Com ``connected_chunks`` de MuscleMap: per a cada etiqueta, només el component connex més gran."""
    out = np.zeros_like(lab)
    estructura = ndimage.generate_binary_structure(lab.ndim, 1)
    for v in np.unique(lab):
        if v == 0:
            continue
        c, n = ndimage.label(lab == v, structure=estructura)
        if n:
            out[c == 1 + int(np.argmax(np.bincount(c.ravel())[1:]))] = v
    return out


class MuscleMapInferencia:
    """Funció d'inferència local per a ``LabelMapSegmenter``. Tot en memòria i a la CPU per defecte."""

    def __init__(self, model_pth: str | Path, cfg: Mapping[str, Any], *, dispositiu: str = "cpu",
                 solapament: float = SOLAPAMENT_PER_DEFECTE, talls_per_bloc: int = 8, _xarxa: Any = None):
        self.m = _importa_torch_monai()
        torch, mc, par = self.m["torch"], cfg["model"], cfg["parameters"]
        if not 0.0 <= float(solapament) < 1.0:
            raise SegmentationError("CONFIG_MODEL", f"solapament fora de [0, 1): {solapament}")
        if isinstance(talls_per_bloc, bool) or int(talls_per_bloc) < 1:
            raise SegmentationError("CONFIG_MODEL", f"talls_per_bloc ha de ser ≥ 1: {talls_per_bloc}")
        self.talls_per_bloc = int(talls_per_bloc)
        if _xarxa is None:  # _xarxa: només per a proves amb una xarxa petita sense pesos reals
            _xarxa = self.m["UNet"](
                spatial_dims=int(mc["spatial_dims"]), in_channels=int(mc["in_channels"]),
                out_channels=int(mc["out_channels"]), channels=tuple(mc["channels"]), act=mc["act"],
                strides=tuple(mc["strides"]), num_res_units=int(mc["num_res_units"]), norm=self.m["Norm"].INSTANCE)
            estat = torch.load(str(model_pth), map_location="cpu", weights_only=True)
            _xarxa.load_state_dict(estat)
            del estat
        self.xarxa = _xarxa.to(dispositiu).eval()
        self.dispositiu = dispositiu
        self.valors = np.array([0] + valors_etiquetes(cfg), dtype=np.int32)
        T = self.m
        orient = T["Orientation"](axcodes="RAS")
        espai = T["Spacing"](pixdim=tuple(float(v) for v in par["pix_dim"]), mode="bilinear")
        retall = T["CropForeground"](margin=20)
        farciment = T["SpatialPad"](spatial_size=(256, 256, 1), method="end", mode="constant")
        self.pre = T["Compose"]([orient, espai, T["NormalizeIntensity"](nonzero=True), retall, farciment])
        # Inversa només de les transformacions espacials: la normalització d'intensitat no és invertible
        # (Invertd de MuscleMap també se la salta) i no deixa cap operació a la pila del MetaTensor.
        self.inversa = T["Compose"]([orient, espai, retall, farciment])
        self.inferer = T["SliceInferer"](roi_size=tuple(par["roi_size"]),
                                         sw_batch_size=int(par["spatial_window_batch_size"]),
                                         spatial_dim=2, mode="gaussian", overlap=float(solapament))

    accepta_progres = True  # LabelMapSegmenter li passa ``progres`` del context

    def __call__(self, data_zyx: np.ndarray, geometry: Any,
                 progres: Optional[Callable[[int, int], None]] = None) -> np.ndarray:
        """Mapa d'etiquetes (z, y, x). ``progres(fets, total)`` es crida després de cada bloc de talls.

        La xarxa és 2D i ``SliceInferer`` tracta cada tall per separat, de manera que s'infereix per blocs
        de ``talls_per_bloc`` talls i es fa l'``argmax`` a cada bloc. Així no cal guardar mai els logits de
        tot el volum (114 canals en float32: diversos GB en una cuixa real). La inversa es fa sobre el mapa
        d'etiquetes amb interpolació al veí més proper, com ``Invertd(nearest_interp=True)`` de MONAI.
        MuscleMap inverteix els logits amb interpolació lineal i després fa l'argmax: la diferència
        només afecta vòxels de vora quan cal remostrejar (``pix_dim`` diferent de l'espaiat de la imatge).
        """
        torch, MetaTensor = self.m["torch"], self.m["MetaTensor"]
        d = np.nan_to_num(np.asarray(data_zyx, dtype=np.float32), nan=0.0)
        # (z, y, x) → canal × (x, y, z): l'afí RAS del projecte ja s'aplica a [x, y, z, 1]
        img = MetaTensor(torch.from_numpy(np.ascontiguousarray(d.transpose(2, 1, 0)[None])),
                         affine=torch.as_tensor(np.asarray(geometry.affine_ras, dtype=np.float64)))
        t = self.pre(img)
        nz = int(t.shape[-1])
        entrada = t.as_tensor()
        idx = torch.zeros(tuple(t.shape[1:]), dtype=torch.int16)
        with torch.inference_mode():
            for a in range(0, nz, self.talls_per_bloc):
                b = min(nz, a + self.talls_per_bloc)
                lg = self.inferer(entrada[None, ..., a:b].to(self.dispositiu), self.xarxa)[0]
                idx[..., a:b] = torch.argmax(lg, dim=0).to(torch.int16).cpu()
                del lg
                if progres is not None:
                    progres(b, nz)
        ops = self.m["convert_applied_interp_mode"](list(t.applied_operations), mode="nearest")
        etiq = MetaTensor(idx[None].to(torch.float32), affine=t.affine, applied_operations=ops)
        orig = self.inversa.inverse(etiq)  # torna a la graella i l'orientació originals
        idx_o = np.rint(np.asarray(orig)[0]).astype(np.int32)
        if idx_o.shape != d.shape[::-1]:
            raise SegmentationError("SORTIDA_MODEL", f"la inversa dona {idx_o.shape}, no {d.shape[::-1]}")
        lab = self.valors[np.clip(idx_o, 0, len(self.valors) - 1)].transpose(2, 1, 0)
        return component_mes_gran_per_etiqueta(lab).astype(np.int32)


def crea_segmentador_musclemap(model_pth: str | Path, *, estacions: Iterable[str] = ("cuixa",),
                               hash_esperat: Optional[str] = None, dispositiu: str = "cpu",
                               solapament: float = SOLAPAMENT_PER_DEFECTE,
                               talls_per_bloc: int = 8) -> LabelMapSegmenter:
    """``LabelMapSegmenter`` amb MuscleMap a partir dels fitxers locals. Cap accés a la xarxa."""
    pth, js = fitxers_model(model_pth)
    cfg = carrega_config(js)
    h = sha256_fitxer(pth)
    if hash_esperat is not None and h.lower() != str(hash_esperat).lower().removeprefix("sha256:"):
        raise SegmentationError("HASH_PESOS", "el SHA-256 dels pesos no coincideix amb l'autoritzat")
    musc, refs, ign = taules_musclemap(cfg, estacions)
    if not musc:
        raise SegmentationError("TAULA_ETIQUETES", f"el model no té músculs de {sorted(set(estacions))}")
    inferencia = MuscleMapInferencia(pth, cfg, dispositiu=dispositiu, solapament=solapament,
                                     talls_per_bloc=talls_per_bloc)
    versio = str(cfg.get("version") or cfg["model"].get("version") or cfg.get("model_version") or pth.parent.name)
    meta = {"nom": f"MuscleMap ({pth.stem})", "versio": versio, "llicencia": LLICENCIA, "hash_pesos": f"sha256:{h}"}
    return LabelMapSegmenter(inferencia, musc, meta, taula_referencies=refs, etiquetes_ignorades=ign)
