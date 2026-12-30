"""Single-window, offline-first dark CS2 Lineup Manager with multi-image gallery."""
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from storage.bundle import export_lineups, import_lineups
from storage.lineups import MAPS, LineupStore
from ui.manager import LineupManager
from ui.radar_widget import RadarViewerDialog

UTILITY_COLORS = {
    "smoke": "#67e8f9",
    "flash": "#fde047",
    "molotov": "#fb923c",
    "he": "#f87171",
}

APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #18181b;
    color: #f4f4f5;
    font-family: 'Segoe UI';
    font-size: 13px;
}
QWidget#sidebar {
    background-color: #141417;
    border-right: 1px solid #27272a;
}
QLineEdit, QComboBox {
    background-color: #27272a;
    color: #f4f4f5;
    border: 1px solid #3f3f46;
    border-radius: 6px;
    padding: 6px 8px;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid #3b82f6;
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
QListWidget {
    background-color: #18181b;
    color: #f4f4f5;
    border: 1px solid #27272a;
    border-radius: 6px;
    outline: 0;
    padding: 4px;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 5px;
    margin-bottom: 2px;
}
QListWidget::item:hover {
    background-color: #27272a;
}
QListWidget::item:selected {
    background-color: #2563eb;
    color: #ffffff;
}
QListWidget#thumbStrip {
    background-color: #111114;
    border: 1px solid #27272a;
    border-radius: 8px;
    padding: 4px;
}
QListWidget#thumbStrip::item {
    padding: 4px 6px;
    margin-right: 4px;
}
QPushButton {
    background-color: #27272a;
    color: #f4f4f5;
    border: 1px solid #3f3f46;
    border-radius: 6px;
    padding: 7px 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #3f3f46;
}
QPushButton:disabled {
    color: #71717a;
    border-color: #27272a;
}
QPushButton#primary {
    background-color: #2563eb;
    border-color: #2563eb;
    color: #ffffff;
}
QPushButton#primary:hover {
    background-color: #1d4ed8;
}
QPushButton#danger {
    background-color: #451a1a;
    border-color: #7f1d1d;
    color: #fecaca;
}
QPushButton#danger:hover {
    background-color: #7f1d1d;
}
"""


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


class MainWindow(QMainWindow):
    """Lightweight offline CS2 Lineup Manager with sidebar and multi-image gallery."""

    def __init__(self) -> None:
        super().__init__()
        self.store = LineupStore()
        self.items: list[dict[str, Any]] = []
        self._gallery: list[tuple[str, Path]] = []
        self._image_index = 0
        self.current_pixmap = QPixmap()

        self.setWindowTitle("CS2 Lineup Manager")
        self.setWindowIcon(QIcon(str(resource_path("assets/icon.ico"))))
        self.resize(1160, 760)
        self.setMinimumSize(860, 580)
        self.setStyleSheet(APP_STYLESHEET)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(1)
        self.setCentralWidget(splitter)

        # ---- Left Sidebar ----
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setMinimumWidth(260)
        sidebar.setMaximumWidth(360)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 14, 14, 14)
        side_layout.setSpacing(10)

        header = QLabel("CS2 Lineup Manager")
        header.setStyleSheet("font-size: 16px; font-weight: 700; color: #f4f4f5;")
        side_layout.addWidget(header)

        # Filters
        self.map_filter = QComboBox()
        self.map_filter.addItems(["All maps", *MAPS])
        self.map_filter.currentTextChanged.connect(self.refresh_list)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.side_filter = QComboBox()
        self.side_filter.addItems(["All sides", "T", "CT"])
        self.side_filter.currentTextChanged.connect(self.refresh_list)

        self.utility_filter = QComboBox()
        self.utility_filter.addItems(["All utility", "Smoke", "Flash", "Molotov", "HE"])
        self.utility_filter.currentTextChanged.connect(self.refresh_list)

        filter_row.addWidget(self.side_filter)
        filter_row.addWidget(self.utility_filter)

        side_layout.addWidget(self.map_filter)
        side_layout.addLayout(filter_row)

        # Search
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search lineups…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.refresh_list)
        side_layout.addWidget(self.search_edit)

        # Lineup list
        self.list_widget = QListWidget()
        self.list_widget.currentRowChanged.connect(self._on_selection_changed)
        side_layout.addWidget(self.list_widget, 1)

        self.count_label = QLabel("0 lineups")
        self.count_label.setStyleSheet("color: #a1a1aa; font-size: 12px;")
        side_layout.addWidget(self.count_label)

        btn_new = QPushButton("+ New Lineup")
        btn_new.setObjectName("primary")
        btn_new.clicked.connect(self.add_lineup)
        side_layout.addWidget(btn_new)

        btn_radar = QPushButton("Radar Map")
        btn_radar.setToolTip("Open the interactive radar map to browse pinned lineups")
        btn_radar.clicked.connect(self.open_radar_map)
        side_layout.addWidget(btn_radar)

        bundle_row = QHBoxLayout()
        bundle_row.setSpacing(6)
        btn_export_all = QPushButton("Export Filtered")
        btn_export_all.setToolTip("Export all currently visible/filtered lineups as a portable .zip bundle")
        btn_export_all.clicked.connect(self.export_filtered)
        btn_import = QPushButton("Import .zip")
        btn_import.setToolTip("Import lineups and images from a shared .zip bundle")
        btn_import.clicked.connect(self.import_bundle)
        bundle_row.addWidget(btn_export_all)
        bundle_row.addWidget(btn_import)
        side_layout.addLayout(bundle_row)

        splitter.addWidget(sidebar)

        # ---- Main Area ----
        main = QWidget()
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(20, 16, 20, 14)
        main_layout.setSpacing(10)

        # Active image header (label + counter)
        img_top = QHBoxLayout()
        self.step_badge = QLabel("")
        self.step_badge.setStyleSheet(
            "background-color: #27272a; color: #f4f4f5; padding: 4px 10px; border-radius: 5px; font-weight: 700;"
        )
        self.step_counter = QLabel("")
        self.step_counter.setStyleSheet("color: #a1a1aa; font-size: 12px; font-weight: 600;")
        img_top.addWidget(self.step_badge)
        img_top.addStretch()
        img_top.addWidget(self.step_counter)
        main_layout.addLayout(img_top)

        # Large image viewer
        self.image_label = QLabel("Select a lineup or click + New Lineup")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMinimumSize(420, 280)
        self.image_label.setStyleSheet(
            "background-color: #111114; border: 1px solid #27272a; border-radius: 10px; color: #71717a;"
        )
        main_layout.addWidget(self.image_label, 1)

        # Carousel controls + thumbnail strip
        nav_row = QHBoxLayout()
        nav_row.setSpacing(8)
        self.prev_img_btn = QPushButton("‹ Prev Image")
        self.prev_img_btn.setEnabled(False)
        self.prev_img_btn.clicked.connect(self.prev_image)

        self.thumb_strip = QListWidget()
        self.thumb_strip.setObjectName("thumbStrip")
        self.thumb_strip.setFlow(QListWidget.Flow.LeftToRight)
        self.thumb_strip.setWrapping(False)
        self.thumb_strip.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.thumb_strip.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.thumb_strip.setIconSize(QSize(72, 44))
        self.thumb_strip.setFixedHeight(66)
        self.thumb_strip.currentRowChanged.connect(self._on_thumb_selected)

        self.next_img_btn = QPushButton("Next Image ›")
        self.next_img_btn.setEnabled(False)
        self.next_img_btn.clicked.connect(self.next_image)

        nav_row.addWidget(self.prev_img_btn)
        nav_row.addWidget(self.thumb_strip, 1)
        nav_row.addWidget(self.next_img_btn)
        main_layout.addLayout(nav_row)

        # Title + action buttons
        title_row = QHBoxLayout()
        self.title_label = QLabel("No lineup selected")
        self.title_label.setWordWrap(True)
        self.title_label.setStyleSheet("font-size: 22px; font-weight: 700;")
        title_row.addWidget(self.title_label, 1)

        self.export_btn = QPushButton("Export")
        self.export_btn.setToolTip("Export this lineup and its images as a shareable .zip file")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self.export_current)
        self.edit_btn = QPushButton("Edit")
        self.edit_btn.setEnabled(False)
        self.edit_btn.clicked.connect(self.edit_lineup)
        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setObjectName("danger")
        self.delete_btn.setEnabled(False)
        self.delete_btn.clicked.connect(self.delete_lineup)
        title_row.addWidget(self.export_btn)
        title_row.addWidget(self.edit_btn)
        title_row.addWidget(self.delete_btn)
        main_layout.addLayout(title_row)

        # Badges
        self.badges_label = QLabel("")
        self.badges_label.setTextFormat(Qt.TextFormat.RichText)
        main_layout.addWidget(self.badges_label)

        # Short note
        self.note_label = QLabel("")
        self.note_label.setWordWrap(True)
        self.note_label.setStyleSheet("color: #d4d4d8; font-size: 13px; padding: 2px 0;")
        main_layout.addWidget(self.note_label)

        # Status toast
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #86efac; font-size: 12px; font-weight: 600;")
        self.status_label.hide()
        main_layout.addWidget(self.status_label)

        splitter.addWidget(main)
        splitter.setSizes([290, 870])

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.status_label.hide)

        # Shortcuts
        QShortcut(QKeySequence.StandardKey.Paste, self).activated.connect(self._paste_to_selected)
        QShortcut(QKeySequence(Qt.Key.Key_Left), self).activated.connect(self._shortcut_prev_image)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self).activated.connect(self._shortcut_next_image)

        self.refresh_list()

    def show_status(self, message: str, success: bool = True) -> None:
        color = "#86efac" if success else "#fca5a5"
        self.status_label.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")
        self.status_label.setText(message)
        self.status_label.show()
        self._toast_timer.start(3500)

    def _current_filters(self) -> tuple[str | None, str | None, str | None, str]:
        m = self.map_filter.currentText()
        s = self.side_filter.currentText()
        u = self.utility_filter.currentText()
        return (
            None if m == "All maps" else m,
            None if s == "All sides" else s.lower(),
            None if u == "All utility" else u.lower(),
            self.search_edit.text().strip(),
        )

    def refresh_list(self, select_file: str | None = None) -> None:
        prev = self._selected_record()
        target_file = select_file or (prev.get("_file") if prev else None)
        map_name, side, utility, search = self._current_filters()
        self.items = self.store.load(map_name, side, utility, search)

        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        selected_row = -1
        for i, item in enumerate(self.items):
            name = str(item.get("name") or "Unnamed lineup").strip()
            util = str(item.get("utility_type") or "").upper()
            s = str(item.get("side") or "").upper()
            n_img = len(item.get("images") or [])
            img_tag = f" · {n_img} img" if n_img else ""
            self.list_widget.addItem(f"{name}\n{item.get('map', '')} · {s} · {util}{img_tag}")
            if target_file and item.get("_file") == target_file:
                selected_row = i
        self.list_widget.blockSignals(False)

        n = len(self.items)
        self.count_label.setText(f"{n} lineup{'s' if n != 1 else ''}")

        if selected_row >= 0:
            self.list_widget.setCurrentRow(selected_row)
        elif self.items:
            self.list_widget.setCurrentRow(0)
        else:
            self._render_record(None)

    def _selected_record(self) -> dict[str, Any] | None:
        row = self.list_widget.currentRow()
        if 0 <= row < len(self.items):
            return self.items[row]
        return None

    def _on_selection_changed(self, row: int) -> None:
        self._render_record(self.items[row] if 0 <= row < len(self.items) else None)

    def _render_record(self, item: dict[str, Any] | None) -> None:
        self._gallery = []
        self._image_index = 0
        self.thumb_strip.blockSignals(True)
        self.thumb_strip.clear()
        self.thumb_strip.blockSignals(False)

        if item is None:
            self.title_label.setText("No lineup selected")
            self.badges_label.setText("")
            self.note_label.setText("Add a lineup with + New Lineup, or adjust your filters.")
            self.step_badge.setText("")
            self.step_counter.setText("")
            self.current_pixmap = QPixmap()
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("No image")
            self.export_btn.setEnabled(False)
            self.edit_btn.setEnabled(False)
            self.delete_btn.setEnabled(False)
            self.prev_img_btn.setEnabled(False)
            self.next_img_btn.setEnabled(False)
            return

        self.export_btn.setEnabled(True)
        self.edit_btn.setEnabled(True)
        self.delete_btn.setEnabled(True)
        self.title_label.setText(str(item.get("name") or "Unnamed lineup").strip())

        util = str(item.get("utility_type") or "").lower()
        color = UTILITY_COLORS.get(util, "#c4b5fd")
        map_name = str(item.get("map") or "—")
        side = str(item.get("side") or "—").upper()
        throw_type = str(item.get("throw_type") or "stand").upper()

        self.badges_label.setText(
            f"<span style='background:#27272a;color:#e4e4e7;padding:3px 8px;border-radius:4px;font-weight:600;'>{map_name}</span> "
            f"<span style='background:#27272a;color:#e4e4e7;padding:3px 8px;border-radius:4px;font-weight:600;'>{side}</span> "
            f"<span style='background:#27272a;color:{color};padding:3px 8px;border-radius:4px;font-weight:700;'>{util.upper()}</span> "
            f"<span style='background:#27272a;color:#a1a1aa;padding:3px 8px;border-radius:4px;font-weight:600;'>{throw_type}</span>"
        )
        note = str(item.get("description") or "").strip()
        self.note_label.setText(note if note else "No note added.")

        self._gallery = self.store.image_files(item)
        self.thumb_strip.blockSignals(True)
        for label, path in self._gallery:
            pix = QPixmap(str(path))
            icon = (
                QIcon(pix.scaled(72, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                if not pix.isNull()
                else QIcon()
            )
            self.thumb_strip.addItem(QListWidgetItem(icon, label))
        self.thumb_strip.blockSignals(False)

        self._show_gallery_index(0)

    def _show_gallery_index(self, idx: int) -> None:
        total = len(self._gallery)
        if total == 0:
            self.current_pixmap = QPixmap()
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("No images attached — press Ctrl+V to paste a screenshot")
            self.step_badge.setText("No Images")
            self.step_counter.setText("0 / 0")
            self.prev_img_btn.setEnabled(False)
            self.next_img_btn.setEnabled(False)
            return

        self._image_index = idx % total
        label, path = self._gallery[self._image_index]
        self.current_pixmap = QPixmap(str(path))
        self.step_badge.setText(label)
        self.step_counter.setText(f"{self._image_index + 1} / {total}")
        self.prev_img_btn.setEnabled(total > 1)
        self.next_img_btn.setEnabled(total > 1)

        self.thumb_strip.blockSignals(True)
        self.thumb_strip.setCurrentRow(self._image_index)
        self.thumb_strip.blockSignals(False)
        self._update_image_display()

    def _on_thumb_selected(self, row: int) -> None:
        if 0 <= row < len(self._gallery):
            self._show_gallery_index(row)

    def prev_image(self) -> None:
        if len(self._gallery) > 1:
            self._show_gallery_index(self._image_index - 1)

    def next_image(self) -> None:
        if len(self._gallery) > 1:
            self._show_gallery_index(self._image_index + 1)

    def _shortcut_prev_image(self) -> None:
        if not self.search_edit.hasFocus():
            self.prev_image()

    def _shortcut_next_image(self) -> None:
        if not self.search_edit.hasFocus():
            self.next_image()

    def _update_image_display(self) -> None:
        if self.current_pixmap.isNull():
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("Image unavailable")
            return
        self.image_label.setText("")
        scaled = self.current_pixmap.scaled(
            self.image_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.image_label.setPixmap(scaled)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self.current_pixmap.isNull():
            self._update_image_display()

    def add_lineup(self) -> None:
        map_name, side, utility, _ = self._current_filters()
        dialog = LineupManager(
            self.store,
            default_map=map_name or "de_mirage",
            default_side=side or "t",
            default_utility=utility or "smoke",
            parent=self,
        )
        if dialog.exec() == LineupManager.DialogCode.Accepted:
            self.refresh_list(select_file=str(dialog.saved_path) if dialog.saved_path else None)
            self.show_status("Lineup added.")

    def edit_lineup(self) -> None:
        record = self._selected_record()
        if not record:
            return
        dialog = LineupManager(self.store, record=record, parent=self)
        if dialog.exec() == LineupManager.DialogCode.Accepted:
            self.refresh_list(select_file=str(dialog.saved_path) if dialog.saved_path else None)
            self.show_status("Lineup updated.")

    def delete_lineup(self) -> None:
        record = self._selected_record()
        if not record:
            return
        name = record.get("name", "this lineup")
        reply = QMessageBox.question(
            self,
            "Delete Lineup",
            f"Delete '{name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        if self.store.delete(record):
            self.refresh_list()
            self.show_status("Lineup deleted.")

    def export_current(self) -> None:
        record = self._selected_record()
        if not record:
            return
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(record.get("name", "lineup")).strip())
        default_name = f"{record.get('map', 'cs2')}_{safe_name or 'lineup'}.zip"
        path, _ = QFileDialog.getSaveFileName(self, "Export Lineup", default_name, "Lineup Bundle (*.zip)")
        if not path:
            return
        try:
            summary = export_lineups(self.store, [record], path)
            self.show_status(f"Exported 1 lineup ({summary['images']} image(s)) to {Path(path).name}.")
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def export_filtered(self) -> None:
        if not self.items:
            QMessageBox.information(self, "Nothing to Export", "No lineups match the current filter.")
            return
        map_name = self.map_filter.currentText()
        prefix = "all_maps" if map_name == "All maps" else map_name
        default_name = f"cs2_lineups_{prefix}_{len(self.items)}.zip"
        path, _ = QFileDialog.getSaveFileName(self, "Export Filtered Lineups", default_name, "Lineup Bundle (*.zip)")
        if not path:
            return
        try:
            summary = export_lineups(self.store, self.items, path)
            self.show_status(f"Exported {summary['lineups']} lineup(s) ({summary['images']} image(s)) to {Path(path).name}.")
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def import_bundle(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Lineup Bundle", "", "Lineup Bundle (*.zip)")
        if not path:
            return
        try:
            summary = import_lineups(self.store, path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Import Failed", str(exc))
            return
        self.refresh_list()
        msg = f"Imported {summary['lineups']} lineup(s) and {summary['images']} image(s)."
        if summary["skipped"]:
            msg += f" Skipped {summary['skipped']} invalid entry/entries."
        self.show_status(msg, success=summary["lineups"] > 0)
        if summary["errors"]:
            QMessageBox.warning(self, "Import Warnings", "\n".join(summary["errors"][:10]))

    def open_radar_map(self) -> None:
        map_name, _, _, _ = self._current_filters()
        if not map_name:
            sel = self._selected_record()
            map_name = str(sel.get("map")) if sel and sel.get("map") in MAPS else "de_mirage"
        dlg = RadarViewerDialog(map_name, self.items if self._current_filters()[0] else self.store.load(), parent=self)
        dlg.lineup_selected.connect(self._select_from_radar)
        dlg.exec()

    def _select_from_radar(self, record: dict[str, Any]) -> None:
        target_file = record.get("_file")
        if not target_file:
            return
        self.refresh_list(select_file=target_file)
        self.show_status(f"Selected '{record.get('name', 'lineup')}' from radar.")

    def _paste_to_selected(self) -> None:
        if self.search_edit.hasFocus():
            return
        img = QApplication.clipboard().image()
        if img.isNull():
            return
        record = self._selected_record()
        if not record:
            return
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        idx = len(record.get("images") or [])
        label = "Stand Position" if idx == 0 else ("Aim Point" if idx == 1 else ("Bounce / Pop" if idx == 2 else f"Step {idx + 1}"))
        try:
            saved = self.store.save(
                record,
                image_bytes=bytes(buf.data()),
                image_ext=".png",
                image_label=label,
                old_file=record.get("_file"),
            )
            self.refresh_list(select_file=str(saved))
            self._show_gallery_index(len(self._gallery) - 1)
            self.show_status(f"Added '{label}' image from clipboard.")
        except (OSError, ValueError) as exc:
            self.show_status(f"Paste failed: {exc}", success=False)


# Backwards-compatible alias
Overlay = MainWindow
