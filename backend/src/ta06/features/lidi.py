"""Lidi (pick-up stick) identification for DiTenun Modul Lidi outputs.

One binary row pattern = one lidi (thread-lift pattern). The DiTenun generator picks
jmlBaris/2 source rows, mirrors them (a + a[::-1]) and scales 10x.

Two methods:
- manifest_match: when the image is listed in the DiTenun manifest, candidate orders
  from row Hamming distance are re-rendered exactly like CreateImageMotif.imageEven and
  compared pixel-by-pixel with the image.
- row_pattern: otherwise, every unique row pattern of the recovered grid is one lidi.

Ported from src/ulos_extractor/lidi.py (main branch).
"""

from __future__ import annotations

import csv
import io
import itertools
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

WHITE_THR = 200  # ditenun ConvertArrayImage rule: rgb > 200 = white
DITENUN_SCALE = 10  # ditenun ScaleImage
MAX_CANDIDATES = 6  # top lidi classes per position tried during verification


class LidiFeatures(BaseModel):
    method: str  # "manifest_match" | "row_pattern"
    # how cells were turned black/white: "hitam_putih" (non-white = lifted, ditenun rule)
    # or "warna_dasar_lungsin" (colored design: each warp thread's ground color = white, motif = black)
    binarization: str = "hitam_putih"
    grid_status: str | None = None
    n_rows: int
    n_cols: int
    n_unique_lidi: int
    mirror: bool
    usage: dict[str, int]
    sequence: list[int]
    # bit string per lidi number ("1" = lifted), for visualisation
    lidi_patterns: dict[str, str] = Field(default_factory=dict)
    # observed row bits, aligned with sequence
    row_patterns: list[str] = Field(default_factory=list)
    blank_rows: int | None = None
    reuse_ratio: float | None = None
    verified_render: bool | None = None
    renders_tested: int | None = None
    source_image: str | None = None
    n_source_lidi: int | None = None
    equivalent_lidi: list[list[int]] | None = None
    row_hamming: list[int] | None = None
    confidence: float | None = None
    algorithm: str | None = None
    expected: list[int] | None = None
    match_rate: float | None = None
    exact_match: bool | None = None
    index_match: bool | None = None


def binarize(img_bgr: np.ndarray) -> np.ndarray:
    """True = lifted cell (not white)."""
    return ~(img_bgr > WHITE_THR).all(axis=2)


def is_black_white(grid_rgb: np.ndarray, min_ratio: float = 0.95) -> bool:
    """True when nearly every cell is near-white or near-black (a Modul Lidi style output)."""
    flat = grid_rgb.reshape(-1, 3).astype(int)
    white = (flat > WHITE_THR).all(axis=1)
    black = (flat < 80).all(axis=1)
    return float(np.mean(white | black)) >= min_ratio


