"""End-to-end 8-stage visual feature extraction pipeline orchestrator."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Callable

from ta06.adapters.modullidi_adapter import ModulLidiAdapter
from ta06.config import RuntimePaths, TA06Config, load_config, utc_now_iso
from ta06.extraction.background import separate_background
from ta06.extraction.grid_recovery import recover_grid
from ta06.extraction.zones import segment_fabric_zones
from ta06.features.color import compute_color_features
from ta06.features.design_elements import extract_design_elements, save_digital_grid_artifact
from ta06.features.lidi import extract_lidi
from ta06.features.structural import compute_structural_features
from ta06.ingestion.loader import compute_sha256, determine_completeness, validate_and_load_image
from ta06.profiles.schema import (
    ArtifactReference,
    FeatureProfile,
    GridReference,
    run_consistency_check,
)
from ta06.provenance.tracker import build_provenance_record
from ta06.storage.duckdb_store import DuckDBStore


ProgressCallback = Callable[[str, int], None]

STAGES = [
    ("image_validation", 12),
    ("background_separation", 25),
    ("grid_recovery", 40),
    ("structural_extraction", 55),
    ("color_extraction", 70),
    ("design_element_extraction", 82),
    ("feature_profile_generation", 92),
    ("provenance_recording", 100),
]


def run_extraction_pipeline(
    image_path: Path,
    design_id: str,
    ulos_type: str = "unknown",
    origin_function: str = "modul_lidi",
    dataset_group: str = "unassigned",
    source_id: str | None = None,
    config: TA06Config | None = None,
    store: DuckDBStore | None = None,
    paths: RuntimePaths | None = None,
    on_progress: ProgressCallback | None = None,
) -> FeatureProfile:
    """Execute all 8 stages of the TA06 extraction pipeline and persist results."""
    cfg = config or load_config()
    rt = paths or RuntimePaths()
    rt.ensure_dirs()
    db = store or DuckDBStore(rt.duckdb_path)
    db.record_config(cfg)

    started_at = utc_now_iso()
    run_id = f"run-{uuid.uuid4().hex[:12]}"
    src_id = source_id or f"imgsrc-{design_id}"

    def _emit(stage: str, pct: int) -> None:
        if on_progress:
            on_progress(stage, pct)

    # Stage 1: Image validation
    _emit("image_validation", 10)
    meta, rgba = validate_and_load_image(image_path)
    completeness = determine_completeness(meta.is_valid, ulos_type, origin_function, dataset_group)
    db.upsert_design(
        design_id=design_id,
        source_id=src_id,
        ulos_type=ulos_type,
        origin_function=origin_function,
        dataset_group=dataset_group,
        completeness_status=completeness,
    )
    image_id = db.insert_image(design_id, meta.model_dump())
    db.create_extraction_run(run_id, design_id, image_id, cfg.config_version)

    if not meta.is_valid or rgba is None:
        err = "; ".join(meta.validation_errors) or "Gambar tidak valid."
        db.update_extraction_run(run_id, "failed", "image_validation", 10, error_message=err, finished=True)
        raise ValueError(f"Validasi gambar gagal untuk {image_path}: {err}")

    try:
        # Stage 2: Background separation
        db.update_extraction_run(run_id, "running", "background_separation", 25)
        _emit("background_separation", 25)
        bg = separate_background(rgba, cfg.extraction)

        # Stage 3: Grid recovery
        db.update_extraction_run(run_id, "running", "grid_recovery", 40)
        _emit("grid_recovery", 40)
        grid = recover_grid(bg.cropped_rgba, bg.foreground_mask, cfg.extraction)

        # Stage 4: Structural extraction (S1-S5)
        db.update_extraction_run(run_id, "running", "structural_extraction", 55)
        _emit("structural_extraction", 55)
        structural = compute_structural_features(
            grid.grid_active, grid.grid_uncertain, grid.recoverability_status, cfg.extraction
        )

        # Stage 5: Color extraction (C1-C4, CIELAB + CIEDE2000)
        db.update_extraction_run(run_id, "running", "color_extraction", 70)
        _emit("color_extraction", 70)
        modullidi = ModulLidiAdapter(rt.modullidi_dir)
        ref_palette = modullidi.load_palette()
        color_res = compute_color_features(
            grid.grid_rgb, grid.grid_uncertain, grid.recoverability_status, cfg.extraction, ref_palette
        )

        # Stage 6: Design element extraction (bands, motifs, digital grid artifact)
        db.update_extraction_run(run_id, "running", "design_element_extraction", 82)
        _emit("design_element_extraction", 82)
        elements = extract_design_elements(
            grid.grid_active,
            grid.grid_uncertain,
            color_res.color_index_grid,
            bg.fabric_bbox,
            grid.cell_width,
            grid.cell_height,
            grid.recoverability_status,
            color_res.color_recoverability_status,
            cfg.extraction,
        )
        fabric_zones = segment_fabric_zones(bg.cropped_rgba, bg.fabric_bbox)
        lidi = extract_lidi(
            image_path,
            rgba,
            grid.grid_rgb,
            grid.grid_active,
            rt.data_dir / "raw" / "ditenun" / "manifest.csv",
            rt.modullidi_dir,
            grid.recoverability_status,
        )

        version, prev_profile_id = db.next_profile_version(design_id)
        profile_id = f"fp-{design_id}-v{version}-{uuid.uuid4().hex[:6]}"

        grid_artifact_path = rt.artifacts_dir / f"{profile_id}_digital_grid.json"
        save_digital_grid_artifact(
            artifact_path=grid_artifact_path,
            design_id=design_id,
            rows=grid.rows,
            cols=grid.cols,
            cell_w=grid.cell_width,
            cell_h=grid.cell_height,
            color_index_grid=color_res.color_index_grid,
            uncertain_grid=grid.grid_uncertain,
            palette=[c.model_dump() for c in color_res.palette],
        )

        # Stage 7: Feature Profile generation
        db.update_extraction_run(run_id, "running", "feature_profile_generation", 92)
        _emit("feature_profile_generation", 92)

        # Overall recoverability status = worst of grid & color
        status_rank = {"exact": 0, "approximate": 1, "not_recoverable": 2}
        overall_status = (
            grid.recoverability_status
            if status_rank[grid.recoverability_status] >= status_rank[color_res.color_recoverability_status]
            else color_res.color_recoverability_status
        )
        overall_reason = f"Grid: {grid.status_reason} Warna: {color_res.color_status_reason}"

        ended_at = utc_now_iso()
        prov = build_provenance_record(
            design_id=design_id,
            profile_id=profile_id,
            source_id=src_id,
            config=cfg,
            started_at=started_at,
            ended_at=ended_at,
            previous_profile_id=prev_profile_id,
        )

        art_ref = ArtifactReference(
            artifact_id=f"art-grid-{profile_id}",
            artifact_type="digital_grid_json",
            file_path=str(grid_artifact_path),
            sha256=compute_sha256(grid_artifact_path),
            created_at=ended_at,
        )

        grid_ref = GridReference(
            rows=grid.rows,
            cols=grid.cols,
            cell_width_px=grid.cell_width,
            cell_height_px=grid.cell_height,
            fabric_bbox=bg.fabric_bbox,
            background_mode=bg.background_mode,
            mean_cell_uniformity=round(grid.mean_cell_uniformity, 5),
            grid_uniformity_score=round(grid.grid_uniformity_score, 5),
            uncertain_cell_ratio=round(grid.uncertain_cell_ratio, 5),
            detection_method=grid.detection_method,
            recoverability_status=grid.recoverability_status,  # type: ignore[arg-type]
            status_reason=grid.status_reason,
            artifact_path=str(grid_artifact_path),
        )

        structural_map = {
            "S1": structural.S1,
            "S2": structural.S2,
            "S2h": structural.S2h,
            "S2v": structural.S2v,
            "S3": structural.S3,
            "S4": structural.S4,
            "S5": structural.S5,
        }
        color_map = {
            "C1": color_res.C1,
            "C2": color_res.C2,
            "C3": color_res.C3,
            "C4": color_res.C4,
        }

        profile_payload = {
            "profile_id": profile_id,
            "design_id": design_id,
            "source_id": src_id,
            "run_id": run_id,
            "version": version,
            "image_hash": meta.sha256,
            "image_metadata": meta,
            "origin_function": origin_function,
            "dataset_group": dataset_group,
            "ulos_type": ulos_type,
            "orientation": bg.orientation,
            "structural_features": structural_map,
            "row_activity_profile": structural.row_activity_profile,
            "color_features": color_map,
            "design_elements": {
                "motif_group_count": elements.motif_group_count,
                "band_count": len(elements.textile_bands),
                "motif_count": len(elements.motifs),
                "element_statuses": elements.element_statuses,
            },
            "textile_bands": elements.textile_bands,
            "motifs": elements.motifs,
            "fabric_zones": fabric_zones,
            "lidi": lidi,
            "palette": color_res.palette,
            "grid_reference": grid_ref,
            "recoverability_status": overall_status,
            "status_reason": overall_reason,
            "extraction_method": f"ta06_cv_pipeline_v{cfg.pipeline_version}:{grid.detection_method}",
            "configuration_version": cfg.config_version,
            "provenance": prov,
            "artifact_references": [art_ref],
        }
        consistency = run_consistency_check(profile_payload)
        profile_payload["consistency_check"] = consistency

        profile = FeatureProfile(**profile_payload)

        # Stage 8: Provenance recording & persistence
        profile_json_path = rt.profiles_dir / f"{profile_id}.json"
        profile_json_path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
        db.save_feature_profile(profile, profile_json_path, kg_valid=False)
        db.update_extraction_run(run_id, "completed", "provenance_recording", 100, finished=True)
        _emit("provenance_recording", 100)
        return profile
    except Exception as exc:
        db.update_extraction_run(run_id, "failed", "error", 0, error_message=str(exc), finished=True)
        raise
