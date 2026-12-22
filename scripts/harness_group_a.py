"""Harness pembangkit Dataset Uji Kelompok A (D1 Modul Lidi & D2 Modul Pewarnaan).

Selaras dengan Proposal TAIF-2026/2027-06 (Subbab 3.3, 3.4, 3.10, dan Tabel B.1-B.2):
- D1: 376 gambar dasar Modul Lidi (PNG RGBA, mode 2, 3, 4; mode 1 dilewati)
- D2: 376 gambar dasar Modul Pewarnaan (94 citra grayscale x 4 palet tetap -> PNG RGB)
- Varian per gambar dasar (9 dibangkitkan, 1 duplikat dihapus -> 8 disimpan):
    1. orig            (PNG asli)
    2. scale_0.5x      (perubahan skala)
    3. scale_0.75x     (perubahan skala)
    4. scale_1.5x      (perubahan skala)
    5. scale_2.0x      (perubahan skala)
    6. jpeg_q95        (D1 diratakan ke RGB(255,255,255))
    7. jpeg_q75        (D1 diratakan ke RGB(255,255,255))
    8. jpeg_q50        (D1 diratakan ke RGB(255,255,255))
    - png_to_jpg_q95   (dibangkitkan sementara, diverifikasi byte-identik dgn jpeg_q95, lalu dihapus)
- Total keluaran bersih: 3.008 gambar D1 + 3.008 gambar D2 = 6.016 gambar (752 duplikat dihapus)
- Manifest: data/inputs/group_a/manifest_a.csv
"""

from __future__ import annotations

import argparse
import csv
import gc
import hashlib
import importlib.util
import inspect
import io
import json
import random
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
from PIL import Image

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[1]

# Konstanta terukur dari Proposal TAIF-2026/2027-06 (Tabel B.1 & B.2)
FINGERPRINT_REL_FILES: tuple[str, ...] = (
    "Website/CreateImageModule.py",
    "Website/ProcessImage.py",
    "Website/Function.py",
    "Website/Coloring.py",
)
PROPOSAL_CODE_FINGERPRINT = (
    "NO_GIT_SHA256-9e7a27a0d509031332d3f0253669c89ca3b41b5a72d82200cf79af366412dc1c"
)

MODE_SEEDS: dict[int, int] = {
    2: 20261123,
    3: 20261124,
    4: 20261125,
}
EXPECTED_MOTIF_COUNTS: dict[str, int] = {
    "Harungguan": 39,
    "Puca": 28,
    "Sadum": 27,
}
CHECK_MODULE_INPUT_DIMS: tuple[tuple[int, int], ...] = (
    (16, 6),
    (24, 8),
    (32, 10),
    (40, 12),
)  # Dalam batas validasi CheckModule.py: lebar 2-140 px, tinggi 6-12 px

# Asumsi default transformasi skala (4 skala + orig + 3 JPEG = 8 varian tersimpan)
DEFAULT_SCALE_FACTORS: tuple[float, ...] = (0.5, 0.75, 1.5, 2.0)
JPEG_QUALITIES: tuple[int, ...] = (95, 75, 50)
WHITE_BG_RGB: tuple[int, int, int] = (255, 255, 255)

# 4 palet tetap (menghindari C003 dan C005 bersamaan karena HSV keduanya identik 18,75,44).
# Sesuaikan daftar kode di bawah jika ingin memakai kombinasi 4 palet persis dari eksekusi 21 Nov 2026.
FIXED_PALETTE_CODES: dict[str, tuple[str, ...]] = {
    "PAL-01": ("C001", "C003", "C010", "C018", "C026", "C035"),
    "PAL-02": ("C002", "C006", "C012", "C020", "C028", "C034"),
    "PAL-03": ("C004", "C008", "C014", "C022", "C030", "C033"),
    "PAL-04": ("C007", "C011", "C016", "C024", "C031", "C032"),
}

