"""Anatomical fabric zone segmentation (rambu, ujung, pinggir, badan).

Assumes the textile length runs top-to-bottom. Zone boundaries are taken from the
strongest change in the per-row/per-column CIELAB + luminance-texture profile; when no
change is strong enough, default ratios are used.
"""

from __future__ import annotations

import cv2
import numpy as np
from pydantic import BaseModel

DEFAULT_UJUNG_RATIO = 0.15
DEFAULT_PINGGIR_RATIO = 0.08

# landscape images are transposed, so "atas/bawah" become "kiri/kanan" and vice versa
ZONE_LABELS_LANDSCAPE = {
    "rambu_atas": "Rambu Kiri",
    "ujung_atas": "Ujung Kiri",
    "pinggir_kiri": "Pinggir Atas",
    "badan": "Badan",
    "pinggir_kanan": "Pinggir Bawah",
    "ujung_bawah": "Ujung Kanan",
    "rambu_bawah": "Rambu Kanan",
}

ZONE_LABELS = {
    "rambu_atas": "Rambu Atas",
    "ujung_atas": "Ujung Atas",
    "pinggir_kiri": "Pinggir Kiri",
    "badan": "Badan",
    "pinggir_kanan": "Pinggir Kanan",
    "ujung_bawah": "Ujung Bawah",
    "rambu_bawah": "Rambu Bawah",
}


class FabricZone(BaseModel):
    zone_id: str
    label: str
    pixel_bbox: tuple[int, int, int, int]  # (x, y, w, h) in original image
    area_ratio: float
    method: str  # "detected" | "default_ratio" | "residual"


def _profile(img_bgr: np.ndarray, axis: int) -> np.ndarray:
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    mean = lab.mean(axis=axis)
    std = lab[:, :, 0].std(axis=axis)[:, None]
    return np.hstack([mean, std])


def _change_score(desc: np.ndarray, win: int) -> np.ndarray:
    n = len(desc)
    score = np.zeros(n, np.float32)
    c = np.cumsum(np.vstack([np.zeros((1, desc.shape[1])), desc]), axis=0)
    for i in range(win, n - win):
        above = (c[i] - c[i - win]) / win
        below = (c[i + win] - c[i]) / win
        score[i] = np.linalg.norm(above - below)
    return score


def _find_boundary(score: np.ndarray, lo: int, hi: int, prefer_inner_top: bool) -> int | None:
    if hi - lo < 3:
        return None
    pos = score[score > 0]
    if not len(pos):
        return None
    med = float(np.median(pos))
    mad = float(np.median(np.abs(pos - med)))
    thr = med + 3 * max(mad, 1e-3)
    seg = score[lo:hi]
    cand = np.where(seg > thr)[0]
    if not len(cand):
        return None
    # strongest peak; among near-ties take the one closest to the body
    strong = cand[seg[cand] >= 0.8 * seg[cand].max()]
    return lo + int(strong.max() if prefer_inner_top else strong.min())


def _fringe_extent(gray: np.ndarray, from_top: bool, max_ratio: float = 0.12) -> int:
    """Fringe (rambu) length: edge rows dominated by vertical texture (loose threads)."""
    h = gray.shape[0]
    limit = int(h * max_ratio)
    g = gray.astype(np.float32)
    gx = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)).mean(axis=1)
    gy = np.abs(cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)).mean(axis=1)
    ratio = gx / (gy + 1e-3)
    thr = max(2.5, 2.0 * float(np.median(ratio)))
    rows = range(limit) if from_top else range(h - 1, h - 1 - limit, -1)
    n = 0
    for r in rows:
        if ratio[r] > thr:
            n += 1
        else:
            break
    return n if n >= max(3, int(h * 0.01)) else 0


def segment_fabric_zones(
    cropped_rgba: np.ndarray,
    fabric_bbox: tuple[int, int, int, int],
) -> list[FabricZone]:
    """Split the fabric area into anatomical ulos zones, in original-image pixel coordinates."""
    h0, w0 = cropped_rgba.shape[:2]
    if h0 < 20 or w0 < 20:
        return []
    # the textile length is assumed to run along the longer side
    landscape = w0 > h0
    if landscape:
        cropped_rgba = np.ascontiguousarray(np.transpose(cropped_rgba, (1, 0, 2)))
    h, w = cropped_rgba.shape[:2]
    labels = ZONE_LABELS_LANDSCAPE if landscape else ZONE_LABELS

    # composite transparent pixels onto white so they read as background
    alpha = cropped_rgba[:, :, 3:4].astype(np.float32) / 255.0
    rgb = cropped_rgba[:, :, :3].astype(np.float32) * alpha + 255.0 * (1.0 - alpha)
    img_bgr = cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)

    method: dict[str, str] = {}
    r_top = _fringe_extent(gray, True)
    r_bot = _fringe_extent(gray, False)

    row_score = _change_score(_profile(img_bgr, axis=1), max(3, h // 40))
    top = _find_boundary(row_score, r_top + int(h * 0.04), int(h * 0.35), True)
    bot = _find_boundary(row_score, int(h * 0.65), h - r_bot - int(h * 0.04), False)
    method["ujung_atas"] = "detected" if top else "default_ratio"
    method["ujung_bawah"] = "detected" if bot else "default_ratio"
    top = top or r_top + int(h * DEFAULT_UJUNG_RATIO)
    bot = bot or h - r_bot - int(h * DEFAULT_UJUNG_RATIO)

    body = img_bgr[top:bot]
    left = right = None
    if body.shape[0] > 0:
        col_score = _change_score(_profile(body, axis=0), max(3, w // 40))
        left = _find_boundary(col_score, int(w * 0.02), int(w * 0.25), True)
        right = _find_boundary(col_score, int(w * 0.75), int(w * 0.98), False)
    method["pinggir_kiri"] = "detected" if left else "default_ratio"
    method["pinggir_kanan"] = "detected" if right else "default_ratio"
    method["badan"] = "residual"
    left = left or int(w * DEFAULT_PINGGIR_RATIO)
    right = right or w - int(w * DEFAULT_PINGGIR_RATIO)

    boxes = {
        "ujung_atas": (0, r_top, w, top - r_top),
        "pinggir_kiri": (0, top, left, bot - top),
        "badan": (left, top, right - left, bot - top),
        "pinggir_kanan": (right, top, w - right, bot - top),
        "ujung_bawah": (0, bot, w, h - r_bot - bot),
    }
    if r_top:
        boxes = {"rambu_atas": (0, 0, w, r_top), **boxes}
        method["rambu_atas"] = "detected"
    if r_bot:
        boxes["rambu_bawah"] = (0, h - r_bot, w, r_bot)
        method["rambu_bawah"] = "detected"

    fx, fy = fabric_bbox[0], fabric_bbox[1]
    zones: list[FabricZone] = []
    for name, (x, y, bw, bh) in boxes.items():
        if bw <= 2 or bh <= 2:
            continue
        if landscape:
            x, y, bw, bh = y, x, bh, bw
        zones.append(
            FabricZone(
                zone_id=name,
                label=labels[name],
                pixel_bbox=(int(fx + x), int(fy + y), int(bw), int(bh)),
                area_ratio=round(bw * bh / (w * h), 4),
                method=method[name],
            )
        )
    return zones
