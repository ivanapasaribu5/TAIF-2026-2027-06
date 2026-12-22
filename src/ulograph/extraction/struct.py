"""Ekstraksi fitur struktural S1-S5, pemulihan grid sel, dan artefak motif (Subbab 3.5)."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from ulograph.domain.models import (
    BoundingBox,
    FeatureMeasurement,
    ModuleFunction,
    MotifArtifactRef,
    RecoverabilityStatus,
    StructuralFeatures,
)


@dataclass
class FileInspection:
    image_format: str
    width_px: int
    height_px: int
    has_alpha: bool
    compression_detected: bool
    sha256: str
    rgb: np.ndarray
    alpha: np.ndarray | None


@dataclass
class GridRecoveryResult:
    grid: np.ndarray | None  # Nilai: 1=aktif, 0=latar, -1=ragu
    cell_w: int | None
    cell_h: int | None
    offset_x: int
    offset_y: int
    ambiguous_ratio: float | None
    box_uniformity: float | None
    status: RecoverabilityStatus
    status_reason: str | None
    motif_pixel_ratio: float
    non_pattern_boxes: list[BoundingBox]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_image_file(image_path: Path, svg_scale: float = 1.0) -> FileInspection:
    """Pemeriksaan berkas (format, kanal alpha, tanda kompresi, dan SHA-256)."""
    suffix = image_path.suffix.lower()
    raw_sha = sha256_file(image_path)

    if suffix == ".svg":
        try:
            from io import BytesIO
            import cairosvg

            png_bytes = cairosvg.svg2png(url=str(image_path), scale=svg_scale)
            img = Image.open(BytesIO(png_bytes))
            fmt = "SVG"
            compressed = False
        except ImportError as exc:
            raise RuntimeError(
                "Berkas SVG membutuhkan paket opsional cairosvg: pip install -e '.[svg]'"
            ) from exc
    else:
        img = Image.open(image_path)
        raw_fmt = (img.format or suffix.lstrip(".")).upper()
        fmt = "JPG" if raw_fmt in ("JPEG", "JPG") else raw_fmt
        compressed = fmt == "JPG"

    has_alpha = "A" in img.getbands()
    rgba = img.convert("RGBA")
    arr = np.array(rgba, dtype=np.uint8)
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3] if has_alpha else None

    return FileInspection(
        image_format=fmt,
        width_px=int(rgb.shape[1]),
        height_px=int(rgb.shape[0]),
        has_alpha=has_alpha,
        compression_detected=compressed,
        sha256=raw_sha,
        rgb=rgb,
        alpha=alpha,
    )


def _separate_motif_and_background(
    insp: FileInspection,
) -> tuple[np.ndarray, bool, str | None]:
    """Pisahkan piksel motif (1) dan latar (0) via transparansi atau pemisahan terang-gelap."""
    if insp.has_alpha and insp.alpha is not None:
        transparent_ratio = float(np.mean(insp.alpha < 128))
        if 0.0 < transparent_ratio < 1.0:
            mask = (insp.alpha >= 128).astype(np.uint8)
            return mask, True, None

    gray = cv2.cvtColor(insp.rgb, cv2.COLOR_RGB2GRAY)
    if int(gray.max()) - int(gray.min()) < 15:
        return np.zeros_like(gray, dtype=np.uint8), False, "motif dan latar tidak terpisah"

    _, thresh = cv2.threshold(gray, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    border = np.concatenate([thresh[0, :], thresh[-1, :], thresh[:, 0], thresh[:, -1]])
    if float(np.mean(border)) > 0.5:
        thresh = 1 - thresh

    ratio = float(np.mean(thresh))
    if ratio <= 0.001 or ratio >= 0.999:
        return thresh, False, "motif dan latar tidak terpisah"
    return thresh.astype(np.uint8), True, None


def _candidate_cell_sizes_1d(signal: np.ndarray, max_size: int = 40) -> list[int]:
    """Calon ukuran sel dari panjang deret (run-length), FFT, dan autokorelasi."""
    candidates: set[int] = {10}  # Faktor pembesaran baku Modul Lidi (10x)

    if signal.size > 1:
        changes = np.flatnonzero(signal[1:] != signal[:-1]) + 1
        starts = np.concatenate(([0], changes))
        ends = np.concatenate((changes, [signal.size]))
        runs = ends - starts
        valid_runs = runs[(runs >= 2) & (runs <= max_size)]
        if valid_runs.size > 0:
            vals, counts = np.unique(valid_runs, return_counts=True)
            top_runs = vals[np.argsort(-counts)[:5]]
            for r in top_runs:
                candidates.add(int(r))
            gcd_val = int(np.gcd.reduce(top_runs[:3]))
            if 2 <= gcd_val <= max_size:
                candidates.add(gcd_val)

    edge = np.abs(np.diff(signal.astype(np.float64)))
    if edge.size >= 8 and float(edge.sum()) > 0:
        edge_c = edge - edge.mean()
        corr = np.correlate(edge_c, edge_c, mode="full")[edge.size - 1 :]
        if corr[0] > 0:
            corr = corr / corr[0]
            upper = min(max_size, corr.size - 1)
            for lag in range(2, upper):
                if corr[lag] > 0.35 and corr[lag] >= corr[lag - 1] and corr[lag] >= corr[lag + 1]:
                    candidates.add(int(lag))

    if edge.size >= 16 and float(edge.sum()) > 0:
        spec = np.abs(np.fft.rfft(edge - edge.mean()))
        if spec.size > 3:
            peak_idx = int(np.argmax(spec[1:]) + 1)
            if peak_idx > 0:
                est = int(round(edge.size / peak_idx))
                if 2 <= est <= max_size:
                    candidates.add(est)

    return sorted(c for c in candidates if 2 <= c <= max_size)


def _evaluate_grid_candidate(
    mask: np.ndarray, cell_h: int, cell_w: int, cell_uniformity_thr: float
) -> tuple[float, np.ndarray, float, int, int]:
    """Cari offset terbaik untuk pasangan (cell_h, cell_w) dan kembalikan skor keseragaman."""
    h, w = mask.shape
    best_score = -1.0
    best_grid = np.empty((0, 0), dtype=np.int8)
    best_ambig = 1.0
    best_ox, best_oy = 0, 0

    step_y = max(1, cell_h // 4)
    step_x = max(1, cell_w // 4)

    for oy in range(0, min(cell_h, h), step_y):
        n_rows = (h - oy) // cell_h
        if n_rows < 2:
            continue
        for ox in range(0, min(cell_w, w), step_x):
            n_cols = (w - ox) // cell_w
            if n_cols < 2:
                continue
            crop = mask[oy : oy + n_rows * cell_h, ox : ox + n_cols * cell_w]
            blocks = crop.reshape(n_rows, cell_h, n_cols, cell_w)
            means = blocks.mean(axis=(1, 3))
            purity = np.maximum(means, 1.0 - means)
            mean_purity = float(purity.mean())
            if mean_purity > best_score:
                grid = np.full((n_rows, n_cols), -1, dtype=np.int8)
                grid[means >= cell_uniformity_thr] = 1
                grid[(1.0 - means) >= cell_uniformity_thr] = 0
                best_score = mean_purity
                best_grid = grid
                best_ambig = float(np.mean(grid == -1))
                best_ox, best_oy = ox, oy

    return best_score, best_grid, best_ambig, best_ox, best_oy


def recover_cell_grid(
    insp: FileInspection,
    module_function: ModuleFunction,
    params: dict[str, Any],
) -> GridRecoveryResult:
    """Pulihkan grid sel dan tetapkan recoverability status (Tabel 3.4 & 3.5)."""
    if module_function in (ModuleFunction.MODUL_PEWARNAAN, ModuleFunction.UBAH_WARNA_MANUAL):
        return GridRecoveryResult(
            grid=None,
            cell_w=None,
            cell_h=None,
            offset_x=0,
            offset_y=0,
            ambiguous_ratio=None,
            box_uniformity=None,
            status=RecoverabilityStatus.NOT_APPLICABLE,
            status_reason="keluaran fungsi modul tidak berbentuk grid sel",
            motif_pixel_ratio=0.0,
            non_pattern_boxes=[],
        )

    mask, separated, sep_reason = _separate_motif_and_background(insp)
    motif_px_ratio = float(np.mean(mask))
    if not separated:
        return GridRecoveryResult(
            grid=None,
            cell_w=None,
            cell_h=None,
            offset_x=0,
            offset_y=0,
            ambiguous_ratio=None,
            box_uniformity=None,
            status=RecoverabilityStatus.NOT_RECOVERABLE,
            status_reason=sep_reason or "motif dan latar tidak terpisah",
            motif_pixel_ratio=motif_px_ratio,
            non_pattern_boxes=[],
        )

    cell_u_thr = float(params["cell_uniformity_threshold"]["value"])
    box_u_thr = float(params["grid_box_uniformity_threshold"]["value"])
    max_ambig = float(params["max_ambiguous_cell_ratio"]["value"])

    row_sig = (mask.mean(axis=1) > 0.1).astype(np.uint8)
    col_sig = (mask.mean(axis=0) > 0.1).astype(np.uint8)
    mid_row = mask[mask.shape[0] // 2, :]
    mid_col = mask[:, mask.shape[1] // 2]

    cand_h = sorted(set(_candidate_cell_sizes_1d(mid_col) + _candidate_cell_sizes_1d(row_sig)))
    cand_w = sorted(set(_candidate_cell_sizes_1d(mid_row) + _candidate_cell_sizes_1d(col_sig)))

    pairs = [(s, s) for s in sorted(set(cand_h) | set(cand_w))]
    for ch in cand_h[:4]:
        for cw in cand_w[:4]:
            if (ch, cw) not in pairs:
                pairs.append((ch, cw))

    best: tuple[float, np.ndarray | None, float, int, int, int | None, int | None] = (
        -1.0,
        None,
        1.0,
        0,
        0,
        None,
        None,
    )
    for ch, cw in pairs:
        if mask.shape[0] < 2 * ch or mask.shape[1] < 2 * cw:
            continue
        score, grid, ambig, ox, oy = _evaluate_grid_candidate(mask, ch, cw, cell_u_thr)
        if score > best[0] + 1e-4 or (
            abs(score - best[0]) <= 1e-4 and (ch * cw) > (best[5] or 0) * (best[6] or 0)
        ):
            best = (score, grid, ambig, ox, oy, ch, cw)

    box_u, grid, ambig, ox, oy, ch, cw = best
    if grid is None or grid.size == 0:
        return GridRecoveryResult(
            grid=None,
            cell_w=None,
            cell_h=None,
            offset_x=0,
            offset_y=0,
            ambiguous_ratio=None,
            box_uniformity=None,
            status=RecoverabilityStatus.NOT_RECOVERABLE,
            status_reason="ukuran sel grid tidak terdeteksi",
            motif_pixel_ratio=motif_px_ratio,
            non_pattern_boxes=[],
        )

    if ambig > max_ambig:
        return GridRecoveryResult(
            grid=grid,
            cell_w=cw,
            cell_h=ch,
            offset_x=ox,
            offset_y=oy,
            ambiguous_ratio=round(ambig, 6),
            box_uniformity=round(box_u, 6),
            status=RecoverabilityStatus.NOT_RECOVERABLE,
            status_reason=f"rasio sel ragu ({ambig:.3f}) melebihi batas {max_ambig}",
            motif_pixel_ratio=motif_px_ratio,
            non_pattern_boxes=[],
        )

    is_exact_grid = (
        ambig == 0.0
        and box_u >= 0.9999
        and not insp.compression_detected
        and module_function == ModuleFunction.MODUL_LIDI
    )
    if is_exact_grid:
        status = RecoverabilityStatus.EXACT
        reason = None
    elif box_u >= box_u_thr and ambig <= max_ambig:
        status = RecoverabilityStatus.APPROXIMATE
        reason = (
            "keluaran kristik/editor berstatus approximate"
            if module_function in (ModuleFunction.KRISTIK, ModuleFunction.EDITOR)
            else "gambar terkompresi atau keseragaman kotak tidak mutlak"
        )
    else:
        status = RecoverabilityStatus.APPROXIMATE
        reason = f"keseragaman kotak ({box_u:.3f}) di bawah ambang {box_u_thr}"

    return GridRecoveryResult(
        grid=grid,
        cell_w=cw,
        cell_h=ch,
        offset_x=ox,
        offset_y=oy,
        ambiguous_ratio=round(ambig, 6),
        box_uniformity=round(box_u, 6),
        status=status,
        status_reason=reason,
        motif_pixel_ratio=motif_px_ratio,
        non_pattern_boxes=[],
    )


def _count_runs_1d(arr_2d: np.ndarray) -> int:
    """Hitung jumlah rangkaian sel aktif (1) berurutan sepanjang baris (axis=1)."""
    padded = np.pad((arr_2d == 1).astype(np.int8), ((0, 0), (1, 1)), constant_values=0)
    starts = np.diff(padded, axis=1) == 1
    return int(starts.sum())


def _estimate_periodicity(grid: np.ndarray, axis: int, sim_threshold: float) -> float:
    """Estimasi periodisitas (S3) sepanjang axis (0=vertikal/baris, 1=horizontal/kolom)."""
    mat = (grid == 1).astype(np.float64)
    length = mat.shape[axis]
    if length < 3:
        return 0.0

    best_lag = 0
    best_sim = -1.0
    max_lag = length // 2
    for lag in range(1, max_lag + 1):
        if axis == 0:
            a, b = mat[:-lag, :], mat[lag:, :]
            valid = (grid[:-lag, :] != -1) & (grid[lag:, :] != -1)
        else:
            a, b = mat[:, :-lag], mat[:, lag:]
            valid = (grid[:, :-lag] != -1) & (grid[:, lag:] != -1)
        n_valid = int(valid.sum())
        if n_valid == 0:
            continue
        sim = float(np.sum((a == b) & valid) / n_valid)
        if sim >= sim_threshold:
            return float(lag)
        if sim > best_sim:
            best_sim = sim
            best_lag = lag
    return float(best_lag) if best_sim >= 0.5 else 0.0


def extract_structural_features(
    insp: FileInspection,
    recovery: GridRecoveryResult,
    params: dict[str, Any],
    design_id: str,
    activity_id: str,
    artifacts_dir: Path,
    version: int = 1,
) -> tuple[StructuralFeatures, MotifArtifactRef | None]:
    """Hitung S1-S5 dari sel tidak ragu dan simpan artefak komponen motif berversi (JSON + atlas PNG)."""
    st = recovery.status
    rsn = recovery.status_reason

    def na_or_nr(code: str, unit: str | None = None) -> FeatureMeasurement:
        return FeatureMeasurement(code=code, value=None, unit=unit, status=st, status_reason=rsn)

    if (
        st in (RecoverabilityStatus.NOT_APPLICABLE, RecoverabilityStatus.NOT_RECOVERABLE)
        or recovery.grid is None
    ):
        sf = StructuralFeatures(
            s1_density=na_or_nr("S1", "ratio"),
            s2h_horizontal_thickness=na_or_nr("S2h", "sel"),
            s2v_vertical_thickness=na_or_nr("S2v", "sel"),
            s2_lidi_mapping_status=st,
            s3h_horizontal_periodicity=na_or_nr("S3h", "sel"),
            s3v_vertical_periodicity=na_or_nr("S3v", "lidi"),
            s4_component_count=na_or_nr("S4_count", "komponen"),
            s4_small_motif_ratio=na_or_nr("S4_small_ratio", "ratio"),
            s4_shape_diversity=na_or_nr("S4_shape_diversity", "ratio"),
            s5_unique_row_ratio=na_or_nr("S5_unique_row_ratio", "ratio"),
            s5_mean_hamming_distance=na_or_nr("S5_hamming", "ratio"),
        )
        return sf, None

    grid = recovery.grid
    n_non_ambig = int(np.sum(grid != -1))
    n_active = int(np.sum(grid == 1))

    s1 = (n_active / n_non_ambig) if n_non_ambig > 0 else 0.0

    n_runs_h = _count_runs_1d(grid)
    n_runs_v = _count_runs_1d(grid.T)
    s2h = (n_active / n_runs_h) if n_runs_h > 0 else 0.0
    s2v = (n_active / n_runs_v) if n_runs_v > 0 else 0.0

    sim_thr = float(params["periodicity_similarity_threshold"]["value"])
    s3v = _estimate_periodicity(grid, axis=0, sim_threshold=sim_thr)
    s3h = _estimate_periodicity(grid, axis=1, sim_threshold=sim_thr)

    binary = (grid == 1).astype(np.uint8)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    n_comp = max(0, num_labels - 1)
    small_thr = float(params["small_motif_max_cell_ratio"]["value"])
    total_cells = max(1, grid.size)

    comp_records: list[dict[str, Any]] = []
    shape_signatures: set[tuple[int, int, float]] = set()
    small_count = 0
    for cid in range(1, num_labels):
        x = int(stats[cid, cv2.CC_STAT_LEFT])
        y = int(stats[cid, cv2.CC_STAT_TOP])
        w = int(stats[cid, cv2.CC_STAT_WIDTH])
        h = int(stats[cid, cv2.CC_STAT_HEIGHT])
        area = int(stats[cid, cv2.CC_STAT_AREA])
        if (area / total_cells) <= small_thr:
            small_count += 1
        fill = round(area / max(1, w * h), 2)
        shape_signatures.add((w, h, fill))
        ys, xs = np.where(labels == cid)
        comp_records.append(
            {
                "component_id": cid,
                "bbox_cells": {"x": x, "y": y, "width": w, "height": h},
                "area_cells": area,
                "cells": [[int(r), int(c)] for r, c in zip(ys.tolist(), xs.tolist())],
            }
        )

    s4_small_ratio = (small_count / n_comp) if n_comp > 0 else 0.0
    s4_diversity = (len(shape_signatures) / n_comp) if n_comp > 0 else 0.0

    n_rows = grid.shape[0]
    unique_rows = np.unique(grid, axis=0)
    s5_unique_ratio = float(len(unique_rows) / max(1, n_rows))

    hammings: list[float] = []
    for r in range(n_rows - 1):
        valid = (grid[r] != -1) & (grid[r + 1] != -1)
        if np.any(valid):
            hammings.append(float(np.mean(grid[r, valid] != grid[r + 1, valid])))
    s5_hamming = float(np.mean(hammings)) if hammings else 0.0

    artifact_ref = _save_motif_artifacts(
        insp=insp,
        recovery=recovery,
        comp_records=comp_records,
        design_id=design_id,
        activity_id=activity_id,
        artifacts_dir=artifacts_dir,
        version=version,
    )

    sf = StructuralFeatures(
        s1_density=FeatureMeasurement(code="S1", value=round(s1, 6), unit="ratio", status=st, status_reason=rsn),
        s2h_horizontal_thickness=FeatureMeasurement(
            code="S2h", value=round(s2h, 6), unit="sel", status=st, status_reason=rsn
        ),
        s2v_vertical_thickness=FeatureMeasurement(
            code="S2v", value=round(s2v, 6), unit="sel", status=st, status_reason=rsn
        ),
        s2_lidi_mapping_status=RecoverabilityStatus.APPROXIMATE,
        s3h_horizontal_periodicity=FeatureMeasurement(
            code="S3h", value=round(s3h, 4), unit="sel", status=st, status_reason=rsn
        ),
        s3v_vertical_periodicity=FeatureMeasurement(
            code="S3v",
            value=round(s3v, 4),
            unit="lidi",
            status=RecoverabilityStatus.APPROXIMATE,
            status_reason="pemetaan baris ke lidi berstatus approximate",
        ),
        s4_component_count=FeatureMeasurement(
            code="S4_count", value=float(n_comp), unit="komponen", status=st, status_reason=rsn
        ),
        s4_small_motif_ratio=FeatureMeasurement(
            code="S4_small_ratio", value=round(s4_small_ratio, 6), unit="ratio", status=st, status_reason=rsn
        ),
        s4_shape_diversity=FeatureMeasurement(
            code="S4_shape_diversity", value=round(s4_diversity, 6), unit="ratio", status=st, status_reason=rsn
        ),
        s5_unique_row_ratio=FeatureMeasurement(
            code="S5_unique_row_ratio", value=round(s5_unique_ratio, 6), unit="ratio", status=st, status_reason=rsn
        ),
        s5_mean_hamming_distance=FeatureMeasurement(
            code="S5_hamming", value=round(s5_hamming, 6), unit="ratio", status=st, status_reason=rsn
        ),
        n_active_cells=n_active,
        n_non_ambiguous_cells=n_non_ambig,
        n_horizontal_runs=n_runs_h,
        n_vertical_runs=n_runs_v,
    )
    return sf, artifact_ref


def _save_motif_artifacts(
    insp: FileInspection,
    recovery: GridRecoveryResult,
    comp_records: list[dict[str, Any]],
    design_id: str,
    activity_id: str,
    artifacts_dir: Path,
    version: int = 1,
) -> MotifArtifactRef:
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    tag = f"{design_id}_v{version}"
    json_path = artifacts_dir / f"{tag}_motif_components.json"
    atlas_path = artifacts_dir / f"{tag}_motif_atlas.png"

    json_path.write_text(json.dumps(comp_records, indent=2), encoding="utf-8")

    cw = recovery.cell_w or 1
    ch = recovery.cell_h or 1
    ox, oy = recovery.offset_x, recovery.offset_y
    tile_size = 64
    samples = comp_records[:64]
    cols = max(1, math.ceil(math.sqrt(max(1, len(samples)))))
    rows = max(1, math.ceil(max(1, len(samples)) / cols))
    atlas = Image.new("RGB", (cols * tile_size, rows * tile_size), color=(255, 255, 255))

    src_img = Image.fromarray(insp.rgb)
    for idx, comp in enumerate(samples):
        bb = comp["bbox_cells"]
        left = ox + bb["x"] * cw
        top = oy + bb["y"] * ch
        right = min(insp.width_px, left + bb["width"] * cw)
        bottom = min(insp.height_px, top + bb["height"] * ch)
        if right > left and bottom > top:
            crop = src_img.crop((left, top, right, bottom))
            crop.thumbnail((tile_size - 4, tile_size - 4), Image.Resampling.NEAREST)
            r_i, c_i = divmod(idx, cols)
            atlas.paste(crop, (c_i * tile_size + 2, r_i * tile_size + 2))

    atlas.save(atlas_path, format="PNG")

    return MotifArtifactRef(
        artifact_id=f"ART-{design_id}-v{version}",
        components_json_path=str(json_path),
        components_json_sha256=sha256_file(json_path),
        atlas_png_path=str(atlas_path),
        atlas_png_sha256=sha256_file(atlas_path),
        generated_by_activity_id=activity_id,
    )