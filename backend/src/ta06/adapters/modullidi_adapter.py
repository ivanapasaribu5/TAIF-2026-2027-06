"""Read-only adapter for the ModulLidi repository (DiTenun).

Reads palette codes C001-C035, Ulos characteristics (Harungguan, Sadum, Puca),
and static motif inventories without modifying ModulLidi source code or DB.
"""

from __future__ import annotations

import ast
import colorsys
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel
from skimage.color import rgb2lab

from ta06.config import DEFAULT_MODULLIDI_DIR


class ThreadPaletteEntry(BaseModel):
    code: str
    hsv: tuple[int, int, int]
    rgb: tuple[int, int, int]
    hex: str
    lab: tuple[float, float, float]
    source_file: str


class UlosCharacteristicRecord(BaseModel):
    name: str
    garis: str
    pola: str
    warna_dominasi: str
    warna_aksen: str
    kontras_warna: str
    source_file: str


class ModulLidiMotifAsset(BaseModel):
    filename: str
    path: str
    ulos_type: str
    category: str
    size_bytes: int


def hsv_deg_to_rgb(h: int, s: int, v: int) -> tuple[int, int, int]:
    """Convert ModulLidi HSV (H:0-360, S:0-100, V:0-100) to sRGB (0-255)."""
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360.0, max(0.0, min(1.0, s / 100.0)), max(0.0, min(1.0, v / 100.0)))
    return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))


