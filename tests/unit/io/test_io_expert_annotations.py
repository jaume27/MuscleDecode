"""Graus experts per a la Ruta C (JO-6): lectura i validació amb dades sintètiques."""
from __future__ import annotations

import pytest

from muscledecode.io.sources.expert_annotations import (
    COLUMNES,
    llegeix_csv_graus,
    parse_graus_experts,
    regions_expertes,
)


def fila(rid="cuixa.semitendinos.D", valor="4", **over):
    f = {"id_regio": rid, "escala": "mercuri_intern_0_5", "valor": valor, "tall_index": "24",
         "x_mm": "-62.1", "y_mm": "-8.4", "z_mm": "-318"}
    f.update(over)
    return f


def test_valid_rows_become_traceable_grades():
    a = parse_graus_experts([fila(), fila("cuixa.gracil.D", "0", tall_index=12)])
    assert a.rebutjades == []
    assert [(g.id_regio, g.valor, g.tall_index, g.fila) for g in a.graus] == [
        ("cuixa.semitendinos.D", 4, 24, 1), ("cuixa.gracil.D", 0, 12, 2)]
    assert a.graus[0].coordenada_ras_mm == (-62.1, -8.4, -318.0)


@pytest.mark.parametrize("over, motiu", [
    ({"valor": ""}, "falten columnes: valor"),
    ({"tall_index": None}, "falten columnes: tall_index"),
    ({"id_regio": "cuixa.muscul_inventat.D"}, "múscul desconegut"),
    ({"id_regio": "cuixa.sartori.X"}, "format"),
    ({"escala": "fischer"}, "no admesa"),
    ({"valor": "7"}, "fora de l'escala"),
    ({"valor": "2.5"}, "no és un enter"),
    ({"valor": "n/a"}, "no avaluable"),
    ({"tall_index": "-1"}, "≥ 0"),
    ({"x_mm": "abc"}, "no és un número"),
    ({"z_mm": "nan"}, "finit"),
])
def test_incomplete_or_wrong_rows_are_rejected_with_a_reason(over, motiu):
    a = parse_graus_experts([fila(**over), fila("cuixa.gracil.E", "1")])
    assert len(a.graus) == 1 and a.graus[0].id_regio == "cuixa.gracil.E"   # la resta continua
    assert [r.fila for r in a.rebutjades] == [1] and motiu in a.rebutjades[0].motiu


def test_duplicates_and_non_table_rows_are_rejected():
    a = parse_graus_experts([fila(), fila(valor="3"), ["no", "és", "una", "taula"]])
    assert len(a.graus) == 1 and a.graus[0].valor == 4
    assert [(r.fila, r.motiu.split(" (")[0]) for r in a.rebutjades] == [
        (2, "duplicat de la fila 1"), (3, "la fila no és una taula de columnes")]


def test_csv_text_with_semicolons_and_decimal_commas():
    text = ";".join(COLUMNES) + "\n" + "cuixa.sartori.E;mercuri_intern_0_5;2;10;-5,5;3;-200\n"
    a = llegeix_csv_graus(text)
    assert a.rebutjades == [] and a.graus[0].coordenada_ras_mm == (-5.5, 3.0, -200.0)


def test_csv_rejects_ambiguous_columns_and_extra_values():
    with pytest.raises(ValueError, match="duplicades"):
        llegeix_csv_graus(",".join(COLUMNES) + ", valor\n")
    text = ",".join(COLUMNES) + "\n" + ",".join(fila().values()) + ",1\n"
    a = llegeix_csv_graus(text)
    assert not a.graus and "més valors" in a.rebutjades[0].motiu


def test_regions_carry_expert_grades_only():
    regs = regions_expertes(parse_graus_experts([fila(), fila("cuixa.gracil.D", "0")]).graus)
    assert [r.id_regio for r in regs] == ["cuixa.gracil.D", "cuixa.semitendinos.D"]
    st = regs[1]
    assert st.segmentacio is None and st.mesures == {} and st.escales == {}
    g = st.escales_expert["mercuri_intern_0_5"]
    assert g.valor == 4 and g.origen == "expert"
    assert st.evidencia_visual[0].tall_index == 24 and st.evidencia_visual[0].etiqueta_mascara is None
