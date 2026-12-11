from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from .color import color_features
from .grid import grid_features
from .lidi import binarize, lidi_features
from .preprocess import crop_foreground, load_image, orient_vertical, resize_max
from .shape import shape_features
from .texture import texture_features
from .zones import crop_zone, draw_zones, segment_zones


def region_features(img: np.ndarray, k_colors: int) -> dict:
    return {
        "color": color_features(img, k_colors),
        "texture": texture_features(img),
        "shape": shape_features(img),
    }


def zones_to_cells(zones: dict, crop_bbox, rotated: bool, proc_w: int, base_hw, grid_shape) -> None:
    """bbox zona (koordinat gambar olahan) -> bbox sel kristik [kolom, baris, lebar, tinggi], orientasi asli."""
    bh, bw = base_hw
    gr, gc = grid_shape
    for z in zones.values():
        x, y, w, h = z["bbox"]
        if rotated:  # balik rotasi 90 searah jarum jam
            x, y, w, h = y, proc_w - x - w, h, w
        x, y = x + crop_bbox[0], y + crop_bbox[1]
        c0, c1 = round(x / bw * gc), round((x + w) / bw * gc)
        r0, r1 = round(y / bh * gr), round((y + h) / bh * gr)
        z["cells_bbox"] = [int(c0), int(r0), int(max(c1 - c0, 1)), int(max(r1 - r0, 1))]


def extract(path: Path, max_side: int = 1024, k_colors: int = 5, crop: bool = True,
            lidi_info: dict | None = None) -> tuple[dict, np.ndarray, dict]:
    started = datetime.now(timezone.utc)
    raw = load_image(path)
    oh, ow = raw.shape[:2]
    # grid dibaca dari resolusi asli agar ukuran sel tidak rusak oleh resize
    grid, cells, palette = grid_features(raw)
    lidi, lidi_vis = lidi_features(raw, binarize(palette[cells]), lidi_info, path)
    img = resize_max(raw, max_side)
    base_hw = img.shape[:2]
    bbox = (0, 0, img.shape[1], img.shape[0])
    if crop:
        img, bbox = crop_foreground(img)
    img, rotated = orient_vertical(img)
    h, w = img.shape[:2]

    zones = segment_zones(img)
    for z in zones.values():
        z["features"] = region_features(crop_zone(img, z), k_colors)
    zones_to_cells(zones, bbox, rotated, w, base_hw, cells.shape)

    result = {
        "image": {
            "file": path.name,
            "path": str(path.resolve()),
            "original_size": [ow, oh],
            "processed_size": [w, h],
            "foreground_bbox": [int(v) for v in bbox],
            "rotated_90": rotated,
        },
        "global_features": region_features(img, k_colors),
        "grid": grid,
        "lidi": lidi,
        "zones": zones,
        "provenance": {
            "software": "TAIF-2026-2027-06 ulos_extractor",
            "opencv_version": cv2.__version__,
            "params": {"max_side": max_side, "k_colors": k_colors, "crop": crop},
            "started_at": started.isoformat(),
            "ended_at": datetime.now(timezone.utc).isoformat(),
        },
    }
    return result, draw_zones(img, zones), {"cells": cells, "palette": palette, "lidi_vis": lidi_vis}
