"""Read-only adapter for the ModulLidi repository (DiTenun).

Reads palette codes C001-C035, Ulos characteristics (Harungguan, Sadum, Puca),
and static motif inventories without modifying ModulLidi source code or DB.
"""

from __future__ import annotations

import ast
import colorsys
import time
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel
from skimage.color import rgb2lab

from ta06.config import DEFAULT_MODULLIDI_DIR
from ta06.features.color_naming import name_from_lab


class ThreadPaletteEntry(BaseModel):
    code: str
    hsv: tuple[int, int, int]
    rgb: tuple[int, int, int]
    hex: str
    lab: tuple[float, float, float]
    color_name: str = ""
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
        self._characteristics_cache: list[UlosCharacteristicRecord] | None = None
        self._full_meta_cache: tuple[float, dict[str, Any]] | None = None

    def is_available(self) -> bool:
        return self.repo_dir.exists() and (self.repo_dir / "Website").exists()

    def status(self) -> dict[str, Any]:
        seed_colors = self.repo_dir / "Website" / "management" / "commands" / "seed_colors.py"
        seed_chars = self.repo_dir / "Website" / "management" / "commands" / "seed_characteristics.py"
        motifs_dir = self.repo_dir / "static" / "img" / "motifs"
        palette = self.load_palette() if seed_colors.exists() else []
        characteristics = self.load_characteristics() if seed_chars.exists() else []
        priority_motifs = self.list_motif_assets(priority_only=True) if motifs_dir.exists() else []
        all_motifs = self.list_motif_assets(priority_only=False) if motifs_dir.exists() else []
        colored = self.list_colored_outputs()
        user_imgs = self.list_user_images()
        slices = self.list_row_slices()
        return {
            "available": self.is_available(),
            "repo_path": str(self.repo_dir),
            "seed_colors_found": seed_colors.exists(),
            "palette_count": len(palette),
            "seed_characteristics_found": seed_chars.exists(),
            "characteristics_count": len(characteristics),
            "motif_assets_count": len(all_motifs),
            "priority_motifs_count": len(priority_motifs),
            "non_priority_motifs_count": max(0, len(all_motifs) - len(priority_motifs)),
            "colored_outputs_count": len(colored),
            "user_images_count": len(user_imgs),
            "row_slices_count": len(slices),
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
                    color_name=name_from_lab(lab),
                    source_file=str(seed_path),
                )
            )
        self._palette_cache = entries
        return entries

    def load_characteristics(self) -> list[UlosCharacteristicRecord]:
        """Parse UlosCharacteristic records from ModulLidi seed_characteristics.py via AST."""
        if self._characteristics_cache is not None:
            return self._characteristics_cache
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

        self._characteristics_cache = [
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
        return self._characteristics_cache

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

    def list_user_images(self) -> list[ModulLidiMotifAsset]:
        """List actual user-generated motif/coloring outputs in ModulLidi/Image/ (excluding 1px Baris* slices)."""
        img_dir = self.repo_dir / "Image"
        if not img_dir.exists():
            return []
        assets: list[ModulLidiMotifAsset] = []
        for img_path in sorted(img_dir.rglob("*")):
            if not img_path.is_file() or img_path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
                continue
            lower_stem = img_path.stem.lower()
            # Skip temporary 1-pixel row slices (Baris0.jpg .. Baris35.jpg)
            if lower_stem.startswith("baris"):
                continue
            ulos_type = "Lainnya"
            for candidate in ("Harungguan", "Sadum", "Puca"):
                if candidate.lower() in lower_stem or candidate.lower() in str(img_path.parent).lower():
                    ulos_type = candidate
                    break
            rel_parent = img_path.parent.relative_to(img_dir)
            owner = str(rel_parent) if str(rel_parent) != "." else "root"
            assets.append(
                ModulLidiMotifAsset(
                    filename=img_path.name,
                    path=str(img_path),
                    ulos_type=ulos_type,
                    category=f"user_image:{owner}",
                    size_bytes=img_path.stat().st_size,
                )
            )
        return assets

    def list_row_slices(self) -> list[dict[str, Any]]:
        """Inventory row slice artifacts in ModulLidi/motif_awal/slices/ and Baris*.jpg."""
        slices: list[dict[str, Any]] = []
        slices_dir = self.repo_dir / "motif_awal" / "slices"
        if slices_dir.exists():
            for p in sorted(slices_dir.iterdir()):
                if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                    slices.append({"filename": p.name, "path": str(p), "source": "motif_awal/slices", "size_bytes": p.stat().st_size})
        img_dir = self.repo_dir / "Image"
        if img_dir.exists():
            for p in sorted(img_dir.rglob("Baris*")):
                if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                    slices.append({"filename": p.name, "path": str(p), "source": "Image/Baris", "size_bytes": p.stat().st_size})
        return slices

    def _read_modullidi_env(self) -> dict[str, str]:
        env_map: dict[str, str] = {}
        for fname in (".env", ".env.example"):
            p = self.repo_dir / fname
            if p.exists():
                for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    env_map.setdefault(k.strip(), v.strip().strip('"').strip("'"))
        return env_map

    def load_mysql_metadata(self, limit: int = 100) -> dict[str, Any]:
        """Optionally read Motif & MotifForm1 lidi metadata from ModulLidi MySQL DB (read-only, fast timeout)."""
        env = self._read_modullidi_env()
        host = env.get("DB_HOST", "127.0.0.1")
        if host == "db":
            host = "127.0.0.1"
        port = int(env.get("DB_PORT", "3306") or "3306")
        user = env.get("DB_USER", "root")
        password = env.get("DB_PASSWORD") or env.get("DB_ROOT_PASSWORD") or ""
        db_name = env.get("DB_NAME", "ditenun")

        conn = None
        try:
            try:
                import pymysql  # type: ignore

                conn = pymysql.connect(
                    host=host,
                    port=port,
                    user=user,
                    password=password,
                    database=db_name,
                    connect_timeout=1.5,
                    read_timeout=2.0,
                    cursorclass=pymysql.cursors.DictCursor,
                )
            except ImportError:
                try:
                    import mysql.connector  # type: ignore

                    conn = mysql.connector.connect(
                        host=host,
                        port=port,
                        user=user,
                        password=password,
                        database=db_name,
                        connection_timeout=2,
                    )
                except ImportError:
                    return {
                        "connected": False,
                        "reason": "Driver MySQL (pymysql / mysql-connector-python) tidak terpasang di .venv; menggunakan metadata file & seed lokal.",
                        "motif_form1_records": [],
                        "motif_records": [],
                    }

            cur = conn.cursor(dictionary=True) if not hasattr(conn, "cursorclass") else conn.cursor()
            motif_form1: list[dict[str, Any]] = []
            motifs: list[dict[str, Any]] = []
            try:
                cur.execute(
                    f"SELECT id, user, urutanLidi, urutanLidiAsal, jenisGenerate, jmlBaris, jenisKain, jenisProduk, imgBefore, imgAfter, coloredImage, time FROM website_motifform1 ORDER BY id DESC LIMIT {int(limit)}"
                )
                motif_form1 = [
                    {k: (str(v) if v is not None else None) for k, v in row.items()}
                    for row in cur.fetchall()
                ]
            except Exception:
                pass
            try:
                cur.execute(
                    f"SELECT id, user, raw_url, edit_url, Urutan, jenis, jmlBaris, time FROM website_motif ORDER BY id DESC LIMIT {int(limit)}"
                )
                motifs = [
                    {k: (str(v) if v is not None else None) for k, v in row.items()}
                    for row in cur.fetchall()
                ]
            except Exception:
                pass
            return {
                "connected": True,
                "database": f"{host}:{port}/{db_name}",
                "motif_form1_count": len(motif_form1),
                "motif_count": len(motifs),
                "motif_form1_records": motif_form1,
                "motif_records": motifs,
            }
        except Exception as exc:
            return {
                "connected": False,
                "reason": f"MySQL ModulLidi ({host}:{port}/{db_name}) tidak aktif/tidak terjangkau: {exc}",
                "motif_form1_records": [],
                "motif_records": [],
            }
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def full_metadata(self, include_mysql: bool = False, cache_ttl_seconds: float = 60.0) -> dict[str, Any]:
        """Return complete ModulLidi metadata: characteristics, 35-color palette, inventory, and optional MySQL records."""
        now = time.monotonic()
        if not include_mysql and self._full_meta_cache is not None:
            cached_at, cached_val = self._full_meta_cache
            if (now - cached_at) < cache_ttl_seconds:
                return cached_val

        chars = self.load_characteristics()
        palette = self.load_palette()
        priority_motifs = self.list_motif_assets(priority_only=True)
        all_motifs = self.list_motif_assets(priority_only=False)
        non_priority_motifs = [a for a in all_motifs if a.category.lower() not in {"harungguan", "puca", "sadum"}]
        colored = self.list_colored_outputs()
        user_imgs = self.list_user_images()
        slices = self.list_row_slices()

        by_category: dict[str, int] = {}
        for a in all_motifs:
            by_category[a.category] = by_category.get(a.category, 0) + 1

        res: dict[str, Any] = {
            "available": self.is_available(),
            "repo_path": str(self.repo_dir),
            "characteristics": [c.model_dump() for c in chars],
            "palette": [p.model_dump() for p in palette],
            "supported_modes": {"1": "TabuSearch", "2": "GreedySearch", "3": "RandomSearch", "4": "ACO"},
            "cell_size_expected_px": 10,
            "inventory": {
                "colored_outputs": len(colored),
                "priority_motifs": len(priority_motifs),
                "non_priority_motifs": len(non_priority_motifs),
                "user_images": len(user_imgs),
                "row_slices": len(slices),
                "motifs_by_category": by_category,
                "total_extractable": len(colored) + len(all_motifs) + len(user_imgs),
            },
        }
        if not include_mysql:
            self._full_meta_cache = (now, res)
        else:
            res = dict(res)
            res["mysql_metadata"] = self.load_mysql_metadata()
        return res

    def discover_all_outputs(
        self,
        include_user_images: bool = False,
        include_non_priority: bool = True,
    ) -> list[dict[str, Any]]:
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
                    "category": "coloring_output",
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
                    "category": asset.category,
                    "design_id_prefix": f"ML-{asset.ulos_type[:3].upper()}",
                }
            )

        # 3. Non-priority motifs (admin_collection, geometric, pro_geometric, generated — 51 images)
        if include_non_priority:
            cat_label = {
                "admin_collection": "Koleksi Admin",
                "geometric": "Geometris",
                "pro_geometric": "Pro Geometris",
                "generated": "Generated",
            }
            for asset in self.list_motif_assets(priority_only=False):
                cat_key = asset.category.lower()
                if cat_key in {"harungguan", "puca", "sadum"}:
                    continue
                stem_l = Path(asset.filename).stem.lower()
                inferred_type = cat_label.get(cat_key, asset.category)
                for cand in ("Harungguan", "Sadum", "Puca"):
                    if cand.lower() in stem_l:
                        inferred_type = cand
                        break
                discovered.append(
                    {
                        "path": asset.path,
                        "filename": asset.filename,
                        "ulos_type": inferred_type,
                        "origin_function": "modul_lidi",
                        "dataset_group": "B",
                        "category": asset.category,
                        "design_id_prefix": f"ML-{cat_key[:3].upper()}",
                    }
                )

        # 4. Runtime Django media/ outputs (if ModulLidi Django app has generated new files)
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
                            "category": "media",
                            "design_id_prefix": "ML-MEDIA",
                        }
                    )

        # 5. Full motif in motif_awal/slices (e.g. hasil_akhir.png, excluding 1px slice_* files)
        slices_dir = self.repo_dir / "motif_awal" / "slices"
        if slices_dir.exists():
            for img_path in sorted(slices_dir.iterdir()):
                if (
                    img_path.is_file()
                    and img_path.suffix.lower() in {".png", ".jpg", ".jpeg"}
                    and not img_path.stem.lower().startswith("slice_")
                ):
                    discovered.append(
                        {
                            "path": str(img_path),
                            "filename": img_path.name,
                            "ulos_type": "Lainnya",
                            "origin_function": "modul_lidi",
                            "dataset_group": "B",
                            "category": "motif_awal",
                            "design_id_prefix": "ML-AWAL",
                        }
                    )

        # 6. Historical user outputs in ModulLidi/Image/ (excluding Baris*.jpg 1px slices)
        if include_user_images:
            for asset in self.list_user_images():
                discovered.append(
                    {
                        "path": asset.path,
                        "filename": asset.filename,
                        "ulos_type": asset.ulos_type,
                        "origin_function": "modul_pewarnaan" if "color" in asset.filename.lower() else "modul_lidi",
                        "dataset_group": "B",
                        "category": asset.category,
                        "design_id_prefix": "ML-USR",
                    }
                )

        return discovered
