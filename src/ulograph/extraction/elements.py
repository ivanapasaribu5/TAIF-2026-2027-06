"""Orkestrator RM1: Ekstraksi 5 kelompok elemen desain & pembentukan Feature Profile JSON (Subbab 3.7)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import yaml

from ulograph.extraction.color import ColorExtractionResult, extract_color_features
from ulograph.extraction.struct import (
    FileInspection,
    GridRecoveryResult,
    extract_structural_features,
    inspect_image_file,
    recover_cell_grid,
    sha256_file,
)
from ulograph.domain.models import (
    BoundingBox,
    ColorRole,
    DesignElements,
    DesignMetadata,
    DigitalGridElement,
    ExtractionProvenance,
    FabricAreaDivisionElement,
    FeatureProfile,
    FeatureRelation,
    FeatureRelationType,
    IdentityOrientationElement,
    LajurItem,
    LajurKind,
    ModuleFunction,
    MotifDetailElement,
    MotifGroupItem,
    RecoverabilityStatus,
    UlosType,
)

METHOD_VERSION = "ulograph-extract-0.1.0"


def load_config(config_path: Path = Path("configs/params_v1.yaml")) -> dict[str, Any]:
    return yaml.safe_load(config_path.read_text(encoding="utf-8"))


def _next_profile_version(profiles_dir: Path, design_id: str) -> tuple[int, str | None]:
    """Cari versi terakhir untuk design_id di folder profiles, lalu kembalikan (versi_baru, profile_id_sebelumnya)."""
    if not profiles_dir.exists():
        return 1, None
    prefix = f"{design_id}_v"
    suffix = "_profile.json"
    versions: list[int] = []
    for p in profiles_dir.glob(f"{prefix}*{suffix}"):
        mid = p.name[len(prefix) : -len(suffix)]
        if mid.isdigit():
            versions.append(int(mid))
    if not versions:
        return 1, None
    latest = max(versions)
    return latest + 1, f"FP-{design_id}-v{latest}"


def _build_cell_color_grid(
    recovery: GridRecoveryResult,
    color_res: ColorExtractionResult,
) -> np.ndarray | None:
    """Bangun grid pola digital bernomor kelas warna (-1 untuk sel ragu)."""
    if recovery.grid is None or recovery.cell_h is None or recovery.cell_w is None:
        return None
    if recovery.status in (RecoverabilityStatus.NOT_APPLICABLE, RecoverabilityStatus.NOT_RECOVERABLE):
        return None

    # Modul Lidi tidak memiliki label_map warna; pakai grid biner (0=latar, 1=motif, -1=ragu)
    if color_res.label_map is None:
        return recovery.grid.astype(np.int32)

    n_rows, n_cols = recovery.grid.shape
    ch, cw = recovery.cell_h, recovery.cell_w
    ox, oy = recovery.offset_x, recovery.offset_y
    out = np.full((n_rows, n_cols), -1, dtype=np.int32)

    for r in range(n_rows):
        y0 = oy + r * ch
        for c in range(n_cols):
            if recovery.grid[r, c] == -1:
                out[r, c] = -1
                continue
            x0 = ox + c * cw
            patch = color_res.label_map[y0 : y0 + ch, x0 : x0 + cw]
            valid = patch[patch >= 0]
            if valid.size == 0:
                out[r, c] = -1
            else:
                vals, counts = np.unique(valid, return_counts=True)
                out[r, c] = int(vals[int(np.argmax(counts))])
    return out


def _detect_identity_orientation(
    insp: FileInspection,
    metadata: DesignMetadata,
    recovery: GridRecoveryResult,
) -> IdentityOrientationElement:
    """Elemen kelompok 1: Identitas (dari metadata), orientasi, batas kain, bingkai (Subbab 3.7.1)."""
    if insp.has_alpha and insp.alpha is not None:
        fg_mask = insp.alpha >= 128
        has_bg = bool(np.any(~fg_mask))
    else:
        # Deteksi latar seragam dari warna mayoritas 4 sudut
        corners = np.array(
            [insp.rgb[0, 0], insp.rgb[0, -1], insp.rgb[-1, 0], insp.rgb[-1, -1]], dtype=np.int16
        )
        bg_color = np.median(corners, axis=0)
        dist = np.abs(insp.rgb.astype(np.int16) - bg_color).sum(axis=2)
        fg_mask = dist > 15
        has_bg = bool(np.mean(~fg_mask) > 0.01)

    ys, xs = np.where(fg_mask)
    if ys.size > 0:
        x0, x1 = int(xs.min()), int(xs.max())
        y0, y1 = int(ys.min()), int(ys.max())
        fabric_bbox = BoundingBox(x=x0, y=y0, width=x1 - x0 + 1, height=y1 - y0 + 1)
        fabric_area_ratio = round(float(fg_mask.mean()), 6)
    else:
        fabric_bbox = BoundingBox(x=0, y=0, width=insp.width_px, height=insp.height_px)
        fabric_area_ratio = 1.0

    # Bingkai: baris/kolom paling pinggir memiliki warna seragam (deviasi std < 2)
    top_u = float(insp.rgb[0, :, :].std()) < 2.0
    bot_u = float(insp.rgb[-1, :, :].std()) < 2.0
    left_u = float(insp.rgb[:, 0, :].std()) < 2.0
    right_u = float(insp.rgb[:, -1, :].std()) < 2.0
    frame_detected = (top_u and bot_u) or (left_u and right_u)

    status = (
        RecoverabilityStatus.APPROXIMATE
        if insp.compression_detected
        else RecoverabilityStatus.EXACT
    )

    return IdentityOrientationElement(
        ulos_type=metadata.ulos_type,
        design_id=metadata.design_id,
        design_name=metadata.design_name,
        orientation_vertical="top_to_bottom",
        orientation_horizontal="left_to_right",
        image_width_px=insp.width_px,
        image_height_px=insp.height_px,
        fabric_bbox=fabric_bbox,
        fabric_area_ratio=fabric_area_ratio,
        has_transparent_or_uniform_background=has_bg,
        frame_detected=frame_detected,
        non_pattern_regions=recovery.non_pattern_boxes,
        status=status,
    )


def _compute_row_histograms(matrix: np.ndarray, n_classes: int) -> np.ndarray:
    """Ringkas setiap baris menjadi vektor proporsi warna h_r."""
    n_rows = matrix.shape[0]
    hists = np.zeros((n_rows, n_classes), dtype=np.float64)
    for r in range(n_rows):
        row = matrix[r]
        valid = row[(row >= 0) & (row < n_classes)]
        if valid.size == 0:
            continue
        counts = np.bincount(valid, minlength=n_classes)
        hists[r] = counts / float(valid.size)
    return hists


def _divide_fabric_area(
    matrix: np.ndarray | None,
    base_status: RecoverabilityStatus,
    params: dict[str, Any],
) -> FabricAreaDivisionElement:
    """Elemen kelompok 3: Pembagian lajur mendatar & lebar tepi/tengah (Subbab 3.7.3)."""
    if matrix is None or matrix.size == 0 or base_status in (
        RecoverabilityStatus.NOT_APPLICABLE,
        RecoverabilityStatus.NOT_RECOVERABLE,
    ):
        return FabricAreaDivisionElement(
            lajurs=[],
            status=base_status,
            status_reason="matriks warna/grid tidak tersedia untuk pembagian lajur",
        )

    change_thr = float(params["row_profile_change_threshold"]["value"])
    min_h = int(params["min_lajur_height_rows"]["value"])
    n_rows, n_cols = matrix.shape
    max_label = int(matrix.max())
    n_classes = max(2, max_label + 1)

    row_hists = _compute_row_histograms(matrix, n_classes)

    # Cari batas lajur dari jarak L1 total-variation antarbaris berurutan
    raw_segments: list[list[int]] = [[0, 0]]
    for r in range(1, n_rows):
        dist = 0.5 * float(np.abs(row_hists[r] - row_hists[r - 1]).sum())
        if dist > change_thr:
            raw_segments.append([r, r])
        else:
            raw_segments[-1][1] = r

    # Gabungkan lajur yang lebih tipis dari min_h ke lajur tetangga paling mirip
    segments = [seg[:] for seg in raw_segments]
    changed = True
    while changed and len(segments) > 1:
        changed = False
        for i, (s, e) in enumerate(segments):
            if (e - s + 1) < min_h:
                cur_prof = row_hists[s : e + 1].mean(axis=0)
                cand_idx = None
                best_d = 999.0
                for nb in (i - 1, i + 1):
                    if 0 <= nb < len(segments):
                        ns, ne = segments[nb]
                        nb_prof = row_hists[ns : ne + 1].mean(axis=0)
                        d = 0.5 * float(np.abs(cur_prof - nb_prof).sum())
                        if d < best_d:
                            best_d = d
                            cand_idx = nb
                if cand_idx is not None:
                    if cand_idx < i:
                        segments[cand_idx][1] = e
                    else:
                        segments[cand_idx][0] = s
                    segments.pop(i)
                    changed = True
                    break

    # Klasifikasi jenis lajur: pembatas (tipis & seragam), tepi (ujung atas/bawah), badan
    lajurs: list[LajurItem] = []
    divider_ids: list[str] = []
    for idx, (s, e) in enumerate(segments):
        lid = f"LAJ-{idx + 1:02d}"
        height = e - s + 1
        sub = matrix[s : e + 1, :]
        valid_sub = sub[sub >= 0]
        is_uniform = valid_sub.size > 0 and (len(np.unique(valid_sub)) == 1)

        if is_uniform and height <= max(min_h + 1, int(0.05 * n_rows)):
            kind = LajurKind.PEMBATAS
            divider_ids.append(lid)
        elif idx == 0 or idx == len(segments) - 1:
            kind = LajurKind.TEPI if len(segments) >= 3 else LajurKind.BADAN
        else:
            kind = LajurKind.BADAN

        lajurs.append(
            LajurItem(
                lajur_id=lid,
                order_index=idx,
                row_start=s,
                row_end=e,
                kind=kind,
                gap_from_previous_rows=0,
            )
        )

    # Pemisahan kolom tepi kiri, tengah, dan tepi kanan dengan jarak profil kolom
    col_hists = _compute_row_histograms(matrix.T, n_classes)
    col_breaks = [
        c
        for c in range(1, n_cols)
        if 0.5 * float(np.abs(col_hists[c] - col_hists[c - 1]).sum()) > change_thr
    ]
    if len(col_breaks) >= 2:
        left_b = col_breaks[0]
        right_b = n_cols - col_breaks[-1]
        center_w = max(0, n_cols - left_b - right_b)
    else:
        left_b, right_b, center_w = 0, 0, n_cols

    return FabricAreaDivisionElement(
        lajurs=lajurs,
        left_border_cols=left_b,
        center_width_cols=center_w,
        right_border_cols=right_b,
        divider_lajur_ids=divider_ids,
        status=base_status,
    )


def _enrich_palette_locations_and_roles(
    color_res: ColorExtractionResult,
    fabric_area: FabricAreaDivisionElement,
    color_matrix: np.ndarray | None,
) -> None:
    """Isi lokasi lajur dan peran warna (dasar, tepi, motif, aksen) pada PaletteElement."""
    if color_matrix is None or not color_res.palette_element.colors:
        return

    accent_hexes = set(color_res.color_features.c3_accent_colors.value or [])
    body_counts: dict[int, int] = {}
    border_counts: dict[int, int] = {}

    for swatch in color_res.palette_element.colors:
        cidx = swatch.color_index
        lajur_hits: list[str] = []
        for lajur in fabric_area.lajurs:
            sub = color_matrix[lajur.row_start : lajur.row_end + 1, :]
            cnt = int(np.sum(sub == cidx))
            if cnt > 0:
                lajur_hits.append(lajur.lajur_id)
                if lajur.kind == LajurKind.BADAN:
                    body_counts[cidx] = body_counts.get(cidx, 0) + cnt
                elif lajur.kind == LajurKind.TEPI:
                    border_counts[cidx] = border_counts.get(cidx, 0) + cnt
        swatch.lajur_ids = lajur_hits

    dasar_idx = max(body_counts, key=body_counts.get) if body_counts else 0
    tepi_idx = max(border_counts, key=border_counts.get) if border_counts else None

    for swatch in color_res.palette_element.colors:
        roles: list[ColorRole] = []
        if swatch.color_index == dasar_idx:
            roles.append(ColorRole.DASAR)
        if tepi_idx is not None and swatch.color_index == tepi_idx:
            roles.append(ColorRole.TEPI)
        if swatch.hex_code in accent_hexes:
            roles.append(ColorRole.AKSEN)
        if swatch.color_index != dasar_idx:
            roles.append(ColorRole.MOTIF)
        swatch.roles = roles


def _mask_iou(m1: np.ndarray, m2: np.ndarray) -> float:
    h = max(m1.shape[0], m2.shape[0])
    w = max(m1.shape[1], m2.shape[1])
    p1 = np.zeros((h, w), dtype=bool)
    p2 = np.zeros((h, w), dtype=bool)
    p1[: m1.shape[0], : m1.shape[1]] = m1 > 0
    p2[: m2.shape[0], : m2.shape[1]] = m2 > 0
    union = int(np.logical_or(p1, p2).sum())
    if union == 0:
        return 0.0
    return float(np.logical_and(p1, p2).sum() / union)


def _describe_geometric_shape(mask: np.ndarray) -> tuple[str, str]:
    """Deskripsi bentuk geometris sederhana & arah (tanpa menebak nama motif budaya)."""
    h, w = mask.shape
    aspect = w / max(1, h)
    fill = float(mask.mean())
    if aspect > 1.4:
        orient = "horizontal"
    elif aspect < 0.7:
        orient = "vertikal"
    else:
        orient = "seimbang"

    if fill >= 0.85:
        shape = "blok_persegi"
    elif fill >= 0.45:
        shape = "geometris_padat"
    else:
        shape = "garis_atau_rangka_terbuka"
    return shape, orient


def _extract_motif_details(
    cell_color_grid: np.ndarray | None,
    fabric_area: FabricAreaDivisionElement,
    artifact_ref: Any,
    grid_status: RecoverabilityStatus,
    params: dict[str, Any],
) -> MotifDetailElement:
    """Elemen kelompok 4: Rincian motif per lajur (pengelompokan IoU >= 0.9 & simetri) (Subbab 3.7.4)."""
    if cell_color_grid is None or grid_status in (
        RecoverabilityStatus.NOT_APPLICABLE,
        RecoverabilityStatus.NOT_RECOVERABLE,
    ):
        return MotifDetailElement(
            motif_groups=[],
            artifact=artifact_ref,
            status=grid_status,
            status_reason="grid sel tidak tersedia untuk rincian motif",
        )

    iou_thr = float(params["motif_grouping_min_iou"]["value"])
    groups_out: list[MotifGroupItem] = []
    body_lajur_ids = {l.lajur_id for l in fabric_area.lajurs if l.kind == LajurKind.BADAN}
    group_counter = 1

    for lajur in fabric_area.lajurs:
        sub = cell_color_grid[lajur.row_start : lajur.row_end + 1, :]
        valid = sub[sub >= 0]
        if valid.size == 0:
            continue
        vals, counts = np.unique(valid, return_counts=True)
        base_color = int(vals[int(np.argmax(counts))])
        motif_bin = ((sub >= 0) & (sub != base_color)).astype(np.uint8)
        n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(motif_bin, connectivity=8)

        clusters: list[dict[str, Any]] = []
        for cid in range(1, n_labels):
            x = int(stats[cid, cv2.CC_STAT_LEFT])
            y = int(stats[cid, cv2.CC_STAT_TOP])
            w = int(stats[cid, cv2.CC_STAT_WIDTH])
            h = int(stats[cid, cv2.CC_STAT_HEIGHT])
            area = int(stats[cid, cv2.CC_STAT_AREA])
            comp_mask = (labels[y : y + h, x : x + w] == cid).astype(np.uint8)
            bbox = BoundingBox(x=x, y=lajur.row_start + y, width=w, height=h)

            matched = None
            for cl in clusters:
                if _mask_iou(cl["prototype"], comp_mask) >= iou_thr:
                    matched = cl
                    break
            if matched is None:
                clusters.append({"prototype": comp_mask, "bboxes": [bbox], "total_area": area})
            else:
                matched["bboxes"].append(bbox)
                matched["total_area"] += area

        lajur_cells = max(1, sub.size)
        for cl in clusters:
            proto = cl["prototype"]
            bboxes = sorted(cl["bboxes"], key=lambda b: (b.y, b.x))
            shape_desc, orient = _describe_geometric_shape(proto)
            sym_h = bool(np.array_equal(proto, np.fliplr(proto)))
            sym_v = bool(np.array_equal(proto, np.flipud(proto)))

            xs = [b.x for b in bboxes]
            diffs = [xs[i + 1] - xs[i] for i in range(len(xs) - 1) if xs[i + 1] > xs[i]]
            repeat_dist = int(round(float(np.median(diffs)))) if diffs else None

            groups_out.append(
                MotifGroupItem(
                    motif_group_id=f"MTF-{group_counter:03d}",
                    lajur_id=lajur.lajur_id,
                    occurrence_count=len(bboxes),
                    positions=bboxes,
                    relative_size_in_lajur=round(float(cl["total_area"] / lajur_cells), 6),
                    geometric_shape_desc=shape_desc,
                    orientation=orient,
                    repeat_unit_cols=int(proto.shape[1]) if len(bboxes) > 1 else None,
                    repeat_distance_cols=repeat_dist,
                    symmetric_horizontal=sym_h,
                    symmetric_vertical=sym_v,
                    is_main_motif_candidate=False,
                    is_distinct_non_repeating=(len(bboxes) == 1),
                )
            )
            group_counter += 1

    # Tandai kelompok motif paling luas di bagian badan sebagai calon motif utama
    body_groups = [g for g in groups_out if g.lajur_id in body_lajur_ids]
    if body_groups:
        main_g = max(body_groups, key=lambda g: g.relative_size_in_lajur)
        main_g.is_main_motif_candidate = True

    return MotifDetailElement(
        motif_groups=groups_out,
        artifact=artifact_ref,
        status=grid_status,
    )


def _rle_row_summary(row: np.ndarray, label_names: dict[int, str]) -> str:
    if row.size == 0:
        return ""
    parts: list[str] = []
    cur = int(row[0])
    cnt = 1
    for val in row[1:]:
        iv = int(val)
        if iv == cur:
            cnt += 1
        else:
            parts.append(f"{cnt} {label_names.get(cur, f'W{cur}')}")
            cur = iv
            cnt = 1
    parts.append(f"{cnt} {label_names.get(cur, f'W{cur}')}")
    return ", ".join(parts)


def _save_digital_grid_element(
    cell_color_grid: np.ndarray | None,
    recovery: GridRecoveryResult,
    color_res: ColorExtractionResult,
    design_id: str,
    grids_dir: Path,
    version: int = 1,
) -> DigitalGridElement:
    """Elemen kelompok 5: Grid pola digital, urutan warna ringkas, penanda ulang, & grid sederhana."""
    if cell_color_grid is None or recovery.status in (
        RecoverabilityStatus.NOT_APPLICABLE,
        RecoverabilityStatus.NOT_RECOVERABLE,
    ):
        return DigitalGridElement(
            status=recovery.status,
            status_reason=recovery.status_reason,
        )

    grids_dir.mkdir(parents=True, exist_ok=True)
    tag = f"{design_id}_v{version}"
    grid_path = grids_dir / f"{tag}_grid.json"
    simp_path = grids_dir / f"{tag}_grid_simplified.json"

    label_names = {-1: "ragu"}
    if color_res.palette_element.colors:
        for sw in color_res.palette_element.colors:
            label_names[sw.color_index] = sw.hex_code
    else:
        label_names[0] = "latar"
        label_names[1] = "motif"

    row_summaries: list[str] = []
    repeat_markers: list[dict[str, Any]] = []
    prev_sig: str | None = None
    run_start = 0
    for r in range(cell_color_grid.shape[0]):
        sig = _rle_row_summary(cell_color_grid[r], label_names)
        row_summaries.append(f"B{r + 1}: {sig}")
        if sig == prev_sig:
            continue
        if prev_sig is not None and (r - run_start) > 1:
            repeat_markers.append(
                {"row_start": run_start + 1, "row_end": r, "repeat_count": r - run_start}
            )
        prev_sig = sig
        run_start = r
    if prev_sig is not None and (cell_color_grid.shape[0] - run_start) > 1:
        repeat_markers.append(
            {
                "row_start": run_start + 1,
                "row_end": cell_color_grid.shape[0],
                "repeat_count": cell_color_grid.shape[0] - run_start,
            }
        )

    # Grid sederhana: haluskan sel terisolasi dengan filter median 3x3 (hanya pada sel tidak ragu)
    shifted = (cell_color_grid + 2).astype(np.uint8)
    med = cv2.medianBlur(shifted, 3).astype(np.int32) - 2
    simplified = np.where(cell_color_grid == -1, -1, med)
    changed_cells = int(np.sum(simplified != cell_color_grid))

    grid_payload = {
        "design_id": design_id,
        "version": version,
        "rows": int(cell_color_grid.shape[0]),
        "cols": int(cell_color_grid.shape[1]),
        "cell_width_px": recovery.cell_w,
        "cell_height_px": recovery.cell_h,
        "legend": {str(k): v for k, v in label_names.items()},
        "matrix": cell_color_grid.tolist(),
    }
    simp_payload = {**grid_payload, "matrix": simplified.tolist(), "changed_cells": changed_cells}

    grid_path.write_text(json.dumps(grid_payload), encoding="utf-8")
    simp_path.write_text(json.dumps(simp_payload), encoding="utf-8")

    return DigitalGridElement(
        cell_width_px=recovery.cell_w,
        cell_height_px=recovery.cell_h,
        grid_rows=int(cell_color_grid.shape[0]),
        grid_cols=int(cell_color_grid.shape[1]),
        ambiguous_cell_ratio=recovery.ambiguous_ratio,
        ambiguous_sentinel=-1,
        grid_file_path=str(grid_path),
        grid_file_sha256=sha256_file(grid_path),
        row_color_runs_summary=row_summaries[:200],  # Batas ringkasan di JSON; lengkap di grid_path
        repeat_markers=repeat_markers,
        simplified_grid_file_path=str(simp_path),
        simplified_changed_cells=changed_cells,
        status=recovery.status,
        status_reason=recovery.status_reason,
    )


def run_extraction_pipeline(
    image_path: Path,
    design_id: str,
    ulos_type: UlosType,
    design_name: str,
    module_function: ModuleFunction,
    dataset_group: str = "B",
    module_params: dict[str, Any] | None = None,
    config_path: Path = Path("configs/params_v1.yaml"),
    output_root: Path = Path("data/outputs"),
    random_seed: int | None = None,
) -> tuple[FeatureProfile, Path]:
    """Jalankan pipeline ekstraksi lengkap RM1 dengan auto-versioning dan simpan Feature Profile JSON."""
    cfg = load_config(config_path)
    ext_params = cfg["extraction"]
    palette_path = Path(cfg["domain"]["palette_reference"]["file"])
    seed = int(random_seed if random_seed is not None else ext_params["random_seed"])

    insp = inspect_image_file(image_path, svg_scale=float(ext_params.get("svg_raster_scale", 1.0)))

    profiles_dir = output_root / "profiles"
    version, prev_profile_id = _next_profile_version(profiles_dir, design_id)
    activity_id = f"ACT-EXT-{design_id}-v{version}-{uuid.uuid4().hex[:8]}"
    profile_id = f"FP-{design_id}-v{version}"

    metadata = DesignMetadata(
        design_id=design_id,
        ulos_type=ulos_type,
        design_name=design_name,
        module_function=module_function,
        dataset_group=dataset_group,  # type: ignore[arg-type]
        source_file_path=str(image_path),
        source_file_sha256=insp.sha256,
        image_format=insp.image_format,  # type: ignore[arg-type]
        width_px=insp.width_px,
        height_px=insp.height_px,
        has_alpha=insp.has_alpha,
        compression_detected=insp.compression_detected,
        module_params=module_params or {},
    )

    # 1. Fitur struktural & pemulihan grid
    recovery = recover_cell_grid(insp, module_function, ext_params)
    struct_feats, artifact_ref = extract_structural_features(
        insp=insp,
        recovery=recovery,
        params=ext_params,
        design_id=design_id,
        activity_id=activity_id,
        artifacts_dir=output_root / "artifacts",
        version=version,
    )

    # 2. Fitur warna & palet kandidat
    color_res = extract_color_features(
        insp=insp,
        module_function=module_function,
        params=ext_params,
        palette_path=palette_path,
        random_seed=seed,
    )

    # 3. Lima kelompok elemen desain
    cell_color_grid = _build_cell_color_grid(recovery, color_res)
    id_orient = _detect_identity_orientation(insp, metadata, recovery)

    # Untuk pembagian lajur: gunakan cell_color_grid bila ada; jika pewarnaan non-grid, pakai label_map
    if cell_color_grid is not None:
        area_matrix = cell_color_grid
        area_status = recovery.status
    elif color_res.label_map is not None:
        area_matrix = color_res.label_map
        area_status = RecoverabilityStatus.APPROXIMATE
    else:
        area_matrix = None
        area_status = RecoverabilityStatus.NOT_RECOVERABLE

    fabric_area = _divide_fabric_area(area_matrix, area_status, ext_params)
    _enrich_palette_locations_and_roles(color_res, fabric_area, area_matrix)

    motif_detail = _extract_motif_details(
        cell_color_grid=cell_color_grid,
        fabric_area=fabric_area,
        artifact_ref=artifact_ref,
        grid_status=recovery.status,
        params=ext_params,
    )
    digital_grid = _save_digital_grid_element(
        cell_color_grid=cell_color_grid,
        recovery=recovery,
        color_res=color_res,
        design_id=design_id,
        grids_dir=output_root / "grids",
        version=version,
    )

    # 4. Relasi turunan antarfitur (Subbab 3.8.2): S1 = N_rangkaian * S2h / N_tidak_ragu
    relations: list[FeatureRelation] = []
    if (
        struct_feats.s1_density.status in (RecoverabilityStatus.EXACT, RecoverabilityStatus.APPROXIMATE)
        and struct_feats.s2h_horizontal_thickness.status in (RecoverabilityStatus.EXACT, RecoverabilityStatus.APPROXIMATE)
        and struct_feats.n_horizontal_runs is not None
        and struct_feats.n_non_ambiguous_cells
    ):
        derived_s1 = (
            struct_feats.n_horizontal_runs * float(struct_feats.s2h_horizontal_thickness.value)
        ) / struct_feats.n_non_ambiguous_cells
        diff = abs(float(struct_feats.s1_density.value) - derived_s1)
        relations.append(
            FeatureRelation(
                relation_id=f"REL-DER-{design_id}-v{version}-S2h-S1",
                source_feature="S2h",
                target_feature="S1",
                source_status=struct_feats.s2h_horizontal_thickness.status,
                target_status=struct_feats.s1_density.status,
                relation_type=FeatureRelationType.TURUNAN,
                value=round(diff, 8),
                method="derived_identity_diff_abs(S1 - N_runs_h * S2h / N_non_ambig)",
                generated_by_activity_id=activity_id,
            )
        )

    provenance = ExtractionProvenance(
        activity_id=activity_id,
        method_version=METHOD_VERSION,
        config_version=cfg["config_version"],
        parameters={k: v["value"] if isinstance(v, dict) and "value" in v else v for k, v in ext_params.items()},
        random_seed=seed,
        executed_at=datetime.now(timezone.utc),
        source_image_sha256=insp.sha256,
    )

    profile = FeatureProfile(
        profile_id=profile_id,
        version=version,
        previous_profile_id=prev_profile_id,
        design_metadata=metadata,
        provenance=provenance,
        structural_features=struct_feats,
        color_features=color_res.color_features,
        design_elements=DesignElements(
            identity_orientation=id_orient,
            palette=color_res.palette_element,
            fabric_area_division=fabric_area,
            motif_detail=motif_detail,
            digital_grid=digital_grid,
        ),
        feature_relations=relations,
    )

    profiles_dir.mkdir(parents=True, exist_ok=True)
    profile_path = profiles_dir / f"{design_id}_v{version}_profile.json"
    profile_path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
    return profile, profile_path