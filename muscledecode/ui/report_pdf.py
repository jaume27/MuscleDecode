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
    body = re.sub(r"<header>.*?</header>", "", body, flags=re.S)
    # Noms de les mesures al text de lectura. Les xifres i el registre es conserven.
    return (body.replace("«csa_max»", "àrea transversal màxima")
                .replace("«focus_max_mm2»", "àrea del focus més gran")
                .replace("«n_focus»", "nombre de focus"))


_HEADER = """<html><head><meta charset="utf-8"><style>
body { font-family: 'Segoe UI', sans-serif; font-size: 13px; color: #172f49; }
h1 { font-size: 25px; margin: 0 0 8px; color: #102b46; }
h2 { font-size: 18px; margin: 17px 0 6px; color: #086e72; }
h3 { font-size: 15px; color: #1a4766; }
p { margin: 5px 0 9px; }
li { margin-bottom: 2px; }
table { border-collapse: collapse; }
td, th { border: 1px solid #d5e0e9; padding: 5px; font-size: 12px; }
th { background: #e6eff6; color: #173c59; text-align: left; }
.meta { color: #475f76; font-size: 12px; }
.peu { color: #52677c; font-size: 11px; }
.next { page-break-before: always; margin-top: 0; }
</style></head><body>"""


def build_report_html(session, report_html: str, *, image: bool = True, versio: str = "",
                      ara: Optional[datetime] = None, extra_html: str = "") -> str:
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
        _HEADER,
        "<h1>Informe de RM muscular</h1>",
        f"<p class='meta'>Pacient: <b>{_e(pseud)}</b> &nbsp;·&nbsp; Generat: {ara:%d/%m/%Y %H:%M}"
        f" &nbsp;·&nbsp; Revisat per: {_e(s.usuari or '—')} &nbsp;·&nbsp; MuscleDecode {_e(versio)}</p>",
    ]
    if s.sintetic:
        parts.append("<table width='100%'><tr><td style='background:#FAEEDA;border:1px solid #BA7517;"
                     "color:#633806;padding:6px'><b>ESTUDI SINTÈTIC</b> — imatges i resultats d'un fantoma "
                     "generat per ordinador, per fer proves. No és un informe clínic.</td></tr></table>")
    parts += ["<h2>Resum</h2><table width='100%'>",
              f"<tr><th>Resultat de l'anàlisi</th><td>{_e(r.get('estat', '—'))}"
              + (f" ({_e(r['pas'])}: {_e(r['motiu'])})" if r.get("pas") else "") + "</td></tr>",
              f"<tr><th>Sèries llegides</th><td>{len(s.volumes)}</td></tr>",
              f"<tr><th>Músculs a l'empremta</th><td>{len(files)}</td></tr>",
              "<tr><th>Troballes revisades</th><td>"
              + (", ".join(f"{n} {_ESTATS.get(k, k)}" for k, n in sorted(estats.items())) or "cap") + "</td></tr>",
              "</table>", extra_html]
    if image:
        parts.append(f"<h2>Imatge de referència</h2><p align='center'><img src='{IMATGE_URL}' width='380'></p>"
                     "<p class='meta'>Tall amb més superfície muscular, amb els contorns de cada múscul. "
                     "Convenció radiològica: la dreta del pacient és a l'esquerra de la imatge.</p>")
    if files:
        parts.append("<h2 class='next'>Empremta muscular</h2><p class='meta'>Grau Mercuri-equivalent 0–5 i proporció de "
                     "l'àrea muscular amb senyal de greix en T1 (no és PDFF). n/a = no avaluable; — = sense dada.</p>"
                     "<table width='100%'><tr><th>Estació</th><th>Múscul</th><th>Dreta (D)</th><th>Esquerra (E)</th></tr>")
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
        parts.append("<h2 class='next'>Qualitat de la imatge</h2><ul>")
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
                            ara: Optional[datetime] = None, extra_html: str = "") -> str:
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
        _HEADER,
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
    parts.append("<h2>Resum</h2><table width='100%'>"
                 f"<tr><th>Interval de cuixa</th><td>talls {p.first + 1}–{p.last + 1} ({_e(p.source)})</td></tr>"
                 f"<tr><th>Versió dels contorns</th><td>{p.versio}"
                 + (" (amb correccions del metge)" if p.versio > 1 else "") + "</td></tr>"
                 f"<tr><th>Talls amb omissions</th><td>{len(p.omissions)}</td></tr>"
                 f"<tr><th>Esquema de resultats</th><td>{_e(c2.versio_esquema)}"
                 + (" · PROVISIONAL" if getattr(c2, "provisional", False) else "") + "</td></tr></table>")
    parts.append("<h2>Mesures per compartiment</h2><p class='meta'>n/a = no avaluable (amb el motiu). "
                 "Greix T1 = proporció de l'àrea amb senyal de greix en T1 (no és PDFF).</p><table width='100%'><tr>"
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
        parts.append("<h2>Comparació dreta/esquerra</h2><table width='100%'><tr><th>Compartiment</th>"
                     "<th>Diferència D/E</th></tr>" + "".join(comps) + "</table>")
    if s.qc is not None and s.qc.incidencies:
        parts.append("<h2>Qualitat de la imatge</h2><ul>")
        parts += [f"<li>{_e(i['tipus'])} ({_e(i['abast'])}): {_e(i['efecte'])}</li>" for i in s.qc.incidencies]
        parts.append("</ul>")
    if p.avisos:
        parts.append("<h2>Avisos de les mesures</h2><ul>" + "".join(f"<li>{_e(a)}</li>" for a in p.avisos) + "</ul>")
    n_corr = sum(1 for a in s.audit if a.accio == "correccio_contorn")
    n_dec = sum(1 for a in s.audit if a.accio == "decisio_compartiment")
    parts.append(f"<p class='meta'><b>Traçabilitat</b> &nbsp;·&nbsp; {n_corr} correccions de contorn"
                 f" &nbsp;·&nbsp; {n_dec} decisions registrades a l’auditoria.</p>")
    parts.append(extra_html)
    if image:
        parts.append(f"<h2>Imatge de referència</h2><p align='center'><img src='{IMATGE_URL}' width='380'></p>"
                     "<p class='meta'>Tall amb més superfície dels compartiments, amb els contorns revisats. "
                     "Convenció radiològica: la dreta del pacient és a l'esquerra de la imatge.</p>")
    parts.append("<p class='peu'>Eina de recerca · Mesures de compartiments. "
                 "No equivalen a mesures musculars individuals ni a un grau Mercuri.</p></body></html>")
    return "".join(parts)


# --- Interfície simple: taula per múscul, heatmap i perfil a l'informe ----------------------------------
HEAT_URL = "img://heatmap"
PERFIL_URL = "img://perfil"


def _gray(data: np.ndarray, aff: np.ndarray, k: int):
    ss = screen_slice(data, aff, k)
    lo, hi = auto_levels(data)
    g = np.clip((np.nan_to_num(ss.image) - lo) / max(hi - lo, 1e-6), 0, 1)
    return ss, np.repeat((g * 255).astype(np.uint8)[..., None], 3, axis=2)


def _aspect(rgb: np.ndarray, ss) -> np.ndarray:
    py, px = ss.pixel_mm[1], ss.pixel_mm[0]
    if abs(py - px) > 1e-6:
        rgb = np.repeat(rgb, max(1, int(round(py / px))), axis=0)
    return np.ascontiguousarray(rgb)


def heat_slice_rgb(session) -> Optional[np.ndarray]:
    """Tall amb més múscul mesurat, amb el heatmap de greix a sobre (RGB uint8)."""
    from muscledecode.app.usecases.study_summary import mapa_greix, volum_base
    from muscledecode.ui.widgets.display import heat_rgb
    base, heat = volum_base(session), mapa_greix(session)
    if base is None or heat is None or heat.shape != base.data.shape:
        return None
    data, aff = np.asarray(base.data), np.asarray(base.geometry.affine_ras, dtype=float)
    k = int(np.argmax(np.isfinite(heat).reshape(heat.shape[0], -1).sum(axis=1)))
    ss, rgb = _gray(data, aff, k)
    h = mask_slice(heat, k, ss.flip_x, ss.flip_y)
    ok = np.isfinite(h)
    col = heat_rgb(h).astype(np.float32)
    rgb = rgb.astype(np.float32)
    rgb[ok] = 0.35 * rgb[ok] + 0.65 * col[ok]
    return _aspect(rgb.astype(np.uint8), ss)


def profile_rgb(talls, d, e, w: int = 900, h: int = 300) -> np.ndarray:
    """Gràfica del % de greix per tall (dreta blau, esquerra taronja), dibuixada en memòria."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen

    img = QImage(w, h, QImage.Format.Format_RGB888)
    img.fill(QColor("white"))
    qp = QPainter(img)
    qp.setRenderHint(QPainter.RenderHint.Antialiasing)
    font = QFont("Segoe UI")
    font.setPixelSize(14 if w >= 600 else 10)
    qp.setFont(font)
    l, r, t, b = 52, 16, 36, 40
    pw, ph = w - l - r, h - t - b
    x = np.asarray(talls, dtype=float) + 1
    x0, x1 = (x.min(), x.max()) if len(x) > 1 else (x[0] - 1, x[0] + 1)
    def px(xv, yv):
        return QPointF(l + (xv - x0) / max(x1 - x0, 1e-6) * pw, t + (1 - yv / 100.0) * ph)
    qp.setPen(QPen(QColor("#d5dade"), 1))
    for yv in (0, 25, 50, 75, 100):
        p = px(x0, yv)
        qp.drawLine(QPointF(l, p.y()), QPointF(l + pw, p.y()))
        qp.setPen(QColor("#5e666d"))
        qp.drawText(QRectF(0, p.y() - 8, l - 6, 16), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), f"{yv} %")
        qp.setPen(QPen(QColor("#d5dade"), 1))
    qp.setPen(QColor("#5e666d"))
    for xv in x[:: max(1, len(x) // 10)]:
        p = px(xv, 0)
        qp.drawText(QRectF(p.x() - 15, t + ph + 4, 30, 16), int(Qt.AlignmentFlag.AlignCenter), str(int(xv)))
    qp.drawText(QRectF(l, h - 18, pw, 16), int(Qt.AlignmentFlag.AlignCenter), "Tall (de dalt a baix de la cuixa)")
    for vals, color, nom, ly in ((d, "#2F7FD0", "Dreta", 0), (e, "#E08A1E", "Esquerra", 1)):
        pen = QPen(QColor(color), 2.8)
        if ly:
            pen.setStyle(Qt.PenStyle.DashLine)
        qp.setPen(pen)
        prev = last_slice = None
        for xv, yv in zip(x, np.asarray(vals, dtype=float)):
            if not np.isfinite(yv):
                prev = None
                continue
            p = px(xv, yv)
            if prev is not None and xv == last_slice + 1:
                qp.drawLine(prev, p)
            last_slice = xv
            qp.drawEllipse(p, 2.5, 2.5)
            prev = p
        xlegend = w - 208 + 95 * ly
        qp.drawLine(QPointF(xlegend, 14), QPointF(xlegend + 24, 14))
        qp.drawText(QPointF(xlegend + 30, 18), nom)
    qp.end()
    ptr = img.constBits()
    arr = np.frombuffer(ptr, dtype=np.uint8, count=img.sizeInBytes()).reshape(h, img.bytesPerLine())
    return arr[:, : w * 3].reshape(h, w, 3).copy()          # còpia: la memòria del QImage s'allibera


def study_images(session) -> dict[str, np.ndarray]:
    from muscledecode.app.usecases.study_summary import perfil_greix
    out = {}
    heat = heat_slice_rgb(session)
    if heat is not None:
        out[HEAT_URL] = heat
    perfil = perfil_greix(session)
    if perfil is not None:
        out[PERFIL_URL] = profile_rgb(*perfil)
    return out


def _c(x, unit="", dec=1) -> str:
    return "n/a" if x is None else f"{x:.{dec}f}".replace(".", ",") + unit


def study_section_html(session, images: Mapping[str, np.ndarray], *, table: bool = True) -> str:
    """Secció «Resultats per múscul» (taula D/E), heatmap i perfil de greix."""
    from muscledecode.app.usecases.study_summary import resum_estudi
    from muscledecode.ui.widgets.display import heat_rgb
    resum = resum_estudi(session)
    parts = []
    if table and resum.files:
        parts.append("<h2>Resultats per múscul</h2><p class='meta'>Greix = proporció de l'àrea del múscul amb "
                     "senyal de greix en T1 (%, no és PDFF). D − E en punts percentuals. Grau = Mercuri-equivalent "
                     "derivat (n/a si queda fora dels llindars calibrats).</p><table width='100%'><tr><th width='25%'>Múscul</th>"
                     "<th>Greix D</th><th>Greix E</th><th>D − E</th><th>Grau D</th><th>Grau E</th>"
                     "<th>Volum D (cm³)</th><th>Volum E (cm³)</th></tr>")
        for f in resum.files:
            if not f.trobat:                   # múscul esperat que el segmentador no ha trobat: es diu, sense dades
                parts.append(f"<tr><td><i>{_e(f.nom)}</i></td><td colspan='7' align='center'><i>no trobat "
                             f"({_e(f.d.motiu or 'sense contorn')})</i></td></tr>")
                continue
            cells = []
            for c in (f.d, f.e):
                if c.greix_pct is None:
                    cells.append("<td align='center'><i>n/a</i></td>")
                else:
                    r, g, b = (int(v) for v in heat_rgb(np.array([c.greix_pct / 100.0]))[0])
                    cells.append(f"<td align='right' style='background:rgb({(r + 510) // 3},{(g + 510) // 3},"
                                 f"{(b + 510) // 3})'>{_c(c.greix_pct, ' %')}</td>")
            dif = f.diferencia_pp
            difc = "—" if dif is None else (("+" if dif > 0 else "") + _c(dif))
            bold = dif is not None and abs(dif) >= 10
            parts.append(f"<tr><td>{_e(f.nom)}</td>{''.join(cells)}<td align='right'>"
                         + (f"<b>{difc}</b>" if bold else difc) + "</td>"
                         f"<td align='center'>{f.d.grau if f.d.grau is not None else 'n/a'}</td>"
                         f"<td align='center'>{f.e.grau if f.e.grau is not None else 'n/a'}</td>"
                         f"<td align='right'>{_c(f.d.volum_cm3)}</td><td align='right'>{_c(f.e.volum_cm3)}</td></tr>")
        parts.append("</table>")
        if resum.automatics:
            parts.append(f"<p>MuscleMap · {resum.bilaterals} músculs amb contorns bilaterals. "
                         "Contorns estimats automàticament.</p>")
        if resum.unilaterals:
            parts.append(f"<p><b>Falta contorn</b> · {_e(', '.join(resum.unilaterals))}</p>")
        md, me = resum.mitjana
        if md is not None and me is not None:
            parts.append(f"<p>Mitjana de greix: dreta <b>{_c(md, ' %')}</b>, esquerra <b>{_c(me, ' %')}</b>.</p>")
    if HEAT_URL in images:
        regio = "múscul" if table else "compartiment"
        parts.append(f"<h2 class='next'>Mapa de greix T1</h2><p align='center'><img src='{HEAT_URL}' width='380'></p>"
                     f"<p class='meta'>Probabilitat de greix de cada vòxel de {regio}, de 0 (blau) a 1 (vermell), "
                     "segons el model de mescla en T1. Convenció radiològica: la dreta del pacient és a l'esquerra de la imatge.</p>")
    if PERFIL_URL in images:
        parts.append(f"<h2>Greix al llarg de la cuixa</h2><p align='center'><img src='{PERFIL_URL}' width='520'></p>")
    return "".join(parts)


def qimage_from_rgb(rgb: np.ndarray):
    from PySide6.QtGui import QImage

    a = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w, _ = a.shape
    return QImage(a.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


def make_document(html: str, image_rgb: Optional[np.ndarray] = None, extra: Optional[Mapping[str, np.ndarray]] = None):
    """QTextDocument amb l'HTML i les imatges com a recursos (també per a la vista prèvia)."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QTextDocument

    doc = QTextDocument()
    if image_rgb is not None:
        doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(IMATGE_URL), qimage_from_rgb(image_rgb))
    for url, rgb in (extra or {}).items():
        doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(url), qimage_from_rgb(rgb))
    # Una adquisició quadrada o vertical ha de cabre també amb la llegenda.
    images = {**(extra or {}), IMATGE_URL: image_rgb}
    for url in (IMATGE_URL, HEAT_URL):
        rgb = images.get(url)
        if rgb is not None:
            width = min(380, round(216 * rgb.shape[1] / max(1, rgb.shape[0])))
            html = html.replace(f"src='{url}' width='380'", f"src='{url}' width='{width}'")
    doc.setHtml(html)
    return doc


