import cv2
import numpy as np


def _binarize(gray: np.ndarray) -> np.ndarray:
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, bw = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # motif = kelas minoritas
    if (bw > 0).mean() > 0.5:
        bw = 255 - bw
    return cv2.morphologyEx(bw, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))


def classify_polygon(cnt: np.ndarray) -> str:
    peri = cv2.arcLength(cnt, True)
    approx = cv2.approxPolyDP(cnt, 0.03 * peri, True)
    n = len(approx)
    area = cv2.contourArea(cnt)
    circularity = 4 * np.pi * area / (peri ** 2) if peri else 0
    if n == 3:
        return "segitiga"
    if n == 4:
        (_, _), (rw, rh), angle = cv2.minAreaRect(cnt)
        ang = abs(angle) % 90
        if 30 <= ang <= 60:
            return "belah_ketupat"
        ratio = max(rw, rh) / max(1e-6, min(rw, rh))
        return "persegi" if ratio < 1.25 else "persegi_panjang"
    if n >= 8 and circularity > 0.8:
        return "lingkaran"
    # bentuk zigzag/bintang: cekung tajam
    hull = cv2.convexHull(cnt)
    solidity = area / max(1e-6, cv2.contourArea(hull))
    if solidity < 0.6:
        return "zigzag_bintang"
    return "poligon"


def contour_features(bw: np.ndarray, max_shapes_hu: int = 10) -> dict:
    h, w = bw.shape
    contours, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_a, max_a = 0.0003 * h * w, 0.5 * h * w
    contours = [c for c in contours if min_a <= cv2.contourArea(c) <= max_a]
    shape_counts: dict[str, int] = {}
    areas, solidities, aspects = [], [], []
    for c in contours:
        label = classify_polygon(c)
        shape_counts[label] = shape_counts.get(label, 0) + 1
        a = cv2.contourArea(c)
        areas.append(a / (h * w))
        solidities.append(a / max(1e-6, cv2.contourArea(cv2.convexHull(c))))
        _, _, cw, ch = cv2.boundingRect(c)
        aspects.append(cw / max(1, ch))
    largest = sorted(contours, key=cv2.contourArea, reverse=True)[:max_shapes_hu]
    hu = []
    for c in largest:
        m = cv2.HuMoments(cv2.moments(c)).ravel()
        hu.append([round(float(-np.sign(x) * np.log10(abs(x))) if x != 0 else 0.0, 4) for x in m])
    total = sum(shape_counts.values())
    return {
        "motif_count": total,
        "shape_counts": dict(sorted(shape_counts.items(), key=lambda x: -x[1])),
        "dominant_shape": max(shape_counts, key=shape_counts.get) if shape_counts else None,
        "mean_area_ratio": round(float(np.mean(areas)), 6) if areas else 0.0,
        "mean_solidity": round(float(np.mean(solidities)), 4) if solidities else 0.0,
        "mean_aspect_ratio": round(float(np.mean(aspects)), 4) if aspects else 0.0,
        "motif_coverage": round(float((bw > 0).mean()), 4),
        "hu_moments_top": hu,
    }


def line_features(gray: np.ndarray) -> dict:
    edges = cv2.Canny(gray, 50, 150)
    h, w = gray.shape
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=40,
                            minLineLength=max(10, min(h, w) // 20), maxLineGap=4)
    bins = {"horizontal": 0.0, "vertikal": 0.0, "diagonal_kanan": 0.0, "diagonal_kiri": 0.0}
    if lines is not None:
        for x1, y1, x2, y2 in lines.reshape(-1, 4):
            length = np.hypot(x2 - x1, y2 - y1)
            ang = np.degrees(np.arctan2(-(y2 - y1), x2 - x1)) % 180
            if ang < 22.5 or ang >= 157.5:
                bins["horizontal"] += length
            elif 67.5 <= ang < 112.5:
                bins["vertikal"] += length
            elif ang < 67.5:
                bins["diagonal_kanan"] += length
            else:
                bins["diagonal_kiri"] += length
    total = sum(bins.values()) or 1.0
    return {
        "edge_density": round(float((edges > 0).mean()), 4),
        "line_count": 0 if lines is None else int(len(lines)),
        "line_orientation_share": {k: round(v / total, 4) for k, v in bins.items()},
    }


def symmetry_features(gray: np.ndarray) -> dict:
    g = gray.astype(np.float32)

    def corr(a, b):
        a, b = a - a.mean(), b - b.mean()
        d = np.sqrt((a ** 2).sum() * (b ** 2).sum())
        return float((a * b).sum() / d) if d else 0.0

    return {
        "symmetry_left_right": round(corr(g, g[:, ::-1]), 4),
        "symmetry_top_bottom": round(corr(g, g[::-1, :]), 4),
    }


def _period_1d(profile: np.ndarray, min_lag: int = 4) -> tuple[int | None, float]:
    x = profile - profile.mean()
    n = len(x)
    if n < min_lag * 3 or not x.any():
        return None, 0.0
    f = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    ac /= ac[0]
    # puncak lokal pertama setelah ac turun di bawah 0
    below = np.where(ac[min_lag:] < 0)[0]
    start = min_lag + (below[0] if len(below) else 0)
    seg = ac[start: n // 2]
    if len(seg) < 3:
        return None, 0.0
    i = int(np.argmax(seg))
    return int(start + i), round(float(seg[i]), 4)


def periodicity_features(gray: np.ndarray) -> dict:
    g = gray.astype(np.float32)
    px, sx = _period_1d(g.mean(axis=0))
    py, sy = _period_1d(g.mean(axis=1))
    h, w = gray.shape
    return {
        "repeat_period_x_px": px,
        "repeat_period_y_px": py,
        "repeat_period_x_ratio": round(px / w, 4) if px else None,
        "repeat_period_y_ratio": round(py / h, 4) if py else None,
        "repeat_strength_x": sx,
        "repeat_strength_y": sy,
    }


def shape_features(img_bgr: np.ndarray) -> dict:
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    bw = _binarize(gray)
    return {
        "contours": contour_features(bw),
        "lines": line_features(gray),
        "symmetry": symmetry_features(gray),
        "periodicity": periodicity_features(gray),
    }
