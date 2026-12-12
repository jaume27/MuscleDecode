"""PO-14: MuscleMap com a model local (resposta de treball a Q3/Q4).

Sense pesos reals al repositori: les proves fan servir el JSON i les etiquetes documentades de MuscleMap
amb mapes d'etiquetes construïts des del fantoma. La inferència de punta a punta (torch + monai) corre
amb una xarxa petita aleatòria i només si les dependències opcionals hi són.
"""

from __future__ import annotations

import json
import socket
from functools import lru_cache

import numpy as np
import pytest
from scipy import ndimage

from muscledecode.processing.segmentation import SegmentationError, crea_segmentador_musclemap, taules_musclemap
from muscledecode.processing.segmentation.musclemap import (
    MUSCULS_MUSCLEMAP,
    REFERENCIES_MUSCLEMAP,
    carrega_config,
    component_mes_gran_per_etiqueta,
    fitxers_model,
    sha256_fitxer,
)
from muscledecode.processing.segmentation.pretrained import LabelMapSegmenter
from tools.synthetic import make_phantom

TRONC = [3101, 3102]  # estructura qualsevol fora de cuixa i cama


def _labels(extra=()):
    out = []
    for base, (nom, _, _) in {**MUSCULS_MUSCLEMAP, **REFERENCIES_MUSCLEMAP}.items():
        out += [{"value": base + 1, "anatomy": nom, "side": "left"}, {"value": base + 2, "anatomy": nom, "side": "right"}]
    return out + [{"value": v, "anatomy": "tronc", "side": s} for v, s in zip(TRONC, ("left", "right"))] + list(extra)


def _cfg(labels=None, **model):
    labels = _labels() if labels is None else labels
    return {"model": {"spatial_dims": 2, "in_channels": 1, "out_channels": len(labels) + 1, "channels": [4, 8],
                      "strides": [2], "num_res_units": 1, "act": "PRELU", "norm": "instance", **model},
            "parameters": {"pix_dim": [2.0, 2.0, -1], "roi_size": [64, 64], "spatial_window_batch_size": 4},
            "labels": labels, "version": "prova"}


def test_taules_de_cuixa_amb_referencies_i_ignorades():
    musc, refs, ign = taules_musclemap(_cfg(), ("cuixa",))
    assert len(musc) == 26 and musc[7131] == "cuixa.recte_femoral.E" and musc[7132] == "cuixa.recte_femoral.D"
    assert refs == {6171: "femur", 6172: "femur", 7231: "rotula", 7232: "rotula"}
    assert {8101, 8102, 8161, 8172, *TRONC} <= set(ign)
    assert not any(7100 <= v < 7300 or v in (6171, 6172) for v in ign)
    musc_cama, refs_cama, _ = taules_musclemap(_cfg(), ("cama",))
    assert len(musc_cama) == 20 and musc_cama[8132] == "cama.soli.D" and refs_cama[8161] == "tibia"


def test_etiquetes_canviades_es_rebutgen():
    lab = _labels()
    for e in lab:
        if e["value"] == 7141:
            e["anatomy"] = "gracilis"
    with pytest.raises(SegmentationError) as err:
        taules_musclemap(_cfg(lab))
    assert err.value.codi == "CONFIG_MODEL"
    lab = _labels()
    for e in lab:
        if e["value"] == 7142:
            e["side"] = "left"
    with pytest.raises(SegmentationError):
        taules_musclemap(_cfg(lab))
    # Formats alternatius del nom (guions baixos, majúscules) s'accepten
    lab = [{**e, "anatomy": e["anatomy"].upper().replace(" ", "_")} for e in _labels()]
    assert len(taules_musclemap(_cfg(lab))[0]) == 26


@pytest.mark.parametrize("canvi", [
    lambda c: c.pop("parameters"),
    lambda c: c["model"].pop("channels"),
    lambda c: c["model"].update(norm="batch"),
    lambda c: c["model"].update(out_channels=3),
    lambda c: c["parameters"].update(pix_dim=[1, 1]),
    lambda c: c.update(labels=[]),
])
def test_config_invalida(tmp_path, canvi):
    c = _cfg()
    canvi(c)
    (tmp_path / "m.json").write_text(json.dumps(c))
    with pytest.raises(SegmentationError) as err:
        carrega_config(tmp_path / "m.json")
    assert err.value.codi == "CONFIG_MODEL"


