"""Interactive CS2 Radar Map Picker and Pin Viewer widgets."""
import math
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from storage.lineups import MAPS, normalize_map_pin

UTILITY_COLORS = {
    "smoke": "#38bdf8",
    "flash": "#eab308",
    "molotov": "#f97316",
    "he": "#22c55e",
}
SIDE_DOT_COLORS = {
    "t": "#f59e0b",
    "ct": "#60a5fa",
}
UTILITY_SHORT = {
    "smoke": "S",
    "flash": "F",
    "molotov": "M",
    "he": "HE",
}


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


def radar_image_path(map_name: str) -> Path:
    key = map_name.removeprefix("de_").strip().lower()
    return resource_path(f"assets/{key}.webp")


DIALOG_STYLESHEET = """
QDialog, QWidget {
    background-color: #18181b;
    color: #f4f4f5;
    font-family: 'Segoe UI';
    font-size: 13px;
}
QComboBox {
    background-color: #27272a;
    color: #f4f4f5;
    border: 1px solid #3f3f46;
    border-radius: 6px;
    padding: 5px 8px;
}
QComboBox QAbstractItemView {
    background-color: #18181b;
    color: #f4f4f5;
    border: 1px solid #3f3f46;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
    outline: 0;
}
QComboBox QAbstractItemView::item {
    min-height: 26px;
    padding: 4px 8px;
}
QComboBox QAbstractItemView::item:hover {
    background-color: #3f3f46;
    color: #ffffff;
}
QPushButton {
    background-color: #27272a;
    color: #f4f4f5;
    border: 1px solid #3f3f46;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #3f3f46;
}
QPushButton#primary {
    background-color: #2563eb;
    border-color: #2563eb;
    color: #ffffff;
}
QPushButton#primary:hover {
    background-color: #1d4ed8;
}
"""


