"""Color feature extraction (C1, C2, C3, C4) in CIELAB using CIEDE2000."""

from __future__ import annotations

from typing import Any

import numpy as np
from pydantic import BaseModel, model_validator
from skimage.color import deltaE_ciede2000, rgb2lab

from ta06.adapters.modullidi_adapter import ThreadPaletteEntry
from ta06.config import ExtractionParams
from ta06.features.color_naming import name_from_hex, name_from_lab
from ta06.features.color_names import color_name_id


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


class PaletteCandidate(BaseModel):
    code: str
    hex: str
    color_name: str = ""
    name: str = ""
    delta_e00: float
    within_threshold: bool
    note: str = "Kandidat warna digital terdekat (bukan verifikasi warna benang fisik)."

    @model_validator(mode="after")
    def _fill_name(self) -> "PaletteCandidate":
        if not self.color_name:
            self.color_name = name_from_hex(self.hex)
        if not self.name:
            self.name = self.color_name or color_name_id(_hex_to_rgb(self.hex))
        return self


class ExtractedColorGroup(BaseModel):
    color_index: int
    rgb: tuple[int, int, int]
    hex: str
    color_name: str = ""
    name: str = ""  # indonesian color name, filled from CIELAB/rgb (also for older profiles)
    lab: tuple[float, float, float]
    area_ratio: float
    cell_count: int
    role: str  # "dominant" | "accent" | "secondary"
    delta_e00_to_dominant: float
    digital_candidates: list[PaletteCandidate]

    @model_validator(mode="after")
    def _fill_name(self) -> "ExtractedColorGroup":
        if not self.color_name:
            self.color_name = name_from_lab(self.lab)
        if not self.name:
            self.name = self.color_name or color_name_id(self.rgb)
        return self


class ColorFeatureItem(BaseModel):
    code: str
    name: str
    value: Any
    formula: str
    parameters: dict[str, Any]
    recoverability_status: str
    status_reason: str
    details: dict[str, Any] = {}


class ColorFeaturesResult(BaseModel):
    C1: ColorFeatureItem
    C2: ColorFeatureItem
    C3: ColorFeatureItem
    C4: ColorFeatureItem
    palette: list[ExtractedColorGroup]
    color_index_grid: list[list[int]]
    raw_unique_color_count: int
    merged_color_count: int
    color_recoverability_status: str
    color_status_reason: str


def _rgb_array_to_lab(rgb_arr: np.ndarray) -> np.ndarray:
    """Convert (N, 3) uint8 RGB array to (N, 3) float64 CIELAB (D65)."""
    if len(rgb_arr) == 0:
        return np.zeros((0, 3), dtype=np.float64)
    norm = rgb_arr.astype(np.float64) / 255.0
    return rgb2lab(norm.reshape(-1, 1, 3)).reshape(-1, 3)


def _ciede2000_pair(lab1: np.ndarray, lab2: np.ndarray) -> float:
    return float(deltaE_ciede2000(lab1.reshape(1, 3), lab2.reshape(1, 3))[0])


def _ciede2000_matrix(labs: np.ndarray) -> np.ndarray:
    n = len(labs)
    if n == 0:
        return np.zeros((0, 0), dtype=np.float64)
    a = np.repeat(labs[:, np.newaxis, :], n, axis=1)
    b = np.repeat(labs[np.newaxis, :, :], n, axis=0)
    return deltaE_ciede2000(a, b)


