import cv2
import numpy as np

# warna acuan; tiga warna utama ulos (bolean): merah, hitam, putih
REFERENCE_COLORS = {
    "merah": (180, 30, 30),
    "merah_tua": (110, 20, 25),
    "hitam": (20, 20, 20),
    "putih": (240, 240, 235),
    "abu_muda": (190, 190, 190),
    "abu_abu": (128, 128, 128),
    "abu_tua": (75, 75, 75),
    "cokelat": (120, 70, 35),
    "emas": (200, 160, 60),
    "kuning": (230, 200, 40),
    "oranye": (230, 120, 30),
    "hijau": (40, 130, 60),
    "biru": (40, 70, 160),
    "biru_tua": (20, 30, 80),
    "biru_muda": (90, 150, 210),
    "biru_langit": (130, 190, 230),
    "nila": (35, 55, 120),
    "toska": (45, 150, 145),
    "cyan": (55, 175, 175),
    "ungu": (110, 50, 120),
    "lavender": (175, 150, 195),
    "magenta": (180, 60, 140),
    "merah_muda": (220, 120, 150),
    "merah_bata": (155, 65, 55),
    "marun": (115, 35, 40),
    "koral": (235, 120, 105),
    "kuning_muda": (245, 220, 130),
    "hijau_muda": (100, 175, 105),
    "hijau_tua": (25, 85, 45),
    "zaitun": (125, 125, 55),
    "lime": (155, 205, 75),
    "cokelat_muda": (165, 115, 75),
    "cokelat_tua": (85, 45, 25),
    "krem": (235, 225, 195),
    "perak": (170, 175, 175),
}


def _rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    px = np.asarray(rgb, dtype=np.uint8).reshape(-1, 1, 3)
    return cv2.cvtColor(px, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)


_REF_NAMES = list(REFERENCE_COLORS)
_REF_LAB = _rgb_to_lab(np.array(list(REFERENCE_COLORS.values())))


def color_name(rgb) -> str:
    lab = _rgb_to_lab(np.array([rgb]))[0]
    return _REF_NAMES[int(np.argmin(np.linalg.norm(_REF_LAB - lab, axis=1)))]


def dominant_colors(img_bgr: np.ndarray, k: int = 5, sample: int = 20000) -> list[dict]:
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    if len(lab) > sample:
        idx = np.random.default_rng(0).choice(len(lab), sample, replace=False)
        lab = lab[idx]
    k = max(1, min(k, len(np.unique(lab, axis=0))))
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 0.5)
    cv2.setRNGSeed(0)
    _, labels, centers = cv2.kmeans(lab, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.ravel(), minlength=k)
    rgb = cv2.cvtColor(centers.astype(np.uint8).reshape(-1, 1, 3), cv2.COLOR_LAB2RGB).reshape(-1, 3)
    out = []
    for i in np.argsort(-counts):
        r, g, b = (int(v) for v in rgb[i])
        out.append({
            "rgb": [r, g, b],
            "hex": f"#{r:02x}{g:02x}{b:02x}",
            "proportion": round(float(counts[i] / counts.sum()), 4),
            "name": color_name((r, g, b)),
        })
    return out


def color_features(img_bgr: np.ndarray, k: int = 5) -> dict:
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[:, :, i].astype(np.float32) for i in range(3))
    hue_hist = cv2.calcHist([hsv], [0], (hsv[:, :, 1] > 40).astype(np.uint8), [18], [0, 180]).ravel()
    hue_hist = hue_hist / hue_hist.sum() if hue_hist.sum() > 0 else hue_hist
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    a, b = lab[:, :, 1] - 128, lab[:, :, 2] - 128
    # colorfulness hasler & susstrunk
    rgb = img_bgr[:, :, ::-1].astype(np.float32)
    rg = rgb[:, :, 0] - rgb[:, :, 1]
    yb = 0.5 * (rgb[:, :, 0] + rgb[:, :, 1]) - rgb[:, :, 2]
    colorfulness = np.hypot(rg.std(), yb.std()) + 0.3 * np.hypot(rg.mean(), yb.mean())

    dom = dominant_colors(img_bgr, k)
    names: dict[str, float] = {}
    for c in dom:
        names[c["name"]] = round(names.get(c["name"], 0) + c["proportion"], 4)

    return {
        "dominant_colors": dom,
        "color_name_distribution": dict(sorted(names.items(), key=lambda x: -x[1])),
        "hue_histogram_18": [round(float(x), 4) for x in hue_hist],
        "hsv_mean": [round(float(x.mean()), 2) for x in (h, s, v)],
        "hsv_std": [round(float(x.std()), 2) for x in (h, s, v)],
        "lab_mean": [round(float(lab[:, :, 0].mean() * 100 / 255), 2), round(float(a.mean()), 2), round(float(b.mean()), 2)],
        "colorfulness": round(float(colorfulness), 2),
    }
