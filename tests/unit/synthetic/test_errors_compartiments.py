"""JA-16 · Veritat dels sectors i separació dels errors de càlcul i contorn."""
import numpy as np
import pytest

from tools.synthetic.errors_compartiments import ErrorRegio, errors_cas, resum, sectors_coneguts
from tools.synthetic.phantom import make_phantom


def test_sectors_exclusius_i_complets_inclouen_el_greix_intermuscular():
    img, _, v = make_phantom(seed=1, shape=(6, 128, 224), volum_parcial=False)
    m = sectors_coneguts(img, v)
    assert len(m) == 6
    refs = v["referencies"]
    env = refs["cos"] & ~refs["greix_subcutani"] & ~refs["femur"]
    np.testing.assert_array_equal(sum(mk.data.astype(int) for mk in m.values()), env)
    for rid, mk in m.items():
        assert mk.data.any() and (mk.data & refs["greix_intermuscular"]).any()
        assert rid == mk.muscle.id_regio
        x = np.where(mk.data)[2].mean() * img.geometry.affine_ras[0, 0] + img.geometry.affine_ras[0, 3]
        assert (x > 0) == rid.endswith(".D")


def test_biaix_eam_dispersio_i_absencia():
    files = [ErrorRegio(0, "D", "greix_t1", 1, -3), ErrorRegio(0, "E", "greix_t1", -1, 5)]
    assert resum(files, "greix_t1", "total") == dict(casos=1, regions=2, biaix=1, eam=3, desviacio=3)
    assert resum(files, "greix_t1", "calcul")["biaix"] == 0
    assert resum([], "greix_t1", "total") == dict(casos=0, regions=0, biaix=None, eam=None, desviacio=None)


def test_mateixa_llavor_i_mateixa_regio():
    files = errors_cas("base", 0)
    assert files == errors_cas("base", 0)
    assert len({(f.id_regio, f.mesura) for f in files}) == 18
    assert all(f.llavor == 0 and f.calcul == pytest.approx(0, abs=1e-10) for f in files)
    assert any(abs(f.contorn) > 0 for f in files)
