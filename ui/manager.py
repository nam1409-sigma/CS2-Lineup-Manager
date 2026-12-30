"""Modal dialog for creating and editing local CS2 lineup records with multiple images."""
import sys
import uuid
from pathlib import Path
from typing import Any

from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from storage.lineups import IMAGE_LABELS, MAPS, LineupStore, normalize_images, normalize_map_pin
from ui.radar_widget import RadarPickerDialog

DARK_STYLESHEET = """
QDialog, QWidget {
    background-color: #18181b;
    color: #f4f4f5;
    font-family: 'Segoe UI';
    font-size: 13px;
}
QLineEdit, QTextEdit, QComboBox {
    background-color: #27272a;
    color: #f4f4f5;
    border: 1px solid #3f3f46;
    border-radius: 6px;
    padding: 6px 8px;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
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
    background-color: #111114;
    color: #f4f4f5;
    border: 1px solid #3f3f46;
    border-radius: 6px;
    outline: 0;
    padding: 4px;
}
QListWidget::item {
    padding: 6px;
    border-radius: 5px;
    margin-bottom: 2px;
}
QListWidget::item:selected {
    background-color: #2563eb;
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
"""


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


class LineupManager(QDialog):
    """Add or edit a lineup with multiple labeled images (file picker & Ctrl+V paste)."""

    def __init__(
        self,
        store: LineupStore,
        record: dict[str, Any] | None = None,
        default_map: str = "de_mirage",
        default_side: str = "t",
        default_utility: str = "smoke",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.record = record
        self.saved_path: Path | None = None
        # Each entry: {"label": str, "path": str, "source": str|None, "bytes": bytes|None, "pixmap": QPixmap}
        self._images: list[dict[str, Any]] = []
        self._map_pin: dict[str, float] | None = normalize_map_pin(record.get("map_pin")) if record else None

        is_edit = record is not None
        self.setWindowTitle("Edit Lineup" if is_edit else "New Lineup")
        self.setWindowIcon(QIcon(str(resource_path("assets/icon.ico"))))
        self.setMinimumWidth(600)
        self.setStyleSheet(DARK_STYLESHEET)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(8)

        self.map_combo = QComboBox()
        self.map_combo.addItems(list(MAPS))

        self.side_combo = QComboBox()
        self.side_combo.addItems(["T", "CT"])

        self.kind_combo = QComboBox()
        self.kind_combo.addItems(["Smoke", "Flash", "Molotov", "HE"])

        self.throw_combo = QComboBox()
        self.throw_combo.addItems(["Stand", "Jumpthrow", "Runthrow", "Left+Right", "Right-click"])

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. Window Smoke from T Spawn")

        self.note_edit = QTextEdit()
        self.note_edit.setPlaceholderText("Optional short note or stand/aim cue…")
        self.note_edit.setFixedHeight(68)

        map_row = QHBoxLayout()
        map_row.addWidget(self.map_combo, 1)
        pick_pin_btn = QPushButton("Pick on Map")
        pick_pin_btn.setToolTip("Place an optional radar pin for this lineup")
        pick_pin_btn.clicked.connect(self.pick_map_pin)
        map_row.addWidget(pick_pin_btn)
        self.pin_status = QLabel("")
        self.pin_status.setStyleSheet("color: #a1a1aa; font-size: 12px;")
        map_row.addWidget(self.pin_status)

        form.addRow("Map", map_row)
        form.addRow("Side", self.side_combo)
        form.addRow("Utility", self.kind_combo)
        form.addRow("Title", self.name_edit)
        form.addRow("Throw type", self.throw_combo)
        form.addRow("Note", self.note_edit)
        layout.addLayout(form)

        # ---- Multi-image section ----
        img_header = QLabel("Images (Stand Position, Aim Point, Bounce / Pop, etc.)")
        img_header.setStyleSheet("font-weight: 600; color: #d4d4d8;")
        layout.addWidget(img_header)

        self.img_list = QListWidget()
        self.img_list.setIconSize(QSize(64, 40))
        self.img_list.setFixedHeight(165)
        self.img_list.currentRowChanged.connect(self._on_image_selected)
        layout.addWidget(self.img_list)

        # Label editor for the selected image
        label_row = QHBoxLayout()
        label_row.addWidget(QLabel("Label:"))
        self.label_combo = QComboBox()
        self.label_combo.setEditable(True)
        self.label_combo.addItems(list(IMAGE_LABELS))
        self.label_combo.setEnabled(False)
        self.label_combo.currentTextChanged.connect(self._on_label_changed)
        label_row.addWidget(self.label_combo, 1)
        layout.addLayout(label_row)

        img_btns = QHBoxLayout()
        add_btn = QPushButton("+ Add Image…")
        add_btn.clicked.connect(self.add_image)
        paste_btn = QPushButton("Paste (Ctrl+V)")
        paste_btn.clicked.connect(self.paste_image)
        self.up_btn = QPushButton("↑ Up")
        self.up_btn.setEnabled(False)
        self.up_btn.clicked.connect(lambda: self._move_image(-1))
        self.down_btn = QPushButton("↓ Down")
        self.down_btn.setEnabled(False)
        self.down_btn.clicked.connect(lambda: self._move_image(1))
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setEnabled(False)
        self.remove_btn.clicked.connect(self.remove_image)
        for w in (add_btn, paste_btn, self.up_btn, self.down_btn, self.remove_btn):
            img_btns.addWidget(w)
        img_btns.addStretch()
        layout.addLayout(img_btns)

        # Dialog actions
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save changes" if is_edit else "Add lineup")
        save_btn.setObjectName("primary")
        save_btn.clicked.connect(self.save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

        paste_shortcut = QShortcut(QKeySequence.StandardKey.Paste, self)
        paste_shortcut.activated.connect(self._on_paste_shortcut)

        # Populate existing fields
        if record:
            self._set_combo_ci(self.map_combo, record.get("map", default_map))
            self._set_combo_ci(self.side_combo, record.get("side", default_side))
            self._set_combo_ci(self.kind_combo, record.get("utility_type", default_utility))
            self._set_combo_ci(self.throw_combo, record.get("throw_type", "stand"))
            self.name_edit.setText(str(record.get("name", "")))
            self.note_edit.setPlainText(str(record.get("description", "")))
            for entry in normalize_images(record):
                resolved = self.store.resolve_image_path(record, entry["path"])
                pix = QPixmap(str(resolved)) if resolved else QPixmap()
                self._images.append({
                    "label": entry["label"],
                    "path": entry["path"],
                    "source": None,
                    "bytes": None,
                    "pixmap": pix,
                })
        else:
            self._set_combo_ci(self.map_combo, default_map)
            self._set_combo_ci(self.side_combo, default_side)
            self._set_combo_ci(self.kind_combo, default_utility)

        self._refresh_image_list(0 if self._images else -1)
        self._update_pin_status()

    def _update_pin_status(self) -> None:
        if self._map_pin:
            self.pin_status.setText(f"({self._map_pin['x']:.2f}, {self._map_pin['y']:.2f})")
            self.pin_status.setStyleSheet("color: #86efac; font-size: 12px;")
        else:
            self.pin_status.setText("No pin")
            self.pin_status.setStyleSheet("color: #71717a; font-size: 12px;")

    def pick_map_pin(self) -> None:
        dlg = RadarPickerDialog(
            map_name=self.map_combo.currentText(),
            utility=self.kind_combo.currentText().lower(),
            side=self.side_combo.currentText().lower(),
            pin=self._map_pin,
            parent=self,
        )
        if dlg.exec() == RadarPickerDialog.DialogCode.Accepted:
            self._map_pin = dlg.selected_pin
            self._update_pin_status()

    @staticmethod
    def _set_combo_ci(combo: QComboBox, value: str) -> None:
        target = str(value).strip().casefold()
        for i in range(combo.count()):
            if combo.itemText(i).strip().casefold() == target:
                combo.setCurrentIndex(i)
                return

    def _default_label(self) -> str:
        idx = len(self._images)
        if idx == 0:
            return "Stand Position"
        if idx == 1:
            return "Aim Point"
        if idx == 2:
            return "Bounce / Pop"
        return f"Step {idx + 1}"

    def _refresh_image_list(self, select_row: int = -1) -> None:
        self.img_list.blockSignals(True)
        self.img_list.clear()
        for i, entry in enumerate(self._images):
            pix: QPixmap = entry["pixmap"]
            icon = QIcon(pix.scaled(64, 40, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)) if not pix.isNull() else QIcon()
            tag = "new" if (entry["source"] or entry["bytes"]) else "saved"
            item = QListWidgetItem(icon, f"{i + 1}. {entry['label']} ({tag})")
            self.img_list.addItem(item)
        self.img_list.blockSignals(False)

        if 0 <= select_row < len(self._images):
            self.img_list.setCurrentRow(select_row)
            self._on_image_selected(select_row)
        else:
            self._on_image_selected(-1)

    def _on_image_selected(self, row: int) -> None:
        valid = 0 <= row < len(self._images)
        self.label_combo.setEnabled(valid)
        self.remove_btn.setEnabled(valid)
        self.up_btn.setEnabled(valid and row > 0)
        self.down_btn.setEnabled(valid and row < len(self._images) - 1)
        if valid:
            self.label_combo.blockSignals(True)
            self.label_combo.setCurrentText(self._images[row]["label"])
            self.label_combo.blockSignals(False)

    def _on_label_changed(self, text: str) -> None:
        row = self.img_list.currentRow()
        if 0 <= row < len(self._images):
            label = text.strip() or "Image"
            self._images[row]["label"] = label
            item = self.img_list.item(row)
            if item:
                tag = "new" if (self._images[row]["source"] or self._images[row]["bytes"]) else "saved"
                item.setText(f"{row + 1}. {label} ({tag})")

    def _on_paste_shortcut(self) -> None:
        if not QApplication.clipboard().image().isNull():
            self.paste_image()

    def add_image(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Choose lineup images",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp)",
        )
        if not paths:
            return
        for p in paths:
            self._images.append({
                "label": self._default_label(),
                "path": "",
                "source": p,
                "bytes": None,
                "pixmap": QPixmap(p),
            })
        self._refresh_image_list(len(self._images) - 1)

    def paste_image(self) -> None:
        img = QApplication.clipboard().image()
        if img.isNull():
            QMessageBox.information(self, "No image in clipboard", "Copy a screenshot or image first, then press Ctrl+V.")
            return
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        self._images.append({
            "label": self._default_label(),
            "path": "",
            "source": None,
            "bytes": bytes(buf.data()),
            "pixmap": QPixmap.fromImage(img),
        })
        self._refresh_image_list(len(self._images) - 1)

    def _move_image(self, delta: int) -> None:
        row = self.img_list.currentRow()
        new_row = row + delta
        if 0 <= row < len(self._images) and 0 <= new_row < len(self._images):
            self._images[row], self._images[new_row] = self._images[new_row], self._images[row]
            self._refresh_image_list(new_row)

    def remove_image(self) -> None:
        row = self.img_list.currentRow()
        if 0 <= row < len(self._images):
            self._images.pop(row)
            self._refresh_image_list(min(row, len(self._images) - 1))

    def save(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Missing title", "Please enter a lineup title.")
            self.name_edit.setFocus()
            return

        map_name = self.map_combo.currentText()
        identifier = str(self.record.get("id") or "").strip() if self.record else ""
        if not identifier:
            identifier = uuid.uuid4().hex[:12]

        final_images: list[dict[str, str]] = []
        try:
            for entry in self._images:
                label = str(entry["label"]).strip() or "Image"
                if entry["source"] or entry["bytes"]:
                    rel = self.store.save_image_file(
                        map_name,
                        identifier,
                        source_image=entry["source"],
                        image_bytes=entry["bytes"],
                        image_ext=".png",
                    )
                    final_images.append({"label": label, "path": rel})
                elif entry["path"]:
                    final_images.append({"label": label, "path": entry["path"]})

            payload: dict[str, Any] = {
                "id": identifier,
                "map": map_name,
                "side": self.side_combo.currentText().lower(),
                "utility_type": self.kind_combo.currentText().lower(),
                "throw_type": self.throw_combo.currentText().lower(),
                "name": name,
                "stand_position": self.record.get("stand_position", "") if self.record else "",
                "description": self.note_edit.toPlainText().strip(),
                "images": final_images,
                "map_pin": self._map_pin,
            }
            old_file = self.record.get("_file") if self.record else None
            self.saved_path = self.store.save(payload, old_file=old_file)
            self.accept()
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.critical(self, "Save failed", str(exc))
