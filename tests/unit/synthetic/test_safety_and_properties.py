"""Seguretat (no escriu, no fa servir la xarxa) i propietats amb moltes configuracions aleatòries."""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

from synthetic_helpers import SMALL
from tools.synthetic import PATRONS, default_thigh_muscles, make_phantom
from tools.synthetic import phantom as ph

ARREL = Path(__file__).resolve().parents[3]


# ------------------------------------------------------------------ seguretat
def test_no_crea_fitxers_al_directori_de_treball(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    make_phantom(seed=0, **SMALL)
    assert list(tmp_path.iterdir()) == []


def test_ni_escriu_al_disc_ni_obre_connexions():
    """En un procés net, un audit hook fa fallar qualsevol obertura en escriptura o connexió de xarxa."""
    codi = textwrap.dedent("""
        import sys
        def hook(event, args):
            if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
                raise RuntimeError(f"escriptura prohibida: {args[0]}")
            if event in ("socket.connect", "socket.bind"):
                raise RuntimeError("xarxa prohibida")
            if event in ("os.mkdir", "os.remove", "os.rename", "shutil.rmtree"):
                raise RuntimeError(f"operació de fitxers prohibida: {event}")
        from tools.synthetic import make_phantom   # importem abans (pycache) i activem el hook després
        sys.addaudithook(hook)
        make_phantom(seed=0, shape=(2, 96, 208), spacing_mm=(8.4, 1.0, 1.0),
                     biaix={"amplitud": 0.3, "tipus": "lineal"})
        print("OK")
    """)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-c", codi], cwd=ARREL, capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip().endswith("OK")


def test_resultat_independent_del_directori(tmp_path, monkeypatch):
    a, _, _ = make_phantom(seed=8, **SMALL)
    monkeypatch.chdir(tmp_path)
    b, _, _ = make_phantom(seed=8, **SMALL)
    np.testing.assert_array_equal(a.data, b.data)


def test_crides_independents_no_comparteixen_estat():
    a1, m1, v1 = make_phantom(seed=8, **SMALL)
    make_phantom(seed=99, sigma_soroll=0.2, biaix={"amplitud": 0.5, "tipus": "radial"}, **SMALL)
    a2, m2, v2 = make_phantom(seed=8, **SMALL)
    np.testing.assert_array_equal(a1.data, a2.data)


# ------------------------------------------------------------------ propietats (configuracions aleatòries)
def _config_aleatoria(seed: int):
    rng = np.random.default_rng(1000 + seed)
    noms = list(ph.LAYOUT_CUIXA)
    per_costat = {c: {n: (float(rng.uniform(0, 1)), str(rng.choice(PATRONS))) for n in noms} for c in ("D", "E")}
    musc = default_thigh_muscles(per_costat=per_costat)
    for m in musc:
        m.pendent_z = float(rng.uniform(-0.5, 0.5))
    biaix = None if rng.random() < 0.3 else {"amplitud": float(rng.uniform(0, 0.5)),
                                             "tipus": str(rng.choice(["lineal", "radial"]))}
    return musc, biaix, float(rng.uniform(0, 0.08)), bool(rng.random() < 0.8)


@pytest.mark.parametrize("seed", range(15))
def test_propietats_en_configuracions_aleatories(seed):
    musc, biaix, sigma, rician = _config_aleatoria(seed)
    img, masks, ver = make_phantom(seed=seed, muscles=musc, biaix=biaix, sigma_soroll=sigma, rician=rician,
                                   shape=(3, 96, 208), spacing_mm=(8.4, 1.0, 1.0))
    # dades vàlides
    assert np.all(np.isfinite(img.data))
    if rician:
        assert img.data.min() >= 0
    # màscares exclusives i no buides
    suma = sum(mk.data.astype(int) for mk in masks.values())
    assert suma.max() == 1
    # veritat coherent amb el que s'ha demanat
    z = np.arange(3) / 2
    for m in musc:
        rid = m.muscle.id_regio
        esperat = np.clip(m.fraccio_greix + m.pendent_z * (z - 0.5), 0, 1)
        np.testing.assert_allclose(ver["fraccio_per_tall"][rid], esperat, atol=0.01)
        assert ver["fraccio_mascara"][rid] == pytest.approx(ver["fraccio_area_greix"][rid], abs=0.06)
        mapa = ver["mapa_greix"][rid]
        assert mapa.min() >= 0 and mapa.max() <= 1 + 1e-6
    # biaix i soroll fora del senyal ideal
    if sigma == 0:
        np.testing.assert_allclose(img.data, ver["senyal_ideal"] * ver["biaix"], rtol=1e-5, atol=1e-3)
