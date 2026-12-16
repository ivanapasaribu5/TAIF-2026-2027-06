"""Background separation and fabric bounding-box detection."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ta06.config import ExtractionParams


@dataclass
class BackgroundResult:
    cropped_rgba: np.ndarray          # Hc x Wc x 4 uint8
    foreground_mask: np.ndarray       # Hc x Wc bool (True = active motif/ink, False = background/transparent)
    fabric_bbox: tuple[int, int, int, int]  # (x, y, w, h) in original image
    background_mode: str              # "alpha_transparent" | "white_background" | "border_color"
    background_rgb: tuple[int, int, int]
    orientation: str                  # "portrait" | "landscape" | "square"


def separate_background(rgba: np.ndarray, params: ExtractionParams) -> BackgroundResult:
    """Separate fabric/motif foreground from background in an RGBA image.

    For ModulLidi PNG RGBA outputs, transparent pixels (alpha < threshold) are
    background while opaque pixels represent active motif/fabric cells.
    For opaque images (JPG/PNG RGB), bright white pixels or dominant border
    pixels are identified as background while keeping the full textile area.
    """
    h, w = rgba.shape[:2]
    alpha = rgba[:, :, 3]
    rgb = rgba[:, :, :3]

    transparent_mask = alpha < params.alpha_foreground_threshold
    transparent_ratio = float(np.mean(transparent_mask))

    if transparent_ratio > 0.01:
        # ModulLidi PNG RGBA style: non-transparent pixels are active motif cells
        fg_full = ~transparent_mask
        bg_mode = "alpha_transparent"
        bg_rgb = (255, 255, 255)
        ys, xs = np.where(fg_full)
        if len(xs) > 0 and len(ys) > 0:
            x0, x1 = int(xs.min()), int(xs.max()) + 1
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            # Preserve exact alignment to 10px grid if the original image is already grid-aligned
            cs = params.cell_size_expected_px
            if w % cs == 0 and h % cs == 0:
                x0 = (x0 // cs) * cs
                y0 = (y0 // cs) * cs
                x1 = min(w, ((x1 + cs - 1) // cs) * cs)
                y1 = min(h, ((y1 + cs - 1) // cs) * cs)
        else:
            x0, y0, x1, y1 = 0, 0, w, h
        cropped = rgba[y0:y1, x0:x1]
        fg_crop = fg_full[y0:y1, x0:x1]
    else:
        # Opaque image (e.g., Modul Pewarnaan, JPEG variation, grayscale motif)
        lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
        # Check border pixels to see if there is a white margin
        border = np.concatenate([lum[0, :], lum[-1, :], lum[:, 0], lum[:, -1]])
        white_border_ratio = float(np.mean(border >= params.white_bg_luminance_threshold))

        if white_border_ratio > 0.5:
            bg_mode = "white_background"
            bg_rgb = (255, 255, 255)
            non_white = lum < params.white_bg_luminance_threshold
            ys, xs = np.where(non_white)
            if len(xs) > 0 and len(ys) > 0:
                x0, x1 = int(xs.min()), int(xs.max()) + 1
                y0, y1 = int(ys.min()), int(ys.max()) + 1
                cs = params.cell_size_expected_px
                if w % cs == 0 and h % cs == 0:
                    x0 = (x0 // cs) * cs
                    y0 = (y0 // cs) * cs
                    x1 = min(w, ((x1 + cs - 1) // cs) * cs)
                    y1 = min(h, ((y1 + cs - 1) // cs) * cs)
            else:
                x0, y0, x1, y1 = 0, 0, w, h
            cropped = rgba[y0:y1, x0:x1]
            fg_crop = non_white[y0:y1, x0:x1]
        else:
            # Full-bleed colored fabric (e.g., Modul Pewarnaan): dominant border color is base fabric
            bg_mode = "border_color"
            border_rgb = np.vstack([rgb[0, :, :], rgb[-1, :, :], rgb[:, 0, :], rgb[:, -1, :]])
            med = np.median(border_rgb, axis=0)
            bg_rgb = (int(round(med[0])), int(round(med[1])), int(round(med[2])))
            dist = np.linalg.norm(rgb.astype(np.float32) - med.astype(np.float32), axis=2)
            # Active motif cells are pixels that differ meaningfully from base fabric color
            fg_full = dist > 25.0
            if float(np.mean(fg_full)) < 0.01:
                # Uniform image fallback: treat all pixels as foreground
                fg_full = np.ones((h, w), dtype=bool)
            x0, y0, x1, y1 = 0, 0, w, h
            cropped = rgba
            fg_crop = fg_full

    ch, cw = cropped.shape[:2]
    if ch > cw * 1.05:
        orientation = "portrait"
    elif cw > ch * 1.05:
        orientation = "landscape"
    else:
        orientation = "square"

    return BackgroundResult(
        cropped_rgba=cropped,
        foreground_mask=fg_crop,
        fabric_bbox=(x0, y0, x1 - x0, y1 - y0),
        background_mode=bg_mode,
        background_rgb=bg_rgb,
        orientation=orientation,
    )
