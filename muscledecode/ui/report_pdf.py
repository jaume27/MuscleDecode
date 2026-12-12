"""Informe en PDF per al metge (JO-4): HTML a partir de la sessió i PDF fet **en memòria** amb Qt.

El text clínic és el de ``BuildReport`` (R4, cada frase enllaçada a un camp del fingerprint). Aquí
s'hi afegeix el que el metge necessita per llegir-lo d'una ullada, tot tret de la sessió (res
inventat): resum, imatge de referència amb contorns, taula de l'empremta, qualitat i traçabilitat.
Res s'escriu al disc: ``render_pdf`` retorna bytes, i desar-los és ``app.SaveFinalReport``.
"""
from __future__ import annotations

import html as _html
import re
from datetime import datetime
from typing import Mapping, Optional

import numpy as np

from muscledecode.ui.widgets.display import (
    GRAU_COLORS,
    PALETTE,
    auto_levels,
    fingerprint_rows,
    mask_slice,
    screen_slice,
)

IMATGE_URL = "img://tall_referencia"
_ESTATS = {"acceptada": "acceptades", "rebutjada": "rebutjades", "no_avaluable": "no avaluables",
           "proposada": "pendents", "corregida": "corregides (pendents de recàlcul)"}


def _e(x) -> str:
    return _html.escape(str(x), quote=True)


def reference_slice(session, key: str = "fusio_T1", masks_src=None) -> Optional[tuple[np.ndarray, int, str]]:
    """(RGB uint8, tall, clau) del tall amb més múscul del volum `key`, amb els contorns a sobre."""
    vol = session.derived.get(key) or session.volumes.get(key)
    if vol is None:
        keys = sorted(session.derived) + sorted(session.volumes)
        if not keys:
            return None
        key = keys[0]
        vol = session.derived.get(key) or session.volumes.get(key)
    data, aff = np.asarray(vol.data), np.asarray(vol.geometry.affine_ras, dtype=float)
    masks = {k: np.asarray(m.data, dtype=bool) for k, m in (session.masks if masks_src is None else masks_src).items()
             if np.asarray(m.data).shape == data.shape
             and np.allclose(np.asarray(m.geometry.affine_ras), aff, atol=1e-4)}
    if masks:
        area = sum(m.reshape(m.shape[0], -1).sum(axis=1) for m in masks.values())
        k = int(np.argmax(area))
    else:
        k = data.shape[0] // 2
    ss = screen_slice(data, aff, k)
    lo, hi = auto_levels(data)
    g = np.clip((np.nan_to_num(ss.image) - lo) / max(hi - lo, 1e-6), 0, 1)
    rgb = np.repeat((g * 255).astype(np.uint8)[..., None], 3, axis=2)
    for n, name in enumerate(sorted(masks)):
        m = mask_slice(masks[name], k, ss.flip_x, ss.flip_y)
        if not m.any():
            continue
        inner = m.copy()
        inner[1:-1, 1:-1] = m[1:-1, 1:-1] & m[:-2, 1:-1] & m[2:, 1:-1] & m[1:-1, :-2] & m[1:-1, 2:]
        rgb[m & ~inner] = PALETTE[n % len(PALETTE)][:3]
    # píxels quadrats en mm: s'estira si cal perquè la proporció física sigui la real
    py, px = ss.pixel_mm[1], ss.pixel_mm[0]
    if abs(py - px) > 1e-6:
        reps = max(1, int(round(py / px)))
        rgb = np.repeat(rgb, reps, axis=0)
    return np.ascontiguousarray(rgb), k, key


def _body_of(report_html: str) -> str:
    m = re.search(r"<body[^>]*>(.*)</body>", report_html, flags=re.S)
    body = m.group(1) if m else report_html
    return re.sub(r"<header>.*?</header>", "", body, flags=re.S)


