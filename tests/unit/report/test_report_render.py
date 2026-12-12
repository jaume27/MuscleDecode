"""Tests de ``render_report``: formats provisionals en memòria i escapament HTML (D17)."""

from __future__ import annotations

import json
import re

import pytest

import r4_report_fixtures as rx

from muscledecode.domain.report import build_report, render_report


def _report(refs=None):
    fp = rx.fingerprint_b()
    if refs is not None:
        fp["referencies"] = refs
    sm = rx.reviewed(fp)
    return build_report(fp, sm.findings.values())


def test_text_i_html_son_bytes_utf8():
    r = _report()
    for fmt in ("text", "html"):
        out = render_report(r, fmt)
        assert isinstance(out, bytes)
        out.decode("utf-8")


def test_totes_les_frases_surten_al_text():
    r = _report()
    text = render_report(r).decode()
    for _, s in r.sentences():
        assert s.text in text


def test_html_enllaca_cada_frase_amb_el_seu_camp():
    r = _report()
    html = render_report(r, "html").decode()
    items = re.findall(r"<li ([^>]*)>", html)
    assert len(items) == len(r.sentences())
    for attrs, (_, s) in zip(items, r.sentences()):
        assert f'data-camp="{s.camp}"' in attrs
        if s.evidencia:
            ev = json.loads(re.search(r"data-evidencia='([^']*)'", attrs)[1].replace("&#39;", "'"))
            assert [e["tall_index"] for e in ev] == [e.tall_index for e in s.evidencia]


def test_html_escapa_el_text():
    r = _report(refs=[{"id": "li_2015", "cita": "<script>alert(1)</script> 2015"}])
    html = render_report(r, "html").decode()
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_format_desconegut():
    with pytest.raises(ValueError, match="format"):
        render_report(_report(), "pdf")