def test_fitxers_absents_i_hash(tmp_path):
    with pytest.raises(SegmentationError) as err:
        fitxers_model(tmp_path / "model.pth")
    assert err.value.codi == "MODEL_NO_DISPONIBLE"
    (tmp_path / "model.pth").write_bytes(b"pesos sintetics")
    (tmp_path / "model.json").write_text(json.dumps(_cfg()))
    with pytest.raises(SegmentationError) as err:
        crea_segmentador_musclemap(tmp_path / "model.pth", hash_esperat="sha256:" + "0" * 64)
    assert err.value.codi == "HASH_PESOS"
    import importlib.util
    if importlib.util.find_spec("torch") is None or importlib.util.find_spec("monai") is None:
        with pytest.raises(SegmentationError) as err:
            crea_segmentador_musclemap(tmp_path / "model.pth", hash_esperat=sha256_fitxer(tmp_path / "model.pth"))
        assert err.value.codi == "DEPENDENCIA_ABSENT"


@lru_cache(maxsize=1)
def _fantoma_musclemap():
    """Mapa d'etiquetes amb els valors de MuscleMap construït des del fantoma (com sortiria del model)."""
    img, masks, info = make_phantom(seed=3, shape=(6, 128, 224))
    inv = {(est, nom): base for base, (_, est, nom) in MUSCULS_MUSCLEMAP.items()}
    lab = np.zeros(img.data.shape, np.int32)
    for rid, m in masks.items():
        est, nom, lat = rid.split(".")
        lab[np.asarray(m.data)] = inv[(est, nom)] + (1 if lat == "E" else 2)
    a = np.asarray(img.geometry.affine_ras)
    x_ras = a[0, 0] * np.arange(lab.shape[2]) + a[0, 3]
    femur = np.asarray(info["referencies"]["femur"])
    lab[femur & (x_ras < 0)[None, None, :]] = 6171
    lab[femur & (x_ras > 0)[None, None, :]] = 6172
    lab[0, :3, :3] = TRONC[0]  # una estructura de tronc que s'ha d'ignorar
    return img, masks, femur, lab


def test_segmentador_amb_etiquetes_musclemap(monkeypatch):
    monkeypatch.setattr(socket, "socket", lambda *a, **k: (_ for _ in ()).throw(AssertionError("xarxa")))
    img, masks, femur, lab = _fantoma_musclemap()
    musc, refs, ign = taules_musclemap(_cfg())
    meta = {"nom": "MuscleMap (prova)", "versio": "prova", "llicencia": "MIT", "hash_pesos": "sha256:0"}
    r = LabelMapSegmenter(lambda d, g: lab.copy(), musc, meta, taula_referencies=refs, etiquetes_ignorades=ign).segment(img, {})
    for rid, m in masks.items():
        assert np.array_equal(r.masks[rid].data, np.asarray(m.data)), rid
    absents = set(r.masks) - set(masks)  # músculs que el fantoma no té: buits i no identificables
    assert absents and all(r.masks[k].estat == "no_identificable" for k in absents)
    assert np.array_equal(r.referencies["femur"], femur) and r.origen_referencies["femur"] == "model"
    assert any("etiquetes_ignorades" in t for t in r.traca)
    # Costats girats (convenció radiològica): es detecta per l'afí
    girat = np.where(lab % 10 == 1, lab + 1, np.where(lab % 10 == 2, lab - 1, lab))
    with pytest.raises(SegmentationError) as err:
        LabelMapSegmenter(lambda d, g: girat, musc, meta, taula_referencies=refs, etiquetes_ignorades=ign).segment(img, {})
    assert err.value.codi == "LATERALITAT_INCONSISTENT"


