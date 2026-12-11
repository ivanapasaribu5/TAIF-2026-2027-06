"""segmentasi anatomi ulos berbasis zona.

asumsi: gambar sudah diorientasikan vertikal (panjang kain atas-bawah).
susunan dari luar ke dalam:

    rambu_atas            (fringe)
    ujung_atas            (end field)
    pembatas_atas         (border)
    sisi_kiri | pembatas_kiri | badan_tengah | pembatas_kanan | sisi_kanan
    pembatas_bawah        (border)
    ujung_bawah           (end field)
    rambu_bawah           (fringe)

batas zona dicari dari perubahan terbesar pada profil warna-tekstur per baris/kolom.
zona yang tidak terdeteksi tetap dibuat dengan rasio bawaan dan ditandai method="estimated".
"""
import cv2
import numpy as np

DEFAULT_RATIOS = {"rambu": 0.03, "ujung": 0.15, "sisi": 0.08, "pembatas": 0.015}

# jenis zona -> (label laporan, warna bgr)
ZONE_TYPES = {
    "badan_tengah": ("Badan tengah (Central Field)", (255, 0, 255)),
    "sisi_kiri": ("Sisi kiri (Left Side Panel)", (0, 200, 0)),
    "sisi_kanan": ("Sisi kanan (Right Side Panel)", (0, 150, 255)),
    "pembatas": ("Batas/pembatas (Border)", (0, 0, 255)),
    "ujung": ("Bagian ujung (End Field)", (255, 120, 0)),
    "rambu": ("Rumbai (Fringe/Rambu)", (0, 220, 220)),
}

ZONE_ORDER = [
    "rambu_atas", "ujung_atas", "pembatas_atas",
    "sisi_kiri", "pembatas_kiri", "badan_tengah", "pembatas_kanan", "sisi_kanan",
    "pembatas_bawah", "ujung_bawah", "rambu_bawah",
]


def zone_type(name: str) -> str:
    return name if name in ZONE_TYPES else name.rsplit("_", 1)[0]


def _profile(img_bgr: np.ndarray, axis: int) -> np.ndarray:
    """deskriptor per baris (axis=1) atau per kolom (axis=0): mean lab + std luminansi."""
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


def _threshold(score: np.ndarray) -> float:
    pos = score[score > 0]
    if not len(pos):
        return np.inf
    med = np.median(pos)
    mad = np.median(np.abs(pos - med))
    return med + 3 * max(mad, 1e-3)


def _find_boundary(score: np.ndarray, lo: int, hi: int, prefer: str) -> int | None:
    if hi - lo < 3:
        return None
    seg = score[lo:hi]
    cand = np.where(seg > _threshold(score))[0]
    if not len(cand):
        return None
    # ambil puncak terkuat; bila setara, yang paling dekat ke badan
    best = seg[cand].max()
    strong = cand[seg[cand] >= 0.8 * best]
    i = strong.max() if prefer == "inner" else strong.min()
    return lo + int(i)


def _border_width(score: np.ndarray, at: int, n: int, inward: int) -> int | None:
    """lebar pembatas: pita perubahan kuat di batas zona, diukur ke arah badan (inward = +1/-1)."""
    thr = max(_threshold(score), 0.5 * score[at])
    lo, hi = max(2, int(n * 0.005)), max(3, int(n * 0.05))
    k = 0
    while 0 <= at + inward * (k + 1) < n and score[at + inward * (k + 1)] > thr and k < hi:
        k += 1
    return k if k >= lo else None


def _fringe_extent(gray: np.ndarray, from_top: bool, max_ratio: float = 0.12) -> int:
    """panjang rambu: baris di ujung dengan tekstur dominan vertikal (benang lepas)."""
    h = gray.shape[0]
    limit = int(h * max_ratio)
    g = gray.astype(np.float32)
    gx = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)).mean(axis=1)
    gy = np.abs(cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)).mean(axis=1)
    ratio = gx / (gy + 1e-3)
    # kain bergaris vertikal juga punya rasio tinggi, jadi bandingkan dengan median kain
    thr = max(2.5, 2.0 * float(np.median(ratio)))
    rows = range(limit) if from_top else range(h - 1, h - 1 - limit, -1)
    n = 0
    for r in rows:
        if ratio[r] > thr:
            n += 1
        else:
            break
    return n if n >= max(3, int(h * 0.01)) else 0


