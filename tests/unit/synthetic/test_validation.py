"""Validació d'entrades: els errors s'han de detectar, no ignorar-se en silenci."""
from __future__ import annotations

import math

import pytest

from synthetic_helpers import SMALL
from tools.synthetic import PhantomMuscle, default_thigh_muscles, make_phantom, thigh_centre_mm

ID = default_thigh_muscles(costats=("D",))[0].muscle


# ------------------------------------------------------------------ paràmetres de make_phantom
@pytest.mark.parametrize("kw", [
    dict(shape=(2, 96)),
    dict(shape=(0, 96, 208)),
    dict(shape=(2, 96.5, 208)),
    dict(shape=(2, -96, 208)),
    dict(spacing_mm=(8.4, 1.0)),
    dict(spacing_mm=(8.4, 0.0, 0.0)),
    dict(spacing_mm=(-1.0, 1.0, 1.0)),
    dict(spacing_mm=(8.4, 1.0, 0.8)),            # píxel no quadrat
    dict(spacing_mm=(math.nan, 1.0, 1.0)),
    dict(sigma_soroll=-0.1),
    dict(sigma_soroll=math.nan),
    dict(supermostreig=0),
    dict(supermostreig=2.5),
    dict(escala=0.0),
    dict(escala=-5.0),
    dict(intensitat_intermuscular=-0.2),
    dict(biaix={"amplitud": 0.3, "tipus": "sinusoidal"}),
    dict(biaix={"amplitud": -0.3, "tipus": "lineal"}),
    dict(biaix={"amplitud": 5.0, "tipus": "lineal"}),
    dict(biaix={"amplitud": 0.3, "tipus": "lineal", "freq": 2}),
    dict(muscles=[]),
], ids=lambda kw: ",".join(f"{k}={v}" for k, v in kw.items()))
def test_parametres_invalids(kw):
    args = {**SMALL, "seed": 0, **kw}
    with pytest.raises(ValueError):
        make_phantom(**args)


def test_fov_massa_petit_dona_error():
    with pytest.raises(ValueError, match="FOV"):
        make_phantom(seed=0, shape=(2, 80, 160), spacing_mm=(8.4, 1.0, 1.0))


def test_truncament_permes_marca_els_musculs_tallats():
    _, masks, ver = make_phantom(seed=0, shape=(2, 80, 160), spacing_mm=(8.4, 1.0, 1.0),
                                 permetre_truncament=True, sigma_soroll=0.0)
    assert any(ver["truncat"].values())
    for rid, t in ver["truncat"].items():
        m = masks[rid].data[0]
        assert t == bool(m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any())


def test_sense_truncament_cap_muscul_toca_la_vora(net):
    _, _, ver = net
    assert not any(ver["truncat"].values())


# ------------------------------------------------------------------ músculs
def test_muscul_repetit():
    m = default_thigh_muscles(costats=("D",))
    with pytest.raises(ValueError, match="repetit"):
        make_phantom(seed=0, muscles=m + [m[0]], **SMALL)


def test_muscul_fora_de_la_cuixa():
    fora = PhantomMuscle(muscle=ID, centre_mm=(0.0, 0.0), semieixos_mm=(3.0, 3.0), fraccio_greix=0.2)
    with pytest.raises(ValueError, match="buit"):
        make_phantom(seed=0, muscles=[fora], **SMALL)


def test_muscul_tapat_per_un_altre():
    m = default_thigh_muscles(costats=("D",))[0]
    copia = PhantomMuscle(muscle=default_thigh_muscles(costats=("D",))[1].muscle, centre_mm=m.centre_mm,
                          semieixos_mm=(1.0, 1.0), fraccio_greix=0.1)
    with pytest.raises(ValueError, match="buit"):
        make_phantom(seed=0, muscles=[m, copia], **SMALL)


def test_muscul_massa_petit_per_a_la_resolucio():
    cx, cy = thigh_centre_mm("D")
    petit = PhantomMuscle(muscle=ID, centre_mm=(cx + 20.0, cy + 20.0), semieixos_mm=(0.3, 0.3),
                          fraccio_greix=0.1)
    with pytest.raises(ValueError):
        make_phantom(seed=0, muscles=[petit], **SMALL)


@pytest.mark.parametrize("kw", [
    dict(fraccio_greix=-0.1),
    dict(fraccio_greix=1.1),
    dict(fraccio_greix=math.nan),
    dict(patro="espiral"),
    dict(semieixos_mm=(0.0, 3.0)),
    dict(semieixos_mm=(3.0,)),
    dict(centre_mm=(math.inf, 0.0)),
    dict(pendent_z=math.nan),
    dict(talls=(2, 2)),
    dict(talls=(3, 1)),
    dict(talls=(-1, 2)),
    dict(talls=(0, 1.5)),
    dict(talls=(0,)),
    dict(talls=(True, 2)),
    dict(talls=(None, 2)),
    dict(talls=("a", 2)),
    dict(talls=5),
], ids=lambda kw: ",".join(f"{k}={v}" for k, v in kw.items()))
def test_phantom_muscle_invalid(kw):
    base = dict(muscle=ID, centre_mm=(60.0, 0.0), semieixos_mm=(4.0, 4.0), fraccio_greix=0.2)
    with pytest.raises(ValueError):
        PhantomMuscle(**{**base, **kw})


# ------------------------------------------------------------------ default_thigh_muscles
@pytest.mark.parametrize("kw", [
    dict(fraccions={"biceps": (0.2, "homogeni")}),
    dict(costats=("X",)),
    dict(costats=("D", "D")),
    dict(per_costat={"E": {"sartori": (0.2, "homogeni")}}, costats=("D",)),
    dict(per_costat={"D": {"inventat": (0.2, "homogeni")}}),
    dict(fraccions={"sartori": (1.5, "homogeni")}),
    dict(fraccions={"sartori": (0.5, "espiral")}),
], ids=lambda kw: ",".join(f"{k}={v}" for k, v in kw.items()))
def test_default_thigh_muscles_invalid(kw):
    with pytest.raises(ValueError):
        default_thigh_muscles(**kw)


def test_thigh_centre_invalid():
    with pytest.raises(ValueError):
        thigh_centre_mm("dreta")
