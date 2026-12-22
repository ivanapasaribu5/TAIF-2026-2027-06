"""Ekstraksi fitur warna C1-C4 berbasis CIELAB/CIEDE2000 dan pencocokan palet DiTenun (Subbab 3.6)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from skimage.color import deltaE_ciede2000, rgb2lab
from sklearn.cluster import MiniBatchKMeans

from ulograph.extraction.struct import FileInspection
from ulograph.domain.models import (
    ColorFeatures,
    ColorSwatchItem,
    FeatureMeasurement,
    ModuleFunction,
    PaletteCandidate,
    PaletteElement,
    RecoverabilityStatus,
)


@dataclass
class ColorExtractionResult:
    color_features: ColorFeatures
    palette_element: PaletteElement
    label_map: np.ndarray | None  # Indeks kelompok warna per piksel (-1 = ragu / transparan)


def _load_ditenun_palette(palette_path: Path) -> list[dict[str, Any]]:
    """Membaca palette_ditenun.json baik berformat dict ('colors') maupun list."""
    if not palette_path.exists():
        return []
    raw = json.loads(palette_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        return raw.get("colors", [])
    return raw


def _match_palette_candidates(
    lab_vec: np.ndarray,
    ditenun_palette: list[dict[str, Any]],
    max_delta_e00: float,
    top_k: int = 3,
) -> tuple[list[PaletteCandidate], bool]:
    """Cari top-3 kandidat kode palet digital DiTenun terdekat menurut Delta E00."""
    if not ditenun_palette:
        return [], False

    # Kelompokkan kode yang warnanya identik (misal C003 & C005) agar tampil bersamaan
    seen_codes: set[str] = set()
    scored: list[tuple[float, dict[str, Any]]] = []
    ref_lab = np.array([[[lab_vec[0], lab_vec[1], lab_vec[2]]]], dtype=np.float64)

    for entry in ditenun_palette:
        code = entry["code"]
        if code in seen_codes:
            continue
        seen_codes.add(code)
        eq_codes = entry.get("identical_to", entry.get("equivalent_codes", []))
        for eq in eq_codes:
            seen_codes.add(eq)

        lab_vals = entry.get("lab", entry.get("cielab"))
        cand_lab = np.array([[[*lab_vals]]], dtype=np.float64)
        de = float(deltaE_ciede2000(ref_lab, cand_lab)[0, 0])
        scored.append((de, entry))

    scored.sort(key=lambda item: item[0])
    candidates: list[PaletteCandidate] = []
    for de, entry in scored[:top_k]:
        eq_codes = entry.get("identical_to", entry.get("equivalent_codes", []))
        candidates.append(
            PaletteCandidate(
                palette_code=entry["code"],
                equivalent_codes=eq_codes,
                delta_e00=round(de, 4),
                within_threshold=(de <= max_delta_e00),
            )
        )
    has_close = any(c.within_threshold for c in candidates)
    return candidates, has_close


def _merge_similar_clusters(
    centers_rgb: np.ndarray,
    labels: np.ndarray,
    merge_de00: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Gabungkan kelompok warna yang sangat mirip (Delta E00 < ambang)."""
    n_clusters = len(centers_rgb)
    if n_clusters <= 1:
        return centers_rgb, labels

    centers_lab = rgb2lab(
        (centers_rgb.astype(np.float64) / 255.0).reshape(-1, 1, 3)
    ).reshape(-1, 3)
    counts = np.array([int(np.sum(labels == i)) for i in range(n_clusters)], dtype=np.int64)
    order = np.argsort(-counts)

    parent = list(range(n_clusters))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for idx_a in range(n_clusters):
        i = int(order[idx_a])
        ri = find(i)
        for idx_b in range(idx_a + 1, n_clusters):
            j = int(order[idx_b])
            rj = find(j)
            if ri == rj:
                continue
            de = float(deltaE_ciede2000(centers_lab[ri], centers_lab[rj]))
            if de < merge_de00:
                parent[rj] = ri

    groups: dict[int, list[int]] = {}
    for i in range(n_clusters):
        groups.setdefault(find(i), []).append(i)

    new_centers: list[np.ndarray] = []
    remap: dict[int, int] = {}
    for new_id, (_, members) in enumerate(
        sorted(groups.items(), key=lambda kv: -sum(counts[m] for m in kv[1]))
    ):
        weights = np.array([counts[m] for m in members], dtype=np.float64)
        total_w = float(weights.sum())
        if total_w > 0:
            avg_rgb = np.sum(centers_rgb[members] * weights[:, None], axis=0) / total_w
        else:
            avg_rgb = centers_rgb[members[0]]
        new_centers.append(np.round(avg_rgb).astype(np.uint8))
        for m in members:
            remap[m] = new_id

    new_labels = np.full_like(labels, -1)
    for old_id, new_id in remap.items():
        new_labels[labels == old_id] = new_id
    return np.array(new_centers, dtype=np.uint8), new_labels


