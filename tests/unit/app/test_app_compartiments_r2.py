"""JO-11, JO-12 i JO-14 · Correcció, mesures C2 i revisió dels compartiments (només sintètics)."""
import numpy as np
import pytest

from muscledecode.app.events import EventBus
from muscledecode.app.session import Session
from muscledecode.app.usecases import OpenStudy, RunAnalysis
from muscledecode.app.usecases.segment_thighs import (CorrectThighContour, ReviewCompartments,
                                                      SegmentThighs)
from muscledecode.io import synthetic_ref
from muscledecode.processing.segmentation import SegmentationError
from muscledecode.processing.segmentation.edit import ContourEditError


@pytest.fixture(scope="module")
def base():
    s, b = Session(), EventBus()
    OpenStudy(s, b).execute(synthetic_ref(seed=7, sense_contorns=True))
    RunAnalysis(s, b).execute()
    assert s.compartiments is not None
    return s


@pytest.fixture
def s(base):
    SegmentThighs(base).execute(3, 8)
    base.usuari = "jt"
    return base


def _rid(p, costat="D"):
    return next(r for r in sorted(p.masks) if r.endswith("." + costat) and p.masks[r].data.any())


def test_c2_calculat_amb_sis_regions_i_versio(s):
    p = s.compartiments
    assert p.seg.interval == (3, 8) and p.versio == 1 and p.c2_error is None
    assert len(p.c2.c2.regions) == 6
    assert all(r.versio_contorns == 1 for r in p.c2.c2.regions)
    assert ReviewCompartments(s).pending() == sorted(p.masks)


def test_correccio_nomes_canvia_el_costat_i_tall_triats_i_desfer(s):
    p0 = s.compartiments
    rid = _rid(p0, "D")
    k = next(k for k in range(3, 9) if p0.masks[rid].data[k].any())
    ys, xs = np.nonzero(p0.masks[rid].data[k])
    cy, cx = float(ys.mean()), float(xs.mean())
    pol = [(cy - 1, cx - 1), (cy - 1, cx + 1), (cy + 1, cx + 1), (cy + 1, cx - 1)]
    corr = CorrectThighContour(s).execute(rid, k, pol)
    assert corr.acceptada, corr.solapaments
    p1 = s.compartiments
    assert p1.versio == 2 and p1.c2.c2.region(rid).versio_contorns == 2
    for other, m in p0.masks.items():
        if other != rid:
            assert np.array_equal(m.data, p1.masks[other].data)
    diff = p0.masks[rid].data != p1.masks[rid].data
    assert diff[k].any() and not np.delete(diff, k, axis=0).any()
    assert p0.masks[rid].data.flags.writeable is False                   # l'original no canvia
    assert CorrectThighContour(s).undo() is p0 and s.compartiments.versio == 1


def test_solapament_rebutjat_conserva_les_dades(s):
    p0 = s.compartiments
    rid = _rid(p0, "D")
    altre = next(r for r in sorted(p0.masks) if r != rid and r.endswith(".D") and p0.masks[r].data.any())
    k = next(k for k in range(3, 9) if p0.masks[altre].data[k].any())
    ys, xs = np.nonzero(p0.masks[altre].data[k])
    pol = [(ys.min(), xs.min()), (ys.min(), xs.max()), (ys.max(), xs.max()), (ys.max(), xs.min())]
    corr = CorrectThighContour(s).execute(rid, k, pol)
    assert not corr.acceptada and corr.motiu == "SOLAPAMENT" and altre in corr.solapaments
    assert s.compartiments is p0 and not CorrectThighContour(s).can_undo()


def test_esborrar_i_tall_fora_interval(s):
    p0 = s.compartiments
    rid = _rid(p0, "E")
    k = next(k for k in range(3, 9) if p0.masks[rid].data[k].any())
    assert CorrectThighContour(s).execute(rid, k, np.zeros((0, 2))).acceptada
    assert not s.compartiments.masks[rid].data[k].any()
    with pytest.raises(ContourEditError, match="TALL_FORA_INTERVAL"):
        CorrectThighContour(s).execute(rid, 0, [(1, 1), (1, 3), (3, 3)])


def test_decisio_antiga_no_aprova_una_versio_nova(s):
    rv = ReviewCompartments(s)
    regs = rv.regions()
    rv.decide(regs, "acceptada")
    assert rv.complete() and not rv.pending()
    rid = _rid(s.compartiments, "D")
    k = next(k for k in range(3, 9) if s.compartiments.masks[rid].data[k].any())
    corr = CorrectThighContour(s).execute(rid, k, np.zeros((0, 2)))
    afectades = set().union(*corr.dependencies.values()) & set(regs)
    pend = rv.pending()
    assert rid in pend and set(pend) == afectades and not rv.complete()   # la resta continua decidida
    assert any(e.accio == "decisio_invalidada" for e in s.audit)
    rv.reopen([regs[0]])
    assert regs[0] in rv.pending()


def test_usuari_absent_o_invalid(s):
    rv = ReviewCompartments(s)
    for u in (None, "nom amb espais"):
        s.usuari = u
        with pytest.raises(ValueError):
            rv.decide(rv.regions()[:1], "acceptada")
    assert len(rv.pending()) == 6


def test_resposta_antiga_es_descarta(s):
    import muscledecode.app.usecases.segment_thighs as st
    rid = _rid(s.compartiments, "D")
    orig = st._mesura

    def tard(sess, vol, seg):
        out = orig(sess, vol, seg)
        sess.compartiments_rev += 1                   # p. ex. s'ha tancat o reanalitzat mentrestant
        return out
    st._mesura = tard
    try:
        with pytest.raises(SegmentationError, match="RESULTAT_ANTIC"):
            CorrectThighContour(s).execute(rid, 5, np.zeros((0, 2)))
    finally:
        st._mesura = orig
    assert s.compartiments.versio == 1
