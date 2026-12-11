"""representasi grid/kristik: gambar motif dibaca sebagai matriks sel benang."""
import cv2
import numpy as np

from .color import color_name

PITCH_RANGE = (1.5, 40.0)
PITCH_MIN_COHERENCE = 0.5
MAX_COLORS = 16


def _edges(gray: np.ndarray, axis: int) -> np.ndarray:
    d = np.abs(np.diff(gray.astype(np.int16), axis=axis)) > 0
    return np.flatnonzero(d.any(axis=1 - axis)) + 1.0


def estimate_pitch(edges: np.ndarray) -> tuple[float, float, float]:
    """ukuran sel (px, boleh pecahan) dari keselarasan fase posisi tepi. kembalikan (pitch, offset, koherensi)."""
    if len(edges) < 4:
        return 1.0, 0.0, 0.0
    ps = np.arange(*PITCH_RANGE, 0.01)
    z = np.exp(2j * np.pi * edges[None, :] / ps[:, None]).mean(axis=1)
    r = np.abs(z)
    if r.max() < PITCH_MIN_COHERENCE:
        return 1.0, 0.0, float(r.max())
    # kelompok pitch koheren terbesar (pecahan pitch selalu koheren juga), lalu puncaknya
    ok = np.flatnonzero(r >= 0.9 * r.max())
    grp = ok[ok > ok[-1] - int(0.5 / 0.01)]
    i = grp[np.argmax(r[grp])]
    p = float(ps[i])
    offset = (np.angle(z[i]) / (2 * np.pi) * p) % p
    return round(p, 2), float(offset), float(r[i])


def _centers(size: int, pitch: float, offset: float) -> np.ndarray:
    if pitch == 1.0:
        return np.arange(size)
    start = offset - pitch if offset > pitch / 2 else offset
    c = np.arange(start + pitch / 2, size, pitch)
    return np.clip(np.round(c[c >= 0]).astype(int), 0, size - 1)


def to_cells(img_bgr: np.ndarray) -> tuple[np.ndarray, dict]:
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    px, ox, rx = estimate_pitch(_edges(gray, 1))
    py, oy, ry = estimate_pitch(_edges(gray, 0))
    cells = img_bgr[_centers(gray.shape[0], py, oy)][:, _centers(gray.shape[1], px, ox)]
    return cells, {"cell_px": [px, py], "pitch_coherence": [round(rx, 3), round(ry, 3)]}


def quantize(cells: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """matriks indeks warna + palet bgr."""
    flat = cells.reshape(-1, 3)
    palette, idx = np.unique(flat, axis=0, return_inverse=True)
    if len(palette) > MAX_COLORS:
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
        _, idx, centers = cv2.kmeans(flat.astype(np.float32), MAX_COLORS, None, crit, 3, cv2.KMEANS_PP_CENTERS)
        palette = centers.round().astype(np.uint8)
    idx = idx.reshape(cells.shape[:2])
    # urutkan palet berdasar frekuensi, indeks 0 = warna latar
    order = np.argsort(-np.bincount(idx.ravel(), minlength=len(palette)))
    remap = np.empty_like(order)
    remap[order] = np.arange(len(order))
    return remap[idx], palette[order]


def _repeat(m: np.ndarray, axis: int, thr: float = 0.9, margin: float = 0.05) -> tuple[int | None, float]:
    """periode ulang (dalam sel): puncak skor pergeseran setelah peluruhan awal; none jika tidak berulang."""
    n = m.shape[axis]
    shifts = np.arange(1, n // 2 + 1)
    if len(shifts) < 3:
        return None, 0.0
    sc = np.array([
        (np.take(m, range(n - s), axis=axis) == np.take(m, range(s, n), axis=axis)).mean() for s in shifts
    ])
    base = float(np.median(sc))
    # lewati pergeseran kecil yang cocok hanya karena garis panjang
    below = np.flatnonzero(sc < base)
    if not len(below):
        return None, round(float(sc.max()), 4)
    rest = slice(below[0], None)
    peak = float(sc[rest].max())
    if peak < thr or peak - base < margin:
        return None, round(peak, 4)
    i = below[0] + int(np.argmax(sc[rest]))
    return int(shifts[i]), round(float(sc[i]), 4)


def _runs(m: np.ndarray) -> dict:
    out = {}
    for name, a in (("horizontal", m), ("vertikal", m.T)):
        lengths = []
        for row in a:
            b = np.flatnonzero(np.diff(row) != 0)
            lengths.extend(np.diff(np.concatenate([[-1], b, [len(row) - 1]])).tolist())
        lengths = np.array(lengths)
        out[name] = {
            "mean_run_cells": round(float(lengths.mean()), 3),
            "max_run_cells": int(lengths.max()),
            "transitions_per_line": round(float((len(lengths) - len(a)) / len(a)), 3),
        }
    return out


def grid_features(img_bgr: np.ndarray) -> tuple[dict, np.ndarray, np.ndarray]:
    cells, meta = to_cells(img_bgr)
    idx, palette = quantize(cells)
    rows, cols = idx.shape
    counts = np.bincount(idx.ravel(), minlength=len(palette)) / idx.size
    rep_y = _repeat(idx, 0)
    rep_x = _repeat(idx, 1)
    feats = {
        **meta,
        "grid_cols": int(cols),
        "grid_rows": int(rows),
        "n_colors": int(len(palette)),
        "palette": [
            {"index": i, "hex": "#%02x%02x%02x" % tuple(int(v) for v in c[::-1]),
             "name": color_name(c[::-1]), "proportion": round(float(p), 4)}
            for i, (c, p) in enumerate(zip(palette, counts))
        ],
        "foreground_ratio": round(float(1 - counts[0]), 4),
        "runs": _runs(idx),
        "repeat_unit_cells": {"y": rep_y[0], "x": rep_x[0], "score_y": rep_y[1], "score_x": rep_x[1]},
        "symmetry_cells": {
            "left_right": round(float((idx == idx[:, ::-1]).mean()), 4),
            "top_bottom": round(float((idx == idx[::-1]).mean()), 4),
        },
    }
    return feats, idx, palette


def draw_chart(idx: np.ndarray, palette: np.ndarray, max_side: int = 8000) -> np.ndarray:
    """pola kristik penuh dengan garis kotak, garis tebal tiap 10 sel."""
    rows, cols = idx.shape
    cell = int(np.clip(max_side // max(rows, cols), 2, 10))
    img = cv2.resize(palette[idx], None, fx=cell, fy=cell, interpolation=cv2.INTER_NEAREST)
    # sel kecil: garis tipis tiap sel akan menutupi motif, jadi hanya garis per 10 sel
    thin = cell >= 4
    for i in range(rows + 1):
        if i % 10 == 0 or thin:
            img[min(i * cell, img.shape[0] - 1), :] = (60, 60, 60) if i % 10 == 0 else (170, 170, 170)
    for j in range(cols + 1):
        if j % 10 == 0 or thin:
            img[:, min(j * cell, img.shape[1] - 1)] = (60, 60, 60) if j % 10 == 0 else (170, 170, 170)
    return img


def repeat_unit(idx: np.ndarray, unit: dict) -> np.ndarray | None:
    if unit["y"] is None and unit["x"] is None:
        return None
    return idx[:unit["y"] or idx.shape[0], :unit["x"] or idx.shape[1]]
