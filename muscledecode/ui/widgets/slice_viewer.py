"""Visor de talls (pyqtgraph): imatge en mm, finestra/nivell, contorns i lletres d'orientació."""
from __future__ import annotations

from typing import Mapping, Optional

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QSlider, QVBoxLayout, QWidget

from muscledecode.ui.widgets.display import (
    PALETTE,
    auto_levels,
    contour_overlay,
    mask_slice,
    orientation_labels,
    screen_slice,
)


class SliceViewer(QWidget):
    sliceChanged = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._data: Optional[np.ndarray] = None
        self._affine: Optional[np.ndarray] = None
        self._masks: dict[str, np.ndarray] = {}
        self._visible: set[str] = set()
        self._colors: dict[str, tuple[int, int, int, int]] = {}

        self.graphics = pg.GraphicsLayoutWidget()
        self.view = self.graphics.addViewBox(lockAspect=True, invertY=True, enableMenu=False)
        self.image = pg.ImageItem(axisOrder="row-major")
        self.overlay = pg.ImageItem(axisOrder="row-major")
        self.view.addItem(self.image)
        self.view.addItem(self.overlay)
        self.lut = pg.HistogramLUTItem(image=self.image)          # finestra/nivell
        self.graphics.addItem(self.lut)

        self.labels = {k: QLabel("") for k in ("esquerra", "dreta", "dalt", "baix")}
        for lab in self.labels.values():
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lab.setStyleSheet("font-weight: bold;")
        grid = QGridLayout()
        grid.addWidget(self.labels["dalt"], 0, 1)
        grid.addWidget(self.labels["esquerra"], 1, 0)
        grid.addWidget(self.graphics, 1, 1)
        grid.addWidget(self.labels["dreta"], 1, 2)
        grid.addWidget(self.labels["baix"], 2, 1)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setEnabled(False)
        self.slider.valueChanged.connect(self._render)
        self.info = QLabel("Cap volum")
        lay = QVBoxLayout(self)
        lay.addLayout(grid, 1)
        lay.addWidget(self.slider)
        lay.addWidget(self.info)

    # --- API ---------------------------------------------------------------------------------
    @property
    def current_slice(self) -> int:
        return int(self.slider.value())

    def clear(self) -> None:
        self._data = self._affine = None
        self._masks, self._visible = {}, set()
        self.image.clear()
        self.overlay.clear()
        self.slider.setEnabled(False)
        for lab in self.labels.values():
            lab.setText("")
        self.info.setText("Cap volum")

    def set_volume(self, data: np.ndarray, affine: np.ndarray, title: str = "") -> None:
        # Els contorns del volum anterior poden tenir una altra graella.
        self._masks, self._visible = {}, set()
        self._data, self._affine = np.asarray(data), np.asarray(affine, dtype=float)
        self._title = title
        nz = self._data.shape[0]
        for k, txt in orientation_labels(self._affine).items():
            self.labels[k].setText(txt)
        self.slider.blockSignals(True)
        self.slider.setRange(0, nz - 1)
        self.slider.setValue(nz // 2)
        self.slider.setEnabled(nz > 1)
        self.slider.blockSignals(False)
        self._render()
        lo, hi = auto_levels(self._data)
        self.lut.setLevels(lo, hi)
        self.view.autoRange()

    def set_masks(self, masks: Mapping[str, np.ndarray]) -> None:
        """Màscares 3D a la mateixa graella que el volum (qui crida ho comprova)."""
        self._masks = {k: np.asarray(m, dtype=bool) for k, m in masks.items()}
        self._colors = {k: PALETTE[n % len(PALETTE)] for n, k in enumerate(sorted(self._masks))}
        self._visible = set(self._masks)
        self._render()

    def set_visible_masks(self, names) -> None:
        self._visible = set(names) & set(self._masks)
        self._render()

    def set_slice(self, k: int) -> None:
        self.slider.setValue(int(k))

    def overlay_array(self) -> Optional[np.ndarray]:
        return self.overlay.image

    def image_array(self) -> Optional[np.ndarray]:
        return self.image.image

    # --- pintar ------------------------------------------------------------------------------
    def _render(self, *_):
        if self._data is None:
            return
        k = self.current_slice
        ss = screen_slice(self._data, self._affine, k)
        img = np.nan_to_num(ss.image, nan=float(np.nanmin(ss.image)) if np.isfinite(ss.image).any() else 0.0)
        levels = self.lut.getLevels() if self.image.image is not None else auto_levels(self._data)
        self.image.setImage(img, autoLevels=False, levels=levels)
        h, w = img.shape
        rect = QRectF(0, 0, w * ss.pixel_mm[0], h * ss.pixel_mm[1])
        self.image.setRect(rect)
        names = sorted(self._visible)
        if names:
            ms = [mask_slice(self._masks[n], k, ss.flip_x, ss.flip_y) for n in names]
            ov = contour_overlay(ms, img.shape, [self._colors[n] for n in names])
            self.overlay.setImage(ov, autoLevels=False)
            self.overlay.setRect(rect)
        else:
            self.overlay.clear()
        self.info.setText(f"{self._title}  ·  tall {k + 1}/{self._data.shape[0]}")
        self.sliceChanged.emit(k)
