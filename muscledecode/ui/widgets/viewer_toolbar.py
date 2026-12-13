"""Barra d'eines del visor: eines, preajustos de finestra/nivell, disposició i sincronització."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QToolBar, QWidget

from muscledecode.ui.widgets.display import LAYOUTS, WL_PRESETS

# (eina, text, drecera, ajuda)
EINES_UI = (
    ("wl", "Finestra/nivell", "W", "Arrossegar: horitzontal = contrast, vertical = brillantor"),
    ("pan", "Desplaçar", "P", "Arrossegar per moure la imatge"),
    ("zoom", "Zoom", "Z", "Arrossegar amunt/avall per ampliar o reduir (o Ctrl+roda)"),
    ("mesura", "Mesurar", "M", "Arrossegar entre dos punts: distància en mm"),
)


class ViewerToolbar(QToolBar):
    toolChanged = Signal(str)
    presetChosen = Signal(str)
    layoutChosen = Signal(str)
    syncChanged = Signal(bool)
    resetRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__("Eines del visor", parent)
        self.setMovable(False)
        self.tool_actions: dict[str, QAction] = {}
        group = QActionGroup(self)
        group.setExclusive(True)
        for eina, text, key, tip in EINES_UI:
            act = QAction(f"{text}", self)
            act.setCheckable(True)
            act.setShortcut(QKeySequence(key))
            act.setToolTip(f"{text} ({key}) — {tip}")
            act.triggered.connect(lambda _=False, e=eina: self.toolChanged.emit(e))
            group.addAction(act)
            self.addAction(act)
            self.tool_actions[eina] = act
        self.tool_actions["wl"].setChecked(True)
        self.reset_action = QAction("Vista inicial", self)
        self.reset_action.setShortcut(QKeySequence("R"))
        self.reset_action.setToolTip("Vista inicial (R): imatge sencera i finestra/nivell automàtica")
        self.reset_action.triggered.connect(self.resetRequested.emit)
        self.addAction(self.reset_action)

        self.options = QWidget(self)
        options = QHBoxLayout(self.options)
        options.setContentsMargins(0, 0, 6, 0)
        options.addWidget(QLabel("Finestra"))
        self.preset_combo = QComboBox()
        self.preset_combo.addItems(list(WL_PRESETS))
        self.preset_combo.setToolTip("Preajustos per percentils: a la RM la intensitat no té unitats fixes")
        self.preset_combo.activated.connect(lambda _i: self.presetChosen.emit(self.preset_combo.currentText()))
        options.addWidget(self.preset_combo)
        options.addSpacing(8)

        options.addWidget(QLabel("Vistes"))
        self.layout_combo = QComboBox()
        self.layout_combo.addItems(list(LAYOUTS))
        self.layout_combo.setToolTip("1×1, 1×2 o 2×2 (dreceres 1, 2 i 4)")
        self.layout_combo.currentTextChanged.connect(self.layoutChosen.emit)
        options.addWidget(self.layout_combo)
        self.layout_actions: dict[str, QAction] = {}
        for key, name in (("1", "1×1"), ("2", "1×2"), ("4", "2×2")):
            act = QAction(name, self)
            act.setShortcut(QKeySequence(key))
            act.triggered.connect(lambda _=False, n=name: self.layout_combo.setCurrentText(n))
            self.layout_actions[name] = act
        # dreceres sense botó: qui conté la barra les afegeix amb addActions (perquè no ocupin lloc)
        self.extra_actions: list[QAction] = list(self.layout_actions.values())
        self.sync_check = QCheckBox("Sincronitzar talls")
        self.sync_check.setChecked(True)
        self.sync_check.setToolTip("Les altres vistes van al tall de la mateixa posició física (mm)")
        self.sync_check.toggled.connect(self.syncChanged.emit)
        options.addWidget(self.sync_check)

    def set_tool(self, eina: str) -> None:
        self.tool_actions[eina].setChecked(True)