def segment_zones(img_bgr: np.ndarray) -> dict:
    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    m = {}

    def est(v, name):
        m[name] = "detected" if v else "estimated"
        return v

    # rambu
    r_top = est(_fringe_extent(gray, True), "rambu_atas") or max(2, int(h * DEFAULT_RATIOS["rambu"]))
    r_bot = est(_fringe_extent(gray, False), "rambu_bawah") or max(2, int(h * DEFAULT_RATIOS["rambu"]))

    # ujung: batas ujung -> badan
    row_score = _change_score(_profile(img_bgr, axis=1), max(3, h // 40))
    top = est(_find_boundary(row_score, r_top + int(h * 0.04), int(h * 0.35), "inner"), "ujung_atas") \
        or r_top + int(h * DEFAULT_RATIOS["ujung"])
    bot = est(_find_boundary(row_score, int(h * 0.65), h - r_bot - int(h * 0.04), "outer"), "ujung_bawah") \
        or h - r_bot - int(h * DEFAULT_RATIOS["ujung"])

    # pembatas horizontal: pita perubahan di batas ujung, ke arah badan
    d_pb = max(2, int(h * DEFAULT_RATIOS["pembatas"]))
    bt = est(_border_width(row_score, top, h, +1) if m["ujung_atas"] == "detected" else None, "pembatas_atas") or d_pb
    bb = est(_border_width(row_score, bot, h, -1) if m["ujung_bawah"] == "detected" else None, "pembatas_bawah") or d_pb
    y0, y1 = top + bt, bot - bb

    # sisi kiri/kanan dalam rentang badan
    body = img_bgr[y0:y1]
    col_score = _change_score(_profile(body, axis=0), max(3, w // 40))
    left = est(_find_boundary(col_score, int(w * 0.02), int(w * 0.25), "inner"), "sisi_kiri") \
        or int(w * DEFAULT_RATIOS["sisi"])
    right = est(_find_boundary(col_score, int(w * 0.75), int(w * 0.98), "outer"), "sisi_kanan") \
        or w - int(w * DEFAULT_RATIOS["sisi"])

    d_pv = max(2, int(w * DEFAULT_RATIOS["pembatas"]))
    bl = est(_border_width(col_score, left, w, +1) if m["sisi_kiri"] == "detected" else None, "pembatas_kiri") or d_pv
    br = est(_border_width(col_score, right, w, -1) if m["sisi_kanan"] == "detected" else None, "pembatas_kanan") or d_pv
    m["badan_tengah"] = "residual"

    boxes = {
        "rambu_atas": (0, 0, w, r_top),
        "ujung_atas": (0, r_top, w, top - r_top),
        "pembatas_atas": (0, top, w, bt),
        "sisi_kiri": (0, y0, left, y1 - y0),
        "pembatas_kiri": (left, y0, bl, y1 - y0),
        "badan_tengah": (left + bl, y0, right - br - left - bl, y1 - y0),
        "pembatas_kanan": (right - br, y0, br, y1 - y0),
        "sisi_kanan": (right, y0, w - right, y1 - y0),
        "pembatas_bawah": (0, bot - bb, w, bb),
        "ujung_bawah": (0, bot, w, h - r_bot - bot),
        "rambu_bawah": (0, h - r_bot, w, r_bot),
    }

    zones = {}
    for name in ZONE_ORDER:
        x, y, bw, bh = boxes[name]
        if bw < 1 or bh < 1:
            continue
        t = zone_type(name)
        zones[name] = {
            "type": t,
            "label": ZONE_TYPES[t][0],
            "bbox": [int(x), int(y), int(bw), int(bh)],
            "area_ratio": round(bw * bh / (w * h), 4),
            "method": m[name],
        }
    return zones


def crop_zone(img: np.ndarray, zone: dict) -> np.ndarray:
    x, y, w, h = zone["bbox"]
    return img[y:y + h, x:x + w]


def _text(img, s, org, scale, color, thick=1):
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), thick + 2, cv2.LINE_AA)
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


def draw_zones(img_bgr: np.ndarray, zones: dict, alpha: float = 0.35) -> np.ndarray:
    """overlay warna per jenis zona + nomor di gambar, legenda di kanan."""
    h, w = img_bgr.shape[:2]
    f = max(1, round(max(h, w) / 1500))  # skala teks/garis untuk gambar besar (kristik)
    overlay = img_bgr.copy()
    vis = img_bgr.copy()
    for name, z in zones.items():
        x, y, bw, bh = z["bbox"]
        color = ZONE_TYPES[z["type"]][1]
        cv2.rectangle(overlay, (x, y), (x + bw - 1, y + bh - 1), color, -1)
    vis = cv2.addWeighted(overlay, alpha, vis, 1 - alpha, 0)
    for name, z in zones.items():
        x, y, bw, bh = z["bbox"]
        color = ZONE_TYPES[z["type"]][1]
        style = (2 if z["method"] != "estimated" else 1) * f
        cv2.rectangle(vis, (x, y), (x + bw - 1, y + bh - 1), color, style)

    names = list(zones)
    for i, name in enumerate(names, 1):
        x, y, bw, bh = zones[name]["bbox"]
        cx, cy = x + bw // 2, y + bh // 2
        _text(vis, str(i), (cx - 6 * f, cy + 6 * f), 0.5 * f, (0, 0, 0), f)

    # legenda
    lw, lh = 420 * f, 26 * f
    legend = np.full((max(h, 70 * f + lh * (len(names) + len(ZONE_TYPES) + 2)), lw, 3), 255, np.uint8)
    _text(legend, "Zona (nomor di gambar)", (10 * f, 24 * f), 0.55 * f, (0, 0, 0), 2 * f)
    yy = 50 * f
    for i, name in enumerate(names, 1):
        z = zones[name]
        cv2.rectangle(legend, (10 * f, yy - 14 * f), (28 * f, yy + 2 * f), ZONE_TYPES[z["type"]][1], -1)
        tag = "" if z["method"] in ("detected", "residual") else " (estimasi)"
        _text(legend, f"{i}. {name}{tag}", (36 * f, yy), 0.45 * f, (0, 0, 0), f)
        yy += lh
    yy += 10 * f
    _text(legend, "Jenis zona", (10 * f, yy), 0.55 * f, (0, 0, 0), 2 * f)
    yy += lh
    for t, (label, color) in ZONE_TYPES.items():
        cv2.rectangle(legend, (10 * f, yy - 14 * f), (28 * f, yy + 2 * f), color, -1)
        _text(legend, label, (36 * f, yy), 0.45 * f, (0, 0, 0), f)
        yy += lh
    _text(legend, "garis tipis = estimasi (tidak terdeteksi)", (10 * f, yy + 6 * f), 0.4 * f, (90, 90, 90), f)

    vis = np.pad(vis, ((0, legend.shape[0] - h), (0, 0), (0, 0)), constant_values=255)
    return np.hstack([vis, legend])
