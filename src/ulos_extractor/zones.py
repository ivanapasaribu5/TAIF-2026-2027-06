"""segmentasi anatomi ulos berbasis zona.

asumsi: gambar sudah diorientasikan vertikal (panjang kain atas-bawah).
zona: rambu (jumbai) atas/bawah, ujung/kepala atas/bawah, pinggir kiri/kanan, badan.
batas zona dicari dari perubahan terbesar pada profil warna-tekstur per baris/kolom;
bila tidak ada perubahan yang cukup kuat, dipakai rasio bawaan.
"""
import cv2
import numpy as np

DEFAULT_RATIOS = {"ujung": 0.15, "pinggir": 0.08}

ZONE_COLORS = {
    "rambu_atas": (200, 200, 0), "rambu_bawah": (200, 200, 0),
    "ujung_atas": (0, 0, 255), "ujung_bawah": (0, 0, 255),
    "pinggir_kiri": (0, 200, 0), "pinggir_kanan": (0, 200, 0),
    "badan": (255, 0, 255),
}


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


def _find_boundary(score: np.ndarray, lo: int, hi: int, prefer: str) -> int | None:
    if hi - lo < 3:
        return None
    seg = score[lo:hi]
    med = np.median(score[score > 0]) if (score > 0).any() else 0
    mad = np.median(np.abs(score[score > 0] - med)) if (score > 0).any() else 0
    thr = med + 3 * max(mad, 1e-3)
    cand = np.where(seg > thr)[0]
    if not len(cand):
        return None
    # ambil puncak terkuat; bila setara, yang paling dekat ke badan
    best = seg[cand].max()
    strong = cand[seg[cand] >= 0.8 * best]
    i = strong.max() if prefer == "inner_top" else strong.min()
    return lo + int(i)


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
    method = {}

    r_top = _fringe_extent(gray, True)
    r_bot = _fringe_extent(gray, False)

    row_score = _change_score(_profile(img_bgr, axis=1), max(3, h // 40))
    top = _find_boundary(row_score, r_top + int(h * 0.04), int(h * 0.35), "inner_top")
    bot = _find_boundary(row_score, int(h * 0.65), h - r_bot - int(h * 0.04), "inner_bottom")
    method["ujung_atas"] = "detected" if top else "default_ratio"
    method["ujung_bawah"] = "detected" if bot else "default_ratio"
    top = top or r_top + int(h * DEFAULT_RATIOS["ujung"])
    bot = bot or h - r_bot - int(h * DEFAULT_RATIOS["ujung"])

    body = img_bgr[top:bot]
    col_score = _change_score(_profile(body, axis=0), max(3, w // 40))
    left = _find_boundary(col_score, int(w * 0.02), int(w * 0.25), "inner_top")
    right = _find_boundary(col_score, int(w * 0.75), int(w * 0.98), "inner_bottom")
    method["pinggir_kiri"] = "detected" if left else "default_ratio"
    method["pinggir_kanan"] = "detected" if right else "default_ratio"
    method["badan"] = "residual"
    left = left or int(w * DEFAULT_RATIOS["pinggir"])
    right = right or w - int(w * DEFAULT_RATIOS["pinggir"])

    boxes = {
        "ujung_atas": (0, r_top, w, top - r_top),
        "ujung_bawah": (0, bot, w, h - r_bot - bot),
        "pinggir_kiri": (0, top, left, bot - top),
        "pinggir_kanan": (right, top, w - right, bot - top),
        "badan": (left, top, right - left, bot - top),
    }
    if r_top:
        boxes["rambu_atas"] = (0, 0, w, r_top)
        method["rambu_atas"] = "detected"
    if r_bot:
        boxes["rambu_bawah"] = (0, h - r_bot, w, r_bot)
        method["rambu_bawah"] = "detected"

    zones = {}
    for name, (x, y, bw, bh) in boxes.items():
        if bw <= 2 or bh <= 2:
            continue
        zones[name] = {
            "bbox": [int(x), int(y), int(bw), int(bh)],
            "area_ratio": round(bw * bh / (w * h), 4),
            "method": method[name],
        }
    return zones


def crop_zone(img: np.ndarray, zone: dict) -> np.ndarray:
    x, y, w, h = zone["bbox"]
    return img[y:y + h, x:x + w]


def draw_zones(img_bgr: np.ndarray, zones: dict) -> np.ndarray:
    vis = img_bgr.copy()
    overlay = img_bgr.copy()
    for name, z in zones.items():
        x, y, w, h = z["bbox"]
        color = ZONE_COLORS.get(name, (255, 255, 255))
        cv2.rectangle(overlay, (x, y), (x + w, y + h), color, -1)
        cv2.rectangle(vis, (x, y), (x + w - 1, y + h - 1), color, 2)
    vis = cv2.addWeighted(overlay, 0.25, vis, 0.75, 0)
    for name, z in zones.items():
        x, y, _, _ = z["bbox"]
        cv2.putText(vis, name, (x + 4, y + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
        cv2.putText(vis, name, (x + 4, y + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    return vis