def test_taules_solapades_es_rebutgen():
    meta = {"nom": "m", "versio": "0", "llicencia": "MIT", "hash_pesos": "x"}
    with pytest.raises(SegmentationError):
        LabelMapSegmenter(lambda d, g: d, {7141: "cuixa.sartori.E"}, meta, taula_referencies={7141: "femur"})
    with pytest.raises(SegmentationError):
        LabelMapSegmenter(lambda d, g: d, {7141: "cuixa.sartori.E"}, meta, etiquetes_ignorades=[7141])


def test_component_mes_gran():
    lab = np.zeros((1, 10, 10), np.int32)
    lab[0, 1:4, 1:4] = 7
    lab[0, 7, 7] = 7
    lab[0, 6:9, 1:3] = 9
    out = component_mes_gran_per_etiqueta(lab)
    assert out[0, 7, 7] == 0 and (out == 7).sum() == 9 and (out == 9).sum() == 6


def test_inferencia_local_de_punta_a_punta(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    pytest.importorskip("monai")
    from monai.networks.layers import Norm
    from monai.networks.nets import UNet

    cfg = _cfg()
    mc = cfg["model"]
    torch.manual_seed(0)
    xarxa = UNet(spatial_dims=2, in_channels=1, out_channels=mc["out_channels"], channels=tuple(mc["channels"]),
                 strides=tuple(mc["strides"]), num_res_units=1, act="PRELU", norm=Norm.INSTANCE)
    torch.save(xarxa.state_dict(), tmp_path / "m.pth")
    (tmp_path / "m.json").write_text(json.dumps(cfg))
    monkeypatch.setattr(socket, "socket", lambda *a, **k: (_ for _ in ()).throw(AssertionError("xarxa")))
    img, _, _, _ = _fantoma_musclemap()
    seg = crea_segmentador_musclemap(tmp_path / "m.pth", hash_esperat=sha256_fitxer(tmp_path / "m.pth"),
                                     solapament=0.25)
    lab = seg.inferencia(np.asarray(img.data), img.geometry)
    assert lab.shape == img.data.shape and lab.dtype == np.int32
    assert set(np.unique(lab)) <= {0, *[e["value"] for e in cfg["labels"]]}
    assert seg.metadades["llicencia"] == "MIT" and seg.metadades["versio"] == "prova"


def test_la_inversa_torna_a_la_graella_i_orientacio_originals():
    """Xarxa falsa: classe 1 on la intensitat normalitzada és positiva (greix). El resultat ha de caure
    sobre el greix del volum original, als mateixos vòxels: valida orientació, remostreig i inversa."""
    torch = pytest.importorskip("torch")
    pytest.importorskip("monai")
    from muscledecode.processing.segmentation.musclemap import MuscleMapInferencia

    class Brillant(torch.nn.Module):
        def forward(self, x):
            zeros = torch.zeros_like(x)
            return torch.cat([zeros, 10 * x] + [zeros] * (cfg["model"]["out_channels"] - 2), dim=1)

    cfg = _cfg()
    img, _, _, _ = _fantoma_musclemap()
    for flip in (False, True):  # també amb l'eix x de la imatge invertit (afí amb x negativa)
        vol_data, aff = np.asarray(img.data).copy(), np.asarray(img.geometry.affine_ras, float).copy()
        vol_data[:, :, : vol_data.shape[2] // 2] = 0  # una sola cuixa: una inversió d'eix cauria al buit
        if flip:
            vol_data = vol_data[:, :, ::-1]
            aff[:3, 3] += aff[:3, 0] * (vol_data.shape[2] - 1)
            aff[:3, 0] *= -1
        geo = type("G", (), {"affine_ras": aff})()
        lab = MuscleMapInferencia("x", cfg, solapament=0.25, _xarxa=Brillant())(vol_data, geo)
        pred = lab == min(e["value"] for e in cfg["labels"])
        nz = vol_data[vol_data != 0]
        brillant = vol_data > nz.mean()  # el que la normalització deixa positiu
        greix = ndimage.binary_dilation(brillant, structure=np.ones((1, 3, 3)), iterations=2)  # vora de 2 mm
        assert pred.sum() > 0.5 * brillant.sum()
        assert (pred & greix).sum() / pred.sum() > 0.97
