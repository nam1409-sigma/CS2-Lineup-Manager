"""Load, save, delete, and archive local CS2 lineup JSON records."""
import json
import shutil
import uuid
from pathlib import Path
from typing import Any

from config import DATA_DIR

MAPS = (
    "de_mirage",
    "de_inferno",
    "de_dust2",
    "de_ancient",
    "de_anubis",
    "de_nuke",
    "de_overpass",
    "de_train",
    "de_vertigo",
    "de_cache",
)
SIDES = ("t", "ct")
VALID_TYPES = {"smoke", "flash", "molotov", "he"}
VALID_THROWS = {"stand", "jumpthrow", "runthrow", "left+right", "right-click"}
IMAGE_LABELS = ("Stand Position", "Aim Point", "Bounce / Pop", "Custom")


def normalize_map_pin(value: Any) -> dict[str, float] | None:
    """Validate an optional normalized radar pin {'x': 0..1, 'y': 0..1}."""
    if not isinstance(value, dict):
        return None
    try:
        x = float(value["x"])
        y = float(value["y"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
        return None
    return {"x": round(x, 5), "y": round(y, 5)}


def normalize_images(record: dict[str, Any]) -> list[dict[str, str]]:
    """Return a normalized list of {'label': str, 'path': str} entries."""
    raw = record.get("images")
    result: list[dict[str, str]] = []
    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, str) and entry.strip():
                result.append({"label": "Image", "path": entry.strip().replace("\\", "/")})
            elif isinstance(entry, dict):
                path = str(entry.get("path") or "").strip().replace("\\", "/")
                if path:
                    label = str(entry.get("label") or "Image").strip() or "Image"
                    result.append({"label": label, "path": path})
    if not result:
        legacy = str(record.get("image_path") or "").strip().replace("\\", "/")
        if legacy:
            result.append({"label": "Image", "path": legacy})
    return result


class LineupStore:
    """File-backed repository; lineups are fully offline-first."""

    def __init__(self, root: Path = DATA_DIR) -> None:
        self.root = Path(root)

    def load(
        self,
        map_name: str | None = None,
        side: str | None = None,
        utility_type: str | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        if not self.root.exists():
            return []
        query = (search or "").strip().casefold()
        records: list[dict[str, Any]] = []
        for file in self.root.glob("*/*/*.json"):
            if file.parts[-3].startswith("_"):
                continue
            rec_map = file.parts[-3]
            rec_side = file.parts[-2].lower()
            if map_name and rec_map != map_name:
                continue
            if side and rec_side != side.lower():
                continue
            try:
                item = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if utility_type and item.get("utility_type", "").lower() != utility_type.lower():
                continue
            item.setdefault("map", rec_map)
            item.setdefault("side", rec_side)
            item["images"] = normalize_images(item)
            pin = normalize_map_pin(item.get("map_pin"))
            if pin is not None:
                item["map_pin"] = pin
            else:
                item.pop("map_pin", None)
            item["_file"] = str(file)
            if query:
                haystack = " ".join(
                    str(item.get(k, ""))
                    for k in ("name", "description", "stand_position", "throw_type", "utility_type")
                ).casefold()
                if query not in haystack:
                    continue
            records.append(item)
        return sorted(records, key=lambda r: (str(r.get("name", "")).casefold(), str(r.get("id", ""))))

    def save_image_file(
        self,
        map_name: str,
        identifier: str,
        source_image: str | None = None,
        image_bytes: bytes | None = None,
        image_ext: str = ".png",
    ) -> str:
        """Copy or write an image into data/<map>/images/ and return its relative path."""
        short = uuid.uuid4().hex[:6]
        if source_image:
            src = Path(source_image)
            ext = src.suffix.lower() or ".png"
            destination = self.root / map_name / "images" / f"{identifier}_{short}{ext}"
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, destination)
            return str(destination.relative_to(self.root / map_name)).replace("\\", "/")
        if image_bytes:
            ext = image_ext if image_ext.startswith(".") else f".{image_ext}"
            destination = self.root / map_name / "images" / f"{identifier}_{short}{ext.lower()}"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(image_bytes)
            return str(destination.relative_to(self.root / map_name)).replace("\\", "/")
        raise ValueError("No image source or bytes provided.")

    def save(
        self,
        record: dict[str, Any],
        source_image: str | None = None,
        image_bytes: bytes | None = None,
        image_ext: str = ".png",
        old_file: str | None = None,
        image_label: str = "Image",
    ) -> Path:
        """Validate and persist a record with its images list."""
        map_name = str(record["map"]).strip()
        side = str(record["side"]).strip().lower()
        utility_type = str(record["utility_type"]).strip().lower()
        throw_type = str(record.get("throw_type") or "stand").strip().lower()
        if side not in SIDES:
            raise ValueError("Invalid side (expected T or CT).")
        if utility_type not in VALID_TYPES:
            raise ValueError("Invalid utility type.")
        if throw_type not in VALID_THROWS:
            throw_type = "stand"

        identifier = str(record.get("id") or "").strip() or uuid.uuid4().hex[:12]
        images = normalize_images(record)

        if source_image or image_bytes:
            rel = self.save_image_file(
                map_name,
                identifier,
                source_image=source_image,
                image_bytes=image_bytes,
                image_ext=image_ext,
            )
            images.append({"label": image_label, "path": rel})

        first_path = images[0]["path"] if images else ""
        result: dict[str, Any] = {
            "id": identifier,
            "map": map_name,
            "side": side,
            "name": str(record["name"]).strip(),
            "utility_type": utility_type,
            "throw_type": throw_type,
            "stand_position": str(record.get("stand_position") or "").strip(),
            "description": str(record.get("description") or "").strip(),
            "image_path": first_path,
            "images": images,
        }
        pin = normalize_map_pin(record.get("map_pin"))
        if pin is not None:
            result["map_pin"] = pin
        target = self.root / map_name / side / f"{identifier}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        if old_file:
            old_path = Path(old_file)
            if old_path.is_file() and old_path.resolve() != target.resolve():
                try:
                    old_path.unlink()
                except OSError:
                    pass
        return target

    def resolve_image_path(self, record: dict[str, Any], rel: str) -> Path | None:
        rel = str(rel or "").strip()
        if not rel:
            return None
        file_str = record.get("_file")
        if file_str:
            rec_file = Path(file_str)
            candidate = rec_file.parent.parent / rel
            if candidate.is_file():
                return candidate
            alt = rec_file.parent / rel
            if alt.is_file():
                return alt
        map_name = record.get("map")
        if map_name:
            candidate = self.root / map_name / rel
            if candidate.is_file():
                return candidate
        fallback = self.root / rel
        return fallback if fallback.is_file() else None

    def image_files(self, record: dict[str, Any]) -> list[tuple[str, Path]]:
        """Return list of (label, Path) for all existing images on a record."""
        out: list[tuple[str, Path]] = []
        for entry in normalize_images(record):
            p = self.resolve_image_path(record, entry["path"])
            if p is not None:
                out.append((entry["label"], p))
        return out

    def image_file(self, record: dict[str, Any]) -> Path | None:
        files = self.image_files(record)
        return files[0][1] if files else None

    def delete(self, record: dict[str, Any]) -> bool:
        """Delete a lineup JSON record and its associated image files."""
        file_str = record.get("_file")
        if not file_str:
            return False
        path = Path(file_str)
        removed = False
        if path.is_file():
            path.unlink()
            removed = True
        for _, img in self.image_files(record):
            try:
                img.unlink()
            except OSError:
                pass
        return removed