def render_pdf(html: str, image_rgb: Optional[np.ndarray] = None, title: str = "Informe de RM muscular",
               extra: Optional[Mapping[str, np.ndarray]] = None) -> bytes:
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
    doc = make_document(html, image_rgb, extra)
    # Coordena la mida del text i la pàgina en píxels lògics, independentment de
    # l'escala del monitor. Deixa una franja per a capçalera i peu a cada pàgina.
    from PySide6.QtCore import QRectF, QSizeF, Qt
    from PySide6.QtGui import QColor, QFont, QPainter

    scale = writer.resolution() / 96.0
    width, height = writer.width() / scale, writer.height() / scale
    top, bottom = 46, 42
    body_h = height - top - bottom
    doc.setPageSize(QSizeF(width, body_h))
    count = doc.pageCount()
    with QPainter(writer) as painter:
        for i in range(count):
            if i:
                writer.newPage()
            painter.save()
            painter.scale(scale, scale)
            font = QFont("Segoe UI")
            font.setPixelSize(13)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor("#087d7c"))
            painter.drawText(QRectF(3, 0, width - 6, 25), Qt.AlignmentFlag.AlignLeft, "MuscleDecode")
            font.setPixelSize(11)
            font.setBold(False)
            painter.setFont(font)
            painter.setPen(QColor("#445e78"))
            tag = "ESTUDI SINTÈTIC" if "ESTUDI SINTÈTIC" in html else "EINA DE RECERCA"
            painter.drawText(QRectF(3, 2, width - 6, 25), Qt.AlignmentFlag.AlignRight, tag)
            footer = QRectF(3, height - 23, width - 6, 20)
            painter.drawText(footer, Qt.AlignmentFlag.AlignLeft, "RM muscular    /    Revisió de resultats")
            painter.drawText(footer, Qt.AlignmentFlag.AlignRight, f"{i + 1}   /   {count}")
            painter.setPen(QColor("#bdd3dd"))
            for y in (28, int(height - 33)):
                painter.drawLine(3, y, int(width - 3), y)
            painter.translate(0, top - i * body_h)
            area = QRectF(0, i * body_h, width, body_h)
            painter.setClipRect(area)
            doc.drawContents(painter, area)
            painter.restore()
    del writer                                  # tanca el PDF
    buf.close()
    return bytes(ba.data())


def pdf_for_session(session, report_html: str, versio: str = "") -> tuple[bytes, str]:
    """(bytes del PDF, html) a partir de la sessió i de l'HTML de ``BuildReport``."""
    ref = reference_slice(session)
    html = build_report_html(session, report_html, image=ref is not None, versio=versio)
    return render_pdf(html, ref[0] if ref else None), html