MANIFEST_COLUMNS: tuple[str, ...] = (
    "sample_id",
    "subset",
    "base_id",
    "ulos_type",
    "module_function",
    "mode",
    "palette_id",
    "seed",
    "source_motif_path",
    "variant",
    "transform_param",
    "image_format",
    "has_alpha",
    "width_px",
    "height_px",
    "sha256",
    "base_sha256",
    "file_size_bytes",
    "dedup_note",
    "versi_kode",
    "generated_at_utc",
    "output_path",
)


@dataclass(frozen=True)
class MotifEntry:
    ulos_type: str
    path: Path
    unique_intensities: int


@dataclass(frozen=True)
class LocalModulLidi:
    root: Path
    create_image: ModuleType
    process_image: ModuleType
    function: ModuleType
    apply_coloring_fn: Any
    check_module: ModuleType | None


# ============================================================================
# Utilitas deterministik, hashing, dan pembersihan aman Windows (WinError 32)
# ============================================================================


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def rel_posix(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def safe_remove_dir(path: Path, retries: int = 5, delay_s: float = 0.25) -> None:
    """Hapus folder sementara dengan pelepasan handle eksplisit (mitigasi WinError 32)."""
    if not path.exists():
        return
    gc.collect()
    for attempt in range(1, retries + 1):
        try:
            shutil.rmtree(path)
            return
        except PermissionError:
            if attempt == retries:
                raise
            gc.collect()
            time.sleep(delay_s * attempt)


def compute_code_fingerprint(modul_lidi_root: Path) -> str:
    """Hitung fingerprint SHA-256 gabungan 4 berkas sumber sesuai Tabel B.2."""
    missing = [rel for rel in FINGERPRINT_REL_FILES if not (modul_lidi_root / rel).exists()]
    if missing:
        raise FileNotFoundError(
            f"Berkas sumber Modul Lidi tidak lengkap di {modul_lidi_root}: {missing}"
        )
    h = hashlib.sha256()
    for rel in FINGERPRINT_REL_FILES:
        h.update((modul_lidi_root / rel).read_bytes())
    return f"NO_GIT_SHA256-{h.hexdigest()}"


def _load_module_from_file(mod_name: str, file_path: Path) -> ModuleType:
    if not file_path.exists():
        raise FileNotFoundError(f"Modul tidak ditemukan: {file_path}")
    spec = importlib.util.spec_from_file_location(mod_name, str(file_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Gagal memuat spesifikasi modul: {file_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _extract_apply_coloring_fn(coloring_path: Path) -> Any:
    """Muat fungsi `apply_coloring` asli dari Website/Coloring.py secara terisolasi (tanpa Django/pymoo/openai)."""
    import ast
    from skimage.color import hsv2rgb

    src = coloring_path.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(src, filename=str(coloring_path))
    fn_src: str | None = None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "apply_coloring":
            fn_src = ast.get_source_segment(src, node)
            break
    if not fn_src:
        raise AttributeError(f"Fungsi `apply_coloring` tidak ditemukan di {coloring_path}")
    ns: dict[str, Any] = {"np": np, "hsv2rgb": hsv2rgb}
    exec(compile(fn_src, str(coloring_path), "exec"), ns)
    return ns["apply_coloring"]


def load_local_modul_lidi(modul_lidi_root: Path) -> LocalModulLidi:
    """Muat salinan kode lokal Modul Lidi & Pewarnaan (tanpa mengubah kode sumber)."""
    if not modul_lidi_root.exists():
        raise FileNotFoundError(f"Folder sumber Modul Lidi tidak ditemukan: {modul_lidi_root}")
    root_str = str(modul_lidi_root.resolve())
    if root_str not in sys.path:
        sys.path.insert(0, root_str)

    # Buat paket virtual Website agar relative import (.Function, .ProcessImage) di CreateImageModule.py bekerja
    pkg = ModuleType("Website")
    pkg.__path__ = [str((modul_lidi_root / "Website").resolve())]
    sys.modules["Website"] = pkg

    func_mod = _load_module_from_file("Website.Function", modul_lidi_root / "Website/Function.py")
    proc_mod = _load_module_from_file("Website.ProcessImage", modul_lidi_root / "Website/ProcessImage.py")
    create_mod = _load_module_from_file("Website.CreateImageModule", modul_lidi_root / "Website/CreateImageModule.py")
    apply_coloring_fn = _extract_apply_coloring_fn(modul_lidi_root / "Website/Coloring.py")
    check_path = modul_lidi_root / "Website/CheckModule.py"
    check_mod = _load_module_from_file("Website.CheckModule", check_path) if check_path.exists() else None

    return LocalModulLidi(
        root=modul_lidi_root,
        create_image=create_mod,
        process_image=proc_mod,
        function=func_mod,
        apply_coloring_fn=apply_coloring_fn,
        check_module=check_mod,
    )


def inspect_sources(modul_lidi_root: Path) -> None:
    """Tampilkan daftar fungsi & signature di Website/*.py secara statis (AST) tanpa perlu eksekusi import Django/pants."""
    import ast

    rel_files = (
        "Website/CreateImageModule.py",
        "Website/ProcessImage.py",
        "Website/Function.py",
        "Website/Coloring.py",
        "Website/CheckModule.py",
    )
    print(f"=== INSPEKSI SIGNATURE MODUL LOKAL (AST): {modul_lidi_root} ===")
    for rel in rel_files:
        fpath = modul_lidi_root / rel
        if not fpath.exists():
            print(f"\n[{rel}] (tidak ditemukan)")
            continue
        tree = ast.parse(fpath.read_text(encoding="utf-8", errors="replace"), filename=str(fpath))
        imports: list[str] = []
        funcs: list[str] = []
        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
            elif isinstance(node, ast.FunctionDef):
                sig = ast.unparse(node.args)
                funcs.append(f"def {node.name}({sig})")
        print(f"\n[{rel}]")
        if imports:
            print(f"  imports: {', '.join(sorted(set(imports)))}")
        if not funcs:
            print("  (tidak ada fungsi top-level)")
        for f_sig in funcs:
            print(f"  {f_sig}")


# ============================================================================
# Muat motif grayscale (94 citra: 39/28/27) dan 4 palet tetap DiTenun
# ============================================================================


def find_grayscale_motifs(motifs_root: Path, strict_counts: bool = True) -> list[MotifEntry]:
    if not motifs_root.exists():
        raise FileNotFoundError(
            f"Folder 94 citra motif grayscale tidak ditemukan: {motifs_root}. "
            "Berikan path via --motifs-dir."
        )

    entries: list[MotifEntry] = []
    counts: dict[str, int] = {k: 0 for k in EXPECTED_MOTIF_COUNTS}
    subdirs = {d.name.lower(): d for d in motifs_root.iterdir() if d.is_dir()}

    for ulos_type, expected_n in EXPECTED_MOTIF_COUNTS.items():
        folder = subdirs.get(ulos_type.lower())
        if folder is None:
            raise FileNotFoundError(
                f"Subfolder '{ulos_type}' tidak ditemukan di {motifs_root}. "
                f"Subfolder terdeteksi: {sorted(subdirs.keys())}"
            )
        pngs = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".png")
        counts[ulos_type] = len(pngs)
        for p in pngs:
            with Image.open(p) as im:
                gray = np.array(im.convert("L"), dtype=np.uint8)
            uniq_n = int(np.unique(gray).size)
            if not (4 <= uniq_n <= 10):
                raise ValueError(
                    f"Citra {p} memiliki {uniq_n} intensitas unik (di luar rentang Tabel 3.1: 4-10)."
                )
            entries.append(MotifEntry(ulos_type=ulos_type, path=p, unique_intensities=uniq_n))

    if strict_counts and counts != EXPECTED_MOTIF_COUNTS:
        raise ValueError(
            f"Jumlah citra motif tidak sesuai Tabel B.2 (target {EXPECTED_MOTIF_COUNTS}, aktual {counts})."
        )
    return entries


def load_fixed_palettes(palette_json_path: Path) -> dict[str, list[tuple[int, int, int]]]:
    """Muat 4 palet tetap dalam format HSV (H: 0-360, S: 0-100, V: 0-100) sesuai apply_coloring()."""
    doc = json.loads(palette_json_path.read_text(encoding="utf-8"))
    by_code = {c["code"]: tuple(int(v) for v in c["hsv"]) for c in doc["colors"]}
    if len(by_code) != 35:
        raise ValueError(f"Palet DiTenun harus 35 warna (C001-C035), ditemukan {len(by_code)}.")
    palettes: dict[str, list[tuple[int, int, int]]] = {}
    for pal_id, codes in FIXED_PALETTE_CODES.items():
        palettes[pal_id] = [by_code[code] for code in codes]
    return palettes


# ============================================================================
# ADAPTER LOKAL DITENUN (Terikat ke CreateImageMotif.imageEven & apply_coloring)
# ============================================================================


def generate_d1_image(
    mods: LocalModulLidi,
    input_jpg: Path,
    mode: int,
    seed: int,
    work_dir: Path,
) -> Image.Image:
    """Adapter pemanggilan Modul Lidi lokal (CreateImageMotif.imageEven mode 2, 3, 4) -> PNG RGBA."""
    import os

    if mode not in (2, 3, 4):
        raise ValueError(f"Mode {mode} tidak diizinkan (Tabel B.2 hanya memakai mode 2, 3, 4).")
    assert input_jpg.suffix == ".jpg", f"Input Modul Lidi wajib '.jpg' huruf kecil: {input_jpg}"

    random.seed(seed)
    np.random.seed(seed)

    with Image.open(input_jpg) as im:
        img_h = im.height

    media_dir = work_dir / "media"
    image_dir = work_dir / "Image"
    media_dir.mkdir(parents=True, exist_ok=True)
    image_dir.mkdir(parents=True, exist_ok=True)

    staged_jpg = media_dir / input_jpg.name
    if staged_jpg.resolve() != input_jpg.resolve():
        shutil.copy2(input_jpg, staged_jpg)

    jml_baris = max(4, (img_h if img_h % 2 == 0 else img_h - 1))
    creator_cls = mods.create_image.CreateImageMotif

    prev_cwd = Path.cwd()
    os.chdir(work_dir)
    try:
        creator = creator_cls(
            fullpath=str(staged_jpg),
            namaMotif=staged_jpg.name,
            jmlBaris=jml_baris,
            Baris=1,
            mode=str(mode),
            username="harness_run",
            sessionName=f"m{mode}",
        )
        rel_out_url, _ = creator.imageEven()
    finally:
        os.chdir(prev_cwd)

    out_path = work_dir / rel_out_url.lstrip("/")
    if not out_path.exists():
        raise FileNotFoundError(f"Keluaran Modul Lidi tidak ditemukan: {out_path}")
    with Image.open(out_path) as im:
        return im.convert("RGBA").copy()


def generate_d2_image(
    mods: LocalModulLidi,
    motif_png: Path,
    palette_hsv: list[tuple[int, int, int]],
    palette_id: str,
    work_dir: Path,
) -> Image.Image:
    """Adapter pemanggilan Modul Pewarnaan lokal (`apply_coloring` di Coloring.py) -> PNG RGB."""
    with Image.open(motif_png) as im:
        gray = np.array(im.convert("L"), dtype=np.uint8)

    uniq_vals = sorted(int(v) for v in np.unique(gray))
    color_dict = {
        val: palette_hsv[idx % len(palette_hsv)]
        for idx, val in enumerate(uniq_vals)
    }
    colored_rgb = mods.apply_coloring_fn(gray, color_dict)
    return Image.fromarray(np.asarray(colored_rgb, dtype=np.uint8), mode="RGB")


# ============================================================================
# Transformasi 8 varian + deduplikasi byte-identik png_to_jpg_q95 vs jpeg_q95
# ============================================================================


def flatten_to_white_rgb(img: Image.Image) -> Image.Image:
    if img.mode == "RGBA" or "A" in img.getbands():
        rgba = img.convert("RGBA")
        canvas = Image.new("RGB", rgba.size, WHITE_BG_RGB)
        canvas.paste(rgba, mask=rgba.split()[3])
        return canvas
    return img.convert("RGB")


def encode_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def encode_jpeg_bytes(rgb_img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    rgb_img.save(buf, format="JPEG", quality=quality, subsampling=2, optimize=False)
    return buf.getvalue()


def save_base_and_variants(
    base_img: Image.Image,
    out_dir: Path,
    subset: str,
    base_id: str,
    ulos_type: str,
    module_function: str,
    mode_val: int | None,
    palette_id: str | None,
    seed_val: int | None,
    source_motif_path: Path,
    versi_kode: str,
    scale_factors: tuple[float, ...],
) -> tuple[list[dict[str, Any]], int]:
    """Simpan 1 gambar dasar + 7 transformasi (4 skala + 3 JPEG) & cek duplikat png_to_jpg_q95."""
    out_dir.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).isoformat()
    is_d1 = subset == "D1"
    resample = Image.Resampling.NEAREST if is_d1 else Image.Resampling.BILINEAR
    resample_name = "nearest" if is_d1 else "bilinear"

    orig_img = base_img.convert("RGBA") if is_d1 else base_img.convert("RGB")
    orig_bytes = encode_png_bytes(orig_img)
    base_sha = sha256_bytes(orig_bytes)

    rows: list[dict[str, Any]] = []
    dedup_removed = 0

    def record_file(variant: str, param: str, ext: str, payload: bytes, im_meta: Image.Image, note: str = "") -> None:
        fpath = out_dir / f"{base_id}_{variant}.{ext}"
        fpath.write_bytes(payload)
        rows.append(
            {
                "sample_id": f"{base_id}_{variant}",
                "subset": subset,
                "base_id": base_id,
                "ulos_type": ulos_type,
                "module_function": module_function,
                "mode": "" if mode_val is None else str(mode_val),
                "palette_id": palette_id or "",
                "seed": "" if seed_val is None else str(seed_val),
                "source_motif_path": rel_posix(source_motif_path),
                "variant": variant,
                "transform_param": param,
                "image_format": "JPG" if ext == "jpg" else "PNG",
                "has_alpha": str("A" in im_meta.getbands()),
                "width_px": str(im_meta.width),
                "height_px": str(im_meta.height),
                "sha256": sha256_bytes(payload),
                "base_sha256": base_sha,
                "file_size_bytes": str(len(payload)),
                "dedup_note": note,
                "versi_kode": versi_kode,
                "generated_at_utc": now_iso,
                "output_path": rel_posix(fpath),
            }
        )

    # 1. orig (PNG asli)
    record_file("orig", "none", "png", orig_bytes, orig_img)

    # 2-5. 4 varian skala
    for factor in scale_factors:
        nw = max(1, int(round(orig_img.width * factor)))
        nh = max(1, int(round(orig_img.height * factor)))
        scaled = orig_img.resize((nw, nh), resample=resample)
        record_file(
            f"scale_{factor:g}x",
            f"factor={factor:g};resample={resample_name}",
            "png",
            encode_png_bytes(scaled),
            scaled,
        )

    # 6-8. JPEG 95, 75, 50 (D1 diratakan ke RGB(255,255,255) terlebih dahulu)
    flat_rgb = flatten_to_white_rgb(orig_img)
    jpeg_95_bytes: bytes | None = None
    for q in JPEG_QUALITIES:
        jb = encode_jpeg_bytes(flat_rgb, quality=q)
        note = ""
        if q == 95:
            jpeg_95_bytes = jb
            # Verifikasi varian png_to_jpg_q95 identik byte-per-byte lalu tidak disimpan (Tabel B.2)
            with Image.open(io.BytesIO(orig_bytes)) as reloaded_png:
                reloaded_rgb = flatten_to_white_rgb(reloaded_png)
            png_to_jpg_95_bytes = encode_jpeg_bytes(reloaded_rgb, quality=95)
            if sha256_bytes(png_to_jpg_95_bytes) == sha256_bytes(jb):
                dedup_removed = 1
                note = "png_to_jpg_q95_identik_dihapus"
            else:
                raise RuntimeError(
                    f"Varian png_to_jpg_q95 berbeda dari jpeg_q95 pada {base_id}! "
                    "Periksa konsistensi perataan alpha dan opsi encoder JPEG."
                )
        record_file(
            f"jpeg_q{q}",
            f"quality={q};flattened_bg=255,255,255" if is_d1 else f"quality={q}",
            "jpg",
            jb,
            flat_rgb,
            note=note,
        )

    assert jpeg_95_bytes is not None
    return rows, dedup_removed


def prepare_d1_input_jpg(motif: MotifEntry, spec_idx: int, dest_jpg: Path) -> None:
    """Siapkan JPG kecil sesuai batas CheckModule.py (lebar 2-140, tinggi 6-12, .jpg huruf kecil)."""
    tw, th = CHECK_MODULE_INPUT_DIMS[spec_idx % len(CHECK_MODULE_INPUT_DIMS)]
    with Image.open(motif.path) as im:
        gray = im.convert("L").resize((tw, th), resample=Image.Resampling.NEAREST)
        rgb = gray.convert("RGB")
    rgb.save(dest_jpg, format="JPEG", quality=95, subsampling=2)


# ============================================================================
# Eksperimen E1: Uji Determinisme D1 (mode 2, 3, 4; seed 20261123-20261125)
# ============================================================================


def run_determinism_test(modul_lidi_root: Path, motifs_root: Path) -> None:
    mods = load_local_modul_lidi(modul_lidi_root)
    motifs = find_grayscale_motifs(motifs_root, strict_counts=True)
    sample_motif = motifs[0]

    tmp_root = Path(tempfile.mkdtemp(prefix="ulograph_e1_"))
    try:
        inp_jpg = tmp_root / "e1_input.jpg"
        prepare_d1_input_jpg(sample_motif, 0, inp_jpg)

        print("=== UJI DETERMINISME E1 (MODUL LIDI MODE 2, 3, 4) ===")
        for mode, seed in MODE_SEEDS.items():
            dir_a = tmp_root / f"m{mode}_a"
            dir_b = tmp_root / f"m{mode}_b"
            dir_a.mkdir()
            dir_b.mkdir()
            img_a = generate_d1_image(mods, inp_jpg, mode=mode, seed=seed, work_dir=dir_a)
            img_b = generate_d1_image(mods, inp_jpg, mode=mode, seed=seed, work_dir=dir_b)
            sha_a = sha256_bytes(encode_png_bytes(img_a))
            sha_b = sha256_bytes(encode_png_bytes(img_b))
            if sha_a != sha_b:
                raise AssertionError(
                    f"E1 GAGAL pada mode {mode} (seed={seed}): {sha_a} != {sha_b}"
                )
            print(f"  [OK IDENTIK] Mode {mode} (seed={seed}) -> SHA-256={sha_a}")
            safe_remove_dir(dir_a)
            safe_remove_dir(dir_b)
    finally:
        safe_remove_dir(tmp_root)


# ============================================================================
# Pembangkitan penuh Kelompok A (6.016 berkas + manifest_a.csv)
# ============================================================================


def write_manifest_atomic(manifest_path: Path, rows: list[dict[str, Any]]) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = manifest_path.with_suffix(".csv.tmp")
    with tmp_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(MANIFEST_COLUMNS))
        writer.writeheader()
        writer.writerows(rows)
    tmp_path.replace(manifest_path)


def build_group_a(
    modul_lidi_root: Path,
    motifs_root: Path,
    palette_json: Path,
    images_out_root: Path,
    manifest_path: Path,
    scale_factors: tuple[float, ...],
    strict_fingerprint: bool,
    limit_per_subset: int | None = None,
) -> None:
    code_fp = compute_code_fingerprint(modul_lidi_root)
    if code_fp != PROPOSAL_CODE_FINGERPRINT:
        msg = (
            f"Fingerprint berbeda dari Tabel B.2:\n"
            f"  Aktual : {code_fp}\n"
            f"  Acuan  : {PROPOSAL_CODE_FINGERPRINT}"
        )
        if strict_fingerprint:
            raise RuntimeError(msg)
        print(f"[PERINGATAN] {msg}\n  (Melanjutkan karena --strict-fingerprint tidak aktif.)")
    else:
        print(f"[OK] Fingerprint sesuai Tabel B.2: {code_fp}")

    mods = load_local_modul_lidi(modul_lidi_root)
    motifs = find_grayscale_motifs(motifs_root, strict_counts=True)
    palettes = load_fixed_palettes(palette_json)

    all_rows: list[dict[str, Any]] = []
    total_dedup = 0
    modes_cycle = (2, 3, 4)

    # Susun 376 spesifikasi D1 (94 motif x 4 konfigurasi) & 376 D2 (94 motif x 4 palet tetap)
    d1_specs = [(m, k) for m in motifs for k in range(4)]
    d2_specs = [(m, pal_id, pal_rgb) for m in motifs for pal_id, pal_rgb in palettes.items()]

    if limit_per_subset is not None:
        d1_specs = d1_specs[:limit_per_subset]
        d2_specs = d2_specs[:limit_per_subset]

    tmp_root = Path(tempfile.mkdtemp(prefix="ulograph_harness_"))
    try:
        # 1. Subset D1 (Modul Lidi -> PNG RGBA)
        d1_out_dir = images_out_root / "D1_lidi"
        for idx, (motif, k) in enumerate(d1_specs, start=1):
            mode = modes_cycle[(idx - 1) % len(modes_cycle)]
            seed = MODE_SEEDS[mode]
            base_id = f"D1-{motif.ulos_type[:3].upper()}-{idx:03d}-M{mode}"
            work_dir = tmp_root / base_id
            work_dir.mkdir(parents=True, exist_ok=True)
            inp_jpg = work_dir / f"{base_id.lower()}.jpg"
            prepare_d1_input_jpg(motif, k, inp_jpg)

            img_d1 = generate_d1_image(mods, inp_jpg, mode=mode, seed=seed, work_dir=work_dir)
            rows, dedup_n = save_base_and_variants(
                base_img=img_d1,
                out_dir=d1_out_dir,
                subset="D1",
                base_id=base_id,
                ulos_type=motif.ulos_type,
                module_function="modul_lidi",
                mode_val=mode,
                palette_id=None,
                seed_val=seed,
                source_motif_path=motif.path,
                versi_kode=code_fp,
                scale_factors=scale_factors,
            )
            all_rows.extend(rows)
            total_dedup += dedup_n
            safe_remove_dir(work_dir)

        # 2. Subset D2 (Modul Pewarnaan -> PNG RGB)
        d2_out_dir = images_out_root / "D2_pewarnaan"
        for idx, (motif, pal_id, pal_rgb) in enumerate(d2_specs, start=1):
            base_id = f"D2-{motif.ulos_type[:3].upper()}-{idx:03d}-{pal_id}"
            work_dir = tmp_root / base_id
            work_dir.mkdir(parents=True, exist_ok=True)

            img_d2 = generate_d2_image(mods, motif.path, pal_rgb, pal_id, work_dir=work_dir)
            rows, dedup_n = save_base_and_variants(
                base_img=img_d2,
                out_dir=d2_out_dir,
                subset="D2",
                base_id=base_id,
                ulos_type=motif.ulos_type,
                module_function="modul_pewarnaan",
                mode_val=None,
                palette_id=pal_id,
                seed_val=None,
                source_motif_path=motif.path,
                versi_kode=code_fp,
                scale_factors=scale_factors,
            )
            all_rows.extend(rows)
            total_dedup += dedup_n
            safe_remove_dir(work_dir)
    finally:
        safe_remove_dir(tmp_root)

    write_manifest_atomic(manifest_path, all_rows)
    n_d1 = sum(1 for r in all_rows if r["subset"] == "D1")
    n_d2 = sum(1 for r in all_rows if r["subset"] == "D2")
    print("[SELESAI] Pembangkitan Dataset Kelompok A berhasil.")
    print(f"  D1 tersimpan    : {n_d1} berkas")
    print(f"  D2 tersimpan    : {n_d2} berkas")
    print(f"  Total tersimpan : {len(all_rows)} berkas (duplikat png_to_jpg_q95 dihapus: {total_dedup})")
    print(f"  Manifest        : {manifest_path}")


def dry_run_check(modul_lidi_root: Path, motifs_root: Path, palette_json: Path) -> None:
    print("=== DRY-RUN VERIFIKASI BAHAN KELOMPOK A ===")
    code_fp = compute_code_fingerprint(modul_lidi_root)
    match = "COCOK" if code_fp == PROPOSAL_CODE_FINGERPRINT else "BERBEDA (cek metode concat/file)"
    print(f"  versi_kode  : {code_fp} [{match}]")
    motifs = find_grayscale_motifs(motifs_root, strict_counts=True)
    print(f"  Citra motif : {len(motifs)} PNG grayscale (Harungguan=39, Puca=28, Sadum=27)")
    palettes = load_fixed_palettes(palette_json)
    print(f"  Palet tetap : {len(palettes)} palet -> {list(palettes.keys())}")
    n_vars = 1 + len(DEFAULT_SCALE_FACTORS) + len(JPEG_QUALITIES)
    print(f"  Estimasi    : 376 x {n_vars} = {376 * n_vars} per subset -> {2 * 376 * n_vars} total (752 duplikat dihapus)")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Harness Kelompok A (D1 Modul Lidi & D2 Modul Pewarnaan) - UloGraph"
    )
    p.add_argument("--modul-lidi-root", default="data/external/ModulLidi")
    p.add_argument(
        "--motifs-dir",
        default="data/external/ModulLidi/data",
        help="Folder berisi subfolder Harungguan/, Puca/, Sadum/ (94 PNG grayscale).",
    )
    p.add_argument("--palette-json", default="configs/palette_ditenun.json")
    p.add_argument("--images-out", default="data/outputs/group_a")
    p.add_argument("--manifest", default="data/inputs/group_a/manifest_a.csv")
    p.add_argument(
        "--scale-factors",
        default=",".join(str(x) for x in DEFAULT_SCALE_FACTORS),
        help="Daftar faktor skala dipisah koma (default: 0.5,0.75,1.5,2.0).",
    )
    p.add_argument("--strict-fingerprint", action="store_true")
    p.add_argument(
        "--limit-per-subset",
        type=int,
        default=None,
        help="Opsional uji coba cepat (mis. 2 gambar dasar per subset).",
    )
    mode_grp = p.add_mutually_exclusive_group(required=True)
    mode_grp.add_argument("--dry-run", action="store_true", help="Cek sumber, motif, dan palet saja.")
    mode_grp.add_argument("--inspect-source", action="store_true", help="Cetak signature fungsi di Website/*.py.")
    mode_grp.add_argument("--test-determinism", action="store_true", help="Jalankan uji E1 mode 2, 3, 4.")
    mode_grp.add_argument("--build", action="store_true", help="Bangkitkan D1 & D2 + manifest_a.csv.")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    modul_root = Path(args.modul_lidi_root)
    motifs_root = Path(args.motifs_dir)
    palette_json = Path(args.palette_json)
    scale_factors = tuple(float(x.strip()) for x in args.scale_factors.split(",") if x.strip())

    if args.dry_run:
        dry_run_check(modul_root, motifs_root, palette_json)
    elif args.inspect_source:
        inspect_sources(modul_root)
    elif args.test_determinism:
        run_determinism_test(modul_root, motifs_root)
    elif args.build:
        build_group_a(
            modul_lidi_root=modul_root,
            motifs_root=motifs_root,
            palette_json=palette_json,
            images_out_root=Path(args.images_out),
            manifest_path=Path(args.manifest),
            scale_factors=scale_factors,
            strict_fingerprint=args.strict_fingerprint,
            limit_per_subset=args.limit_per_subset,
        )


if __name__ == "__main__":
    main()
