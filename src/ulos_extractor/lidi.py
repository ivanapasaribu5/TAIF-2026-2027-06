"""identifikasi penggunaan lidi (modul lidi ditenun).

satu baris pola biner = satu lidi (pola angkat benang). generator ditenun memilih jmlBaris/2
baris input lalu mencerminkannya (a + a[::-1]) dan memperbesar 10x.

verifikasi: kandidat urutan dari jarak hamming dirender ulang persis seperti
CreateImageMotif.imageEven (jpg per baris -> vstack -> jpg -> ProcesImage -> ScaleImage),
lalu dibandingkan piksel per piksel dengan gambar.
"""
import csv
import io
import itertools
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

WHITE_THR = 200  # aturan ConvertArrayImage ditenun: rgb > 200 = putih
DITENUN_SCALE = 10  # ScaleImage ditenun


def binarize(img_bgr: np.ndarray) -> np.ndarray:
    """true = sel terangkat (bukan putih)."""
    return ~(img_bgr > WHITE_THR).all(axis=2)


def _mirror(seq: list[int]) -> bool:
    return len(seq) > 1 and seq == seq[::-1]


def _usage(seq: list[int]) -> dict[str, int]:
    vals, counts = np.unique(seq, return_counts=True)
    return {f"L{v}": int(c) for v, c in zip(vals, counts)}


def row_patterns(binary: np.ndarray) -> dict:
    """tanpa sumber: tiap pola baris unik = satu lidi, diberi nomor sesuai urutan kemunculan."""
    labels: dict[bytes, int] = {}
    seq = []
    for row in binary:
        key = np.packbits(row).tobytes() + len(row).to_bytes(4, "little")
        labels.setdefault(key, len(labels) + 1)
        seq.append(labels[key])
    blank = int((~binary.any(axis=1)).sum())
    return {
        "method": "row_pattern",
        "n_rows": len(seq),
        "n_unique_lidi": len(labels),
        "blank_rows": blank,
        "reuse_ratio": round(1 - len(labels) / len(seq), 4) if seq else 0.0,
        "mirror": _mirror(seq),
        "usage": _usage(seq),
        "sequence": seq,
    }


MAX_CANDIDATES = 6  # kelas lidi teratas per posisi yang dicoba saat verifikasi


def _source_bgr(src_path: Path, size: tuple[int, int]) -> np.ndarray:
    # harness ditenun: motif dikonversi L lalu di-resize NEAREST, dibaca cv2.imread(.., 1)
    with Image.open(src_path) as im:
        g = np.array(im.convert("L").resize(size, Image.Resampling.NEAREST))
    return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)


def _jpg(arr: np.ndarray, **kw) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", **kw)
    return buf.getvalue()


def _process_image(im: Image.Image) -> Image.Image:
    a = np.array(im.convert("RGBA"))
    r, g, b = (a[..., i].astype(int) for i in range(3))
    light = (r > 150) & (g > 150) & (b > 200)
    a[light] = (255, 255, 255, 0)
    r, g, b = (a[..., i].astype(int) for i in range(3))
    a[(r < 150) & (g < 150) & (b < 200)] = (0, 0, 0, 255)
    return Image.fromarray(a, "RGBA")


def render_ditenun(lidi_rows: list[np.ndarray], order0: list[int]) -> Image.Image:
    """tiruan imageEven untuk urutan lidi (indeks 0). lidi_rows: baris hasil jpg (cv2.imread)."""
    mix = np.vstack([lidi_rows[i] for i in order0])
    hasil = Image.open(io.BytesIO(_jpg(mix)))
    return ImageOps.scale(_process_image(hasil), DITENUN_SCALE, resample=0)


def apply_variation(img: Image.Image, transform: str, value: dict) -> Image.Image:
    """tiruan variasi harness kelompok a (skala lanczos, jpeg q dengan alpha -> putih)."""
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
    """cari urutan cermin yang render-nya identik dengan target. kembalikan (urutan indeks 0, jumlah render)."""
    half = rows // 2
    pair = [dist[i] + dist[rows - 1 - i] for i in range(half)]
    tested, n = set(), 0
    ks = list(range(1, min(MAX_CANDIDATES, len(classes)) + 1))
    if len(classes) > MAX_CANDIDATES:
        ks.append(len(classes))  # cadangan: semua kelas
    for k in ks:
        cand = [list(np.argsort(p, kind="stable")[:k]) for p in pair]
        for combo in itertools.product(*cand):
            if combo in tested:
                continue
            tested.add(combo)
            first = [classes[c][0] for c in combo]
            order0 = first + first[::-1]
            n += 1
            if _same(apply_variation(render_ditenun(lidi_rows, order0), transform, value), target):
                return order0, n
    return None, n


