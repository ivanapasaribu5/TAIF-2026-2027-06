"""Design element extraction: textile bands (lajur), motif components, and digital grid artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from pydantic import BaseModel

from ta06.config import ExtractionParams


class TextileBand(BaseModel):
    band_id: str
    order_index: int
    row_start: int
    row_end: int             # exclusive
    height_rows: int
    pixel_bbox: tuple[int, int, int, int]  # (x, y, w, h) in original image
    mean_density: float
    dominant_color_index: int
    recoverability_status: str
    status_reason: str


class MotifComponent(BaseModel):
    motif_id: str
    group_id: str
    band_id: str | None
    grid_bbox: tuple[int, int, int, int]   # (col, row, w_cells, h_cells)
    pixel_bbox: tuple[int, int, int, int]  # (x, y, w_px, h_px) in original image
    area_cells: int
    area_ratio: float
    is_small_motif: bool
    dominant_color_index: int
    similarity_to_group: float
    recoverability_status: str


class DesignElementsResult(BaseModel):
    textile_bands: list[TextileBand]
    motifs: list[MotifComponent]
    motif_group_count: int
    element_statuses: dict[str, str]


def segment_textile_bands(
    grid_active: np.ndarray,
    color_index_grid: np.ndarray,
    fabric_bbox: tuple[int, int, int, int],
    cell_w: float,
    cell_h: float,
    grid_status: str,
    params: ExtractionParams,
) -> list[TextileBand]:
    """Segment fabric rows into horizontal textile bands (lajur)."""
    rows, cols = grid_active.shape
    fx, fy, fw, fh = fabric_bbox
    if rows == 0:
        return []

    # Row feature vector: density + normalized color histogram
    n_colors = max(1, int(np.max(color_index_grid)) + 1)
    row_vecs = np.zeros((rows, n_colors + 1), dtype=np.float64)
    for r in range(rows):
        row_vecs[r, 0] = float(np.mean(grid_active[r]))
        hist = np.bincount(color_index_grid[r], minlength=n_colors).astype(np.float64) / max(1, cols)
        row_vecs[r, 1:] = hist

    # Detect boundaries where L1 profile change exceeds threshold
    boundaries = [0]
    for r in range(1, rows):
        change = float(np.sum(np.abs(row_vecs[r] - row_vecs[r - 1])) * 0.5)
        if change >= params.row_profile_change_threshold:
            boundaries.append(r)
    boundaries.append(rows)

    # Merge bands shorter than min_band_height_rows into their nearest neighbor
    raw_spans: list[list[int]] = [[boundaries[i], boundaries[i + 1]] for i in range(len(boundaries) - 1)]
    merged_spans: list[list[int]] = []
    for span in raw_spans:
        if merged_spans and (span[1] - span[0]) < params.min_band_height_rows:
            merged_spans[-1][1] = span[1]
        elif (
            len(merged_spans) == 1
            and (merged_spans[0][1] - merged_spans[0][0]) < params.min_band_height_rows
        ):
            merged_spans[0][1] = span[1]
        else:
            merged_spans.append(span)

    if not merged_spans:
        merged_spans = [[0, rows]]

    bands: list[TextileBand] = []
    for idx, (r0, r1) in enumerate(merged_spans, start=1):
        sub_active = grid_active[r0:r1]
        sub_colors = color_index_grid[r0:r1]
        vals, cnts = np.unique(sub_colors, return_counts=True)
        dom_c = int(vals[int(np.argmax(cnts))]) if len(vals) > 0 else 0
        py0 = int(round(fy + r0 * cell_h))
        py1 = int(round(fy + r1 * cell_h))
        bands.append(
            TextileBand(
                band_id=f"BAND-{idx:02d}",
                order_index=idx,
                row_start=int(r0),
                row_end=int(r1),
                height_rows=int(r1 - r0),
                pixel_bbox=(int(fx), py0, int(fw), max(1, py1 - py0)),
                mean_density=round(float(np.mean(sub_active)), 5),
                dominant_color_index=dom_c,
                recoverability_status=grid_status,
                status_reason=(
                    f"Segmentasi lajur berbasis perubahan profil baris (>= {params.row_profile_change_threshold})."
                ),
            )
        )
    return bands


def _patch_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute similarity between two binary motif patches resized to 16x16."""
    ra = cv2.resize(a.astype(np.uint8), (16, 16), interpolation=cv2.INTER_NEAREST) > 0
    rb = cv2.resize(b.astype(np.uint8), (16, 16), interpolation=cv2.INTER_NEAREST) > 0
    union = int(np.sum(ra | rb))
    if union == 0:
        return 1.0
    inter = int(np.sum(ra & rb))
    return float(inter / union)


