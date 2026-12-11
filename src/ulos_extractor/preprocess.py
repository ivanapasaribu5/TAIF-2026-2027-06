from pathlib import Path

import cv2
import numpy as np

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def list_images(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    return sorted(p for p in path.rglob("*") if p.suffix.lower() in IMAGE_EXTS)


def load_image(path: Path) -> np.ndarray:
    # imdecode handles non-ascii windows paths
    data = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError(f"gagal membaca gambar: {path}")
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.shape[2] == 4:
        alpha = img[:, :, 3:4].astype(np.float32) / 255.0
        white = np.full_like(img[:, :, :3], 255, dtype=np.float32)
        img = (img[:, :, :3] * alpha + white * (1 - alpha)).astype(np.uint8)
    return img


def resize_max(img: np.ndarray, max_side: int) -> np.ndarray:
    h, w = img.shape[:2]
    scale = max_side / max(h, w)
    if scale >= 1:
        return img
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)


def crop_foreground(img: np.ndarray, tol: float = 18.0) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """crop kain dari latar yang seragam (foto/scan). kembalikan (crop, bbox x,y,w,h)."""
    h, w = img.shape[:2]
    b = max(2, min(h, w) // 50)
    border = np.concatenate([
        img[:b].reshape(-1, 3), img[-b:].reshape(-1, 3),
        img[:, :b].reshape(-1, 3), img[:, -b:].reshape(-1, 3),
    ]).astype(np.float32)
    full = (0, 0, w, h)
    # latar tidak seragam -> anggap gambar sudah berupa kain penuh
    if border.std(axis=0).mean() > tol:
        return img, full
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(img.astype(np.float32) - bg, axis=2)
    mask = (dist > tol * 2).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img, full
    x, y, cw, ch = cv2.boundingRect(max(contours, key=cv2.contourArea))
    if cw * ch < 0.2 * w * h:
        return img, full
    return img[y:y + ch, x:x + cw], (x, y, cw, ch)


def orient_vertical(img: np.ndarray) -> tuple[np.ndarray, bool]:
    """putar agar sisi panjang ulos vertikal (ujung di atas/bawah)."""
    h, w = img.shape[:2]
    if w > h:
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE), True
    return img, False
