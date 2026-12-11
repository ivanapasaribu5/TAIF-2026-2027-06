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


def _margin(content: np.ndarray, min_len: int) -> int:
    """lebar margin dari tepi: [garis bingkai tipis] + latar polos >= min_len. 0 jika tidak ada."""
    n = len(content)
    i = 0
    while i < n and content[i]:
        i += 1
    if i >= min_len:  # kain langsung menempel di tepi
        return 0
    j = i
    while j < n and not content[j]:
        j += 1
    return j if j - i >= min_len and j < n else 0


def _edge_trim(content: np.ndarray, min_margin: float = 0.03) -> tuple[int, int]:
    n = len(content)
    min_len = max(3, int(n * min_margin))
    return _margin(content, min_len), n - _margin(content[::-1], min_len)


def crop_foreground(img: np.ndarray, tol: float = 18.0) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """crop kain dari latar seragam (foto/scan/margin gambar desain). kembalikan (crop, bbox x,y,w,h).

    latar = warna paling sering di tepi gambar. kolom/baris kain = yang sebagian besar bukan latar;
    hanya margin di tepi yang dibuang, bagian polos di tengah kain tidak.
    """
    h, w = img.shape[:2]
    full = (0, 0, w, h)
    b = max(2, min(h, w) // 50)
    border = np.concatenate([
        img[:b].reshape(-1, 3), img[-b:].reshape(-1, 3),
        img[:, :b].reshape(-1, 3), img[:, -b:].reshape(-1, 3),
    ])
    q = border // 16
    keys, inv, counts = np.unique(q, axis=0, return_inverse=True, return_counts=True)
    bg = border[inv.ravel() == counts.argmax()].astype(np.float32).mean(axis=0)
    is_bg = np.linalg.norm(img.astype(np.float32) - bg, axis=2) < tol * 2

    # baris/kolom polos = >= 99% latar
    x0, x1 = _edge_trim(is_bg.mean(axis=0) < 0.99)
    y0, y1 = _edge_trim(is_bg[:, x0:x1].mean(axis=1) < 0.99)
    cw, ch = x1 - x0, y1 - y0
    # hampir seluruh gambar = kain, atau sisa terlalu kecil -> jangan crop
    if cw * ch < 0.2 * w * h or (cw >= 0.97 * w and ch >= 0.97 * h):
        return img, full
    return img[y0:y1, x0:x1], (x0, y0, cw, ch)


def orient_vertical(img: np.ndarray) -> tuple[np.ndarray, bool]:
    """putar agar sisi panjang ulos vertikal (ujung di atas/bawah)."""
    h, w = img.shape[:2]
    if w > h:
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE), True
    return img, False