def binarize_colored(grid_rgb: np.ndarray, max_colors: int = 6) -> np.ndarray:
    """Black/white version of a colored design that keeps the motif shapes.

    Cell colors are clustered in CIELAB. The ground color of each warp thread (lungsin,
    the line of cells along the textile length) is its most common color; cells that
    differ from their thread's ground color are motif (True = black / lifted).
    """
    rows, cols = grid_rgb.shape[:2]
    flat = grid_rgb.astype(np.uint8).reshape(-1, 3)
    uniq, inverse = np.unique(flat, axis=0, return_inverse=True)
    inverse = inverse.ravel()
    if len(uniq) < 2:
        return np.zeros((rows, cols), dtype=bool)
    if len(uniq) <= max_colors:
        # few exact colors (clean PNG): each color is its own cluster
        k = len(uniq)
        idx = inverse.reshape(rows, cols)
    else:
        k = max_colors
        lab_u = cv2.cvtColor(uniq.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
        # cluster a sample of cells, then assign every unique color to its nearest center
        sample = lab_u[inverse[np.random.default_rng(0).choice(len(inverse), min(len(inverse), 20000), replace=False)]]
        cv2.setRNGSeed(0)
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 0.5)
        _, _, centers = cv2.kmeans(sample, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
        nearest = np.argmin(((lab_u[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2), axis=1)
        idx = nearest[inverse].reshape(rows, cols)

    # warp runs along the longer side
    along_rows = rows >= cols
    lines = idx.T if along_rows else idx
    ground = np.array([np.bincount(line, minlength=k).argmax() for line in lines])
    lifted = lines != ground[:, None]
    return lifted.T if along_rows else lifted


def _bits(row: np.ndarray) -> str:
    return "".join("1" if v else "0" for v in row)


def _mirror(seq: list[int]) -> bool:
    return len(seq) > 1 and seq == seq[::-1]


def _usage(seq: list[int]) -> dict[str, int]:
    vals, counts = np.unique(seq, return_counts=True)
    return {f"L{v}": int(c) for v, c in zip(vals, counts)}


def row_patterns(binary: np.ndarray) -> LidiFeatures:
    labels: dict[bytes, int] = {}
    patterns: dict[str, str] = {}
    seq = []
    for row in binary:
        key = np.packbits(row).tobytes() + len(row).to_bytes(4, "little")
        if key not in labels:
            labels[key] = len(labels) + 1
            patterns[str(labels[key])] = _bits(row)
        seq.append(labels[key])
    return LidiFeatures(
        method="row_pattern",
        n_rows=len(seq),
        n_cols=int(binary.shape[1]) if binary.ndim == 2 else 0,
        n_unique_lidi=len(labels),
        blank_rows=int((~binary.any(axis=1)).sum()),
        reuse_ratio=round(1 - len(labels) / len(seq), 4) if seq else 0.0,
        mirror=_mirror(seq),
        usage=_usage(seq),
        sequence=seq,
        lidi_patterns=patterns,
        row_patterns=[_bits(r) for r in binary],
    )


# --- manifest matching (exact re-render of ditenun imageEven) ---

def _source_bgr(src_path: Path, size: tuple[int, int]) -> np.ndarray:
    # ditenun harness: motif converted to L, resized NEAREST, read with cv2.imread(.., 1)
    with Image.open(src_path) as im:
        g = np.array(im.convert("L").resize(size, Image.Resampling.NEAREST))
    return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)


def _jpg(arr: np.ndarray, **kw: Any) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", **kw)
    return buf.getvalue()


def _process_image(im: Image.Image) -> Image.Image:
    a = np.array(im.convert("RGBA"))
    r, g, b = (a[..., i].astype(int) for i in range(3))
    a[(r > 150) & (g > 150) & (b > 200)] = (255, 255, 255, 0)
    r, g, b = (a[..., i].astype(int) for i in range(3))
    a[(r < 150) & (g < 150) & (b < 200)] = (0, 0, 0, 255)
    return Image.fromarray(a, "RGBA")


def _render_ditenun(lidi_rows: list[np.ndarray], order0: list[int]) -> Image.Image:
    mix = np.vstack([lidi_rows[i] for i in order0])
    hasil = Image.open(io.BytesIO(_jpg(mix)))
    return ImageOps.scale(_process_image(hasil), DITENUN_SCALE, resample=0)


def _apply_variation(img: Image.Image, transform: str, value: dict) -> Image.Image:
    if transform.startswith("scale_"):
        f = value["factor"]
        return img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))), Image.Resampling.LANCZOS)
    if transform.startswith("jpeg_"):
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        rgb = Image.alpha_composite(bg, img.convert("RGBA")).convert("RGB")
        data = _jpg(np.array(rgb), quality=value["quality"], subsampling=value.get("subsampling", 0),
                    optimize=False, progressive=False)
        return Image.open(io.BytesIO(data))
    return img


def _same(a: Image.Image, b: Image.Image) -> bool:
    if a.size != b.size:
        return False
    mode = "RGBA" if "A" in b.mode else "RGB"
    return np.array_equal(np.array(a.convert(mode)), np.array(b.convert(mode)))


def _verify(lidi_rows, classes, dist, rows, target, transform, value) -> tuple[list[int] | None, int]:
    """find a mirrored order whose render equals the target; returns (0-based order, renders)."""
    half = rows // 2
    pair = [dist[i] + dist[rows - 1 - i] for i in range(half)]
    tested, n = set(), 0
    ks = list(range(1, min(MAX_CANDIDATES, len(classes)) + 1))
    if len(classes) > MAX_CANDIDATES:
        ks.append(len(classes))
    for k in ks:
        cand = [list(np.argsort(p, kind="stable")[:k]) for p in pair]
        for combo in itertools.product(*cand):
            if combo in tested:
                continue
            tested.add(combo)
            first = [classes[c][0] for c in combo]
            order0 = first + first[::-1]
            n += 1
            if _same(_apply_variation(_render_ditenun(lidi_rows, order0), transform, value), target):
                return order0, n
    return None, n


