from dataclasses import replace
import pytest

from muscledecode.model.validate_compartments import load_example
from muscledecode.processing.fingerprint.compartment_qc import assess
from tools.eval.compartments import agreement


def test_known_error_and_absences():
    data = assess(load_example("sis_regions"))
    changed = replace(data, items=tuple(replace(x, valor=x.valor + 2)
                      if x.mesura == "greix_t1" and x.valor is not None else x for x in data.items))
    result = agreement([(changed, data), (None, data)], "greix_t1", "%")
    assert result["total"] == 12 and result["avaluables"] == 5
    assert result["exclusions"] == {"sense_referencia": 2, "sense_prediccio": 5}
    assert result["mae"] == pytest.approx(2) and result["unitat_error"] == "pp"
    assert agreement([(data, None)], "greix_t1", "%")["mae"] is None
    with pytest.raises(ValueError):
        agreement([(data, data)], "greix_t1", "mm2")
