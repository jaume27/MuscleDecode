"""Mediana per tall amb referències incompletes al fantoma."""
import dataclasses

import numpy as np
import pytest

from muscledecode.processing.preproc import relative_intensity_t1
from tools.synthetic import make_phantom
from tools.synthetic.relativa import relativa_des_de_veritat


@pytest.mark.parametrize("clau", ["greix_subcutani", "fons"])
def test_referencia_parcial_i_tall_sense_cap_referencia_finita(clau):
    img, _, veritat = make_phantom(seed=1, shape=(3, 96, 208))
    refs = veritat["referencies"]
    data = img.data.copy()
    y, x = np.argwhere(refs[clau][0])[0]
    data[0, y, x] = np.nan
    data[1][refs[clau][1]] = np.nan
    data.flags.writeable = False
    entrada = dataclasses.replace(img, data=data)
    resultat = relativa_des_de_veritat(entrada, veritat)
    assert np.isnan(resultat.data[0]).sum() == 1
    assert np.isnan(resultat.data[0, y, x])
    assert np.isnan(resultat.data[1]).all()
    assert np.isfinite(resultat.data[2]).all()
    assert not resultat.data.flags.writeable
    np.testing.assert_allclose(resultat.data, relative_intensity_t1(entrada, refs).data, equal_nan=True)


def test_mediana_ignora_infinits_i_preserva_els_voxels_no_valids_com_nan():
    img, _, veritat = make_phantom(seed=1, shape=(2, 96, 208))
    data = img.data.copy()
    refs = veritat["referencies"]
    for clau, valor in (("fons", -np.inf), ("greix_subcutani", np.inf)):
        y, x = np.argwhere(refs[clau][0])[0]
        data[0, y, x] = valor
    data.flags.writeable = False
    resultat = relativa_des_de_veritat(dataclasses.replace(img, data=data), veritat)
    assert np.array_equal(np.isnan(resultat.data), ~np.isfinite(data))
    assert np.isfinite(resultat.data[1]).all()