def extract_color_features(
    insp: FileInspection,
    module_function: ModuleFunction,
    params: dict[str, Any],
    palette_path: Path,
    random_seed: int | None = None,
) -> ColorExtractionResult:
    """Ekstraksi kelompok warna, fitur C1-C4, dan palet kandidat DiTenun."""
    if module_function == ModuleFunction.MODUL_LIDI:
        reason = "keluaran Modul Lidi hanya dua tampilan digital (bukan palet warna benang)"
        st = RecoverabilityStatus.NOT_APPLICABLE
        cf = ColorFeatures(
            c1_color_distribution=FeatureMeasurement(code="C1", value=None, status=st, status_reason=reason),
            c2_dominant_color=FeatureMeasurement(code="C2", value=None, status=st, status_reason=reason),
            c3_accent_colors=FeatureMeasurement(code="C3", value=None, status=st, status_reason=reason),
            c4_max_contrast_delta_e00=FeatureMeasurement(
                code="C4_max", value=None, unit="deltaE00", status=st, status_reason=reason
            ),
            c4_weighted_mean_contrast_delta_e00=FeatureMeasurement(
                code="C4_mean", value=None, unit="deltaE00", status=st, status_reason=reason
            ),
        )
        pe = PaletteElement(colors=[], ambiguous_pixel_ratio=0.0, status=st, status_reason=reason)
        return ColorExtractionResult(color_features=cf, palette_element=pe, label_map=None)

    max_exact = int(params["max_exact_color_count"]["value"])
    merge_de00 = float(params["color_merge_delta_e00"]["value"])
    accent_min_area = float(params["accent_min_area_ratio"]["value"])
    accent_min_de00 = float(params["accent_min_delta_e00"]["value"])
    cand_max_de00 = float(params["palette_candidate_max_delta_e00"]["value"])
    seed = int(random_seed if random_seed is not None else params["random_seed"])

    h, w, _ = insp.rgb.shape
    flat_rgb = insp.rgb.reshape(-1, 3)
    if insp.has_alpha and insp.alpha is not None:
        valid_mask = insp.alpha.reshape(-1) >= 128
    else:
        valid_mask = np.ones(flat_rgb.shape[0], dtype=bool)

    valid_rgb = flat_rgb[valid_mask]
    if valid_rgb.size == 0:
        reason = "tidak ada piksel tidak transparan pada gambar"
        st = RecoverabilityStatus.NOT_RECOVERABLE
        cf = ColorFeatures(
            c1_color_distribution=FeatureMeasurement(code="C1", value=None, status=st, status_reason=reason),
            c2_dominant_color=FeatureMeasurement(code="C2", value=None, status=st, status_reason=reason),
            c3_accent_colors=FeatureMeasurement(code="C3", value=None, status=st, status_reason=reason),
            c4_max_contrast_delta_e00=FeatureMeasurement(
                code="C4_max", value=None, unit="deltaE00", status=st, status_reason=reason
            ),
            c4_weighted_mean_contrast_delta_e00=FeatureMeasurement(
                code="C4_mean", value=None, unit="deltaE00", status=st, status_reason=reason
            ),
        )
        pe = PaletteElement(colors=[], ambiguous_pixel_ratio=1.0, status=st, status_reason=reason)
        return ColorExtractionResult(color_features=cf, palette_element=pe, label_map=None)

    unique_rgb, inverse = np.unique(valid_rgb, axis=0, return_inverse=True)

    if len(unique_rgb) <= max_exact and not insp.compression_detected:
        # Cabang EXACT: satu warna = satu kelompok
        centers_rgb = unique_rgb.astype(np.uint8)
        labels_valid = inverse.astype(np.int32)
        status = RecoverabilityStatus.EXACT
        reason = None
        ambig_ratio = 0.0
    else:
        # Cabang APPROXIMATE: k-means ber-seed tetap + gabungkan warna Delta E00 < 2.5
        k = min(max_exact, len(unique_rgb))
        km = MiniBatchKMeans(n_clusters=k, random_state=seed, n_init=3, batch_size=4096)
        raw_labels = km.fit_predict(valid_rgb.astype(np.float64))
        raw_centers = np.clip(np.round(km.cluster_centers_), 0, 255).astype(np.uint8)
        centers_rgb, labels_valid = _merge_similar_clusters(raw_centers, raw_labels, merge_de00)

        # Tandai titik gambar yang jauh dari warna wakilnya sebagai ragu (Delta E00 > 15)
        valid_lab = rgb2lab(
            (valid_rgb.astype(np.float64) / 255.0).reshape(-1, 1, 3)
        ).reshape(-1, 3)
        centers_lab_tmp = rgb2lab(
            (centers_rgb.astype(np.float64) / 255.0).reshape(-1, 1, 3)
        ).reshape(-1, 3)
        assigned_lab = centers_lab_tmp[labels_valid]
        pixel_de = deltaE_ciede2000(valid_lab, assigned_lab)
        ambig_mask = pixel_de > 15.0
        labels_valid[ambig_mask] = -1
        ambig_ratio = float(np.mean(ambig_mask))

        status = RecoverabilityStatus.APPROXIMATE
        reason = (
            "gambar terkompresi (JPEG/JPG)"
            if insp.compression_detected
            else f"jumlah warna unik ({len(unique_rgb)}) melebihi batas {max_exact}"
        )

    # Urutkan kelompok berdasarkan luas terbesar -> indeks 0 selalu warna dominan
    valid_assigned = labels_valid[labels_valid >= 0]
    total_assigned = max(1, valid_assigned.size)
    counts = np.array(
        [int(np.sum(labels_valid == i)) for i in range(len(centers_rgb))], dtype=np.int64
    )
    order = [int(i) for i in np.argsort(-counts) if counts[i] > 0]

    remap_sorted = {old_i: new_i for new_i, old_i in enumerate(order)}
    sorted_centers_rgb = centers_rgb[order]
    sorted_centers_lab = rgb2lab(
        (sorted_centers_rgb.astype(np.float64) / 255.0).reshape(-1, 1, 3)
    ).reshape(-1, 3)

    full_labels = np.full(flat_rgb.shape[0], -1, dtype=np.int32)
    mapped_valid = np.full_like(labels_valid, -1)
    for old_i, new_i in remap_sorted.items():
        mapped_valid[labels_valid == old_i] = new_i
    full_labels[valid_mask] = mapped_valid
    label_map = full_labels.reshape(h, w)

    # Susun Palet + C1-C4
    ditenun_palette = _load_ditenun_palette(palette_path)
    swatches: list[ColorSwatchItem] = []
    c1_dist: dict[str, float] = {}
    accent_hexes: list[str] = []
    dom_lab = sorted_centers_lab[0]
    weighted_contrast_sum = 0.0
    non_dom_weight_sum = 0.0
    max_accent_contrast = 0.0

    for idx, (rgb_v, lab_v) in enumerate(zip(sorted_centers_rgb, sorted_centers_lab)):
        area = float(counts[order[idx]] / total_assigned)
        hex_code = "#{:02X}{:02X}{:02X}".format(int(rgb_v[0]), int(rgb_v[1]), int(rgb_v[2]))
        c1_dist[hex_code] = round(area, 6)

        cands, has_close = _match_palette_candidates(lab_v, ditenun_palette, cand_max_de00)
        swatches.append(
            ColorSwatchItem(
                color_index=idx,
                hex_code=hex_code,
                rgb=(int(rgb_v[0]), int(rgb_v[1]), int(rgb_v[2])),
                cielab=(round(float(lab_v[0]), 4), round(float(lab_v[1]), 4), round(float(lab_v[2]), 4)),
                area_ratio=round(area, 6),
                lajur_ids=[],
                roles=[],
                nearest_candidates=cands,
                has_close_palette_match=has_close,
            )
        )

        if idx > 0:
            de_dom = float(deltaE_ciede2000(dom_lab, lab_v))
            weighted_contrast_sum += de_dom * area
            non_dom_weight_sum += area
            if area >= accent_min_area and de_dom >= accent_min_de00:
                accent_hexes.append(hex_code)
                if de_dom > max_accent_contrast:
                    max_accent_contrast = de_dom

    c4_mean = (weighted_contrast_sum / non_dom_weight_sum) if non_dom_weight_sum > 0 else 0.0
    c2_dom_hex = swatches[0].hex_code if swatches else None

    cf = ColorFeatures(
        c1_color_distribution=FeatureMeasurement(
            code="C1", value=c1_dist, unit="ratio", status=status, status_reason=reason
        ),
        c2_dominant_color=FeatureMeasurement(
            code="C2", value=c2_dom_hex, unit="hex", status=status, status_reason=reason
        ),
        c3_accent_colors=FeatureMeasurement(
            code="C3", value=accent_hexes, unit="hex_list", status=status, status_reason=reason
        ),
        c4_max_contrast_delta_e00=FeatureMeasurement(
            code="C4_max", value=round(max_accent_contrast, 4), unit="deltaE00", status=status, status_reason=reason
        ),
        c4_weighted_mean_contrast_delta_e00=FeatureMeasurement(
            code="C4_mean", value=round(c4_mean, 4), unit="deltaE00", status=status, status_reason=reason
        ),
    )
    pe = PaletteElement(
        colors=swatches,
        ambiguous_pixel_ratio=round(ambig_ratio, 6),
        status=status,
        status_reason=reason,
    )
    return ColorExtractionResult(color_features=cf, palette_element=pe, label_map=label_map)