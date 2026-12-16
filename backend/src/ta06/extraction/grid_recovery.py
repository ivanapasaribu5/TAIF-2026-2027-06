"""Grid recovery for ModulLidi 10x10 outputs and resized/compressed variants."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ta06.config import ExtractionParams


@dataclass
class GridRecoveryResult:
    rows: int
    cols: int
    cell_width: float
    cell_height: float
    grid_rgb: np.ndarray            # rows x cols x 3 uint8
    grid_active: np.ndarray         # rows x cols bool
    grid_uncertain: np.ndarray      # rows x cols bool
    grid_uniformity: np.ndarray     # rows x cols float32 in [0, 1]
    mean_cell_uniformity: float
    grid_uniformity_score: float    # fraction of cells >= cell_uniformity_threshold
    uncertain_cell_ratio: float
    recoverability_status: str      # "exact" | "approximate" | "not_recoverable"
    status_reason: str
    detection_method: str


def _evaluate_grid(
    rgba: np.ndarray,
    fg_mask: np.ndarray,
    cell_h: float,
    cell_w: float,
    uniformity_thresh: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Sample image into a (rows, cols) grid and compute per-cell uniformity."""
    h, w = rgba.shape[:2]
    rows = max(1, int(round(h / cell_h)))
    cols = max(1, int(round(w / cell_w)))

    grid_rgb = np.zeros((rows, cols, 3), dtype=np.uint8)
    grid_active = np.zeros((rows, cols), dtype=bool)
    grid_uniformity = np.zeros((rows, cols), dtype=np.float32)

    rgb = rgba[:, :, :3]
    y_edges = np.linspace(0, h, rows + 1).round().astype(int)
    x_edges = np.linspace(0, w, cols + 1).round().astype(int)

    for r in range(rows):
        y0, y1 = y_edges[r], max(y_edges[r] + 1, y_edges[r + 1])
        for c in range(cols):
            x0, x1 = x_edges[c], max(x_edges[c] + 1, x_edges[c + 1])
            patch_rgb = rgb[y0:y1, x0:x1]
            patch_fg = fg_mask[y0:y1, x0:x1]
            fg_frac = float(np.mean(patch_fg))
            is_active = fg_frac >= 0.5
            grid_active[r, c] = is_active

            # Representative color: median of active pixels if active, else median of patch
            if is_active and np.any(patch_fg):
                sel = patch_rgb[patch_fg]
            else:
                sel = patch_rgb.reshape(-1, 3)
            med_color = np.median(sel, axis=0)
            grid_rgb[r, c] = np.clip(np.round(med_color), 0, 255).astype(np.uint8)

            # Cell uniformity: combination of foreground consistency & RGB closeness to median
            fg_consistency = fg_frac if is_active else (1.0 - fg_frac)
            color_dist = np.linalg.norm(patch_rgb.astype(np.float32) - med_color.astype(np.float32), axis=2)
            # Tolerance of 18 RGB units absorbs light JPEG quantization while rejecting mixed cells
            color_consistency = float(np.mean(color_dist <= 18.0))
            grid_uniformity[r, c] = min(fg_consistency, color_consistency)

    grid_uncertain = grid_uniformity < uniformity_thresh
    return grid_rgb, grid_active, grid_uncertain, grid_uniformity


def _estimate_cell_size_1d(signal: np.ndarray, expected: int = 10) -> tuple[float, float]:
    """Estimate cell pitch along one axis from transition energy periodicity."""
    if len(signal) < 6:
        return 1.0, 0.0
    # Compute gradient magnitude across axis
    diff = np.abs(np.diff(signal.astype(np.float32), axis=0))
    if diff.ndim > 1:
        profile = diff.mean(axis=tuple(range(1, diff.ndim)))
    else:
        profile = diff
    if float(np.max(profile)) < 1e-5:
        return float(expected), 0.0

    # Test candidate integer/half-integer cell sizes around typical scales (2..30 px)
    n = len(signal)
    candidates = [expected, 5, 7.5, 15, 20, 4, 6, 8, 12, 16, 2, 3, 1]
    best_size = float(expected)
    best_score = -1.0
    for cand in candidates:
        if cand < 1 or cand > n / 2:
            continue
        # Boundary indices occur at multiples of cand
        idx = np.round(np.arange(cand, n - 1, cand)).astype(int) - 1
        idx = idx[(idx >= 0) & (idx < len(profile))]
        if len(idx) == 0:
            continue
        boundary_energy = float(np.mean(profile[idx]))
        mean_energy = float(np.mean(profile)) + 1e-6
        ratio = boundary_energy / mean_energy
        if ratio > best_score:
            best_score = ratio
            best_size = float(cand)
    return best_size, best_score