def build_report_html(session, report_html: str, *, image: bool = True, versio: str = "",
                      ara: Optional[datetime] = None) -> str:
    """Document complet per al metge. `report_html` és l'HTML de ``BuildReport`` (format «html»)."""
    s = session
    ara = ara or datetime.now()
    pseud = s.study.id_pseudonim if s.study is not None else "—"
    r = s.resultat or {}
    estats: dict[str, int] = {}
    for f in s.findings.values():
        estats[f.estat] = estats.get(f.estat, 0) + 1
    files = fingerprint_rows(s.fingerprint)
    sha = ((s.fingerprint or {}).get("proveniencia", {}) or {}).get("config_sha256", "")
    parts = [
        "<html><head><meta charset='utf-8'><style>"
        "body{font-family:'Segoe UI',Arial,sans-serif;font-size:10pt;color:#16191c}"
        "h1{font-size:17pt;margin:0 0 2pt 0} h2{font-size:12.5pt;margin:12pt 0 4pt 0;color:#185FA5}"
        "table{border-collapse:collapse} td,th{border:1px solid #c9ced3;padding:3px 6px}"
        "th{background:#eef1f4;text-align:left} .meta{color:#5e666d} .peu{color:#5e666d;font-size:8.5pt}"
        "</style></head><body>",
        "<h1>Informe de RM muscular</h1>",
        f"<p class='meta'>Pacient: <b>{_e(pseud)}</b> &nbsp;·&nbsp; Generat: {ara:%d/%m/%Y %H:%M}"
        f" &nbsp;·&nbsp; Revisat per: {_e(s.usuari or '—')} &nbsp;·&nbsp; MuscleDecode {_e(versio)}</p>",
    ]
    if s.sintetic:
        parts.append("<table width='100%'><tr><td style='background:#FAEEDA;border:1px solid #BA7517;"
                     "color:#633806;padding:6px'><b>ESTUDI SINTÈTIC</b> — imatges i resultats d'un fantoma "
                     "generat per ordinador, per fer proves. No és un informe clínic.</td></tr></table>")
    parts += ["<h2>Resum</h2><table>",
              f"<tr><th>Resultat de l'anàlisi</th><td>{_e(r.get('estat', '—'))}"
              + (f" ({_e(r['pas'])}: {_e(r['motiu'])})" if r.get("pas") else "") + "</td></tr>",
              f"<tr><th>Sèries llegides</th><td>{len(s.volumes)}</td></tr>",
              f"<tr><th>Músculs a l'empremta</th><td>{len(files)}</td></tr>",
              "<tr><th>Troballes revisades</th><td>"
              + (", ".join(f"{n} {_ESTATS.get(k, k)}" for k, n in sorted(estats.items())) or "cap") + "</td></tr>",
              "</table>"]
    if image:
        parts.append(f"<h2>Imatge de referència</h2><p><img src='{IMATGE_URL}' width='420'></p>"
                     "<p class='meta'>Tall amb més superfície muscular, amb els contorns de cada múscul. "
                     "Convenció radiològica: la dreta del pacient és a l'esquerra de la imatge.</p>")
    if files:
        parts.append("<h2>Empremta muscular</h2><p class='meta'>Grau Mercuri-equivalent 0–5 i proporció de "
                     "l'àrea muscular amb senyal de greix en T1 (no és PDFF). n/a = no avaluable; — = sense dada.</p>"
                     "<table><tr><th>Estació</th><th>Múscul</th><th>Dreta (D)</th><th>Esquerra (E)</th></tr>")
        for row in files:
            cells = []
            for c in (row.d, row.e):
                if c.grau is not None and c.grau in GRAU_COLORS:
                    bg, fg = GRAU_COLORS[c.grau]
                    cells.append(f"<td align='center' style='background:{bg};color:{fg}'>{_e(c.text)}</td>")
                else:
                    cells.append(f"<td align='center'><i>{_e(c.text)}</i></td>")
            parts.append(f"<tr><td>{_e(row.estacio)}</td><td>{_e(row.muscul.replace('_', ' '))}</td>{''.join(cells)}</tr>")
        parts.append("</table>")
    parts.append("<h2>Informe</h2>" + _body_of(report_html))
    if s.qc is not None:
        parts.append("<h2>Qualitat de la imatge</h2><ul>")
        parts += [f"<li>{_e(k)}: {'sí' if v else 'no'}</li>" for k, v in s.qc.capacitats.items()]
        parts += [f"<li>{_e(i['tipus'])} ({_e(i['abast'])}): {_e(i['efecte'])}</li>" for i in s.qc.incidencies]
        parts.append("</ul>")
    parts.append("<h2>Traçabilitat</h2><ul>")
    parts += [f"<li>{_e(st['pas'])}: {_e(st['estat'])}</li>" for st in s.analisi if st.get("estat") != "en_curs"]
    parts.append(f"<li>Decisions del metge registrades a l'auditoria: "
                 f"{sum(1 for a in s.audit if a.accio == 'revisio')}</li>")
    if sha:
        parts.append(f"<li>Configuració (SHA-256): {_e(sha[:16])}…</li>")
    parts.append("</ul><p class='peu'>MuscleDecode · eina de recerca amb el metge al centre: cada troballa ha "
                 "estat revisada pel metge i cada frase de l'informe està enllaçada a una dada de l'empremta. "
                 "Document generat en memòria i desat només on ha triat el metge.</p></body></html>")
    return "".join(parts)


