"""Portable .zip export and import for sharing CS2 lineups offline."""
import json
import posixpath
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from storage.lineups import MAPS, SIDES, VALID_THROWS, VALID_TYPES, LineupStore, normalize_images, normalize_map_pin

MANIFEST_NAME = "manifest.json"
BUNDLE_VERSION = 1


def _is_safe_arc_path(name: str) -> bool:
    """Return True if an archive member path is relative and cannot traverse directories."""
    if not name or "\\" in name:
        name = name.replace("\\", "/")
    if name.startswith("/") or ":" in name:
        return False
    norm = posixpath.normpath(name)
    parts = PurePosixPath(norm).parts
    return bool(parts) and ".." not in parts and not norm.startswith("/")


def export_lineups(
    store: LineupStore,
    lineups: list[dict[str, Any]] | list[str],
    output_zip_path: str | Path,
) -> dict[str, Any]:
    """Package one or more lineups and their images into a portable .zip archive."""
    if not lineups:
        raise ValueError("No lineups selected to export.")

    # Resolve IDs if strings were passed
    if isinstance(lineups[0], str):
        id_set = {str(x) for x in lineups}
        records = [r for r in store.load() if str(r.get("id", "")) in id_set]
    else:
        records = list(lineups)  # type: ignore[arg-type]

    if not records:
        raise ValueError("No matching lineups found to export.")

    out_path = Path(output_zip_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    manifest_lineups: list[dict[str, Any]] = []
    exported_images = 0
    skipped_images = 0
    used_arc_names: set[str] = set()

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rec in records:
            map_name = str(rec.get("map") or "").strip()
            side = str(rec.get("side") or "").strip().lower()
            ident = str(rec.get("id") or uuid.uuid4().hex[:12]).strip()
            if not map_name or side not in SIDES:
                continue

            bundled_images: list[dict[str, str]] = []
            for entry in normalize_images(rec):
                src = store.resolve_image_path(rec, entry["path"])
                if src is None or not src.is_file():
                    skipped_images += 1
                    continue
                ext = src.suffix.lower() or ".png"
                arc_name = f"images/{map_name}_{ident}_{uuid.uuid4().hex[:6]}{ext}"
                while arc_name in used_arc_names:
                    arc_name = f"images/{map_name}_{ident}_{uuid.uuid4().hex[:6]}{ext}"
                used_arc_names.add(arc_name)
                zf.write(src, arcname=arc_name)
                bundled_images.append({"label": entry["label"], "path": arc_name})
                exported_images += 1

            entry_dict: dict[str, Any] = {
                "id": ident,
                "map": map_name,
                "side": side,
                "name": str(rec.get("name") or "Unnamed lineup").strip(),
                "utility_type": str(rec.get("utility_type") or "smoke").strip().lower(),
                "throw_type": str(rec.get("throw_type") or "stand").strip().lower(),
                "stand_position": str(rec.get("stand_position") or "").strip(),
                "description": str(rec.get("description") or "").strip(),
                "image_path": bundled_images[0]["path"] if bundled_images else "",
                "images": bundled_images,
            }
            pin = normalize_map_pin(rec.get("map_pin"))
            if pin is not None:
                entry_dict["map_pin"] = pin
            manifest_lineups.append(entry_dict)

        manifest = {
            "version": BUNDLE_VERSION,
            "lineups": manifest_lineups,
        }
        zf.writestr(MANIFEST_NAME, json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")

    return {
        "lineups": len(manifest_lineups),
        "images": exported_images,
        "skipped_images": skipped_images,
        "path": str(out_path),
    }


def import_lineups(store: LineupStore, zip_path: str | Path) -> dict[str, Any]:
    """Safely validate and import lineups + images from a .zip bundle without overwriting existing ones."""
    src_zip = Path(zip_path)
    if not src_zip.is_file():
        raise FileNotFoundError(f"Archive not found: {src_zip}")

    imported_lineups = 0
    imported_images = 0
    skipped = 0
    errors: list[str] = []

    with zipfile.ZipFile(src_zip, "r") as zf:
        names = set(zf.namelist())
        if MANIFEST_NAME not in names:
            raise ValueError("Invalid bundle: missing manifest.json.")

        # Validate member paths upfront against zip-slip
        for member in names:
            if not _is_safe_arc_path(member):
                errors.append(f"Rejected unsafe archive entry: {member}")
                return {"lineups": 0, "images": 0, "skipped": 0, "errors": errors}

        try:
            manifest = json.loads(zf.read(MANIFEST_NAME).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid manifest.json: {exc}") from exc

        lineups = manifest.get("lineups")
        if not isinstance(lineups, list):
            raise ValueError("Invalid manifest.json: 'lineups' must be a list.")

        for raw in lineups:
            if not isinstance(raw, dict):
                skipped += 1
                errors.append("Skipped invalid lineup entry (not an object).")
                continue

            map_name = str(raw.get("map") or "").strip()
            side = str(raw.get("side") or "").strip().lower()
            utility_type = str(raw.get("utility_type") or "smoke").strip().lower()
            throw_type = str(raw.get("throw_type") or "stand").strip().lower()
            name = str(raw.get("name") or "").strip()

            if map_name not in MAPS or side not in SIDES or not name:
                skipped += 1
                errors.append(f"Skipped invalid lineup: '{name or 'unnamed'}' ({map_name}/{side}).")
                continue
            if utility_type not in VALID_TYPES:
                utility_type = "smoke"
            if throw_type not in VALID_THROWS:
                throw_type = "stand"

            orig_id = str(raw.get("id") or "").strip() or uuid.uuid4().hex[:12]
            ident = orig_id
            target_json = store.root / map_name / side / f"{ident}.json"
            if target_json.exists():
                ident = f"{orig_id[:8]}_{uuid.uuid4().hex[:4]}"

            saved_images: list[dict[str, str]] = []
            for entry in normalize_images(raw):
                arc_path = entry["path"].replace("\\", "/")
                if not _is_safe_arc_path(arc_path) or arc_path not in names:
                    errors.append(f"Missing/invalid image in archive for '{name}': {arc_path}")
                    continue
                try:
                    data = zf.read(arc_path)
                    ext = Path(arc_path).suffix.lower() or ".png"
                    rel = store.save_image_file(
                        map_name,
                        ident,
                        image_bytes=data,
                        image_ext=ext,
                    )
                    saved_images.append({"label": entry["label"], "path": rel})
                    imported_images += 1
                except (OSError, KeyError, ValueError) as exc:
                    errors.append(f"Could not extract image '{arc_path}': {exc}")

            record: dict[str, Any] = {
                "id": ident,
                "map": map_name,
                "side": side,
                "name": name,
                "utility_type": utility_type,
                "throw_type": throw_type,
                "stand_position": str(raw.get("stand_position") or "").strip(),
                "description": str(raw.get("description") or "").strip(),
                "images": saved_images,
            }
            pin = normalize_map_pin(raw.get("map_pin"))
            if pin is not None:
                record["map_pin"] = pin
            try:
                store.save(record)
                imported_lineups += 1
            except (OSError, ValueError) as exc:
                skipped += 1
                errors.append(f"Failed to save '{name}': {exc}")

    return {
        "lineups": imported_lineups,
        "images": imported_images,
        "skipped": skipped,
        "errors": errors,
    }
