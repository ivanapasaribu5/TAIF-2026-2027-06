"""Image validation, SHA-256 hashing, and dataset manifest management."""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path
from typing import Any, Literal

import numpy as np
from PIL import Image
from pydantic import BaseModel


SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


class ImageMetadata(BaseModel):
    file_path: str
    filename: str
    sha256: str
    format: str
    mode: str
    width: int
    height: int
    has_alpha: bool
    file_size_bytes: int
    is_valid: bool
    validation_errors: list[str]


class DatasetManifestRow(BaseModel):
    design_id: str
    dataset_group: Literal["A", "B", "unassigned"] = "unassigned"
    subset: str = ""
    origin_function: str = "unknown"
    ulos_type: str = "unknown"
    file_path: str
    sha256: str
    image_format: str
    width: int
    height: int
    mode_param: str | None = None
    variation: str = "base"
    completeness_status: Literal["lengkap", "belum_lengkap", "invalid"] = "belum_lengkap"
    verification_status: Literal["belum_diperiksa", "terverifikasi", "ditolak"] = "belum_diperiksa"


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_and_load_image(path: Path) -> tuple[ImageMetadata, np.ndarray | None]:
    """Validate an image file and load it as RGBA numpy array (uint8, HxWx4)."""
    errors: list[str] = []
    p = Path(path)
    if not p.exists():
        meta = ImageMetadata(
            file_path=str(p),
            filename=p.name,
            sha256="",
            format="UNKNOWN",
            mode="",
            width=0,
            height=0,
            has_alpha=False,
            file_size_bytes=0,
            is_valid=False,
            validation_errors=[f"File tidak ditemukan: {p}"],
        )
        return meta, None

    if p.suffix.lower() not in SUPPORTED_EXTENSIONS:
        errors.append(f"Ekstensi tidak didukung: {p.suffix}")

    file_size = p.stat().st_size
    if file_size == 0:
        errors.append("Ukuran file 0 byte.")

    sha = compute_sha256(p)
    try:
        with Image.open(p) as im:
            im.load()
            fmt = (im.format or p.suffix.lstrip(".")).upper()
            orig_mode = im.mode
            w, h = im.size
            has_alpha = "A" in orig_mode or (orig_mode == "P" and "transparency" in im.info)
            if w < 2 or h < 2:
                errors.append(f"Dimensi gambar terlalu kecil: {w}x{h}")
            rgba = np.array(im.convert("RGBA"), dtype=np.uint8)
    except Exception as exc:
        meta = ImageMetadata(
            file_path=str(p.resolve()),
            filename=p.name,
            sha256=sha,
            format="INVALID",
            mode="",
            width=0,
            height=0,
            has_alpha=False,
            file_size_bytes=file_size,
            is_valid=False,
            validation_errors=errors + [f"Gagal membaca gambar: {exc}"],
        )
        return meta, None

    meta = ImageMetadata(
        file_path=str(p.resolve()),
        filename=p.name,
        sha256=sha,
        format=fmt,
        mode=orig_mode,
        width=w,
        height=h,
        has_alpha=has_alpha,
        file_size_bytes=file_size,
        is_valid=len(errors) == 0,
        validation_errors=errors,
    )
    return meta, rgba


def determine_completeness(
    is_valid: bool, ulos_type: str, origin_function: str, dataset_group: str
) -> Literal["lengkap", "belum_lengkap", "invalid"]:
    if not is_valid:
        return "invalid"
    if (
        ulos_type
        and ulos_type.lower() not in {"unknown", ""}
        and origin_function
        and origin_function.lower() not in {"unknown", ""}
        and dataset_group in {"A", "B"}
    ):
        return "lengkap"
    return "belum_lengkap"


def read_manifest_csv(csv_path: Path) -> list[dict[str, Any]]:
    """Read an existing dataset manifest CSV (e.g., Kelompok A manifest.csv)."""
    if not csv_path.exists():
        return []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_manifest_csv(rows: list[DatasetManifestRow], csv_path: Path) -> Path:
    """Write a deduplicated manifest CSV from actual dataset records."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(DatasetManifestRow.model_fields.keys())
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row.model_dump())
    return csv_path
