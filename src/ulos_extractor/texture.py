import cv2
import numpy as np
from skimage.feature import graycomatrix, graycoprops, local_binary_pattern

GLCM_PROPS = ("contrast", "dissimilarity", "homogeneity", "energy", "correlation", "ASM")


def glcm_features(gray: np.ndarray, levels: int = 32) -> dict:
    q = (gray.astype(np.float32) / 256 * levels).astype(np.uint8)
    angles = [0, np.pi / 4, np.pi / 2, 3 * np.pi / 4]
    glcm = graycomatrix(q, distances=[1, 3], angles=angles, levels=levels, symmetric=True, normed=True)
    out = {}
    for p in GLCM_PROPS:
        vals = graycoprops(glcm, p)
        out[p.lower()] = round(float(vals.mean()), 5)
        # per sudut (rata-rata jarak) untuk melihat arah anyaman
        out[f"{p.lower()}_by_angle"] = [round(float(v), 5) for v in vals.mean(axis=0)]
    p = glcm.mean(axis=(2, 3))
    out["entropy"] = round(float(-(p[p > 0] * np.log2(p[p > 0])).sum()), 5)
    return out


def lbp_features(gray: np.ndarray, p: int = 8, r: int = 1) -> dict:
    lbp = local_binary_pattern(gray, p, r, method="uniform")
    hist, _ = np.histogram(lbp, bins=p + 2, range=(0, p + 2), density=True)
    return {
        "lbp_histogram": [round(float(x), 5) for x in hist],
        "lbp_uniformity": round(float((hist ** 2).sum()), 5),
    }


def gabor_features(gray: np.ndarray) -> dict:
    g = gray.astype(np.float32) / 255.0
    energies = {}
    for theta_deg in (0, 45, 90, 135):
        for lambd in (4, 8, 16):
            k = cv2.getGaborKernel((31, 31), lambd * 0.5, np.deg2rad(theta_deg), lambd, 0.5, 0)
            resp = cv2.filter2D(g, cv2.CV_32F, k)
            energies[f"t{theta_deg}_l{lambd}"] = float(np.mean(resp ** 2))
    total = sum(energies.values()) or 1.0
    by_angle = {a: sum(v for k, v in energies.items() if k.startswith(f"t{a}_")) / total for a in (0, 45, 90, 135)}
    return {
        "gabor_energy": {k: round(v, 6) for k, v in energies.items()},
        "gabor_orientation_share": {str(k): round(v, 4) for k, v in by_angle.items()},
        "dominant_orientation_deg": int(max(by_angle, key=by_angle.get)),
    }


def texture_features(img_bgr: np.ndarray, max_side: int = 512) -> dict:
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    s = max_side / max(h, w)
    if s < 1:
        gray = cv2.resize(gray, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    return {
        "glcm": glcm_features(gray),
        "lbp": lbp_features(gray),
        "gabor": gabor_features(gray),
    }