def _merge_colors_ciede2000(
    rgbs: np.ndarray,
    counts: np.ndarray,
    max_groups: int,
    merge_de00: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, bool]:
    """Merge colors in CIELAB when count exceeds max_groups.

    Returns (merged_rgbs, merged_labs, merged_counts, was_merged) plus mapping via nearest lab.
    """
    labs = _rgb_array_to_lab(rgbs)
    if len(rgbs) <= max_groups:
        return rgbs, labs, counts, False

    # Pre-quantize very fine JPEG noise if raw unique colors is huge (>128)
    if len(rgbs) > 128:
        q_rgbs = (rgbs // 8) * 8 + 4
        uniq, inv = np.unique(q_rgbs, axis=0, return_inverse=True)
        q_counts = np.zeros(len(uniq), dtype=np.int64)
        np.add.at(q_counts, inv, counts)
        rgbs = uniq.astype(np.uint8)
        counts = q_counts
        labs = _rgb_array_to_lab(rgbs)

    # Keep top 64 by frequency if still very large to keep pairwise ΔE00 fast
    if len(rgbs) > 64:
        order = np.argsort(-counts)
        top_idx = order[:64]
        rest_idx = order[64:]
        top_labs = labs[top_idx]
        top_counts = counts[top_idx].copy()
        for r_i in rest_idx:
            dists = deltaE_ciede2000(top_labs, np.repeat(labs[r_i : r_i + 1], len(top_labs), axis=0))
            nearest = int(np.argmin(dists))
            top_counts[nearest] += counts[r_i]
        rgbs = rgbs[top_idx]
        labs = top_labs
        counts = top_counts

    cur_rgbs = rgbs.astype(np.float64).copy()
    cur_labs = labs.copy()
    cur_counts = counts.astype(np.int64).copy()

    # Phase 1: merge pairs with ΔE00 < merge_de00
    while len(cur_labs) > 1:
        dmat = _ciede2000_matrix(cur_labs)
        np.fill_diagonal(dmat, np.inf)
        min_idx = int(np.argmin(dmat))
        i, j = divmod(min_idx, len(cur_labs))
        min_val = float(dmat[i, j])
        if min_val >= merge_de00 and len(cur_labs) <= max_groups:
            break
        if min_val >= merge_de00 and len(cur_labs) > max_groups:
            # Must continue merging closest pair until <= max_groups
            pass
        # Weighted merge of i and j
        w_i, w_j = cur_counts[i], cur_counts[j]
        w_tot = w_i + w_j
        new_rgb = (cur_rgbs[i] * w_i + cur_rgbs[j] * w_j) / w_tot
        cur_rgbs[i] = new_rgb
        cur_counts[i] = w_tot
        cur_labs[i] = _rgb_array_to_lab(np.round(new_rgb).astype(np.uint8).reshape(1, 3))[0]
        cur_rgbs = np.delete(cur_rgbs, j, axis=0)
        cur_labs = np.delete(cur_labs, j, axis=0)
        cur_counts = np.delete(cur_counts, j, axis=0)

    return np.clip(np.round(cur_rgbs), 0, 255).astype(np.uint8), cur_labs, cur_counts, True


def compute_color_features(
    grid_rgb: np.ndarray,
    grid_uncertain: np.ndarray,
    grid_status: str,
    params: ExtractionParams,
    reference_palette: list[ThreadPaletteEntry],
) -> ColorFeaturesResult:
    """Compute C1, C2, C3, C4 and digital palette candidates (C001-C035)."""
    rows, cols = grid_rgb.shape[:2]
    reliable_mask = ~grid_uncertain
    reliable_rgbs = grid_rgb[reliable_mask]
    if len(reliable_rgbs) == 0:
        reliable_rgbs = grid_rgb.reshape(-1, 3)

    uniq_rgbs, uniq_counts = np.unique(reliable_rgbs, axis=0, return_counts=True)
    raw_unique_count = int(len(uniq_rgbs))

    merged_rgbs, merged_labs, merged_counts, was_merged = _merge_colors_ciede2000(
        uniq_rgbs,
        uniq_counts,
        max_groups=params.max_exact_color_groups,
        merge_de00=params.color_merge_delta_e00,
    )

    # Sort descending by cell count
    order = np.argsort(-merged_counts)
    merged_rgbs = merged_rgbs[order]
    merged_labs = merged_labs[order]
    merged_counts = merged_counts[order]
    total_cells = int(np.sum(merged_counts))

    # Determine color recoverability status
    if grid_status == "not_recoverable":
        color_status = "not_recoverable"
        color_reason = "Grid sel tidak dapat dipulihkan sehingga ekstraksi warna tidak andal."
    elif was_merged or grid_status == "approximate":
        color_status = "approximate"
        if was_merged:
            color_reason = (
                f"Jumlah warna unik ({raw_unique_count}) melebihi batas exact ({params.max_exact_color_groups}); "
                f"digabungkan dengan ΔE00={params.color_merge_delta_e00} menjadi {len(merged_rgbs)} kelompok."
            )
        else:
            color_reason = "Grid terpulihkan secara aproksimasi sehingga proporsi warna bersifat aproksimasi."
    else:
        color_status = "exact"
        color_reason = f"Seluruh {len(merged_rgbs)} kelompok warna terpisah tegas (<= {params.max_exact_color_groups})."

    # Reference palette LAB matrix
    ref_labs = np.array([entry.lab for entry in reference_palette], dtype=np.float64) if reference_palette else np.zeros((0, 3))

    dom_lab = merged_labs[0]
    palette_groups: list[ExtractedColorGroup] = []
    accent_groups: list[ExtractedColorGroup] = []

    for idx in range(len(merged_rgbs)):
        rgb_t = (int(merged_rgbs[idx, 0]), int(merged_rgbs[idx, 1]), int(merged_rgbs[idx, 2]))
        hex_str = f"#{rgb_t[0]:02X}{rgb_t[1]:02X}{rgb_t[2]:02X}"
        lab_t = (round(float(merged_labs[idx, 0]), 4), round(float(merged_labs[idx, 1]), 4), round(float(merged_labs[idx, 2]), 4))
        area_ratio = float(merged_counts[idx] / total_cells) if total_cells > 0 else 0.0
        de_dom = 0.0 if idx == 0 else _ciede2000_pair(dom_lab, merged_labs[idx])

        if idx == 0:
            role = "dominant"
        elif area_ratio >= params.accent_min_area_ratio and de_dom >= params.accent_min_delta_e00:
            role = "accent"
        else:
            role = "secondary"

        # Nearest 3 digital candidates from ModulLidi C001-C035
        candidates: list[PaletteCandidate] = []
        if len(reference_palette) > 0:
            dists = deltaE_ciede2000(ref_labs, np.repeat(merged_labs[idx : idx + 1], len(ref_labs), axis=0))
            top3 = np.argsort(dists)[:3]
            for ref_i in top3:
                entry = reference_palette[int(ref_i)]
                de_val = float(dists[int(ref_i)])
                candidates.append(
                    PaletteCandidate(
                        code=entry.code,
                        hex=entry.hex,
                        color_name=entry.color_name or name_from_lab(entry.lab),
                        delta_e00=round(de_val, 4),
                        within_threshold=bool(de_val <= params.palette_candidate_delta_e00),
                    )
                )

        grp = ExtractedColorGroup(
            color_index=idx,
            rgb=rgb_t,
            hex=hex_str,
            color_name=name_from_lab(lab_t),
            lab=lab_t,
            area_ratio=round(area_ratio, 6),
            cell_count=int(merged_counts[idx]),
            role=role,
            delta_e00_to_dominant=round(de_dom, 4),
            digital_candidates=candidates,
        )
        palette_groups.append(grp)
        if role == "accent":
            accent_groups.append(grp)

    # Assign every grid cell to its nearest merged color index
    flat_rgb = grid_rgb.reshape(-1, 3)
    flat_lab = _rgb_array_to_lab(flat_rgb)
    # Vectorized Euclidean in LAB for fast assignment, or CIEDE2000 for small grids
    if len(flat_lab) <= 25000:
        d_all = np.stack(
            [deltaE_ciede2000(flat_lab, np.repeat(merged_labs[k : k + 1], len(flat_lab), axis=0)) for k in range(len(merged_labs))],
            axis=1,
        )
        idx_grid = np.argmin(d_all, axis=1).reshape(rows, cols)
    else:
        dists = np.linalg.norm(flat_lab[:, np.newaxis, :] - merged_labs[np.newaxis, :, :], axis=2)
        idx_grid = np.argmin(dists, axis=1).reshape(rows, cols)

    # C1 — Color distribution
    c1 = ColorFeatureItem(
        code="C1",
        name="Color Distribution (Proporsi Luas Warna)",
        value={g.hex: g.area_ratio for g in palette_groups},
        formula="area_i = Nsel_warna_i / Nsel_tidak_ragu",
        parameters={
            "max_exact_color_groups": params.max_exact_color_groups,
            "color_merge_delta_e00": params.color_merge_delta_e00,
        },
        recoverability_status=color_status,
        status_reason=color_reason,
        details={"color_group_count": len(palette_groups), "raw_unique_colors": raw_unique_count},
    )

    # C2 — Dominant color
    dom = palette_groups[0]
    c2 = ColorFeatureItem(
        code="C2",
        name="Dominant Color (Warna Dominan)",
        value=dom.hex,
        formula="argmax_i(area_i)",
        parameters={},
        recoverability_status=color_status,
        status_reason=color_reason,
        details={"rgb": list(dom.rgb), "lab": list(dom.lab), "area_ratio": dom.area_ratio},
    )

    # C3 — Accent colors
    c3 = ColorFeatureItem(
        code="C3",
        name="Accent Color (Warna Aksen)",
        value=[g.hex for g in accent_groups],
        formula="area_i >= 0.02 AND ΔE00(c_i, c_dom) >= 10",
        parameters={
            "accent_min_area_ratio": params.accent_min_area_ratio,
            "accent_min_delta_e00": params.accent_min_delta_e00,
        },
        recoverability_status=color_status,
        status_reason=color_reason,
        details={"accent_count": len(accent_groups)},
    )

    # C4 — Contrast (dominant vs accent & area-weighted mean ΔE00)
    non_dom = palette_groups[1:]
    if non_dom:
        non_dom_area = sum(g.area_ratio for g in non_dom)
        weighted_de = (
            sum(g.area_ratio * g.delta_e00_to_dominant for g in non_dom) / non_dom_area
            if non_dom_area > 0
            else 0.0
        )
    else:
        weighted_de = 0.0
    dom_vs_accent = accent_groups[0].delta_e00_to_dominant if accent_groups else 0.0
    max_accent_de = max((g.delta_e00_to_dominant for g in accent_groups), default=0.0)

    c4 = ColorFeatureItem(
        code="C4",
        name="Color Contrast (Kontras CIEDE2000)",
        value=round(weighted_de, 4),
        formula="Σ(area_i * ΔE00(c_i, c_dom)) / Σ(area_i) & ΔE00(c_dom, c_aksen)",
        parameters={"accent_min_delta_e00": params.accent_min_delta_e00},
        recoverability_status=color_status,
        status_reason=color_reason,
        details={
            "dominant_vs_primary_accent_de00": round(dom_vs_accent, 4),
            "dominant_vs_max_accent_de00": round(max_accent_de, 4),
            "area_weighted_mean_de00": round(weighted_de, 4),
        },
    )

    return ColorFeaturesResult(
        C1=c1,
        C2=c2,
        C3=c3,
        C4=c4,
        palette=palette_groups,
        color_index_grid=idx_grid.tolist(),
        raw_unique_color_count=raw_unique_count,
        merged_color_count=len(palette_groups),
        color_recoverability_status=color_status,
        color_status_reason=color_reason,
    )