_DECISIONS = {"acceptada": "acceptada", "rebutjada": "rebutjada", "no_avaluable": "no avaluable"}


def build_compartments_html(session, *, image: bool = True, versio: str = "",
                            ara: Optional[datetime] = None) -> str:
    """JO-15 · Informe dels compartiments de cuixa revisats pel metge (via sense contorns per múscul).

    Només hi surten mesures C2 (JA-15) de la versió de contorns que el metge ha revisat. Una regió
    rebutjada o no avaluable no dona cap valor. Sense grau Mercuri ni empremta: són àrees, volum i
    proporció de greix T1 per compartiment, una proposta revisada, no una classificació.
    """
    from muscledecode.app.usecases.segment_thighs import ReviewCompartments
    from muscledecode.ui.widgets.compartment_panel import comparison_text, measure_text, region_label
    s, p = session, session.compartiments
    ara = ara or datetime.now()
    pseud = s.study.id_pseudonim if s.study is not None else "—"
    rv = ReviewCompartments(s)
    c2 = p.c2.c2 if p is not None and p.c2 is not None else None
    parts = [
        "<html><head><meta charset='utf-8'><style>"
        "body{font-family:'Segoe UI',Arial,sans-serif;font-size:10pt;color:#16191c}"
        "h1{font-size:17pt;margin:0 0 2pt 0} h2{font-size:12.5pt;margin:12pt 0 4pt 0;color:#185FA5}"
        "table{border-collapse:collapse} td,th{border:1px solid #c9ced3;padding:3px 6px}"
        "th{background:#eef1f4;text-align:left} .meta{color:#5e666d} .peu{color:#5e666d;font-size:8.5pt}"
        "</style></head><body>",
        "<h1>Informe de RM muscular · compartiments de cuixa</h1>",
        f"<p class='meta'>Pacient: <b>{_e(pseud)}</b> &nbsp;·&nbsp; Generat: {ara:%d/%m/%Y %H:%M}"
        f" &nbsp;·&nbsp; Revisat per: {_e(s.usuari or '—')} &nbsp;·&nbsp; MuscleDecode {_e(versio)}</p>",
    ]
    if s.sintetic:
        parts.append("<table width='100%'><tr><td style='background:#FAEEDA;border:1px solid #BA7517;"
                     "color:#633806;padding:6px'><b>ESTUDI SINTÈTIC</b> — imatges i resultats d'un fantoma "
                     "generat per ordinador, per fer proves. No és un informe clínic.</td></tr></table>")
    if p is None or c2 is None:
        parts.append("<p>No hi ha mesures de compartiments.</p></body></html>")
        return "".join(parts)
    parts.append("<h2>Resum</h2><table>"
                 f"<tr><th>Interval de cuixa</th><td>talls {p.first + 1}–{p.last + 1} ({_e(p.source)})</td></tr>"
                 f"<tr><th>Versió dels contorns</th><td>{p.versio}"
                 + (" (amb correccions del metge)" if p.versio > 1 else "") + "</td></tr>"
                 f"<tr><th>Talls amb omissions</th><td>{len(p.omissions)}</td></tr>"
                 f"<tr><th>Esquema de resultats</th><td>{_e(c2.versio_esquema)}"
                 + (" · PROVISIONAL" if getattr(c2, "provisional", False) else "") + "</td></tr></table>")
    if image:
        parts.append(f"<h2>Imatge de referència</h2><p><img src='{IMATGE_URL}' width='420'></p>"
                     "<p class='meta'>Tall amb més superfície dels compartiments, amb els contorns revisats. "
                     "Convenció radiològica: la dreta del pacient és a l'esquerra de la imatge.</p>")
    parts.append("<h2>Mesures per compartiment</h2><p class='meta'>n/a = no avaluable (amb el motiu). "
                 "Greix T1 = proporció de l'àrea amb senyal de greix en T1 (no és PDFF).</p><table><tr>"
                 "<th>Regió</th><th>Revisió</th><th>Cobertura</th><th>Àrea màx. (mm²)</th>"
                 "<th>Àrea mitjana (mm²)</th><th>Volum (cm³)</th><th>Greix T1 (%)</th></tr>")
    for rid in rv.regions():
        st = rv.status(rid)
        try:
            reg = c2.region(rid)
        except KeyError:
            reg = None
        if reg is None or st != "acceptada":
            vals = ["—"] * 4
            cob = "—"
        else:
            vals = [measure_text(reg.mesures.get(n), d) for n, d in
                    (("area_maxima", 1), ("area_mitjana", 1), ("volum_interval", 2), ("greix_t1", 1))]
            cob = f"{len(reg.talls_valids)}/{len(reg.talls_seleccionats)} talls"
        parts.append(f"<tr><td>{_e(region_label(rid))}</td><td>{_e(_DECISIONS.get(st, st))}</td>"
                     f"<td>{_e(cob)}</td>" + "".join(f"<td align='right'>{_e(v)}</td>" for v in vals) + "</tr>")
    parts.append("</table>")
    comps = []
    for rid in rv.regions():
        par = rid[:-1] + "E"
        if rid.endswith(".D") and rv.status(rid) == rv.status(par) == "acceptada":
            comps.append(f"<tr><td>{_e(region_label(rid).split(' · ')[0])}</td>"
                         f"<td>{_e(comparison_text(c2, rid))}</td></tr>")
    if comps:
        parts.append("<h2>Comparació dreta/esquerra</h2><table><tr><th>Compartiment</th>"
                     "<th>Diferència D/E</th></tr>" + "".join(comps) + "</table>")
    if s.qc is not None and s.qc.incidencies:
        parts.append("<h2>Qualitat de la imatge</h2><ul>")
        parts += [f"<li>{_e(i['tipus'])} ({_e(i['abast'])}): {_e(i['efecte'])}</li>" for i in s.qc.incidencies]
        parts.append("</ul>")
    if p.avisos:
        parts.append("<h2>Avisos de les mesures</h2><ul>" + "".join(f"<li>{_e(a)}</li>" for a in p.avisos) + "</ul>")
    n_corr = sum(1 for a in s.audit if a.accio == "correccio_contorn")
    n_dec = sum(1 for a in s.audit if a.accio == "decisio_compartiment")
    parts.append(f"<h2>Traçabilitat</h2><ul><li>Correccions de contorn: {n_corr}</li>"
                 f"<li>Decisions del metge registrades a l'auditoria: {n_dec}</li></ul>"
                 "<p class='peu'>MuscleDecode · eina de recerca. Contorns automàtics per compartiment revisats "
                 "pel metge: no són contorns de cada múscul ni un grau Mercuri. Document generat en memòria i "
                 "desat només on ha triat el metge.</p></body></html>")
    return "".join(parts)