class RadarCanvas(QWidget):
    """Renders a CS2 radar image with normalized (0..1) interactive utility pins."""

    pin_picked = Signal(float, float)
    lineup_clicked = Signal(dict)
    empty_clicked = Signal()

    PIN_RADIUS = 8.5

    def __init__(self, map_name: str = "de_mirage", picker_mode: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.map_name = map_name
        self.picker_mode = picker_mode
        self._radar = QPixmap()
        self._image_rect = QRectF()
        self._picker_pin: dict[str, float] | None = None
        self._picker_utility = "smoke"
        self._picker_side = "t"
        self._records: list[dict[str, Any]] = []
        self._selected_file: str | None = None
        self._hovered_file: str | None = None
        self.setMinimumSize(460, 460)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor if picker_mode else Qt.CursorShape.PointingHandCursor)
        self.set_map(map_name)

    def set_map(self, map_name: str) -> None:
        self.map_name = map_name
        path = radar_image_path(map_name)
        self._radar = QPixmap(str(path)) if path.is_file() else QPixmap()
        self.update()

    def set_picker_pin(self, pin: dict[str, float] | None, utility: str = "smoke", side: str = "t") -> None:
        self._picker_pin = normalize_map_pin(pin)
        self._picker_utility = str(utility or "smoke").lower()
        self._picker_side = str(side or "t").lower()
        self.update()

    def set_records(self, records: list[dict[str, Any]], selected_file: str | None = None) -> None:
        self._records = [r for r in records if normalize_map_pin(r.get("map_pin")) is not None]
        self._selected_file = selected_file
        self.update()

    def _compute_image_rect(self) -> QRectF:
        if self._radar.isNull():
            return QRectF(self.rect())
        w, h = self.width(), self.height()
        rw, rh = self._radar.width(), self._radar.height()
        if rw <= 0 or rh <= 0:
            return QRectF(self.rect())
        scale = min(w / rw, h / rh)
        dw, dh = rw * scale, rh * scale
        return QRectF((w - dw) / 2.0, (h - dh) / 2.0, dw, dh)

    def _pin_to_widget(self, pin: dict[str, float]) -> QPointF:
        r = self._image_rect
        return QPointF(r.left() + pin["x"] * r.width(), r.top() + pin["y"] * r.height())

    def _draw_pin(
        self,
        painter: QPainter,
        pt: QPointF,
        utility: str,
        side: str,
        highlighted: bool = False,
    ) -> None:
        rad = self.PIN_RADIUS + (2.0 if highlighted else 0.0)
        fill_color = QColor(UTILITY_COLORS.get(utility, "#94a3b8"))
        side_color = QColor(SIDE_DOT_COLORS.get(side, "#a1a1aa"))

        # Soft drop shadow
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 150))
        painter.drawEllipse(QPointF(pt.x(), pt.y() + 1.2), rad + 1.8, rad + 1.8)

        # Crisp white selection/hover ring when highlighted
        if highlighted:
            painter.setPen(QPen(QColor("#ffffff"), 2.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(pt, rad + 2.2, rad + 2.2)

        # Solid colored circle with dark high-contrast border
        painter.setPen(QPen(QColor("#09090b"), 1.8))
        painter.setBrush(fill_color)
        painter.drawEllipse(pt, rad, rad)

        # Crisp short utility letter inside the circle
        text = UTILITY_SHORT.get(utility, "?")
        font_pt = 6 if len(text) > 1 else 7
        painter.setPen(QColor("#09090b"))
        painter.setFont(QFont("Segoe UI", font_pt, QFont.Weight.Bold))
        painter.drawText(
            QRectF(pt.x() - rad, pt.y() - rad, rad * 2, rad * 2),
            Qt.AlignmentFlag.AlignCenter,
            text,
        )

        # Subtle T/CT indicator dot at bottom-right edge
        dot_r = 2.8
        dot_pt = QPointF(pt.x() + rad * 0.72, pt.y() + rad * 0.72)
        painter.setPen(QPen(QColor("#09090b"), 1.0))
        painter.setBrush(side_color)
        painter.drawEllipse(dot_pt, dot_r, dot_r)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#111114"))

        self._image_rect = self._compute_image_rect()
        if self._radar.isNull():
            painter.setPen(QColor("#a1a1aa"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                f"Radar image not found:\n{radar_image_path(self.map_name).name}",
            )
            return

        painter.drawPixmap(self._image_rect.toRect(), self._radar)

        if self.picker_mode:
            if self._picker_pin is not None:
                self._draw_pin(
                    painter,
                    self._pin_to_widget(self._picker_pin),
                    self._picker_utility,
                    self._picker_side,
                    highlighted=True,
                )
        else:
            for rec in self._records:
                pin = normalize_map_pin(rec.get("map_pin"))
                if pin is None:
                    continue
                is_active = rec.get("_file") in {self._selected_file, self._hovered_file} and rec.get("_file") is not None
                self._draw_pin(
                    painter,
                    self._pin_to_widget(pin),
                    str(rec.get("utility_type") or "").lower(),
                    str(rec.get("side") or "").lower(),
                    highlighted=is_active,
                )

    def _hit_test(self, pos: QPointF) -> dict[str, Any] | None:
        best: dict[str, Any] | None = None
        best_dist = self.PIN_RADIUS + 6.0
        for rec in self._records:
            pin = normalize_map_pin(rec.get("map_pin"))
            if pin is None:
                continue
            pt = self._pin_to_widget(pin)
            dist = math.hypot(pos.x() - pt.x(), pos.y() - pt.y())
            if dist <= best_dist:
                best_dist = dist
                best = rec
        return best

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self.picker_mode:
            hit = self._hit_test(event.position())
            new_hover = hit.get("_file") if hit is not None else None
            if new_hover != self._hovered_file:
                self._hovered_file = new_hover
                self.update()
            if hit is not None:
                tip = f"{hit.get('name', 'Unnamed')} ({str(hit.get('side', '')).upper()} · {str(hit.get('utility_type', '')).upper()})"
                QToolTip.showText(event.globalPosition().toPoint(), tip, self)
            else:
                QToolTip.hideText()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        if self.picker_mode:
            r = self._image_rect
            if r.width() > 0 and r.height() > 0 and r.contains(pos):
                nx = max(0.0, min(1.0, (pos.x() - r.left()) / r.width()))
                ny = max(0.0, min(1.0, (pos.y() - r.top()) / r.height()))
                self._picker_pin = {"x": round(nx, 5), "y": round(ny, 5)}
                self.pin_picked.emit(self._picker_pin["x"], self._picker_pin["y"])
                self.update()
        else:
            hit = self._hit_test(pos)
            if hit is not None:
                self._selected_file = hit.get("_file")
                self.lineup_clicked.emit(hit)
                self.update()
            else:
                self._selected_file = None
                self.empty_clicked.emit()
                self.update()


class RadarPickerDialog(QDialog):
    """Modal dialog for placing or clearing a normalized map pin on a CS2 radar."""

    def __init__(
        self,
        map_name: str,
        utility: str = "smoke",
        side: str = "t",
        pin: dict[str, float] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.selected_pin: dict[str, float] | None = normalize_map_pin(pin)
        self.setWindowTitle(f"Pick Pin on Map — {map_name}")
        self.setWindowIcon(QIcon(str(resource_path("assets/icon.ico"))))
        self.setStyleSheet(DIALOG_STYLESHEET)
        self.resize(560, 620)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        self.info_label = QLabel("")
        self.info_label.setStyleSheet("color: #d4d4d8; font-weight: 600;")
        layout.addWidget(self.info_label)

        self.canvas = RadarCanvas(map_name=map_name, picker_mode=True, parent=self)
        self.canvas.set_picker_pin(self.selected_pin, utility=utility, side=side)
        self.canvas.pin_picked.connect(self._on_pin_picked)
        layout.addWidget(self.canvas, 1)

        btn_row = QHBoxLayout()
        clear_btn = QPushButton("Clear Pin")
        clear_btn.clicked.connect(self._clear_pin)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Pin")
        save_btn.setObjectName("primary")
        save_btn.clicked.connect(self.accept)
        btn_row.addWidget(clear_btn)
        btn_row.addStretch()
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

        self._update_info()

    def _on_pin_picked(self, x: float, y: float) -> None:
        self.selected_pin = {"x": round(x, 5), "y": round(y, 5)}
        self._update_info()

    def _clear_pin(self) -> None:
        self.selected_pin = None
        self.canvas.set_picker_pin(None)
        self._update_info()

    def _update_info(self) -> None:
        if self.selected_pin:
            self.info_label.setText(
                f"Pin set at ({self.selected_pin['x']:.3f}, {self.selected_pin['y']:.3f}) — click anywhere on radar to move"
            )
        else:
            self.info_label.setText("Click on the radar to place a pin (optional).")


class RadarViewerDialog(QDialog):
    """Interactive radar map viewer showing all pinned lineups for a map."""

    lineup_selected = Signal(dict)

    def __init__(self, map_name: str, records: list[dict[str, Any]], parent=None) -> None:
        super().__init__(parent)
        self._all_records = records
        self.setWindowTitle("Interactive Radar Map")
        self.setWindowIcon(QIcon(str(resource_path("assets/icon.ico"))))
        self.setStyleSheet(DIALOG_STYLESHEET)
        self.resize(620, 680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        top = QHBoxLayout()
        top.addWidget(QLabel("Map:"))
        self.map_combo = QComboBox()
        self.map_combo.addItems(list(MAPS))
        if map_name in MAPS:
            self.map_combo.setCurrentText(map_name)
        self.map_combo.currentTextChanged.connect(self._refresh_pins)
        top.addWidget(self.map_combo)
        top.addStretch()
        self.count_label = QLabel("")
        self.count_label.setStyleSheet("color: #a1a1aa; font-size: 12px;")
        top.addWidget(self.count_label)
        layout.addLayout(top)

        self.canvas = RadarCanvas(map_name=self.map_combo.currentText(), picker_mode=False, parent=self)
        self.canvas.lineup_clicked.connect(self._on_lineup_clicked)
        self.canvas.empty_clicked.connect(self._on_empty_clicked)
        layout.addWidget(self.canvas, 1)

        bottom = QHBoxLayout()
        self.status_label = QLabel("Click a pin to open that lineup.")
        self.status_label.setStyleSheet("color: #a1a1aa; font-size: 12px;")
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        bottom.addWidget(self.status_label, 1)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

        self._refresh_pins()

    def set_records(self, records: list[dict[str, Any]], map_name: str | None = None) -> None:
        self._all_records = records
        if map_name and map_name in MAPS:
            self.map_combo.setCurrentText(map_name)
        self._refresh_pins()

    def _refresh_pins(self) -> None:
        m = self.map_combo.currentText()
        self.canvas.set_map(m)
        filtered = [r for r in self._all_records if r.get("map") == m and normalize_map_pin(r.get("map_pin")) is not None]
        self.canvas.set_records(filtered)
        self.count_label.setText(f"{len(filtered)} pinned lineup{'s' if len(filtered) != 1 else ''}")

    def _on_lineup_clicked(self, record: dict[str, Any]) -> None:
        self.status_label.setText(f"Selected: {record.get('name', 'Unnamed')}")
        self.lineup_selected.emit(record)

    def _on_empty_clicked(self) -> None:
        self.status_label.setText("Click a pin to open that lineup.")
