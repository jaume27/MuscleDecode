"""Colors, tipografia i símbol de MuscleDecode per a la pantalla de revisió."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen, QPixmap, QPolygonF

COLORS = {
    "fons": "#0b1321", "panell": "#121f31", "base": "#0d1828", "text": "#eff6fc",
    "text_suau": "#a7bbcf", "accent": "#2068aa", "vora": "#273b51",
}

_QSS = """
QToolBar { background: %(panell)s; border: 0; spacing: 4px; padding: 2px; }
QToolBar QToolButton { color: %(text)s; padding: 4px 8px; border-radius: 4px; }
QToolBar QToolButton:checked { background: %(accent)s; color: #ffffff; }
QToolBar QToolButton:hover:!checked { background: %(vora)s; }
QTabBar::tab { background: %(panell)s; color: %(text_suau)s; padding: 6px 10px; border: 0; }
QTabBar::tab:selected { color: %(text)s; border-bottom: 2px solid #42dbcc; }
QListWidget, QPlainTextEdit, QTableWidget { background: %(base)s; border: 1px solid %(vora)s; border-radius: 5px; }
QStatusBar { background: %(panell)s; color: %(text_suau)s; }
QSplitter::handle { background: %(fons)s; }
QSplitter::handle:hover { background: #35536b; }
QPushButton, QComboBox, QLineEdit {
    background: #1b2e44; border: 1px solid #344d65; border-radius: 6px; padding: 5px 9px;
}
QLineEdit { background: %(base)s; padding: 7px 10px; }
QPushButton:hover, QComboBox:hover { background: #263f58; border-color: #53738e; }
QPushButton:pressed { background: #0c202f; }
QPushButton:disabled { background: #172639; color: #8499ad; border-color: #263a4d; }
QPushButton#primary {
    background: #4be0cc; color: #08232c; font-size: 14px; font-weight: 600;
    border-radius: 8px; border: 2px solid transparent; padding: 7px 20px;
}
QPushButton#primary:hover { background: #80f3de; }
QPushButton#primary:pressed { background: #25bfaf; }
QPushButton#primary:disabled { background: #273c50; color: #a7bbcf; }
QLineEdit:focus, QPushButton:focus, QPushButton#primary:focus { border-color: #abf4ee; }
QHeaderView::section { background: #1c3046; color: #c6d9e8; font-weight: 600; border: none; padding: 5px 3px; }
QTableWidget { gridline-color: #23394e; selection-background-color: #195461; selection-color: white; }
QTableWidget::item { padding: 2px 3px; }
QProgressBar { background: #22394f; border: none; border-radius: 4px; }
QProgressBar::chunk { background: #4be0cc; border-radius: 4px; }
QSlider::groove:horizontal { height: 4px; background: #32465c; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #43d5c6; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; background: #d3fcf4; margin: -5px 0; border-radius: 7px; }
QToolTip { color: #eff6fc; background: #183044; padding: 5px; border: 1px solid #476078; }
QFrame#panel { background: %(panell)s; border: 1px solid %(vora)s; border-radius: 12px; }
QLabel#eyebrow { color: #67e5d4; font-weight: 600; font-size: 11px; letter-spacing: 1.5px; }
QLabel#muted { color: %(text_suau)s; }
"""


def mark(size: int, *, tile: bool = False) -> QPixmap:
    """Tres seccions axials superposades. També es fa servir per a la icona de Windows."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(2)
    with QPainter(pm) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(size / 64, size / 64)
        if tile:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#0c2135"))
            p.drawRoundedRect(QRectF(0, 0, 64, 64), 14, 14)
        for y, color in [(20, "#347cb3"), (10, "#24c9c1"), (0, "#90f9e3")]:
            p.setPen(QPen(QColor(color), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                          Qt.PenJoinStyle.RoundJoin))
            p.setBrush(QColor("#0c2638"))
            p.drawPolygon(QPolygonF([QPointF(x, v + y) for x, v in [(7, 22), (32, 9), (57, 22), (32, 35)]]))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#76ead9"))
        for x in (20, 33):
            p.drawEllipse(QRectF(x, 18, 11, 8))
    return pm


def dark_palette() -> QPalette:
    c = {k: QColor(v) for k, v in COLORS.items()}
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, c["fons"])
    p.setColor(QPalette.ColorRole.WindowText, c["text"])
    p.setColor(QPalette.ColorRole.Base, c["base"])
    p.setColor(QPalette.ColorRole.AlternateBase, c["panell"])
    p.setColor(QPalette.ColorRole.Text, c["text"])
    p.setColor(QPalette.ColorRole.Button, c["panell"])
    p.setColor(QPalette.ColorRole.ButtonText, c["text"])
    p.setColor(QPalette.ColorRole.ToolTipBase, c["panell"])
    p.setColor(QPalette.ColorRole.ToolTipText, c["text"])
    p.setColor(QPalette.ColorRole.Highlight, c["accent"])
    p.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    p.setColor(QPalette.ColorRole.Mid, c["text_suau"])
    p.setColor(QPalette.ColorRole.PlaceholderText, c["text_suau"])
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor("#5e666d"))
    return p


def apply_dark_theme(app) -> None:
    """Estil Fusion amb paleta fosca; es crida un cop, des de `ui.main`."""
    app.setStyle("Fusion")
    font = QFont("Segoe UI")
    font.setPixelSize(13)
    app.setFont(font)
    app.setPalette(dark_palette())
    app.setStyleSheet(_QSS % COLORS)