def extract_motif_components(
    grid_active: np.ndarray,
    grid_uncertain: np.ndarray,
    color_index_grid: np.ndarray,
    bands: list[TextileBand],
    fabric_bbox: tuple[int, int, int, int],
    cell_w: float,
    cell_h: float,
    grid_status: str,
    params: ExtractionParams,
) -> tuple[list[MotifComponent], int]:
    """Extract connected motif components and cluster similar motifs into groups."""
    rows, cols = grid_active.shape
    fx, fy, _fw, _fh = fabric_bbox
    reliable = grid_active & (~grid_uncertain)
    n_reliable = max(1, int(np.sum(~grid_uncertain)))
    small_thresh = max(1.0, params.small_motif_area_ratio * n_reliable)

    num_labels, labels, stats, _centroids = cv2.connectedComponentsWithStats(
        reliable.astype(np.uint8), connectivity=8
    )

    prototypes: list[tuple[str, np.ndarray]] = []
    motifs: list[MotifComponent] = []
    proto_stack = np.zeros((64, 256), dtype=bool)

    for lbl in range(1, num_labels):
        x = int(stats[lbl, cv2.CC_STAT_LEFT])
        y = int(stats[lbl, cv2.CC_STAT_TOP])
        w = int(stats[lbl, cv2.CC_STAT_WIDTH])
        h = int(stats[lbl, cv2.CC_STAT_HEIGHT])
        area = int(stats[lbl, cv2.CC_STAT_AREA])
        patch = labels[y : y + h, x : x + w] == lbl

        # Match against existing motif prototypes (vectorized _patch_similarity over all prototypes)
        best_gid = None
        best_sim = 0.0
        if prototypes:
            rp = (cv2.resize(patch.astype(np.uint8), (16, 16), interpolation=cv2.INTER_NEAREST) > 0).ravel()
            stack = proto_stack[: len(prototypes)]
            union = np.sum(stack | rp, axis=1)
            inter = np.sum(stack & rp, axis=1)
            sims = np.where(union == 0, 1.0, inter / np.maximum(union, 1))
            k = int(np.argmax(sims))
            if sims[k] > 0.0:
                best_sim = float(sims[k])
                best_gid = prototypes[k][0]

        if best_gid is not None and best_sim >= params.motif_similarity_threshold:
            group_id = best_gid
            sim_val = best_sim
        else:
            group_id = f"MGRP-{len(prototypes) + 1:02d}"
            prototypes.append((group_id, patch))
            if len(prototypes) > len(proto_stack):
                proto_stack = np.concatenate([proto_stack, np.zeros_like(proto_stack)])
            proto_stack[len(prototypes) - 1] = (
                cv2.resize(patch.astype(np.uint8), (16, 16), interpolation=cv2.INTER_NEAREST) > 0
            ).ravel()
            sim_val = 1.0

        # Assign to band containing vertical midpoint
        mid_row = y + h / 2.0
        band_id = None
        for b in bands:
            if b.row_start <= mid_row < b.row_end:
                band_id = b.band_id
                break

        comp_colors = color_index_grid[y : y + h, x : x + w][patch]
        vals, cnts = np.unique(comp_colors, return_counts=True)
        dom_c = int(vals[int(np.argmax(cnts))]) if len(vals) > 0 else 0

        px = int(round(fx + x * cell_w))
        py = int(round(fy + y * cell_h))
        pw = max(1, int(round(w * cell_w)))
        ph = max(1, int(round(h * cell_h)))

        motifs.append(
            MotifComponent(
                motif_id=f"MOTIF-{lbl:03d}",
                group_id=group_id,
                band_id=band_id,
                grid_bbox=(x, y, w, h),
                pixel_bbox=(px, py, pw, ph),
                area_cells=area,
                area_ratio=round(area / n_reliable, 6),
                is_small_motif=bool(area < small_thresh),
                dominant_color_index=dom_c,
                similarity_to_group=round(sim_val, 4),
                recoverability_status=grid_status,
            )
        )

    return motifs, len(prototypes)


def extract_design_elements(
    grid_active: np.ndarray,
    grid_uncertain: np.ndarray,
    color_index_grid: list[list[int]],
    fabric_bbox: tuple[int, int, int, int],
    cell_w: float,
    cell_h: float,
    grid_status: str,
    color_status: str,
    params: ExtractionParams,
) -> DesignElementsResult:
    cgrid = np.array(color_index_grid, dtype=np.int32)
    bands = segment_textile_bands(grid_active, cgrid, fabric_bbox, cell_w, cell_h, grid_status, params)
    motifs, grp_count = extract_motif_components(
        grid_active, grid_uncertain, cgrid, bands, fabric_bbox, cell_w, cell_h, grid_status, params
    )
    return DesignElementsResult(
        textile_bands=bands,
        motifs=motifs,
        motif_group_count=grp_count,
        element_statuses={
            "identity_orientation": "exact",
            "color_palette": color_status,
            "textile_bands": grid_status,
            "motif_details": grid_status,
            "digital_grid": grid_status,
        },
    )


def save_digital_grid_artifact(
    artifact_path: Path,
    design_id: str,
    rows: int,
    cols: int,
    cell_w: float,
    cell_h: float,
    color_index_grid: list[list[int]],
    uncertain_grid: np.ndarray,
    palette: list[dict[str, Any]],
) -> Path:
    """Persist the discrete color-index digital grid as a separate JSON artifact."""
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "1.0.0",
        "design_id": design_id,
        "rows": rows,
        "cols": cols,
        "cell_width_px": cell_w,
        "cell_height_px": cell_h,
        "palette": palette,
        "color_index_grid": color_index_grid,
        "uncertain_cells": [
            [int(r), int(c)]
            for r, c in np.argwhere(uncertain_grid)
        ],
    }
    artifact_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return artifact_path
