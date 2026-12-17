"""Pydantic schema for TA06 Feature Profile JSON (Section 7)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from ta06.features.color import ColorFeatureItem, ExtractedColorGroup
from ta06.extraction.zones import FabricZone
from ta06.features.design_elements import MotifComponent, TextileBand
from ta06.features.lidi import LidiFeatures
from ta06.features.structural import StructuralFeatureItem
from ta06.ingestion.loader import ImageMetadata


RecoverabilityStatus = Literal["exact", "approximate", "not_recoverable", "not_applicable"]


class GridReference(BaseModel):
    rows: int
    cols: int
    cell_width_px: float
    cell_height_px: float
    fabric_bbox: tuple[int, int, int, int]
    background_mode: str
    mean_cell_uniformity: float
    grid_uniformity_score: float
    uncertain_cell_ratio: float
    detection_method: str
    recoverability_status: RecoverabilityStatus
    status_reason: str
    artifact_path: str


class ProvenanceRecord(BaseModel):
    activity_id: str
    entity_id: str
    source_entity_id: str
    agent_id: str
    pipeline_version: str
    config_version: str
    config_hash: str
    started_at: str
    ended_at: str
    was_derived_from: str
    was_revision_of: str | None = None
    parameters: dict[str, Any]


class ArtifactReference(BaseModel):
    artifact_id: str
    artifact_type: str
    file_path: str
    sha256: str
    created_at: str


class ConsistencyCheck(BaseModel):
    passed: bool
    checks: dict[str, bool]
    notes: list[str]


class FeatureProfile(BaseModel):
    schema_version: str = "1.0.0"
    profile_id: str
    design_id: str
    source_id: str
    run_id: str
    version: int = 1
    image_hash: str
    image_metadata: ImageMetadata
    origin_function: str
    dataset_group: str = "unassigned"
    ulos_type: str
    orientation: str
    structural_features: dict[str, StructuralFeatureItem]
    row_activity_profile: list[float]
    color_features: dict[str, ColorFeatureItem]
    design_elements: dict[str, Any]
    textile_bands: list[TextileBand]
    motifs: list[MotifComponent]
    fabric_zones: list[FabricZone] = Field(default_factory=list)
    lidi: LidiFeatures | None = None
    palette: list[ExtractedColorGroup]
    grid_reference: GridReference
    recoverability_status: RecoverabilityStatus
    status_reason: str
    extraction_method: str
    configuration_version: str
    provenance: ProvenanceRecord
    artifact_references: list[ArtifactReference] = Field(default_factory=list)
    consistency_check: ConsistencyCheck


def run_consistency_check(profile_data: dict[str, Any]) -> ConsistencyCheck:
    """Verify internal mathematical consistency of a Feature Profile."""
    checks: dict[str, bool] = {}
    notes: list[str] = []

    s1 = profile_data["structural_features"]["S1"].value
    checks["s1_in_unit_interval"] = 0.0 <= s1 <= 1.0
    if not checks["s1_in_unit_interval"]:
        notes.append(f"S1 di luar [0, 1]: {s1}")

    palette = profile_data["palette"]
    area_sum = sum(c.area_ratio for c in palette)
    checks["palette_area_sums_to_one"] = abs(area_sum - 1.0) <= 0.02 if palette else True
    if not checks["palette_area_sums_to_one"]:
        notes.append(f"Total proporsi warna != 1.0 ({area_sum:.4f})")

    bands = profile_data["textile_bands"]
    rows = profile_data["grid_reference"].rows
    band_rows = sum(b.height_rows for b in bands)
    checks["bands_cover_all_rows"] = (band_rows == rows) if rows > 0 else True
    if not checks["bands_cover_all_rows"]:
        notes.append(f"Jumlah baris lajur ({band_rows}) != baris grid ({rows})")

    checks["has_image_hash"] = len(profile_data["image_hash"]) == 64
    checks["has_provenance"] = bool(profile_data["provenance"].activity_id)

    return ConsistencyCheck(passed=all(checks.values()), checks=checks, notes=notes)