def qimage_from_rgb(rgb: np.ndarray):
    from PySide6.QtGui import QImage

    a = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w, _ = a.shape
    return QImage(a.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


def make_document(html: str, image_rgb: Optional[np.ndarray] = None):
    """QTextDocument amb l'HTML i la imatge de referència com a recurs (també per a la vista prèvia)."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QTextDocument

    doc = QTextDocument()
    if image_rgb is not None:
        doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(IMATGE_URL), qimage_from_rgb(image_rgb))
    doc.setHtml(html)
    return doc


def render_pdf(html: str, image_rgb: Optional[np.ndarray] = None, title: str = "Informe de RM muscular") -> bytes:
    """PDF A4 en memòria (QBuffer): no toca el disc."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter

    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buf)
    writer.setTitle(title)
    writer.setCreator("MuscleDecode")
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                     QMarginsF(16, 14, 16, 14), QPageLayout.Unit.Millimeter))
    writer.setResolution(150)
    doc = make_document(html, image_rgb)
    doc.print_(writer)
    del writer                                  # tanca el PDF
    buf.close()
    return bytes(ba.data())


def pdf_for_session(session, report_html: str, versio: str = "") -> tuple[bytes, str]:
    """(bytes del PDF, html) a partir de la sessió i de l'HTML de ``BuildReport``."""
    ref = reference_slice(session)
    html = build_report_html(session, report_html, image=ref is not None, versio=versio)
    return render_pdf(html, ref[0] if ref else None), html
