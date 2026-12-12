"""PO-14 a l'app: MuscleMap com a font de contorns per múscul quan no n'hi ha d'experts (només sintètics).

La inferència real es prova a `tests/unit/segmentation/test_musclemap_po14.py`. Aquí el segmentador de
MuscleMap se substitueix per un ``LabelMapSegmenter`` amb un mapa d'etiquetes fet per intensitat: el que
es prova és el camí de l'anàlisi, no la qualitat del model.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from muscledecode.app.config import Config, ConfigError, load_config
from muscledecode.app.events import EventBus
from muscledecode.app.session import Session
from muscledecode.app.usecases import OpenStudy, RunAnalysis, estat_musclemap
from muscledecode.app.usecases import musclemap_route
from muscledecode.app.usecases.musclemap_route import DEFAULTS_MUSCLEMAP, parametres_musclemap
from muscledecode.io import synthetic_ref
from muscledecode.processing.preproc import body_mask
from muscledecode.processing.segmentation.pretrained import LabelMapSegmenter

SHA = "a" * 64


def _config(**musclemap) -> Config:
    base = load_config()
    return Config(data={**dict(base.data), "musclemap": {**DEFAULTS_MUSCLEMAP, **musclemap}}, sha256=base.sha256)


class _Inferencia:
    accepta_progres = True

    def __init__(self, f):
        self.f = f

    def __call__(self, d, geometry, progres=None):
        for k in (1, 2):
            if progres is not None:
                progres(k, 2)
        return self.f(d, geometry)


def _fals_segmentador():
    """Múscul = teixit fosc del cos; costat per la x RAS (dreta = 7142, esquerra = 7141, el sartori)."""
    def inferencia(d, geometry):
        d = np.nan_to_num(np.asarray(d, float))
        cos = body_mask(d)
        llindar = np.percentile(d[cos], 50)
        musc = cos & (d < llindar)
        a = np.asarray(geometry.affine_ras, float)
        x = a[0, 0] * np.arange(d.shape[2]) + a[0, 3]
        lab = np.zeros(d.shape, np.int32)
        lab[musc & (x > 0)[None, None, :]] = 7142
        lab[musc & (x < 0)[None, None, :]] = 7141
        return lab
    meta = {"nom": "MuscleMap (fals)", "versio": "prova", "llicencia": "MIT", "hash_pesos": f"sha256:{SHA}"}
    return LabelMapSegmenter(_Inferencia(inferencia), {7141: "cuixa.sartori.E", 7142: "cuixa.sartori.D"}, meta)


def _sessio(font: str, config: Config, monkeypatch=None, fals=True, events=None) -> Session:
    if monkeypatch is not None and fals:
        monkeypatch.setattr(musclemap_route, "segmentador_musclemap", lambda _c: _fals_segmentador())
    s, b = Session(), EventBus()
    OpenStudy(s, b).execute(synthetic_ref(seed=7, sense_contorns=True))
    s.font_contorns = font
    RunAnalysis(s, b, config).execute(progress=events.append if events is not None else None)
    return s


def _pas(s, nom):
    return next(st for st in s.analisi if st["pas"] == nom)


def test_la_configuracio_per_defecte_te_musclemap_desactivat():
    c = load_config()
    assert set(c.section("musclemap")) == set(DEFAULTS_MUSCLEMAP)
    assert parametres_musclemap(c) is None
    e = estat_musclemap(c)
    assert not e.configurat and not e.disponible


@pytest.mark.parametrize("musclemap", [
    {"model": "m.pth", "sha256": None},
    {"model": "m.pth", "sha256": "abc"},
    {"model": "m.pth", "sha256": SHA, "dispositiu": "tpu"},
    {"model": "m.pth", "sha256": SHA, "solapament": 1.0},
    {"model": "m.pth", "sha256": SHA, "solapament": True},
    {"model": "m.pth", "sha256": SHA, "inventada": 1},
    {"model": "m.pth", "sha256": SHA, "talls_per_bloc": 0},
    {"model": "m.pth", "sha256": SHA, "volum_min_mm3": -1},
])
def test_configuracio_incorrecta(musclemap):
    c = _config(**musclemap)
    with pytest.raises(ConfigError):
        parametres_musclemap(c)
    e = estat_musclemap(c)
    assert e.configurat and not e.disponible and "configuració incorrecta" in e.motiu


def test_estat_segons_fitxers(tmp_path):
    c = _config(model=str(tmp_path / "m.pth"), sha256=SHA)
    e = estat_musclemap(c)
    assert e.configurat and not e.disponible and "m.pth" in e.motiu
    (tmp_path / "m.pth").write_bytes(b"pesos sintetics")
    (tmp_path / "m.json").write_text(json.dumps({}))
    e = estat_musclemap(c)
    import importlib.util
    deps = all(importlib.util.find_spec(m) for m in ("torch", "monai"))
    assert e.disponible == deps and (e.motiu.startswith("MuscleMap") if deps else "cal instal·lar" in e.motiu)


def test_per_defecte_no_es_fa_servir_musclemap(monkeypatch):
    cridat = []
    monkeypatch.setattr(musclemap_route, "segmentador_musclemap", lambda c: cridat.append(c))
    s = _sessio("expert", _config(model="m.pth", sha256=SHA))
    assert not cridat and not s.masks and s.compartiments is not None
    assert _pas(s, "segmentacio")["estat"] == "pendent"


def test_analisi_amb_contorns_de_musclemap(monkeypatch):
    s = _sessio("musclemap", _config(model="m.pth", sha256=SHA), monkeypatch)
    seg = _pas(s, "segmentacio")
    assert seg["estat"] == "fet" and seg["detall"].startswith("MuscleMap: 2 màscares")
    assert set(s.masks) == {"cuixa.sartori.D", "cuixa.sartori.E"}
    assert all(m.font == "preentrenat" and m.revisio_requerida for m in s.masks.values())
    assert s.compartiments is None                       # el pla B no es proposa si hi ha músculs
    assert {"greix_subcutani", "fons"} <= set(s.referencies)
    assert _pas(s, "qc")["estat"] == "fet"
    assert any(a.accio == "segmentacio_musclemap" and "hash_pesos=sha256:" in a.detall for a in s.audit)
    assert s.resultat["estat"] in ("completa", "parcial")
    # L'empremta diu d'on surten els contorns: el model, amb revisió requerida
    segs = [r["segmentacio"] for r in s.fingerprint["regions"]]
    assert segs and all(g["font"] == "preentrenat" and g["revisio_requerida"] for g in segs)


def test_sense_model_l_analisi_continua_amb_el_pla_b():
    s = _sessio("musclemap", load_config())
    seg = _pas(s, "segmentacio")
    assert seg["estat"] == "pendent" and "MODEL_NO_DISPONIBLE" in seg["detall"]
    assert not s.masks and s.compartiments is not None


def test_tancar_l_estudi_torna_a_la_font_experta(monkeypatch):
    s = _sessio("musclemap", _config(model="m.pth", sha256=SHA), monkeypatch)
    s.clear()
    assert s.font_contorns == "expert" and not s.masks


def test_progres_per_talls_i_avis_de_pocs_musculs(monkeypatch):
    events = []
    s = _sessio("musclemap", _config(model="m.pth", sha256=SHA), monkeypatch, events=events)
    mm = [e for e in events if e.pas == "segmentacio" and e.estat.startswith("MuscleMap")]
    assert [e.estat for e in mm] == ["MuscleMap, tall 1 de 2", "MuscleMap, tall 2 de 2"]
    assert mm[0].percent < mm[1].percent
    assert "ATENCIÓ: només 2 músculs" in _pas(s, "segmentacio")["detall"]


def test_mascares_massa_petites_es_descarten(monkeypatch):
    s = _sessio("musclemap", _config(model="m.pth", sha256=SHA, volum_min_mm3=1e12), monkeypatch)
    seg = _pas(s, "segmentacio")
    assert seg["estat"] == "pendent" and "2 descartades per mida" in seg["detall"]
    assert not s.masks and s.compartiments is not None


def test_dispositiu_auto(monkeypatch):
    from muscledecode.app.usecases.musclemap_route import resol_dispositiu
    assert resol_dispositiu("cpu") == "cpu" and resol_dispositiu("mps") == "mps"
    torch = pytest.importorskip("torch")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: False)
    assert resol_dispositiu("auto") == "cpu"
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: True)
    assert resol_dispositiu("auto") == "mps"
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    assert resol_dispositiu("auto") == "cuda"
    assert parametres_musclemap(_config(model="m.pth", sha256=SHA))["dispositiu"] == "auto"
