from types import SimpleNamespace

import numpy as np

from muscledecode.model.validate_compartments import load_example
from muscledecode.processing.compartment_assessment import assess_po12
from muscledecode.processing.qc import QCCompartiments, QCReport, qc_compartiments

RIGHT = "cuixa.compartiment_anterior.D"
LEFT = "cuixa.compartiment_anterior.E"


def evaluate(qc):
    return {i.key: i for i in assess_po12(load_example("sis_regions"), qc).items}


def test_missing_reference_preserves_other_measures_and_slice_list():
    mask = np.ones((10, 2, 2), bool)
    fat = mask.copy()
    fat[[3, 7]] = False
    fused = SimpleNamespace(volume=SimpleNamespace(data=mask))
    qc = qc_compartiments(QCReport({}, [], {}, False), [], {}, fused,
                          {RIGHT: SimpleNamespace(data=mask)}, {"greix_subcutani": fat, "fons": mask})
    items = evaluate(qc)
    affected = items[RIGHT + ":greix_t1"]
    assert affected.valor is None and affected.efectes[0].talls == (3, 7)
    assert affected.motiu == "CAL_RECALCULAR"
    assert items[RIGHT + ":area_mitjana"].valor is not None
    assert items["bilateral.anterior:volum_interval"].valor is not None
    assert items["bilateral.anterior:greix_t1"].valor is None


def test_scopes_and_unknown():
    issues = [
        dict(tipus="mascara_buida", abast=RIGHT, abast_tipus="regio", detall={}),
        dict(tipus="talls_oblics", abast="femur.D", abast_tipus="costat", detall={}),
        dict(tipus="desconegut", abast="uid_ocult", abast_tipus="estacio", detall={"rang_talls": (5, 6)}),
        dict(tipus="buit_cobertura", abast="talls", abast_tipus="talls", detall={"rang_talls": (0, 2)}),
    ]
    items = evaluate(QCCompartiments(issues, False))
    assert items[RIGHT + ":volum_interval"].valor is None
    assert items[LEFT + ":volum_interval"].valor is not None
    left = items[LEFT + ":area_maxima"]
    assert len(left.efectes) == 1 and left.efectes[0].sense_regla
    assert left.efectes[0].efecte == "revisar"
    assert left.efectes[0].talls == (5, 6) and "uid_ocult" not in repr(left)
    assert len(items[RIGHT + ":area_maxima"].efectes) == 3


def test_global_orientation_and_gap():
    assert all(x.valor is None for x in evaluate(QCCompartiments([], True)).values())
    gap = dict(tipus="buit_cobertura", abast="talls", abast_tipus="talls", detall={"rang_talls": (5, 5)})
    items = evaluate(QCCompartiments([gap], False))
    assert items[RIGHT + ":volum_interval"].valor is None
    # El tall 5 ja s'ha exclòs del càlcul de l'àrea medial esquerra.
    assert items["cuixa.compartiment_medial.E:area_mitjana"].valor is not None
    assert items[LEFT + ":area_mitjana"].valor is None
