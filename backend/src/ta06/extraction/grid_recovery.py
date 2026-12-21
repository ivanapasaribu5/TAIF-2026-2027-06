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


def _group_median(values, cell_ids, mask, n_cells):
    """per-cell median of values[mask] grouped by cell_ids (same as np.median), nan where empty."""
    v = values[mask]
    c = cell_ids[mask]
    out = np.full(n_cells, np.nan, dtype=np.float64)
    if len(v) == 0:
        return out
    order = np.lexsort((v, c))
    v, c = v[order], c[order]
    counts = np.bincount(c, minlength=n_cells)
    starts = np.concatenate([[0], np.cumsum(counts)[:-1]])
    has = counts > 0
    lo = starts[has] + (counts[has] - 1) // 2
    hi = starts[has] + counts[has] // 2
    out[has] = (v[lo].astype(np.float64) + v[hi].astype(np.float64)) / 2.0
    return out

def _evaluate_grid_vectorized(
    rgba: np.ndarray,
    fg_mask: np.ndarray,
    cell_h: float,
    cell_w: float,
    uniformity_thresh: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None:
    """Vectorized _evaluate_grid with identical results; None when cell spans overlap."""
    h, w = rgba.shape[:2]
    rows = max(1, int(round(h / cell_h)))
    cols = max(1, int(round(w / cell_w)))
    y_edges = np.linspace(0, h, rows + 1).round().astype(int)
    x_edges = np.linspace(0, w, cols + 1).round().astype(int)
    # same cell spans as the loop version (each cell at least 1 px; later cells may overlap)
    ry = np.full(h, -1); cx = np.full(w, -1)
    y0 = y_edges[:-1]; y1 = np.maximum(y0 + 1, y_edges[1:])
    x0 = x_edges[:-1]; x1 = np.maximum(x0 + 1, x_edges[1:])
    simple = np.all(y1[:-1] <= y0[1:]) and np.all(x1[:-1] <= x0[1:])
    if not simple:
        return None  # overlapping spans: caller falls back to the loop
    for r in range(rows): ry[y0[r]:y1[r]] = r
    for c in range(cols): cx[x0[c]:x1[c]] = c
    valid = (ry[:, None] >= 0) & (cx[None, :] >= 0)
    cell = (ry[:, None] * cols + cx[None, :])
    n = rows * cols
    cell_f = cell[valid]
    rgb = rgba[:, :, :3][valid].astype(np.float32)
    fg = fg_mask[valid]
    size = np.bincount(cell_f, minlength=n).astype(np.float64)
    fg_frac = np.bincount(cell_f, weights=fg, minlength=n) / np.maximum(size, 1)
    active = fg_frac >= 0.5
    fg_any = np.bincount(cell_f, weights=fg, minlength=n) > 0
    use_fg = active & fg_any
    med = np.zeros((n, 3))
    for ch in range(3):
        m_fg = _group_median(rgb[:, ch], cell_f, fg, n)
        m_all = _group_median(rgb[:, ch], cell_f, np.ones_like(fg), n)
        med[:, ch] = np.where(use_fg, m_fg, m_all)
    grid_rgb = np.clip(np.round(med), 0, 255).astype(np.uint8)
    med32 = med.astype(np.float32)
    dist = np.linalg.norm(rgb - med32[cell_f], axis=1)
    color_cons = np.bincount(cell_f, weights=(dist <= 18.0), minlength=n) / np.maximum(size, 1)
    fg_cons = np.where(active, fg_frac, 1.0 - fg_frac)
    uni = np.minimum(fg_cons, color_cons).astype(np.float32)
    shape = (rows, cols)
    return grid_rgb.reshape(rows, cols, 3), active.reshape(shape), (uni < uniformity_thresh).reshape(shape), uni.reshape(shape)


def _evaluate_grid(
    rgba: np.ndarray,
    fg_mask: np.ndarray,
    cell_h: float,
    cell_w: float,
    uniformity_thresh: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Sample image into a (rows, cols) grid and compute per-cell uniformity."""
    fast = _evaluate_grid_vectorized(rgba, fg_mask, cell_h, cell_w, uniformity_thresh)
    if fast is not None:
        return fast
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


def _estimate_pitch_recall(
    rgb: np.ndarray, axis: int, lo: float = 1.5, hi: float = 40.0, need: float = 0.9
) -> float | None:
    """Largest (possibly fractional) cell pitch whose boundaries explain >= `need` of all edges.

    Handles nearest-neighbour upscales by non-integer factors (e.g. 2.2 px cells), where
    boundaries fall at floor(phase + k * pitch). Returns None when no lattice explains the
    edges (blurred / resampled JPEG), so the caller can fall back.
    """
    diff = np.abs(np.diff(rgb.astype(np.float32), axis=axis)).sum(axis=2)
    prof = diff.mean(axis=1 - axis)
    n = len(prof)
    total = float(prof.sum())
    if n < 6 or total < 1e-5:
        return None

    # narrow the search: the shortest common run between edges is floor(pitch)
    edges = diff > 30.0
    lines = edges if axis == 0 else edges.T  # each line runs along the pitch axis
    step = max(1, lines.shape[1] // 200)
    runs: list[np.ndarray] = []
    for line in lines.T[::step]:
        pos = np.flatnonzero(line)
        if len(pos) > 1:
            runs.append(np.diff(pos))
    if runs:
        rl = np.concatenate(runs)
        counts = np.bincount(rl)
        common = np.flatnonzero(counts >= max(3, 0.02 * len(rl)))
        if len(common):
            lo = max(lo, float(common[0]) - 0.5)
            hi = min(hi, float(common[0]) + 1.5)

    best = None
    for p in np.arange(lo, min(hi, n / 2), 0.005):
        phases = np.arange(0.0, p, 0.1 if p <= 4 else 0.25)
        k = np.arange(1.0, n + 1, p)
        idx = np.clip(np.floor(phases[:, None] + k[None, :]).astype(int) - 1, 0, n - 1)
        if float(prof[idx].sum(axis=1).max()) / total >= need:
            best = float(p)
    return round(best, 3) if best else None


def _nearest_lab(lab: np.ndarray, centers_lab: np.ndarray) -> np.ndarray:
    out = np.empty(len(lab), dtype=np.int32)
    for s in range(0, len(lab), 262144):
        chunk = lab[s : s + 262144]
        out[s : s + 262144] = np.argmin(((chunk[:, None, :] - centers_lab[None]) ** 2).sum(2), axis=1)
    return out


def _quantize_flat_colors(
    rgb: np.ndarray,
    flat_tol: int = 30,
    merge_de00: float = 6.0,
    min_frac: float = 0.0003,
    max_colors: int = 16,
) -> np.ndarray | None:
    """Snap a compressed/resampled flat-color design (e.g. WhatsApp JPEG) back to its few true colors.

    True colors are taken from the modes of pixels inside flat regions (edge pixels carry jpeg/antialias
    blends), deduplicated with CIEDE2000; every pixel is then assigned to its nearest true color.
    Returns None when the image has too few flat regions to be a flat-color design (e.g. a photo).
    """
    from skimage.color import deltaE_ciede2000, rgb2lab

    h, w = rgb.shape[:2]
    f = rgb.astype(np.int16)
    dx = np.abs(f[:, 1:] - f[:, :-1]).sum(axis=2)
    dy = np.abs(f[1:] - f[:-1]).sum(axis=2)
    d = np.zeros((h, w), dtype=np.int16)
    d[:, 1:] = np.maximum(d[:, 1:], dx)
    d[:, :-1] = np.maximum(d[:, :-1], dx)
    d[1:] = np.maximum(d[1:], dy)
    d[:-1] = np.maximum(d[:-1], dy)
    flat = d <= flat_tol
    if flat.mean() < 0.15:
        return None

    pure = rgb[flat]
    key = ((pure[:, 0] >> 3).astype(np.int32) << 10) | ((pure[:, 1] >> 3).astype(np.int32) << 5) | (pure[:, 2] >> 3)
    cnt = np.bincount(key, minlength=1 << 15)
    sums = np.stack([np.bincount(key, weights=pure[:, c].astype(np.float64), minlength=1 << 15) for c in range(3)], axis=1)
    bins = np.flatnonzero(cnt >= max(20, min_frac * len(pure)))
    if len(bins) == 0:
        return None
    bins = bins[np.argsort(-cnt[bins])]
    means = sums[bins] / cnt[bins, None]
    labs = rgb2lab(means[None] / 255.0)[0]

    picked: list[int] = []
    for i in range(len(bins)):
        if picked and float(np.min(deltaE_ciede2000(labs[picked], np.repeat(labs[i : i + 1], len(picked), axis=0)))) < merge_de00:
            continue
        picked.append(i)
        if len(picked) >= max_colors:
            break

    # refine each center with the flat pixels that belong to it
    clab = labs[picked]
    plab = rgb2lab(pure[None] / 255.0)[0]
    lbl = _nearest_lab(plab, clab)
    close = np.linalg.norm(plab - clab[lbl], axis=1) < 10.0
    centers = np.array(
        [pure[(lbl == k) & close].mean(axis=0) if np.any((lbl == k) & close) else means[picked[k]] for k in range(len(picked))]
    )
    weights = np.array([np.sum((lbl == k) & close) for k in range(len(picked))], dtype=np.float64) + 1.0

    # refinement can pull two centers together: merge pairs that ended up closer than merge_de00
    while len(centers) > 1:
        clab = rgb2lab(np.clip(centers, 0, 255)[None] / 255.0)[0]
        dm = np.array([[deltaE_ciede2000(clab[i], clab[j]) if i < j else np.inf for j in range(len(clab))] for i in range(len(clab))])
        i, j = divmod(int(np.argmin(dm)), len(clab))
        if dm[i, j] >= merge_de00:
            break
        keep, drop = (i, j) if weights[i] >= weights[j] else (j, i)
        weights[keep] += weights[drop]
        centers = np.delete(centers, drop, axis=0)
        weights = np.delete(weights, drop)

    centers = np.clip(np.round(centers), 0, 255).astype(np.uint8)
    clab = rgb2lab(centers[None] / 255.0)[0]
    lbl_all = _nearest_lab(rgb2lab(rgb / 255.0).reshape(-1, 3), clab)
    return centers[lbl_all].reshape(h, w, 3)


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

    # integer candidates failed: retry with a fractional pitch (non-integer nearest-neighbour upscale)
    if method != "raw_1px_motif_grid" and (uncertain_ratio > u_max or grid_u_score < 0.5):
        rec_h = _estimate_pitch_recall(cropped_rgba[:, :, :3], axis=0)
        rec_w = _estimate_pitch_recall(cropped_rgba[:, :, :3], axis=1)
        if rec_h and rec_w:
            r_rgb, r_active, r_uncertain, r_uniformity = _evaluate_grid(
                cropped_rgba, foreground_mask, rec_h, rec_w, u_thresh
            )
            if float(np.mean(r_uncertain)) < uncertain_ratio:
                est_h, est_w = rec_h, rec_w
                grid_rgb, grid_active, grid_uncertain, grid_uniformity = r_rgb, r_active, r_uncertain, r_uniformity
                grid_u_score = float(np.mean(~grid_uncertain))
                uncertain_ratio = float(np.mean(grid_uncertain))
                mean_u = float(np.mean(grid_uniformity))
                method = f"edge_recall_h{est_h:.2f}_w{est_w:.2f}"

    # crisp flat-color design without one global lattice (motifs pasted at different cell sizes):
    # a coarse estimate would merge several cells, so read every pixel as one cell instead
    if (
        method != "raw_1px_motif_grid"
        and (uncertain_ratio > 0.01 or mean_u < 0.98)
        and h * w <= 4_000_000
        and len(np.unique(cropped_rgba[:, :, :3].reshape(-1, 3), axis=0)) <= 16
    ):
        p_rgb, p_active, p_uncertain, p_uniformity = _evaluate_grid(
            cropped_rgba, foreground_mask, 1.0, 1.0, u_thresh
        )
        est_h = est_w = 1.0
        grid_rgb, grid_active, grid_uncertain, grid_uniformity = p_rgb, p_active, p_uncertain, p_uniformity
        grid_u_score = float(np.mean(~grid_uncertain))
        uncertain_ratio = float(np.mean(grid_uncertain))
        mean_u = float(np.mean(grid_uniformity))
        method = "pixel_grid_no_lattice"

    # compressed flat-color design (jpeg/whatsapp) with no recoverable lattice: snap colors, then read per pixel
    if (
        method not in ("raw_1px_motif_grid", "pixel_grid_no_lattice")
        and (uncertain_ratio > u_max or grid_u_score < 0.5)
        and h * w <= 4_000_000
    ):
        snapped = _quantize_flat_colors(cropped_rgba[:, :, :3])
        if snapped is not None:
            snapped_rgba = cropped_rgba.copy()
            snapped_rgba[:, :, :3] = snapped
            grid_rgb, grid_active, grid_uncertain, grid_uniformity = _evaluate_grid(
                snapped_rgba, foreground_mask, 1.0, 1.0, u_thresh
            )
            est_h = est_w = 1.0
            grid_u_score = float(np.mean(~grid_uncertain))
            uncertain_ratio = float(np.mean(grid_uncertain))
            mean_u = float(np.mean(grid_uniformity))
            method = "pixel_grid_quantized"

    if method == "pixel_grid_quantized":
        status = "approximate"
        reason = (
            "Gambar terkompresi (mis. JPEG/WhatsApp) tanpa kisi kotak yang terbaca; warna dikembalikan ke warna "
            "datar utamanya lalu setiap piksel dibaca sebagai satu sel. Jumlah sel mengikuti resolusi gambar, "
            "bukan jumlah helai asli."
        )
    elif method == "pixel_grid_no_lattice":
        status = "approximate"
        reason = (
            "Gambar berwarna tegas tanpa satu kisi kotak yang konsisten; setiap piksel dibaca sebagai satu sel "
            "(sesuai konvensi motif Modul Lidi: satu baris piksel = satu lidi)."
        )
    elif method == "raw_1px_motif_grid":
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
