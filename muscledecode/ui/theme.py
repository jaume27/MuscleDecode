"""Tema fosc del mockup (com Starviewer i la majoria de visors mèdics: la imatge destaca sobre fons fosc)."""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette

COLORS = {
    "fons": "#16191c", "panell": "#1e2226", "base": "#121417", "text": "#e6e8ea",
    "text_suau": "#9aa3ab", "accent": "#378ADD", "vora": "#2c3237",
}

_QSS = """
QToolBar { background: %(panell)s; border: 0; spacing: 4px; padding: 2px; }
QToolBar QToolButton { color: %(text)s; padding: 4px 8px; border-radius: 4px; }
QToolBar QToolButton:checked { background: %(accent)s; color: #ffffff; }
QToolBar QToolButton:hover:!checked { background: %(vora)s; }
QTabBar::tab { background: %(panell)s; color: %(text_suau)s; padding: 6px 14px; border: 0; }
QTabBar::tab:selected { color: %(text)s; border-bottom: 2px solid %(accent)s; }
QListWidget, QPlainTextEdit, QTableWidget { background: %(base)s; border: 1px solid %(vora)s; border-radius: 4px; }
QStatusBar { background: %(panell)s; color: %(text_suau)s; }
QSplitter::handle { background: %(vora)s; }
"""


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
    app.setPalette(dark_palette())
    app.setStyleSheet(_QSS % COLORS)