def match_source(img_bgr: np.ndarray, info: dict, path: Path) -> LidiFeatures:
    w, h = info["input_size"]
    src_bgr = _source_bgr(info["source_path"], (w, h))
    src = binarize(src_bgr)
    cell = img_bgr.shape[1] / w
    rows = int(round(img_bgr.shape[0] / cell))
    cy = np.clip(((np.arange(rows) + 0.5) * cell).astype(int), 0, img_bgr.shape[0] - 1)
    cx = np.clip(((np.arange(w) + 0.5) * cell).astype(int), 0, img_bgr.shape[1] - 1)
    out = binarize(img_bgr[cy][:, cx])

    # identical source rows render identically: one lidi class
    keys: dict[bytes, list[int]] = {}
    for i in range(h):
        keys.setdefault(src_bgr[i].tobytes(), []).append(i)
    classes = list(keys.values())
    cls_of = {i: c for c, members in enumerate(classes) for i in members}
    dist = (out[:, None, :] != src[[c[0] for c in classes]][None, :, :]).sum(axis=2)

    transform, value = info.get("transform", "dasar"), info.get("value", {})
    lidi_rows = [cv2.imdecode(np.frombuffer(_jpg(src_bgr[i:i + 1]), np.uint8), 1) for i in range(h)]
    target = Image.open(path)
    target.load()

    order0, renders = None, 0
    if rows % 2 == 0:
        order0, renders = _verify(lidi_rows, classes, dist, rows, target, transform, value)
    verified = order0 is not None
    if not verified:
        order0 = [0] * rows
        for i in range(rows // 2):
            c = int((dist[i] + dist[rows - 1 - i]).argmin())
            order0[i] = order0[rows - 1 - i] = classes[c][0]
        if rows % 2:
            order0[rows // 2] = classes[int(dist[rows // 2].argmin())][0]
    seq = [i + 1 for i in order0]
    row_dist = [int(dist[r, cls_of[i]]) for r, i in enumerate(order0)]

    def renders_as_target(o0: list[int]) -> bool:
        return _same(_apply_variation(_render_ditenun(lidi_rows, o0), transform, value), target)

    equivalent = [[m + 1 for m in classes[cls_of[i]]] for i in order0]
    if verified:
        # other lidi that render identically at this position (indistinguishable from the image)
        for pos in range(rows // 2):
            eq = []
            for cand in range(h):
                o = order0.copy()
                o[pos] = o[rows - 1 - pos] = cand
                if cand == order0[pos] or renders_as_target(o):
                    eq.append(cand + 1)
            equivalent[pos] = equivalent[rows - 1 - pos] = eq

    res = LidiFeatures(
        method="manifest_match",
        n_rows=rows,
        n_cols=w,
        n_unique_lidi=len({cls_of[i] for i in order0}),
        mirror=_mirror(seq),
        usage=_usage(seq),
        sequence=seq,
        lidi_patterns={str(i + 1): _bits(src[i]) for i in range(h)},
        row_patterns=[_bits(r) for r in out],
        verified_render=verified,
        renders_tested=renders,
        source_image=info["source_path"].name,
        n_source_lidi=h,
        equivalent_lidi=equivalent,
        row_hamming=row_dist,
        confidence=1.0 if verified else round(1 - float(np.mean(row_dist)) / w, 4),
        algorithm=info.get("algorithm"),
    )
    exp = info.get("expected")
    if exp:
        ok = len(exp) == rows
        same = [ok and e in eq for e, eq in zip(exp, equivalent)]
        res.expected = exp
        res.match_rate = round(sum(same) / len(exp), 4) if ok else 0.0
        # exact = ditenun's lidi order re-renders pixel-identical to the image
        res.exact_match = bool(ok and verified and renders_as_target([e - 1 for e in exp]))
        res.index_match = seq == exp
    return res


@lru_cache(maxsize=4)
def load_manifest(manifest: Path, modullidi_dir: Path) -> dict[str, dict]:
    """id_unik -> lidi info, only Modul Lidi output rows (those with lidi_order)."""
    out: dict[str, dict] = {}
    if not manifest.exists():
        return out
    root = manifest.parent
    with manifest.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            p = json.loads(r["parameter_pembangkitan"] or "{}")
            if "lidi_order" not in p:
                continue
            rel = Path(p["source_image"])
            # source motif: dataset copy first, then the ModulLidi repo
            src = root / "motif_asli" / rel.parent.name / rel.name
            if not src.exists():
                src = modullidi_dir / rel
            w, h = map(int, p["input_resize_px"].split("x"))
            out[r["id_unik"]] = {
                "source_path": src,
                "input_size": (w, h),
                "transform": r["transformasi"],
                "value": json.loads(r["nilai_parameter"] or "{}"),
                "expected": p["lidi_order"],
                "algorithm": p.get("mode_algorithm"),
            }
    return out


def find_manifest_entry(image_path: Path, manifest: dict[str, dict]) -> dict | None:
    """match on file stem; uploads are stored as '<design_id>_<original name>'."""
    stem = image_path.stem
    if stem in manifest:
        return manifest[stem]
    for key, info in manifest.items():
        if stem.endswith("_" + key):
            return info
    return None


def extract_lidi(
    image_path: Path,
    rgba: np.ndarray,
    grid_rgb: np.ndarray,
    grid_active: np.ndarray,
    manifest_path: Path,
    modullidi_dir: Path,
    grid_status: str | None = None,
) -> LidiFeatures:
    info = find_manifest_entry(image_path, load_manifest(manifest_path, modullidi_dir))
    if info and info["source_path"].exists():
        # transparent pixels count as white, as in the ditenun output
        alpha = rgba[:, :, 3:4].astype(np.float32) / 255.0
        rgb = rgba[:, :, :3].astype(np.float32) * alpha + 255.0 * (1.0 - alpha)
        img_bgr = cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_RGB2BGR)
        try:
            res = match_source(img_bgr, info, image_path)
            res.grid_status = grid_status
            return res
        except Exception:
            pass  # fall back to row patterns
    if is_black_white(grid_rgb):
        res = row_patterns(grid_active & binarize(grid_rgb[:, :, ::-1]))
    else:
        res = row_patterns(binarize_colored(grid_rgb))
        res.binarization = "warna_dasar_lungsin"
    res.grid_status = grid_status
    return res
