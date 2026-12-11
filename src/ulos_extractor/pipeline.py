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


def extract(path: Path, max_side: int = 1024, k_colors: int = 5, crop: bool = True,
            lidi_info: dict | None = None) -> tuple[dict, np.ndarray, dict]:
    started = datetime.now(timezone.utc)
    raw = load_image(path)
    oh, ow = raw.shape[:2]
    # grid dibaca dari resolusi asli agar ukuran sel tidak rusak oleh resize
    grid, cells, palette = grid_features(raw)
    lidi, lidi_vis = lidi_features(raw, binarize(palette[cells]), lidi_info, path)
    img = resize_max(raw, max_side)
    bbox = (0, 0, img.shape[1], img.shape[0])
    if crop:
        img, bbox = crop_foreground(img)
    img, rotated = orient_vertical(img)
    h, w = img.shape[:2]

    zones = segment_zones(img)
    for z in zones.values():
        z["features"] = region_features(crop_zone(img, z), k_colors)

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
