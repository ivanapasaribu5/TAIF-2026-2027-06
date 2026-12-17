"""Indonesian color names for weavers (penenun) who work with names, not hex codes.

Rule-based on sRGB HSV so the result is predictable and explainable: achromatic colors
by brightness, chromatic colors by hue family with tua/muda modifiers and a few names
common in ulos (merah marun, cokelat, kuning keemasan, krem).
"""

from __future__ import annotations

import colorsys


def color_name_id(rgb: tuple[int, int, int]) -> str:
    r, g, b = (c / 255.0 for c in rgb)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    hue = h * 360.0

    # achromatic
    if v < 0.15:
        return "Hitam"
    if s < 0.12 or (s < 0.2 and v < 0.35):
        if v < 0.35:
            return "Abu-abu Tua"
        if v < 0.65:
            return "Abu-abu"
        if v < 0.9:
            return "Abu-abu Muda"
        return "Putih"

    dark = v < 0.45
    light = v > 0.85 and s < 0.45

    if hue < 12 or hue >= 340:
        if dark:
            return "Merah Marun"
        if v < 0.65:
            return "Merah Tua"
        if light:
            return "Merah Muda"
        if s < 0.55:
            return "Merah Pudar"
        return "Merah"
    if hue < 40:
        if light:
            return "Krem" if s < 0.3 else "Jingga Muda"
        if v < 0.6:
            return "Cokelat Tua" if v < 0.35 else "Cokelat"
        if s < 0.5:
            return "Cokelat Muda"
        return "Jingga"
    if hue < 65:
        if light:
            return "Krem" if s < 0.3 else "Kuning Muda"
        if dark:
            return "Cokelat Zaitun"
        if v < 0.8 and s > 0.5:
            return "Kuning Keemasan"
        return "Kuning"
    if hue < 160:
        if dark:
            return "Hijau Tua"
        if light:
            return "Hijau Muda"
        if hue < 90:
            return "Hijau Kekuningan"
        return "Hijau"
    if hue < 195:
        if dark:
            return "Hijau Toska Tua"
        return "Toska Muda" if light else "Toska"
    if hue < 250:
        if dark:
            return "Biru Tua"
        if light:
            return "Biru Muda"
        if v > 0.9 and s < 0.7:
            return "Biru Langit"
        if hue >= 240 and v < 0.6:
            return "Biru Nila"
        return "Biru"
    if hue < 290:
        if dark:
            return "Ungu Tua"
        return "Ungu Muda" if light else "Ungu"
    # 290-340: magenta / pink
    if dark:
        return "Ungu Kemerahan"
    if light:
        return "Merah Muda"
    return "Merah Jambu"
