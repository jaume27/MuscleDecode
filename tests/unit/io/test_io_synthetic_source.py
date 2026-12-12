"""`io.sources.synthetic`: estudi sintètic en memòria amb el mateix contracte que `read_study`."""
from __future__ import annotations

import numpy as np
import pytest

from muscledecode.io import StudyRef, SyntheticStudyRef, open_any, synthetic_ref
from muscledecode.io.sources.synthetic import read_synthetic


def test_synthetic_study_honours_the_read_study_contract():
    res = open_any(synthetic_ref(seed=3))
    assert res.study.id_pseudonim == "sintetic_03" and [s.series_uid for s in res.study.series] == ["serie_01", "serie_02"]
    for v in res.volumes.values():
        d = np.asarray(v.data)
        assert d.dtype == np.float32 and not d.flags.writeable and v.es_original
        assert np.all(np.diag(v.geometry.affine_ras)[:3] > 0)              # RAS+ canònica
        assert v.series.n_talls == d.shape[0] and v.series.gruix_tall_mm == 8.4
    s1, s2 = (res.volumes[u] for u in ("serie_01", "serie_02"))
    top = lambda v: (np.asarray(v.geometry.affine_ras) @ [0, 0, v.data.shape[0] - 1, 1])[2]   # noqa: E731
    assert top(s1) > top(s2)                                                # pelvis → peu
    assert len(res.anotacions) == 16 and all(m.font == "expert" for m in res.anotacions.values())


def test_overlap_and_gain_are_physical():
    res = read_synthetic(synthetic_ref(estacions=((0, 6, 1.0), (4, 6, 2.0))))
    a, b = (np.asarray(v.data) for v in res.volumes.values())
    # canònica: k=0 és el tall més inferior. Els 2 talls superiors de B són els 2 inferiors de A.
    np.testing.assert_allclose(b[-2:], 2.0 * a[:2], rtol=1e-6)


@pytest.mark.parametrize("est", [((0, 20, 1.0),), ((-1, 4, 1.0),), ((0, 4, 0.0),)])
def test_invalid_stations_are_refused(est):
    with pytest.raises(ValueError):
        read_synthetic(synthetic_ref(estacions=est))


def test_dispatch_by_reference_type(tmp_path):
    assert isinstance(synthetic_ref(), SyntheticStudyRef)
    from muscledecode.io import StudyReadError
    with pytest.raises(StudyReadError):
        open_any(StudyRef("x", tmp_path / "res"))
