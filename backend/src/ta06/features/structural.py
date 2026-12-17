"""Structural feature extraction (S1, S2, S2h, S2v, S3, S4, S5)."""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np
from pydantic import BaseModel

from ta06.config import ExtractionParams


class StructuralFeatureItem(BaseModel):
    code: str
    name: str
    value: float
    formula: str
    parameters: dict[str, Any]
    recoverability_status: str
    status_reason: str
    details: dict[str, Any] = {}


class StructuralFeaturesResult(BaseModel):
    S1: StructuralFeatureItem
    S2: StructuralFeatureItem
    S2h: StructuralFeatureItem
    S2v: StructuralFeatureItem
    S3: StructuralFeatureItem
    S4: StructuralFeatureItem
    S5: StructuralFeatureItem
    row_activity_profile: list[float]


def _count_runs_1d(arr: np.ndarray) -> int:
    """Count contiguous True runs along axis=1 (rows) of a 2D boolean array."""
    if arr.size == 0:
        return 0
    padded = np.pad(arr.astype(np.int8), ((0, 0), (1, 1)), mode="constant", constant_values=0)
    diffs = np.diff(padded, axis=1)
    return int(np.sum(diffs == 1))


def _autocorrelation_periodicity(profile: np.ndarray, sim_thresh: float) -> tuple[float, int, float]:
    """Compute normalized autocorrelation periodicity of a 1D signal.

    Returns (periodicity_score_in_0_1, dominant_period_lag, peak_similarity).
    """
    n = len(profile)
    if n < 4:
        return 0.0, 0, 0.0
    x = profile.astype(np.float64) - float(np.mean(profile))
    denom = float(np.dot(x, x))
    if denom < 1e-9:
        # Constant profile (trivial period = 1)
        return 1.0, 1, 1.0

    best_lag = 0
    best_corr = 0.0
    max_lag = n // 2
    for lag in range(1, max_lag + 1):
        a = x[:-lag]
        b = x[lag:]
        na = float(np.linalg.norm(a))
        nb = float(np.linalg.norm(b))
        if na < 1e-9 or nb < 1e-9:
            continue
        corr = float(np.dot(a, b) / (na * nb))
        if corr > best_corr:
            best_corr = corr
            best_lag = lag

    score = max(0.0, min(1.0, best_corr))
    return score, best_lag, score