def match_source(img_bgr: np.ndarray, info: dict, path: Path | None = None) -> tuple[dict, np.ndarray, np.ndarray]:
    """dengan sumber (manifest): kandidat dari hamming per pasangan baris cermin, lalu verifikasi render ulang."""
    w, h = info["input_size"]
    src_bgr = _source_bgr(info["source_path"], (w, h))
    src = binarize(src_bgr)
    cell = img_bgr.shape[1] / w
    rows = int(round(img_bgr.shape[0] / cell))
    cy = np.clip(((np.arange(rows) + 0.5) * cell).astype(int), 0, img_bgr.shape[0] - 1)
    cx = np.clip(((np.arange(w) + 0.5) * cell).astype(int), 0, img_bgr.shape[1] - 1)
    out = binarize(img_bgr[cy][:, cx])

    # baris sumber identik menghasilkan render identik: satu kelas lidi
    keys: dict[bytes, list[int]] = {}
    for i in range(h):
        keys.setdefault(src_bgr[i].tobytes(), []).append(i)
    classes = list(keys.values())
    cls_of = {i: c for c, members in enumerate(classes) for i in members}
    dist = (out[:, None, :] != src[[c[0] for c in classes]][None, :, :]).sum(axis=2)

    order0, renders = None, 0
    if path is not None and rows % 2 == 0:
        lidi_rows = [cv2.imdecode(np.frombuffer(_jpg(src_bgr[i:i + 1]), np.uint8), 1) for i in range(h)]
        target = Image.open(path)
        target.load()
        order0, renders = _verify(lidi_rows, classes, dist, rows, target,
                                  info.get("transform", "dasar"), info.get("value", {}))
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
    transform, value = info.get("transform", "dasar"), info.get("value", {})

    def renders_as_target(o0: list[int]) -> bool:
        return _same(apply_variation(render_ditenun(lidi_rows, o0), transform, value), target)

    equivalent = [[m + 1 for m in classes[cls_of[i]]] for i in order0]
    if verified:
        # lidi lain yang menghasilkan gambar identik di posisi ini (tidak bisa dibedakan dari gambar)
        for pos in range(rows // 2):
            eq = []
            for cand in range(h):
                o = order0.copy()
                o[pos] = o[rows - 1 - pos] = cand
                if cand == order0[pos] or renders_as_target(o):
                    eq.append(cand + 1)
            equivalent[pos] = equivalent[rows - 1 - pos] = eq

    res = {
        "method": "manifest_match",
        "verified_render": verified,
        "renders_tested": renders,
        "source_image": info["source_path"].name,
        "input_size": [w, h],
        "cell_px": round(cell, 3),
        "n_rows": rows,
        "n_source_lidi": h,
        "n_unique_lidi": len({cls_of[i] for i in order0}),
        "mirror": _mirror(seq),
        "usage": _usage(seq),
        "sequence": seq,
        # semua nomor lidi yang polanya identik dengan lidi terpilih (tidak bisa dibedakan dari gambar)
        "equivalent_lidi": equivalent,
        "row_hamming": row_dist,
        "confidence": 1.0 if verified else round(1 - float(np.mean(row_dist)) / w, 4),
    }
    exp = info.get("expected")
    if exp:
        ok = len(exp) == rows
        same = [ok and e in eq for e, eq in zip(exp, equivalent)]
        res["expected"] = exp
        res["match_rate"] = round(sum(same) / len(exp), 4) if ok else 0.0
        # cocok = urutan lidi ditenun dirender ulang identik piksel dengan gambar
        res["exact_match"] = bool(ok and verified and renders_as_target([e - 1 for e in exp]))
        res["index_match"] = seq == exp
    return res, src, out


def find_manifest(path: Path) -> Path | None:
    for d in [path, *path.parents]:
        m = d / "manifest.csv" if d.is_dir() else None
        if m and m.exists():
            return m
    return None


def load_manifest(manifest: Path) -> dict[str, dict]:
    """id_unik -> info lidi, hanya baris keluaran modul lidi (punya lidi_order)."""
    root = manifest.parent
    out = {}
    with manifest.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            p = json.loads(r["parameter_pembangkitan"] or "{}")
            if "lidi_order" not in p:
                continue
            src = Path(p["source_image"])
            w, h = map(int, p["input_resize_px"].split("x"))
            out[r["id_unik"]] = {
                "source_path": root / "motif_asli" / src.parent.name / src.name,
                "input_size": (w, h),
                "transform": r["transformasi"],
                "value": json.loads(r["nilai_parameter"] or "{}"),
                "expected": p["lidi_order"],
                "mode": p.get("mode"),
                "algorithm": p.get("mode_algorithm"),
            }
    return out


def lidi_features(img_bgr: np.ndarray, cells_binary: np.ndarray, info: dict | None = None,
                  path: Path | None = None) -> tuple[dict, np.ndarray]:
    if info and info["source_path"].exists():
        res, src, out = match_source(img_bgr, info, path)
        res["algorithm"] = info.get("algorithm")
        return res, draw_match(src, out, res)
    res = row_patterns(cells_binary)
    return res, draw_patterns(cells_binary, res)


def _lidi_color(k: int) -> tuple[int, int, int]:
    hue = int((k * 47) % 180)
    c = cv2.cvtColor(np.uint8([[[hue, 200, 220]]]), cv2.COLOR_HSV2BGR)[0, 0]
    return tuple(int(v) for v in c)


def _rows_img(binary: np.ndarray, cell: int) -> np.ndarray:
    img = np.where(binary[..., None], 0, 255).astype(np.uint8).repeat(3, axis=2)
    img = cv2.resize(img, None, fx=cell, fy=cell, interpolation=cv2.INTER_NEAREST)
    if cell >= 4:
        img[::cell, :] = 190
        img[:, ::cell] = 190
    return img


def _text(img, s, org, scale=0.45, color=(30, 30, 30), bold=1):
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, bold, cv2.LINE_AA)