def rgb_to_lab_d65(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    """Convert sRGB (0-255) tuple to CIELAB (D65) tuple."""
    arr = np.array([[[rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0]]], dtype=np.float64)
    lab = rgb2lab(arr)[0, 0]
    return float(lab[0]), float(lab[1]), float(lab[2])


class ModulLidiAdapter:
    """Read-only adapter inspecting the local ModulLidi repository."""

    def __init__(self, repo_dir: Path | None = None) -> None:
        self.repo_dir = Path(repo_dir or DEFAULT_MODULLIDI_DIR)
        self._palette_cache: list[ThreadPaletteEntry] | None = None

    def is_available(self) -> bool:
        return self.repo_dir.exists() and (self.repo_dir / "Website").exists()

    def status(self) -> dict[str, Any]:
        seed_colors = self.repo_dir / "Website" / "management" / "commands" / "seed_colors.py"
        seed_chars = self.repo_dir / "Website" / "management" / "commands" / "seed_characteristics.py"
        motifs_dir = self.repo_dir / "static" / "img" / "motifs"
        palette = self.load_palette() if seed_colors.exists() else []
        motifs = self.list_motif_assets() if motifs_dir.exists() else []
        return {
            "available": self.is_available(),
            "repo_path": str(self.repo_dir),
            "seed_colors_found": seed_colors.exists(),
            "palette_count": len(palette),
            "seed_characteristics_found": seed_chars.exists(),
            "motif_assets_count": len(motifs),
            "cell_size_expected_px": 10,
            "supported_modes": {"1": "TabuSearch", "2": "GreedySearch", "3": "RandomSearch", "4": "ACO"},
        }

    def load_palette(self) -> list[ThreadPaletteEntry]:
        """Parse C001-C035 directly from ModulLidi seed_colors.py via AST."""
        if self._palette_cache is not None:
            return self._palette_cache

        seed_path = self.repo_dir / "Website" / "management" / "commands" / "seed_colors.py"
        if not seed_path.exists():
            return []

        tree = ast.parse(seed_path.read_text(encoding="utf-8"))
        raw_pairs: list[tuple[str, str]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "colors_to_seed":
                        val = ast.literal_eval(node.value)
                        if isinstance(val, list):
                            raw_pairs = val

        entries: list[ThreadPaletteEntry] = []
        for code, hsv_str in raw_pairs:
            parts = [int(p.strip()) for p in hsv_str.split(",")]
            h, s, v = parts[0], parts[1], parts[2]
            rgb = hsv_deg_to_rgb(h, s, v)
            hex_str = f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
            lab = rgb_to_lab_d65(rgb)
            entries.append(
                ThreadPaletteEntry(
                    code=code,
                    hsv=(h, s, v),
                    rgb=rgb,
                    hex=hex_str,
                    lab=lab,
                    source_file=str(seed_path),
                )
            )
        self._palette_cache = entries
        return entries

    def load_characteristics(self) -> list[UlosCharacteristicRecord]:
        """Parse UlosCharacteristic records from ModulLidi seed_characteristics.py via AST."""
        seed_path = self.repo_dir / "Website" / "management" / "commands" / "seed_characteristics.py"
        if not seed_path.exists():
            return []

        tree = ast.parse(seed_path.read_text(encoding="utf-8"))
        raw_items: list[dict[str, str]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "characteristics_to_seed":
                        val = ast.literal_eval(node.value)
                        if isinstance(val, list):
                            raw_items = val

        return [
            UlosCharacteristicRecord(
                name=item["NAME"],
                garis=item["garis"],
                pola=item["pola"],
                warna_dominasi=item["warna_dominasi"],
                warna_aksen=item["warna_aksen"],
                kontras_warna=item["kontras_warna"],
                source_file=str(seed_path),
            )
            for item in raw_items
        ]

    def list_motif_assets(self, priority_only: bool = False) -> list[ModulLidiMotifAsset]:
        """List available motif images in ModulLidi/static/img/motifs."""
        motifs_dir = self.repo_dir / "static" / "img" / "motifs"
        if not motifs_dir.exists():
            return []

        priority_map = {"harungguan": "Harungguan", "puca": "Puca", "sadum": "Sadum"}
        assets: list[ModulLidiMotifAsset] = []
        for subdir in sorted(motifs_dir.iterdir()):
            if not subdir.is_dir():
                continue
            key = subdir.name.lower()
            if priority_only and key not in priority_map:
                continue
            ulos_type = priority_map.get(key, subdir.name)
            for img_path in sorted(subdir.iterdir()):
                if img_path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                    assets.append(
                        ModulLidiMotifAsset(
                            filename=img_path.name,
                            path=str(img_path),
                            ulos_type=ulos_type,
                            category=subdir.name,
                            size_bytes=img_path.stat().st_size,
                        )
                    )
        return assets

    def list_colored_outputs(self) -> list[ModulLidiMotifAsset]:
        """List sample colored outputs in ModulLidi/static/ColoringFile/output."""
        out_dir = self.repo_dir / "static" / "ColoringFile" / "output"
        if not out_dir.exists():
            return []
        assets: list[ModulLidiMotifAsset] = []
        for img_path in sorted(out_dir.iterdir()):
            if img_path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                stem = img_path.stem.lower()
                ulos_type = "Unknown"
                for candidate in ("Harungguan", "Sadum", "Puca"):
                    if candidate.lower() in stem:
                        ulos_type = candidate
                        break
                assets.append(
                    ModulLidiMotifAsset(
                        filename=img_path.name,
                        path=str(img_path),
                        ulos_type=ulos_type,
                        category="coloring_output",
                        size_bytes=img_path.stat().st_size,
                    )
                )
        return assets

    def discover_all_outputs(self, include_user_images: bool = False) -> list[dict[str, Any]]:
        """Discover all extractable images from ModulLidi with inferred metadata."""
        discovered: list[dict[str, Any]] = []

        # 1. Colored outputs (Modul Pewarnaan)
        for asset in self.list_colored_outputs():
            discovered.append(
                {
                    "path": asset.path,
                    "filename": asset.filename,
                    "ulos_type": asset.ulos_type,
                    "origin_function": "modul_pewarnaan",
                    "dataset_group": "A",
                    "design_id_prefix": f"ML-CLR-{asset.ulos_type[:3].upper()}",
                }
            )

        # 2. Priority source motifs (Harungguan, Sadum, Puca — 94 images)
        for asset in self.list_motif_assets(priority_only=True):
            discovered.append(
                {
                    "path": asset.path,
                    "filename": asset.filename,
                    "ulos_type": asset.ulos_type,
                    "origin_function": "modul_lidi",
                    "dataset_group": "A",
                    "design_id_prefix": f"ML-{asset.ulos_type[:3].upper()}",
                }
            )

        # 3. Runtime Django media/ outputs (if ModulLidi Django app has generated new files)
        media_dir = self.repo_dir / "media"
        if media_dir.exists():
            for img_path in sorted(media_dir.rglob("*")):
                if img_path.is_file() and img_path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                    lower_name = img_path.stem.lower()
                    ulos_type = "Lainnya"
                    for cand in ("Harungguan", "Sadum", "Puca"):
                        if cand.lower() in lower_name:
                            ulos_type = cand
                            break
                    origin = "modul_pewarnaan" if "color" in lower_name else "modul_lidi"
                    discovered.append(
                        {
                            "path": str(img_path),
                            "filename": img_path.name,
                            "ulos_type": ulos_type,
                            "origin_function": origin,
                            "dataset_group": "B",
                            "design_id_prefix": "ML-MEDIA",
                        }
                    )

        # 4. Optional historical user outputs in ModulLidi/Image/
        if include_user_images:
            img_dir = self.repo_dir / "Image"
            if img_dir.exists():
                for img_path in sorted(img_dir.rglob("*")):
                    if img_path.is_file() and img_path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                        discovered.append(
                            {
                                "path": str(img_path),
                                "filename": img_path.name,
                                "ulos_type": "Lainnya",
                                "origin_function": "modul_lidi",
                                "dataset_group": "B",
                                "design_id_prefix": "ML-USR",
                            }
                        )

        return discovered
