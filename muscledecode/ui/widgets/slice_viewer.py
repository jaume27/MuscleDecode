"""Visor de talls tipus Starviewer (pyqtgraph): imatge en mm, eines i text a les cantonades.

Eines (botó esquerre): «wl» finestra/nivell · «pan» desplaçar · «zoom» · «mesura» distància en mm.
Sempre, sigui quina sigui l'eina: roda = passar talls · Ctrl+roda = zoom · botó dret = finestra/nivell
· botó del mig = desplaçar. Tot es calcula a `widgets.display` (sense Qt); aquí només es pinta.
"""
from __future__ import annotations

from typing import Mapping, Optional

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QEvent, QObject, QRectF, Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QSlider, QVBoxLayout, QWidget

from muscledecode.ui.widgets.display import (
    PALETTE,
    WL_PRESETS,
    auto_levels,
    contour_overlay,
    _coma,
    corner_texts,
    distance_mm,
    drag_window_level,
    from_window_level,
    levels_from_preset,
    mask_slice,
    orientation_labels,
    screen_slice,
    to_window_level,
    heat_overlay,
    view_to_index,
)

EINES = ("wl", "pan", "zoom", "mesura", "contorn")
_COLOR_TEXT = "#e6e8ea"
_COLOR_ACTIU = "#378ADD"
_COLOR_MESURA = (250, 199, 117)


class _ViewBox(pg.ViewBox):
    """ViewBox que envia el ratolí al visor segons l'eina activa."""

    def __init__(self, owner: "SliceViewer") -> None:
        super().__init__(lockAspect=True, invertY=True, enableMenu=False)
        self._owner = owner

    def wheelEvent(self, ev, axis=None):  # noqa: N802 - API de Qt
        if ev.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._owner.zoom_by(1.15 if ev.delta() > 0 else 1 / 1.15)
        else:
            self._owner.step_slice(1 if ev.delta() > 0 else -1)
        ev.accept()

    def mouseClickEvent(self, ev):  # noqa: N802
        o = self._owner
        o.activated.emit()
        if o.tool == "contorn" and ev.button() == Qt.MouseButton.LeftButton:
            p = self.mapSceneToView(ev.scenePos())
            if ev.double():
                o.finish_contour()
            else:
                o.add_vertex(p.x(), p.y())
        elif o.tool == "contorn" and ev.button() == Qt.MouseButton.RightButton:
            o.finish_contour()
        ev.accept()

    def mouseDragEvent(self, ev, axis=None):  # noqa: N802
        o = self._owner
        if ev.isStart():
            o.activated.emit()
        btn = ev.button()
        eina = o.tool
        if btn == Qt.MouseButton.RightButton:
            eina = "wl"
        elif btn == Qt.MouseButton.MiddleButton:
            eina = "pan"
        if eina == "pan":
            if btn == Qt.MouseButton.LeftButton:
                super().mouseDragEvent(ev, axis)
            else:                                   # el ViewBox només desplaça amb l'esquerre
                d = self.mapSceneToView(ev.lastScenePos()) - self.mapSceneToView(ev.scenePos())
                self.translateBy(x=d.x(), y=d.y())
                ev.accept()
            return
        ev.accept()
        d = ev.screenPos() - ev.lastScreenPos()
        if eina == "wl":
            o.drag_wl(d.x(), d.y())
        elif eina == "zoom":
            o.zoom_by(1.01 ** (-d.y()))
        elif eina == "mesura":
            p0 = self.mapSceneToView(ev.buttonDownScenePos())
            p1 = self.mapSceneToView(ev.scenePos())
            o.measure((p0.x(), p0.y()), (p1.x(), p1.y()))


class _Resize(QObject):
    def __init__(self, cb) -> None:
        super().__init__()
        self._cb = cb

    def eventFilter(self, obj, ev):  # noqa: N802
        if ev.type() == QEvent.Type.Resize:
            self._cb()
        return False