def draw_match(src: np.ndarray, out: np.ndarray, res: dict) -> np.ndarray:
    """atas: lidi sumber (baris motif input). bawah: baris hasil dan lidi yang dipakai."""
    w = src.shape[1]
    cell = int(np.clip(1400 // w, 4, 16))
    rh = max(cell, 14)
    left, pad = 210, 10
    used = set(res["sequence"])

    def panel(binary, labels, title):
        n = len(binary)
        canvas = np.full((40 + n * rh + pad, left + w * cell + pad, 3), 255, np.uint8)
        _text(canvas, title, (pad, 26), 0.55, bold=2)
        rows = _rows_img(binary, cell)
        for i, (lab, col, txt) in enumerate(labels):
            y = 40 + i * rh
            canvas[y:y + cell, left:left + w * cell] = rows[i * cell:(i + 1) * cell]
            if col is not None:
                cv2.rectangle(canvas, (left - 28, y), (left - 8, y + cell - 1), col, -1)
            _text(canvas, txt, (pad, y + min(cell, 14) - 2), 0.42)
        return canvas

    top = panel(src, [
        (k, _lidi_color(k) if k in used else None, f"L{k}" + ("  dipakai" if k in used else ""))
        for k in range(1, len(src) + 1)
    ], f"Lidi sumber: {res['source_image']} ({w}x{len(src)}), {len(used)} dari {len(src)} dipakai")
    exp = res.get("expected") or [None] * len(out)
    bottom = panel(out, [
        (k, _lidi_color(k), f"baris {i + 1}: " + "=".join(f"L{x}" for x in eq) + f"  d={d}"
         + (f" (ditenun:L{e})" if e and e not in eq else ""))
        for i, (k, d, e, eq) in enumerate(zip(res["sequence"], res["row_hamming"], exp, res["equivalent_lidi"]))
    ], "Hasil: urutan " + ",".join(map(str, res["sequence"]))
       + (" | terverifikasi render ulang" if res.get("verified_render") else f" | confidence {res['confidence']}")
       + (f" | ditenun: {','.join(map(str, res['expected']))} -> {'SAMA' if res.get('exact_match') else 'BEDA'}"
          if "exact_match" in res else ""))
    width = max(top.shape[1], bottom.shape[1])
    pad_w = lambda im: np.pad(im, ((0, 0), (0, width - im.shape[1]), (0, 0)), constant_values=255)
    return np.vstack([pad_w(top), np.full((6, width, 3), 120, np.uint8), pad_w(bottom)])


def draw_patterns(binary: np.ndarray, res: dict, max_side: int = 6000) -> np.ndarray:
    """pola biner penuh; strip kiri = warna lidi per baris, angka = nomor lidi."""
    rows, cols = binary.shape
    cell = int(np.clip(max_side // max(rows, cols), 1, 12))
    img = _rows_img(binary, cell)
    strip = 70 if cell >= 8 else 24
    canvas = np.full((img.shape[0] + 40, img.shape[1] + strip, 3), 255, np.uint8)
    canvas[40:, strip:] = img
    for i, k in enumerate(res["sequence"]):
        y = 40 + i * cell
        canvas[y:y + cell, 2:20] = _lidi_color(k)
        if cell >= 12:
            _text(canvas, f"L{k}", (22, y + cell - 2), 0.38)
    _text(canvas, f"{res['n_unique_lidi']} lidi unik / {rows} baris | pakai ulang {res['reuse_ratio']}"
          f" | cermin: {'ya' if res['mirror'] else 'tidak'}", (6, 26), 0.55, bold=2)
    return canvas
