from dataclasses import replace
import pytest

from muscledecode.model.compartment_qc import Incident
from muscledecode.model.validate_compartments import load_example
from muscledecode.processing.fingerprint.compartment_qc import assess


def test_local():
    data = load_example("sis_regions")
    issue = Incident("sense_referencies", "cuixa.compartiment_anterior.D", "fons", tall=3)
    items = {x.key: x for x in assess(data, [issue]).items}
    fat = items[issue.abast + ":greix_t1"]
    assert fat.valor is None and fat.efectes[0].incident == issue
    assert fat.evidencia[0].volum == "n4_T1" and fat.evidencia[0].talls[0] == 3
    assert items[issue.abast + ":area_maxima"].valor is not None
    assert items["cuixa.compartiment_anterior.E:greix_t1"].valor is not None
    assert items["bilateral.anterior:greix_t1"].valor is None
    assert items["bilateral.anterior:volum_interval"].valor is not None


def test_unknown_missing_and_global():
    data = load_example("un_costat")
    unknown = Incident("pendent_po12", "D", "regla no definida")
    assert any(x.motiu == "QC_PER_REVISAR" for x in assess(data, [unknown]).items)
    error = Incident("error_orientacio", "global", "orientació")
    assert all(x.valor is None for x in assess(data, [error]).items)
    no_source = replace(data, proveniencia=replace(data.proveniencia, font_volum=None))
    assert all(x.valor is None for x in assess(no_source).items)
    with pytest.raises(ValueError):
        assess(data, [Incident("avis", "X", "error")])