def compute_structural_features(
    grid_active: np.ndarray,
    grid_uncertain: np.ndarray,
    grid_status: str,
    params: ExtractionParams,
) -> StructuralFeaturesResult:
    """Compute S1, S2, S2h, S2v, S3, S4, S5 on the recovered binary motif grid."""
    rows, cols = grid_active.shape
    reliable_mask = ~grid_uncertain
    n_reliable = int(np.sum(reliable_mask))
    active_reliable = grid_active & reliable_mask
    n_active = int(np.sum(active_reliable))

    base_status = grid_status
    base_reason = (
        "Dihitung dari grid sel yang terpulihkan."
        if grid_status != "not_recoverable"
        else "Grid tidak dapat dipulihkan secara andal; nilai fitur tidak dapat diandalkan."
    )

    # S1 — Density: Naktif / Ntidak_ragu
    s1_val = (n_active / n_reliable) if n_reliable > 0 else 0.0
    s1 = StructuralFeatureItem(
        code="S1",
        name="Density (Kepadatan Motif)",
        value=round(s1_val, 6),
        formula="Naktif / Ntidak_ragu",
        parameters={"uncertain_cell_ratio_max": params.uncertain_cell_ratio_max},
        recoverability_status=base_status,
        status_reason=base_reason,
        details={"n_active": n_active, "n_reliable": n_reliable, "total_cells": int(rows * cols)},
    )

    # S2h — Horizontal thickness: Naktif / Nrangkaian_horizontal
    n_runs_h = _count_runs_1d(active_reliable)
    s2h_val = (n_active / n_runs_h) if n_runs_h > 0 else 0.0
    s2h = StructuralFeatureItem(
        code="S2h",
        name="Horizontal Motif Thickness (Ketebalan Horizontal)",
        value=round(s2h_val, 6),
        formula="Naktif / Nrangkaian_horizontal",
        parameters={},
        recoverability_status=base_status,
        status_reason=base_reason,
        details={"n_active": n_active, "n_horizontal_runs": n_runs_h},
    )

    # S2v — Vertical thickness: Naktif / Nrangkaian_vertikal
    n_runs_v = _count_runs_1d(active_reliable.T)
    s2v_val = (n_active / n_runs_v) if n_runs_v > 0 else 0.0
    s2v = StructuralFeatureItem(
        code="S2v",
        name="Vertical Motif Thickness (Ketebalan Vertikal)",
        value=round(s2v_val, 6),
        formula="Naktif / Nrangkaian_vertikal",
        parameters={},
        recoverability_status=base_status,
        status_reason=base_reason,
        details={"n_active": n_active, "n_vertical_runs": n_runs_v},
    )

    # S2 — Combined motif thickness: (S2h + S2v) / 2
    s2_val = 0.5 * (s2h_val + s2v_val)
    s2 = StructuralFeatureItem(
        code="S2",
        name="Motif Thickness (Ketebalan Rangkaian Sel Motif)",
        value=round(s2_val, 6),
        formula="(S2h + S2v) / 2",
        parameters={},
        recoverability_status=base_status,
        status_reason=base_reason,
        details={"s2h": round(s2h_val, 6), "s2v": round(s2v_val, 6)},
    )

    # S3 — Periodicity (vertical & horizontal autocorrelation)
    row_profile = np.mean(active_reliable.astype(np.float64), axis=1)
    col_profile = np.mean(active_reliable.astype(np.float64), axis=0)
    s3_v, lag_v, peak_v = _autocorrelation_periodicity(row_profile, params.repeat_similarity_threshold)
    s3_h, lag_h, peak_h = _autocorrelation_periodicity(col_profile, params.repeat_similarity_threshold)
    s3_val = max(s3_v, s3_h)
    s3 = StructuralFeatureItem(
        code="S3",
        name="Periodicity (Periodisitas Pengulangan Motif)",
        value=round(s3_val, 6),
        formula="max(autocorr_vertical, autocorr_horizontal)",
        parameters={"repeat_similarity_threshold": params.repeat_similarity_threshold},
        recoverability_status=base_status,
        status_reason=base_reason,
        details={
            "vertical_periodicity": round(s3_v, 6),
            "vertical_dominant_lag_rows": lag_v,
            "horizontal_periodicity": round(s3_h, 6),
            "horizontal_dominant_lag_cols": lag_h,
            "meets_repeat_threshold": bool(s3_val >= params.repeat_similarity_threshold),
        },
    )

    # S4 — Fragmentation, connected components, small motifs, shape diversity
    num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(
        active_reliable.astype(np.uint8), connectivity=8
    )
    comp_areas = stats[1:, cv2.CC_STAT_AREA] if num_labels > 1 else np.array([], dtype=np.int32)
    comp_ws = stats[1:, cv2.CC_STAT_WIDTH] if num_labels > 1 else np.array([], dtype=np.int32)
    comp_hs = stats[1:, cv2.CC_STAT_HEIGHT] if num_labels > 1 else np.array([], dtype=np.int32)
    n_components = int(len(comp_areas))
    small_thresh_cells = max(1.0, params.small_motif_area_ratio * max(1, n_reliable))
    small_count = int(np.sum(comp_areas < small_thresh_cells)) if n_components > 0 else 0
    small_ratio = (small_count / n_components) if n_components > 0 else 0.0

    # Shape diversity: normalized Shannon entropy of aspect-ratio buckets
    shape_diversity = 0.0
    if n_components > 1:
        ratios = comp_ws / np.maximum(comp_hs, 1)
        bins = np.histogram(np.log2(np.clip(ratios, 0.125, 8.0)), bins=8, range=(-3.0, 3.0))[0]
        probs = bins[bins > 0] / float(n_components)
        entropy = -float(np.sum(probs * np.log2(probs)))
        shape_diversity = entropy / math.log2(8.0)

    # Fragmentation index: components per 100 active cells (normalized to [0,1] via 1 - exp(-x))
    frag_density = (n_components / max(1, n_active)) if n_active > 0 else 0.0
    s4_val = frag_density
    s4 = StructuralFeatureItem(
        code="S4",
        name="Fragmentation (Fragmentasi & Keragaman Bentuk)",
        value=round(s4_val, 6),
        formula="Nkomponen / Naktif (beserta proporsi motif kecil & entropi keragaman bentuk)",
        parameters={"small_motif_area_ratio": params.small_motif_area_ratio},
        recoverability_status=base_status,
        status_reason=base_reason,
        details={
            "connected_components": n_components,
            "small_motif_count": small_count,
            "small_motif_ratio": round(small_ratio, 6),
            "small_motif_threshold_cells": round(small_thresh_cells, 3),
            "shape_diversity_entropy": round(shape_diversity, 6),
        },
    )

    # S5 — Row activity, unique row ratio, adjacent row Hamming distance
    row_bytes = [active_reliable[r].tobytes() for r in range(rows)]
    unique_rows = len(set(row_bytes))
    unique_row_ratio = (unique_rows / rows) if rows > 0 else 0.0
    if rows > 1:
        hamming_dists = np.mean(active_reliable[1:] != active_reliable[:-1], axis=1)
        mean_hamming = float(np.mean(hamming_dists))
        max_hamming = float(np.max(hamming_dists))
    else:
        mean_hamming = 0.0
        max_hamming = 0.0
    row_activity_var = float(np.var(row_profile)) if rows > 0 else 0.0

    s5 = StructuralFeatureItem(
        code="S5",
        name="Row Activity (Aktivitas Baris & Keragaman Antarbaris)",
        value=round(unique_row_ratio, 6),
        formula="Nbaris_unik / Nbaris (beserta jarak Hamming rata-rata antarbaris)",
        parameters={},
        recoverability_status=base_status,
        status_reason=base_reason,
        details={
            "total_rows": rows,
            "unique_rows": unique_rows,
            "unique_row_ratio": round(unique_row_ratio, 6),
            "mean_adjacent_hamming": round(mean_hamming, 6),
            "max_adjacent_hamming": round(max_hamming, 6),
            "row_activity_variance": round(row_activity_var, 6),
        },
    )

    return StructuralFeaturesResult(
        S1=s1,
        S2=s2,
        S2h=s2h,
        S2v=s2v,
        S3=s3,
        S4=s4,
        S5=s5,
        row_activity_profile=[round(float(v), 5) for v in row_profile],
    )