def _overlay_label(parent: QWidget, align: Qt.AlignmentFlag, bold: bool = False) -> QLabel:
    lab = QLabel("", parent)
    lab.setAlignment(align)
    lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    lab.setStyleSheet(f"color: {_COLOR_TEXT}; background: transparent; font-size: 12px;"
                      + (" font-weight: 600; font-size: 14px;" if bold else ""))
    return lab


class SliceViewer(QFrame):
    sliceChanged = Signal(int)
    activated = Signal()
    statusChanged = Signal(str)
    measured = Signal(float)
    contourDrawn = Signal(object)        # JO-11: llista de vèrtexs (fila, columna) del tall actual

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._data: Optional[np.ndarray] = None
        self._affine: Optional[np.ndarray] = None
        self._title, self._pseudonim = "", ""
        self._masks: dict[str, np.ndarray] = {}
        self._visible: set[str] = set()
        self._heat: Optional[np.ndarray] = None            # heatmap (z, y, x) 0–1, NaN fora del múscul
        self._colors: dict[str, tuple[int, int, int, int]] = {}
        self._levels: tuple[float, float] = (0.0, 1.0)
        self._rang = 1.0
        self._pixel_mm: Optional[tuple[float, float]] = None
        self._zoom0: Optional[float] = None
        self.tool = "wl"
        self.out_of_range = False
        self.last_measure_mm: Optional[float] = None

        self.graphics = pg.GraphicsView(background="#0f1215")
        self.view = _ViewBox(self)
        self.graphics.setCentralItem(self.view)
        self.image = pg.ImageItem(axisOrder="row-major")
        self.overlay = pg.ImageItem(axisOrder="row-major")
        self.view.addItem(self.image)
        self.view.addItem(self.overlay)
        self._line = pg.PlotCurveItem(pen=pg.mkPen(_COLOR_MESURA, width=2))
        self._line_text = pg.TextItem("", color=_COLOR_MESURA, anchor=(0, 1))
        self._draft: list[tuple[float, float]] = []          # vèrtexs del contorn en curs (mm de la vista)
        self._draft_slice: Optional[int] = None
        self._draft_line = pg.PlotCurveItem(pen=pg.mkPen("#ffd54a", width=2))
        self.view.addItem(self._draft_line)
        self._draft_line.setZValue(11)
        for it in (self._line, self._line_text):
            it.setZValue(10)
            self.view.addItem(it)

        a = Qt.AlignmentFlag
        self.corners = {"sup_esq": _overlay_label(self.graphics, a.AlignLeft | a.AlignTop),
                        "sup_dreta": _overlay_label(self.graphics, a.AlignRight | a.AlignTop),
                        "inf_esq": _overlay_label(self.graphics, a.AlignLeft | a.AlignBottom),
                        "inf_dreta": _overlay_label(self.graphics, a.AlignRight | a.AlignBottom)}
        self.labels = {"esquerra": _overlay_label(self.graphics, a.AlignLeft | a.AlignVCenter, True),
                       "dreta": _overlay_label(self.graphics, a.AlignRight | a.AlignVCenter, True),
                       "dalt": _overlay_label(self.graphics, a.AlignHCenter | a.AlignTop, True),
                       "baix": _overlay_label(self.graphics, a.AlignHCenter | a.AlignBottom, True)}
        self._resize = _Resize(self._place_overlays)
        self.graphics.installEventFilter(self._resize)
        self.view.sigRangeChanged.connect(lambda *_: self._update_corners())

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setEnabled(False)
        self.slider.valueChanged.connect(self._render)
        self.info = QLabel("Vista buida: clica-la i tria una sèrie a l'esquerra")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        lay.addWidget(self.graphics, 1)
        lay.addWidget(self.slider)
        lay.addWidget(self.info)
        self.set_active(False)

    # --- API ---------------------------------------------------------------------------------
    @property
    def current_slice(self) -> int:
        return int(self.slider.value())

    @property
    def has_volume(self) -> bool:
        return self._data is not None

    @property
    def title(self) -> str:
        return self._title

    @property
    def shape(self):
        return None if self._data is None else self._data.shape

    @property
    def affine(self):
        return self._affine

    @property
    def zoom(self) -> float:
        """1,0 = vista inicial; 2,0 = el doble de gran."""
        if self._zoom0 is None:
            return 1.0
        w = self.view.viewRect().width()
        return float(self._zoom0 / w) if w > 0 else 1.0

    def window_level(self) -> tuple[float, float]:
        return to_window_level(*self._levels)

    @property
    def levels(self) -> tuple[float, float]:
        return self._levels

    def set_active(self, on: bool) -> None:
        color = _COLOR_ACTIU if on else "transparent"
        self.setStyleSheet(f"SliceViewer {{ border: 2px solid {color}; border-radius: 4px; }}")

    def set_tool(self, tool: str) -> None:
        if tool not in EINES:
            raise ValueError(f"eina desconeguda: {tool}")
        self.tool = tool
        cursors = {"wl": Qt.CursorShape.SizeAllCursor, "pan": Qt.CursorShape.OpenHandCursor,
                   "zoom": Qt.CursorShape.SizeVerCursor, "mesura": Qt.CursorShape.CrossCursor,
                   "contorn": Qt.CursorShape.CrossCursor}
        if tool != "contorn":
            self.cancel_contour()
        self.graphics.viewport().setCursor(cursors[tool])

    def clear(self) -> None:
        self._data = self._affine = None
        self._title = ""
        self._masks, self._visible, self._heat = {}, set(), None
        self._zoom0 = None
        self.image.clear()
        self.overlay.clear()
        self.clear_measure()
        self.cancel_contour()
        self.slider.setEnabled(False)
        for lab in list(self.labels.values()) + list(self.corners.values()):
            lab.setText("")
        self.info.setText("Vista buida: clica-la i tria una sèrie a l'esquerra")

    def set_volume(self, data: np.ndarray, affine: np.ndarray, title: str = "", pseudonim: str = "") -> None:
        # Els contorns del volum anterior poden tenir una altra graella.
        self._masks, self._visible, self._heat = {}, set(), None
        self._data, self._affine = np.asarray(data), np.asarray(affine, dtype=float)
        self._title, self._pseudonim = title, pseudonim
        nz = self._data.shape[0]
        for k, txt in orientation_labels(self._affine).items():
            self.labels[k].setText(txt)
        lo, hi = auto_levels(self._data)
        self._levels = (lo, hi)
        fin = self._data[np.isfinite(self._data)]
        self._rang = float(fin.max() - fin.min()) if fin.size else 1.0
        self.clear_measure()
        self.slider.blockSignals(True)
        self.slider.setRange(0, nz - 1)
        self.slider.setValue(nz // 2)
        self.slider.setEnabled(nz > 1)
        self.slider.blockSignals(False)
        self._render()
        self.reset_view(levels=False)

    def set_masks(self, masks: Mapping[str, np.ndarray]) -> None:
        """Màscares 3D a la mateixa graella que el volum (qui crida ho comprova)."""
        self._masks = {k: np.asarray(m, dtype=bool) for k, m in masks.items()}
        self._colors = {k: PALETTE[n % len(PALETTE)] for n, k in enumerate(sorted(self._masks))}
        self._visible = set(self._masks)
        self._render()

    def set_heatmap(self, heat: Optional[np.ndarray]) -> None:
        """Heatmap de greix (mateixa graella que el volum) o None per treure'l."""
        self._heat = None if heat is None else np.asarray(heat, dtype=np.float32)
        self._render()

    def set_visible_masks(self, names) -> None:
        self._visible = set(names) & set(self._masks)
        self._render()

    def set_slice(self, k: int) -> None:
        if self._data is not None:
            self.slider.setValue(int(np.clip(int(k), 0, self._data.shape[0] - 1)))

    def set_synced_slice(self, k: int, inside: bool) -> None:
        """Tall que arriba d'una altra vista sincronitzada; `inside=False` ho marca a la cantonada."""
        self.out_of_range = not inside
        if self._data is not None and int(k) == self.current_slice:
            self._update_corners()
        self.set_slice(k)

    def step_slice(self, d: int) -> None:
        self.set_slice(self.current_slice + int(d))

    def set_levels(self, lo: float, hi: float) -> None:
        self._levels = (float(lo), float(hi)) if hi > lo else (float(lo), float(lo) + 1e-6)
        self.image.setLevels(self._levels)
        self._update_corners()

    def apply_preset(self, name: str) -> None:
        if self._data is not None:
            self.set_levels(*levels_from_preset(self._data, name))

    def drag_wl(self, dx: float, dy: float) -> None:
        if self._data is None:
            return
        w, l = drag_window_level(*self.window_level(), dx, dy, self._rang)
        self.set_levels(*from_window_level(w, l))

    def zoom_by(self, factor: float) -> None:
        if self._data is not None and factor > 0:
            self.view.scaleBy((1.0 / factor, 1.0 / factor))

    def reset_view(self, levels: bool = True) -> None:
        """Botó «Vista inicial»: imatge sencera, zoom 1× i finestra/nivell automàtica."""
        if self._data is None:
            return
        self.view.autoRange(padding=0.02)
        self._zoom0 = self.view.viewRect().width()
        if levels:
            self.set_levels(*auto_levels(self._data))
        self._update_corners()

    def measure(self, p1, p2) -> float:
        """Distància en mm entre dos punts de la imatge (coordenades de la vista, ja en mm)."""
        mm = distance_mm(p1, p2)
        self._line.setData([p1[0], p2[0]], [p1[1], p2[1]])
        self._line_text.setText(f"{_coma(mm, 1)} mm")
        self._line_text.setPos(p2[0], p2[1])
        self.last_measure_mm = mm
        self.measured.emit(mm)
        self.statusChanged.emit(f"Distància: {_coma(mm, 1)} mm")
        return mm

    # --- JO-11 · dibuix de contorns ----------------------------------------------------------------
    def _screen(self):
        return screen_slice(self._data, self._affine, self.current_slice)

    def add_vertex(self, x_mm: float, y_mm: float) -> None:
        if self._data is None or self._pixel_mm is None:
            return
        if self._draft_slice is not None and self._draft_slice != self.current_slice:
            self._draft = []
        self._draft_slice = self.current_slice
        self._draft.append((float(x_mm), float(y_mm)))
        self._draw_draft()
        self.statusChanged.emit(f"Contorn: {len(self._draft)} punts · doble clic o botó dret per acabar")

    def _draw_draft(self, closed: bool = False) -> None:
        pts = self._draft + (self._draft[:1] if closed and self._draft else [])
        self._draft_line.setData([p[0] for p in pts], [p[1] for p in pts])

    def draft_indices(self) -> list[tuple[float, float]]:
        """Vèrtexs del contorn en curs en índexs ``(fila, columna)`` de ``data[tall]``."""
        if self._data is None or not self._draft:
            return []
        ss = self._screen()
        return [view_to_index(x, y, ss.image.shape, ss.pixel_mm, ss.flip_x, ss.flip_y) for x, y in self._draft]

    def finish_contour(self) -> None:
        pts = self.draft_indices()
        if len(pts) < 3:
            self.statusChanged.emit("Calen almenys 3 punts per tancar el contorn")
            return
        self._draw_draft(closed=True)
        self.contourDrawn.emit(pts)

    def cancel_contour(self) -> None:
        self._draft, self._draft_slice = [], None
        self._draft_line.setData([], [])

    @property
    def draft_slice(self) -> Optional[int]:
        return self._draft_slice

    def clear_measure(self) -> None:
        self._line.setData([], [])
        self._line_text.setText("")
        self.last_measure_mm = None

    def corner_text(self, key: str) -> str:
        return self.corners[key].text()

    def overlay_array(self) -> Optional[np.ndarray]:
        return self.overlay.image

    def image_array(self) -> Optional[np.ndarray]:
        return self.image.image

    def status_text(self) -> str:
        if self._data is None:
            return ""
        w, l = self.window_level()
        cap = f"{self._title} · " if self._title else ""
        return (f"{cap}tall {self.current_slice + 1}/{self._data.shape[0]} · W {w:.0f} L {l:.0f}"
                f" · zoom {_coma(self.zoom, 1)}×")

    # --- pintar ------------------------------------------------------------------------------
    def _place_overlays(self) -> None:
        r = self.graphics.rect()
        m, w, h = 6, r.width(), r.height()
        cw, ch = max(w // 2 - m, 10), 40
        self.corners["sup_esq"].setGeometry(m, m, cw, ch)
        self.corners["sup_dreta"].setGeometry(w - cw - m, m, cw, ch)
        self.corners["inf_esq"].setGeometry(m, h - ch - m, cw, ch)
        self.corners["inf_dreta"].setGeometry(w - cw - m, h - ch - m, cw, ch)
        self.labels["dalt"].setGeometry(w // 2 - 20, m + 18, 40, 20)
        self.labels["baix"].setGeometry(w // 2 - 20, h - m - 38, 40, 20)
        self.labels["esquerra"].setGeometry(m, h // 2 - 10, 24, 20)
        self.labels["dreta"].setGeometry(w - m - 24, h // 2 - 10, 24, 20)
        for lab in list(self.corners.values()) + list(self.labels.values()):
            lab.raise_()

    def _update_corners(self) -> None:
        if self._data is None:
            return
        w, l = self.window_level()
        txt = corner_texts(self._pseudonim, self._title, self.current_slice, self._data.shape[0], w, l,
                           self._pixel_mm, self.zoom, self.out_of_range)
        for k, v in txt.items():
            self.corners[k].setText(v)
        self.statusChanged.emit(self.status_text())

    def _render(self, *_):
        if self._data is None:
            return
        k = self.current_slice
        if self._draft and self._draft_slice != k:
            self.cancel_contour()
        ss = screen_slice(self._data, self._affine, k)
        img = np.nan_to_num(ss.image, nan=float(np.nanmin(ss.image)) if np.isfinite(ss.image).any() else 0.0)
        self.image.setImage(img, autoLevels=False, levels=self._levels)
        h, w = img.shape
        self._pixel_mm = (float(ss.pixel_mm[0]), float(ss.pixel_mm[1]))
        rect = QRectF(0, 0, w * ss.pixel_mm[0], h * ss.pixel_mm[1])
        self.image.setRect(rect)
        names = sorted(self._visible)
        heat = None
        if self._heat is not None and self._heat.shape == self._data.shape:
            heat = heat_overlay(mask_slice(self._heat, k, ss.flip_x, ss.flip_y))
        if names or heat is not None:
            ms = [mask_slice(self._masks[n], k, ss.flip_x, ss.flip_y) for n in names]
            ov = contour_overlay(ms, img.shape, [self._colors[n] for n in names])
            if heat is not None:                         # heatmap a sota i vores cian a sobre (el greix subcutani ja és blanc)
                edge = ov[..., 3] > 0
                ov = heat
                ov[edge] = (0, 230, 255, 255)
            self.overlay.setImage(ov, autoLevels=False)
            self.overlay.setRect(rect)
        else:
            self.overlay.clear()
        self.info.setText(f"{self._title}  ·  tall {k + 1}/{self._data.shape[0]}" if self._title
                          else f"tall {k + 1}/{self._data.shape[0]}")
        self._update_corners()
        self.sliceChanged.emit(k)


__all__ = ["EINES", "SliceViewer", "WL_PRESETS"]
