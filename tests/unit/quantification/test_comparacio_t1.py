"""Mètriques agregades dels experiments de R3."""
import itertools
import math

import numpy as np
import pytest

from tools.synthetic import comparacio_greix_t1 as c


def test_comparacio_inclou_totes_les_variants_gmm2():
    opcions = {(cfg.get("abast", "muscul"), cfg.get("ancorar_greix", False),
                cfg.get("variancia_comuna", False))
               for _, cfg in c.CONFIGURACIONS if cfg["metode"] == "gmm2"}
    assert opcions == set(itertools.product(("muscul", "conjunt"), (True, False), (True, False)))


def test_errors_en_punts_i_cobertura():
    r = c._resum([-3, 4], [4], na=2, no_convergents=1)
    assert r["mae"] == 3.5 and r["rmse"] == pytest.approx(math.sqrt(12.5))
    assert r["max"] == r["sans_max"] == 4 and r["biaix"] == 0.5
    assert r["n"] == r["na"] == 2 and r["pct_na"] == 50 and r["no_convergents"] == 1


def test_cap_avaluable_no_es_error_zero():
    with np.errstate(all="raise"):
        r = c._resum([], [], na=3, no_convergents=2)
    assert r["pct_na"] == 100
    for clau in ("mae", "rmse", "biaix", "max", "sans_max"):
        assert math.isnan(r[clau]) and c._format(r[clau]) == "—"


def test_reproduccio_i_recompte():
    cfg = dict(metode="llindar", llindar=0.65)
    a = c.errors(cfg, dict(sigma_soroll=.05), [3, 4])
    b = c.errors(cfg, dict(sigma_soroll=.05), iter([3, 4]))
    assert a == b
    assert a["n"] == 32 and a["na"] == 0


def test_llavors_invalides():
    with pytest.raises(SystemExit) as exc:
        c.main(["--llavors", "0"])
    assert exc.value.code == 2
