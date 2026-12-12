"""Graella de visors (1×1, 1×2, 2×2) amb un visor actiu i talls sincronitzats per posició física."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QWidget

from muscledecode.ui.widgets.display import LAYOUTS, sync_position
from muscledecode.ui.widgets.slice_viewer import EINES, SliceViewer

MAX_VISORS = 4


class ViewerGrid(QWidget):
    activeChanged = Signal(int)
    statusChanged = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.viewers = [SliceViewer() for _ in range(MAX_VISORS)]
        self.layout_name = "1×1"
        self.sync = True
        self.tool = "wl"
        self._active = 0
        self._syncing = False
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(4)
        for i, v in enumerate(self.viewers):
            v.activated.connect(lambda i=i: self.set_active(i))
            v.sliceChanged.connect(lambda k, i=i: self._on_slice(i, k))
            v.statusChanged.connect(lambda t, i=i: self._on_status(i, t))
        self.set_layout("1×1")
        self.set_active(0)

    # --- API ---------------------------------------------------------------------------------
    @property
    def active_index(self) -> int:
        return self._active

    @property
    def active(self) -> SliceViewer:
        return self.viewers[self._active]

    def visible_viewers(self) -> list[SliceViewer]:
        r, c = LAYOUTS[self.layout_name]
        return self.viewers[: r * c]

    def set_layout(self, name: str) -> None:
        if name not in LAYOUTS:
            raise ValueError(f"disposició desconeguda: {name}")
        self.layout_name = name
        rows, cols = LAYOUTS[name]
        n = rows * cols
        for v in self.viewers:
            self._grid.removeWidget(v)
            v.setVisible(False)
        for i in range(n):
            self._grid.addWidget(self.viewers[i], i // cols, i % cols)
            self.viewers[i].setVisible(True)
        self.set_active(self._active if self._active < n else 0)

    def set_active(self, i: int) -> None:
        self._active = int(i)
        for j, v in enumerate(self.viewers):
            v.set_active(j == self._active and len(self.visible_viewers()) > 1)
        self.activeChanged.emit(self._active)
        self.statusChanged.emit(self.active.status_text())

    def set_tool(self, tool: str) -> None:
        if tool not in EINES:
            raise ValueError(f"eina desconeguda: {tool}")
        self.tool = tool
        for v in self.viewers:
            v.set_tool(tool)

    def set_sync(self, on: bool) -> None:
        self.sync = bool(on)
        if not self.sync:
            for v in self.viewers:
                v.out_of_range = False
                v._update_corners()
        if self.sync and self.active.has_volume:
            self._on_slice(self._active, self.active.current_slice)

    def set_visible_masks(self, names) -> None:
        for v in self.viewers:
            v.set_visible_masks(names)

    def apply_preset(self, name: str) -> None:
        self.active.apply_preset(name)

    def reset_view(self) -> None:
        for v in self.visible_viewers():
            v.reset_view()

    def clear(self) -> None:
        for v in self.viewers:
            v.clear()

    # --- intern ------------------------------------------------------------------------------
    def _on_slice(self, i: int, k: int) -> None:
        if not self.sync or self._syncing:
            return
        src = self.viewers[i]
        if not src.has_volume:
            return
        self._syncing = True
        try:
            if src.out_of_range:                     # qui es mou és la referència
                src.out_of_range = False
                src._update_corners()
            for j, v in enumerate(self.visible_viewers()):
                if j != i and v.has_volume:
                    v.set_synced_slice(*sync_position(src.affine, src.shape, k, v.affine, v.shape))
        finally:
            self._syncing = False

    def _on_status(self, i: int, text: str) -> None:
        if i == self._active:
            self.statusChanged.emit(text)
