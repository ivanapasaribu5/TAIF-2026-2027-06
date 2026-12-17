"""Versioned configuration and workspace path management for TA06."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "extraction_v1.0.0.yaml"
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_OUTPUTS_DIR = PROJECT_ROOT / "outputs"
DEFAULT_ONTOLOGY_DIR = PROJECT_ROOT / "ontology"
DEFAULT_MODULLIDI_DIR = PROJECT_ROOT / "ModulLidi"
DEFAULT_ULOSPEDIA_DIR = PROJECT_ROOT / "ulospedia"


class ExtractionParams(BaseModel):
    cell_size_expected_px: int = Field(default=10, ge=2, le=100)
    cell_uniformity_threshold: float = Field(default=0.80, ge=0.0, le=1.0)
    grid_uniformity_threshold: float = Field(default=0.90, ge=0.0, le=1.0)
    uncertain_cell_ratio_max: float = Field(default=0.20, ge=0.0, le=1.0)
    repeat_similarity_threshold: float = Field(default=0.80, ge=0.0, le=1.0)
    small_motif_area_ratio: float = Field(default=0.005, ge=0.0, le=1.0)
    max_exact_color_groups: int = Field(default=16, ge=2, le=64)
    color_merge_delta_e00: float = Field(default=2.5, ge=0.0, le=50.0)
    accent_min_area_ratio: float = Field(default=0.02, ge=0.0, le=1.0)
    accent_min_delta_e00: float = Field(default=10.0, ge=0.0, le=100.0)
    palette_candidate_delta_e00: float = Field(default=5.0, ge=0.0, le=100.0)
    row_profile_change_threshold: float = Field(default=0.30, ge=0.0, le=1.0)
    min_band_height_rows: int = Field(default=2, ge=1, le=50)
    motif_similarity_threshold: float = Field(default=0.90, ge=0.0, le=1.0)
    alpha_foreground_threshold: int = Field(default=128, ge=1, le=255)
    white_bg_luminance_threshold: int = Field(default=240, ge=150, le=255)
    crop_to_foreground: bool = True


class RobustnessParams(BaseModel):
    resize_scales: list[float] = Field(default_factory=lambda: [0.5, 0.75, 1.5, 2.0])
    jpeg_qualities: list[int] = Field(default_factory=lambda: [95, 75, 50])
    delta_ft_resize_max: float = 0.02
    delta_ft_jpeg_max: float = 0.05
    not_recoverable_drop_max: float = 0.05
    band_motif_stability_min: float = 0.90


class EvaluationParams(BaseModel):
    bootstrap_iterations: int = Field(default=1000, ge=100, le=10000)
    confidence_level: float = Field(default=0.95, ge=0.5, le=0.999)
    min_samples_per_ulos_type: int = Field(default=10, ge=2)
    random_seed: int = 42


class TA06Config(BaseModel):
    config_version: str = "1.0.0"
    pipeline_version: str = "1.0.0"
    frozen: bool = False
    calibration_dataset: str = "Kelompok_A"
    notes: str = ""
    extraction: ExtractionParams = Field(default_factory=ExtractionParams)
    robustness: RobustnessParams = Field(default_factory=RobustnessParams)
    evaluation: EvaluationParams = Field(default_factory=EvaluationParams)

    def config_hash(self) -> str:
        payload = json.dumps(self.model_dump(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class RuntimePaths(BaseModel):
    project_root: Path = PROJECT_ROOT
    data_dir: Path = DEFAULT_DATA_DIR
    outputs_dir: Path = DEFAULT_OUTPUTS_DIR
    ontology_dir: Path = DEFAULT_ONTOLOGY_DIR
    modullidi_dir: Path = DEFAULT_MODULLIDI_DIR
    ulospedia_dir: Path = DEFAULT_ULOSPEDIA_DIR
    duckdb_path: Path = DEFAULT_OUTPUTS_DIR / "ta06.duckdb"
    oxigraph_dir: Path = DEFAULT_OUTPUTS_DIR / "oxigraph_store"
    profiles_dir: Path = DEFAULT_OUTPUTS_DIR / "profiles"
    artifacts_dir: Path = DEFAULT_OUTPUTS_DIR / "artifacts"
    pdfs_dir: Path = DEFAULT_OUTPUTS_DIR / "pattern_sheets"
    uploads_dir: Path = DEFAULT_OUTPUTS_DIR / "uploads"
    logs_dir: Path = DEFAULT_OUTPUTS_DIR / "logs"

    def ensure_dirs(self) -> None:
        for d in [
            self.outputs_dir,
            self.oxigraph_dir,
            self.profiles_dir,
            self.artifacts_dir,
            self.pdfs_dir,
            self.uploads_dir,
            self.logs_dir,
        ]:
            d.mkdir(parents=True, exist_ok=True)


def load_config(path: Path | None = None) -> TA06Config:
    cfg_path = path or DEFAULT_CONFIG_PATH
    if not cfg_path.exists():
        return TA06Config()
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    return TA06Config.model_validate(data)


def save_config(cfg: TA06Config, path: Path | None = None) -> Path:
    cfg_path = path or (PROJECT_ROOT / "configs" / f"extraction_v{cfg.config_version}.yaml")
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        yaml.safe_dump(cfg.model_dump(), sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return cfg_path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_env_file(env_path: Path | None = None) -> dict[str, str]:
    """Read key=value pairs from workspace .env file without extra dependencies."""
    p = env_path or (PROJECT_ROOT / ".env")
    values: dict[str, str] = {}
    if not p.exists():
        return values
    for raw_line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def get_admin_password(env_path: Path | None = None) -> str:
    """Return ADMIN_PASSWORD from .env (or environment variable)."""
    import os

    env_vals = load_env_file(env_path)
    return env_vals.get("ADMIN_PASSWORD") or os.environ.get("ADMIN_PASSWORD") or "admin06"


def validate_config_update(current: TA06Config, updates: dict[str, Any]) -> tuple[bool, list[str], TA06Config | None]:
    errors: list[str] = []
    if current.frozen and not updates.get("unfreeze_override", False):
        errors.append("Konfigurasi saat ini dibekukan (frozen=true) untuk evaluasi Kelompok B.")
        return False, errors, None
    merged = current.model_dump()
    for section in ("extraction", "robustness", "evaluation"):
        if section in updates and isinstance(updates[section], dict):
            merged[section].update(updates[section])
    for top_key in ("config_version", "notes", "frozen", "calibration_dataset"):
        if top_key in updates:
            merged[top_key] = updates[top_key]
    try:
        new_cfg = TA06Config.model_validate(merged)
    except Exception as exc:
        errors.append(str(exc))
        return False, errors, None
    if new_cfg.config_version == current.config_version and new_cfg.config_hash() != current.config_hash():
        errors.append("Perubahan parameter harus menaikkan config_version agar tercatat dan berversi.")
        return False, errors, None
    return True, [], new_cfg