def recover_grid(
    cropped_rgba: np.ndarray,
    foreground_mask: np.ndarray,
    params: ExtractionParams,
) -> GridRecoveryResult:
    """Recover the discrete weaving cell grid from a cropped textile image."""
    h, w = cropped_rgba.shape[:2]
    cs = params.cell_size_expected_px
    u_thresh = params.cell_uniformity_threshold
    g_thresh = params.grid_uniformity_threshold
    u_max = params.uncertain_cell_ratio_max

    # 1) Fast exact path: ModulLidi 10x10 uniform cell check
    if h >= cs and w >= cs and (h % cs == 0) and (w % cs == 0):
        grid_rgb, grid_active, grid_uncertain, grid_uniformity = _evaluate_grid(
            cropped_rgba, foreground_mask, float(cs), float(cs), u_thresh
        )
        grid_u_score = float(np.mean(~grid_uncertain))
        uncertain_ratio = float(np.mean(grid_uncertain))
        mean_u = float(np.mean(grid_uniformity))

        if grid_u_score >= g_thresh and uncertain_ratio <= u_max:
            status = "exact" if mean_u >= 0.98 and uncertain_ratio <= 0.01 else "approximate"
            reason = (
                f"Grid 10x10 piksel seragam terpulihkan secara presisi (keseragaman kotak={grid_u_score:.3f}, sel ragu={uncertain_ratio:.3f})."
                if status == "exact"
                else f"Grid 10x10 terdeteksi dengan variasi kompresi/tepi (keseragaman sel rata-rata={mean_u:.3f}, sel ragu={uncertain_ratio:.3f})."
            )
            return GridRecoveryResult(
                rows=grid_rgb.shape[0],
                cols=grid_rgb.shape[1],
                cell_width=float(cs),
                cell_height=float(cs),
                grid_rgb=grid_rgb,
                grid_active=grid_active,
                grid_uncertain=grid_uncertain,
                grid_uniformity=grid_uniformity,
                mean_cell_uniformity=mean_u,
                grid_uniformity_score=grid_u_score,
                uncertain_cell_ratio=uncertain_ratio,
                recoverability_status=status,
                status_reason=reason,
                detection_method="modullidi_10x10_exact",
            )

    # 2) General path: estimate cell pitch from horizontal/vertical edge periodicity
    # Also handle small raw motifs (e.g., 1px per cell grayscale motifs from ModulLidi/static/img/motifs)
    if h <= 160 and w <= 160:
        # Raw 1px-per-cell motif image
        est_h, est_w = 1.0, 1.0
        method = "raw_1px_motif_grid"
    else:
        est_h, score_h = _estimate_cell_size_1d(cropped_rgba[:, :, :3], expected=cs)
        est_w, score_w = _estimate_cell_size_1d(np.transpose(cropped_rgba[:, :, :3], (1, 0, 2)), expected=cs)
        # Prefer square cells if both axes are close
        if abs(est_h - est_w) <= 1.5:
            avg = round((est_h + est_w) / 2.0, 2)
            est_h = est_w = avg
        method = f"edge_periodicity_h{est_h:.2f}_w{est_w:.2f}"

    grid_rgb, grid_active, grid_uncertain, grid_uniformity = _evaluate_grid(
        cropped_rgba, foreground_mask, est_h, est_w, u_thresh
    )
    grid_u_score = float(np.mean(~grid_uncertain))
    uncertain_ratio = float(np.mean(grid_uncertain))
    mean_u = float(np.mean(grid_uniformity))

    if method == "raw_1px_motif_grid":
        status = "exact"
        reason = f"Citra motif mentah ({w}x{h} piksel) dipetakan 1:1 sebagai sel grid digital."
    elif uncertain_ratio > u_max or grid_u_score < 0.5:
        status = "not_recoverable"
        reason = (
            f"Proporsi sel ragu ({uncertain_ratio:.3f}) melebihi ambang ({u_max:.2f}) "
            f"atau keseragaman kotak terlalu rendah ({grid_u_score:.3f})."
        )
    elif grid_u_score >= g_thresh and mean_u >= 0.98 and uncertain_ratio <= 0.01:
        status = "exact"
        reason = f"Grid terpulihkan secara presisi (ukuran sel={est_w:.2f}x{est_h:.2f} px, keseragaman={grid_u_score:.3f})."
    else:
        status = "approximate"
        reason = (
            f"Grid terpulihkan secara aproksimasi (ukuran sel={est_w:.2f}x{est_h:.2f} px, "
            f"keseragaman kotak={grid_u_score:.3f}, sel ragu={uncertain_ratio:.3f})."
        )

    return GridRecoveryResult(
        rows=grid_rgb.shape[0],
        cols=grid_rgb.shape[1],
        cell_width=float(est_w),
        cell_height=float(est_h),
        grid_rgb=grid_rgb,
        grid_active=grid_active,
        grid_uncertain=grid_uncertain,
        grid_uniformity=grid_uniformity,
        mean_cell_uniformity=mean_u,
        grid_uniformity_score=grid_u_score,
        uncertain_cell_ratio=uncertain_ratio,
        recoverability_status=status,
        status_reason=reason,
        detection_method=method,
    )
