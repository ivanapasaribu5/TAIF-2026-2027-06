"""Perceptual, dynamic Indonesian color naming using CIELAB (D65) & CIEDE2000.

Computes human-readable color names mathematically from actual color values
(HEX, sRGB, or CIELAB) via nearest perceptual CIEDE2000 distance against a
comprehensive set of standard sRGB/W3C/ISCC-NBS reference anchors.
Never relies on static palette code lookup tables.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Iterable

import numpy as np
from skimage.color import deltaE_ciede2000, rgb2lab


# Standard perceptual color anchors: (Indonesian Name, (R, G, B))
# Grounded in W3C/CSS3 & ISCC-NBS perceptual color space coverage.
_COLOR_ANCHORS: tuple[tuple[str, tuple[int, int, int]], ...] = (
    # Achromatic (Netral)
    ("Hitam", (0, 0, 0)),
    ("Hitam Arang", (36, 36, 36)),
    ("Abu-abu Gelap", (74, 74, 74)),
    ("Abu-abu", (128, 128, 128)),
    ("Abu-abu Perak", (184, 184, 184)),
    ("Abu-abu Terang", (222, 222, 222)),
    ("Putih Gading", (245, 243, 236)),
    ("Putih", (255, 255, 255)),
    # Merah & Marun
    ("Merah Marun Gelap", (74, 24, 30)),
    ("Merah Marun", (134, 16, 20)),
    ("Merah Krimson", (184, 20, 44)),
    ("Merah Tua", (158, 22, 22)),
    ("Merah", (210, 30, 28)),
    ("Merah Cerah", (236, 48, 46)),
    ("Merah Bata", (186, 74, 62)),
    ("Merah Muda Tua", (186, 62, 86)),
    ("Merah Mawar", (180, 92, 92)),
    ("Merah Muda", (240, 148, 168)),
    ("Merah Muda Pucat", (250, 208, 218)),
    # Magenta & Fuchsia
    ("Magenta Tua", (174, 14, 82)),
    ("Magenta Cerah", (232, 12, 118)),
    ("Fuchsia", (218, 56, 168)),
    # Oranye & Koral
    ("Merah Oranye", (242, 78, 46)),
    ("Oranye Tua", (204, 86, 18)),
    ("Oranye", (240, 128, 24)),
    ("Oranye Keemasan", (228, 148, 36)),
    ("Oranye Muda", (250, 184, 116)),
    ("Krem Persik", (252, 226, 200)),
    # Cokelat & Krem
    ("Cokelat Sangat Tua", (58, 30, 18)),
    ("Cokelat Tua", (112, 54, 28)),
    ("Cokelat Karat", (148, 68, 34)),
    ("Cokelat", (138, 84, 46)),
    ("Cokelat Muda", (186, 134, 88)),
    ("Krem", (238, 220, 184)),
    # Kuning & Emas
    ("Emas Tua", (176, 132, 0)),
    ("Kuning Emas", (218, 184, 0)),
    ("Kuning", (246, 222, 24)),
    ("Kuning Cerah", (255, 242, 0)),
    ("Kuning Krem", (254, 242, 184)),
    # Hijau & Zaitun
    ("Hijau Zaitun Tua", (88, 96, 30)),
    ("Hijau Zaitun", (134, 146, 42)),
    ("Hijau Limau", (178, 202, 54)),
    ("Hijau Tua", (0, 82, 20)),
    ("Hijau Hutan", (34, 112, 46)),
    ("Hijau Lumut", (80, 136, 72)),
    ("Hijau", (14, 152, 54)),
    ("Hijau Cerah", (18, 228, 76)),
    ("Hijau Muda", (136, 224, 138)),
    ("Hijau Toska Tua", (44, 116, 102)),
    ("Hijau Toska", (44, 168, 152)),
    ("Hijau Mint", (152, 232, 208)),
    # Sian & Biru
    ("Sian Tua", (16, 128, 146)),
    ("Sian", (24, 196, 218)),
    ("Biru Abu-abu Tua", (58, 66, 86)),
    ("Biru Dongker", (24, 38, 84)),
    ("Biru Nila Tua", (56, 44, 138)),
    ("Biru Tua", (28, 66, 142)),
    ("Biru Kobalt", (68, 98, 178)),
    ("Biru", (34, 118, 212)),
    ("Biru Langit", (102, 190, 252)),
    ("Biru Muda", (168, 224, 254)),
    # Ungu & Lavender
    ("Ungu Tua", (78, 34, 118)),
    ("Ungu", (112, 68, 158)),
    ("Ungu Muda", (166, 124, 204)),
    ("Lavender", (212, 194, 240)),
)


def _build_anchor_labs() -> tuple[tuple[str, ...], np.ndarray]:
    names = tuple(name for name, _ in _COLOR_ANCHORS)
    rgbs = np.array([rgb for _, rgb in _COLOR_ANCHORS], dtype=np.float64) / 255.0
    labs = rgb2lab(rgbs.reshape(-1, 1, 3)).reshape(-1, 3)
    return names, labs


_ANCHOR_NAMES, _ANCHOR_LABS = _build_anchor_labs()


def _parse_hex(hex_str: str) -> tuple[int, int, int] | None:
    s = (hex_str or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return None
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return None


def name_from_lab(lab: Iterable[float]) -> str:
    """Return the perceptually nearest Indonesian color name for a CIELAB (D65) coordinate."""
    arr = np.array(list(lab), dtype=np.float64).reshape(1, 3)
    dists = deltaE_ciede2000(_ANCHOR_LABS, np.repeat(arr, len(_ANCHOR_LABS), axis=0))
    idx = int(np.argmin(dists))
    return _ANCHOR_NAMES[idx]


@lru_cache(maxsize=4096)
def name_from_rgb(rgb: tuple[int, int, int]) -> str:
    """Return the perceptually nearest Indonesian color name for an sRGB (0-255) tuple."""
    r = max(0, min(255, int(rgb[0])))
    g = max(0, min(255, int(rgb[1])))
    b = max(0, min(255, int(rgb[2])))
    arr = np.array([[[r / 255.0, g / 255.0, b / 255.0]]], dtype=np.float64)
    lab = rgb2lab(arr)[0, 0]
    return name_from_lab((float(lab[0]), float(lab[1]), float(lab[2])))


@lru_cache(maxsize=4096)
def name_from_hex(hex_str: str) -> str:
    """Return the perceptually nearest Indonesian color name for a HEX color string."""
    rgb = _parse_hex(hex_str)
    if rgb is None:
        return "Tidak Diketahui"
    return name_from_rgb(rgb)
