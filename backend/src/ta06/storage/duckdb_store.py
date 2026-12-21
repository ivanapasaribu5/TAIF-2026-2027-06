"""DuckDB storage layer implementing all TA06 tables without overwriting history."""

from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path
from typing import Any

import duckdb

from ta06.config import RuntimePaths, TA06Config, utc_now_iso
from ta06.profiles.schema import FeatureProfile


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS designs (
    design_id VARCHAR PRIMARY KEY,
    source_id VARCHAR,
    ulos_type VARCHAR,
    origin_function VARCHAR,
    dataset_group VARCHAR,
    subset VARCHAR,
    mode_param VARCHAR,
    variation VARCHAR,
    completeness_status VARCHAR,
    verification_status VARCHAR,
    created_at VARCHAR
);

CREATE TABLE IF NOT EXISTS images (
    image_id VARCHAR PRIMARY KEY,
    design_id VARCHAR,
    file_path VARCHAR,
    filename VARCHAR,
    sha256 VARCHAR,
    format VARCHAR,
    mode VARCHAR,
    width INTEGER,
    height INTEGER,
    has_alpha BOOLEAN,
    file_size_bytes BIGINT,
    is_valid BOOLEAN,
    validation_errors_json VARCHAR,
    created_at VARCHAR
);

CREATE TABLE IF NOT EXISTS parameters (
    config_id VARCHAR PRIMARY KEY,
    config_version VARCHAR,
    pipeline_version VARCHAR,
    config_hash VARCHAR,
    frozen BOOLEAN,
    params_json VARCHAR,
    notes VARCHAR,
    created_at VARCHAR
);

CREATE TABLE IF NOT EXISTS extraction_runs (
    run_id VARCHAR PRIMARY KEY,
    design_id VARCHAR,
    image_id VARCHAR,
    config_version VARCHAR,
    status VARCHAR,
    current_stage VARCHAR,
    progress_pct INTEGER,
    error_message VARCHAR,
    started_at VARCHAR,
    ended_at VARCHAR
);

CREATE TABLE IF NOT EXISTS feature_profiles (
    profile_id VARCHAR PRIMARY KEY,
    design_id VARCHAR,
    run_id VARCHAR,
    version INTEGER,
    schema_version VARCHAR,
    image_hash VARCHAR,
    ulos_type VARCHAR,
    origin_function VARCHAR,
    orientation VARCHAR,
    recoverability_status VARCHAR,
    status_reason VARCHAR,
    config_version VARCHAR,
    json_path VARCHAR,
    kg_valid BOOLEAN,
    profile_json VARCHAR,
    created_at VARCHAR
);

CREATE TABLE IF NOT EXISTS structural_features (
    id VARCHAR PRIMARY KEY,
    profile_id VARCHAR,
    design_id VARCHAR,
    code VARCHAR,
    name VARCHAR,
    value DOUBLE,
    formula VARCHAR,
    recoverability_status VARCHAR,
    details_json VARCHAR
);

CREATE TABLE IF NOT EXISTS color_features (
    id VARCHAR PRIMARY KEY,
    profile_id VARCHAR,
    design_id VARCHAR,
    code VARCHAR,
    name VARCHAR,
    value_json VARCHAR,
    formula VARCHAR,
    recoverability_status VARCHAR,
    details_json VARCHAR
);

CREATE TABLE IF NOT EXISTS palette (
    id VARCHAR PRIMARY KEY,
    profile_id VARCHAR,
    design_id VARCHAR,
    color_index INTEGER,
    hex VARCHAR,
    rgb_json VARCHAR,
    lab_json VARCHAR,
    area_ratio DOUBLE,
    cell_count INTEGER,
    role VARCHAR,
    delta_e00_to_dominant DOUBLE,
    candidates_json VARCHAR
);

CREATE TABLE IF NOT EXISTS bands (
    id VARCHAR PRIMARY KEY,
    profile_id VARCHAR,
    design_id VARCHAR,
    band_id VARCHAR,
    order_index INTEGER,
    row_start INTEGER,
    row_end INTEGER,
    height_rows INTEGER,
    pixel_bbox_json VARCHAR,
    mean_density DOUBLE,
    dominant_color_index INTEGER,
    recoverability_status VARCHAR
);

CREATE TABLE IF NOT EXISTS motifs (
    id VARCHAR PRIMARY KEY,
    profile_id VARCHAR,
    design_id VARCHAR,
    motif_id VARCHAR,
    group_id VARCHAR,
    band_id VARCHAR,
    grid_bbox_json VARCHAR,
    pixel_bbox_json VARCHAR,
    area_cells INTEGER,
    area_ratio DOUBLE,
    is_small_motif BOOLEAN,
    dominant_color_index INTEGER,
    similarity_to_group DOUBLE,
    recoverability_status VARCHAR
);

CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id VARCHAR PRIMARY KEY,
    profile_id VARCHAR,
    design_id VARCHAR,
    artifact_type VARCHAR,
    file_path VARCHAR,
    sha256 VARCHAR,
    created_at VARCHAR
);

CREATE TABLE IF NOT EXISTS sources (
    source_id VARCHAR PRIMARY KEY,
    title VARCHAR,
    source_type VARCHAR,
    locator VARCHAR,
    author VARCHAR,
    year VARCHAR,
    notes VARCHAR,
    created_at VARCHAR
);

CREATE TABLE IF NOT EXISTS claims (
    claim_id VARCHAR PRIMARY KEY,
    ulos_type VARCHAR,
    category VARCHAR,
    statement VARCHAR,
    source_id VARCHAR,
    page_or_line VARCHAR,
    quote VARCHAR,
    context VARCHAR,
    relation_type VARCHAR,
    related_claim_id VARCHAR,
    status VARCHAR,
    created_at VARCHAR,
    updated_at VARCHAR
);

CREATE TABLE IF NOT EXISTS claim_history (
    history_id VARCHAR PRIMARY KEY,
    claim_id VARCHAR,
    previous_status VARCHAR,
    new_status VARCHAR,
    reviewer VARCHAR,
    evidence_note VARCHAR,
    changed_at VARCHAR
);

CREATE TABLE IF NOT EXISTS design_reviews (
    review_id VARCHAR PRIMARY KEY,
    design_id VARCHAR,
    reviewer_name VARCHAR,
    reviewer_role VARCHAR,
    type_verdict VARCHAR,
    motif_verdict VARCHAR,
    color_verdict VARCHAR,
    notes VARCHAR,
    reviewed_at VARCHAR
);

CREATE TABLE IF NOT EXISTS evaluation_results (
    eval_id VARCHAR PRIMARY KEY,
    experiment_code VARCHAR,
    dataset_scope VARCHAR,
    status VARCHAR,
    passed BOOLEAN,
    target_json VARCHAR,
    actual_json VARCHAR,
    metrics_json VARCHAR,
    notes VARCHAR,
    executed_at VARCHAR
);

CREATE TABLE IF NOT EXISTS pattern_sheet_versions (
    sheet_id VARCHAR PRIMARY KEY,
    design_id VARCHAR,
    profile_id VARCHAR,
    version INTEGER,
    pdf_path VARCHAR,
    sha256 VARCHAR,
    claim_ids_json VARCHAR,
    sections_json VARCHAR,
    traceability_json VARCHAR,
    created_at VARCHAR
);
"""


class _PersistentConnProxy:
    """Thin proxy around a persistent DuckDB connection whose close() is a no-op."""

    def __init__(self, con: duckdb.DuckDBPyConnection) -> None:
        self._con = con

    def execute(self, *args: Any, **kwargs: Any):
        return self._con.execute(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._con, name)

    def close(self) -> None:
        # Kept open persistently by DuckDBStore; use DuckDBStore.close() on shutdown.
        pass


class DuckDBStore:
    """Thread-safe DuckDB repository for all TA06 research artifacts."""

    def __init__(self, db_path: Path | None = None) -> None:
        paths = RuntimePaths()
        paths.ensure_dirs()
        self.db_path = Path(db_path or paths.duckdb_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._con: duckdb.DuckDBPyConnection | None = duckdb.connect(str(self.db_path))
        self._init_schema()

    def _connect(self) -> _PersistentConnProxy:
        if self._con is None:
            self._con = duckdb.connect(str(self.db_path))
        return _PersistentConnProxy(self._con)

    def close(self) -> None:
        with self._lock:
            if self._con is not None:
                try:
                    self._con.close()
                finally:
                    self._con = None

    def _init_schema(self) -> None:
        with self._lock:
            con = self._connect()
            try:
                con.execute(SCHEMA_SQL)
            finally:
                con.close()

    def _fetchall_dicts(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        with self._lock:
            con = self._connect()
            try:
                cur = con.execute(sql, params or [])
                cols = [d[0] for d in cur.description]
                return [dict(zip(cols, row)) for row in cur.fetchall()]
            finally:
                con.close()

    def _execute(self, sql: str, params: list[Any] | None = None) -> None:
        with self._lock:
            con = self._connect()
            try:
                con.execute(sql, params or [])
            finally:
                con.close()

    # --- Parameters / Config ---
    def record_config(self, cfg: TA06Config) -> str:
        config_id = f"cfg-{cfg.config_version}-{cfg.config_hash()}"
        self._execute(
            """
            INSERT OR IGNORE INTO parameters
            (config_id, config_version, pipeline_version, config_hash, frozen, params_json, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                config_id,
                cfg.config_version,
                cfg.pipeline_version,
                cfg.config_hash(),
                cfg.frozen,
                json.dumps(cfg.model_dump(), ensure_ascii=False),
                cfg.notes,
                utc_now_iso(),
            ],
        )
        return config_id

    def list_config_history(self) -> list[dict[str, Any]]:
        rows = self._fetchall_dicts("SELECT * FROM parameters ORDER BY created_at DESC")
        for r in rows:
            r["params"] = json.loads(r.pop("params_json") or "{}")
        return rows

    # --- Designs & Images ---
    def upsert_design(
        self,
        design_id: str,
        source_id: str,
        ulos_type: str,
        origin_function: str,
        dataset_group: str = "unassigned",
        subset: str = "",
        mode_param: str | None = None,
        variation: str = "base",
        completeness_status: str = "belum_lengkap",
        verification_status: str = "belum_diperiksa",
    ) -> None:
        self._execute(
            """
            INSERT INTO designs
            (design_id, source_id, ulos_type, origin_function, dataset_group, subset, mode_param, variation, completeness_status, verification_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (design_id) DO UPDATE SET
                ulos_type = excluded.ulos_type,
                origin_function = excluded.origin_function,
                dataset_group = excluded.dataset_group,
                completeness_status = excluded.completeness_status
            """,
            [
                design_id,
                source_id,
                ulos_type,
                origin_function,
                dataset_group,
                subset,
                mode_param,
                variation,
                completeness_status,
                verification_status,
                utc_now_iso(),
            ],
        )

    def insert_image(self, design_id: str, meta_dict: dict[str, Any]) -> str:
        image_id = f"img-{uuid.uuid4().hex[:12]}"
        self._execute(
            """
            INSERT INTO images
            (image_id, design_id, file_path, filename, sha256, format, mode, width, height, has_alpha, file_size_bytes, is_valid, validation_errors_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                image_id,
                design_id,
                meta_dict["file_path"],
                meta_dict["filename"],
                meta_dict["sha256"],
                meta_dict["format"],
                meta_dict["mode"],
                meta_dict["width"],
                meta_dict["height"],
                meta_dict["has_alpha"],
                meta_dict["file_size_bytes"],
                meta_dict["is_valid"],
                json.dumps(meta_dict.get("validation_errors", []), ensure_ascii=False),
                utc_now_iso(),
            ],
        )
        return image_id

    def get_existing_image_hashes(self) -> set[str]:
        """Return SHA-256 hashes of all images that already have a completed Feature Profile."""
        rows = self._fetchall_dicts(
            "SELECT DISTINCT image_hash FROM feature_profiles WHERE image_hash IS NOT NULL AND image_hash != ''"
        )
        return {str(r["image_hash"]) for r in rows}

    def list_designs(
        self,
        search: str | None = None,
        ulos_type: str | None = None,
        origin_function: str | None = None,
        dataset_group: str | None = None,
        image_format: str | None = None,
        verification_status: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = """
        WITH latest_img AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY design_id ORDER BY created_at DESC) AS rn
            FROM images
        ),
        latest_prof AS (
            SELECT design_id, profile_id, recoverability_status, version, kg_valid, created_at AS extracted_at,
                   ROW_NUMBER() OVER (PARTITION BY design_id ORDER BY version DESC, created_at DESC) AS rn
            FROM feature_profiles
        )
        SELECT d.*,
               i.image_id, i.file_path, i.filename, i.sha256, i.format AS image_format,
               i.width, i.height, i.has_alpha, i.is_valid,
               p.profile_id AS latest_profile_id, p.recoverability_status, p.version AS profile_version,
               p.kg_valid, p.extracted_at
        FROM designs d
        LEFT JOIN latest_img i ON d.design_id = i.design_id AND i.rn = 1
        LEFT JOIN latest_prof p ON d.design_id = p.design_id AND p.rn = 1
        WHERE 1=1
        """
        params: list[Any] = []
        if search:
            sql += " AND (LOWER(d.design_id) LIKE ? OR LOWER(COALESCE(i.filename, '')) LIKE ? OR LOWER(COALESCE(d.ulos_type, '')) LIKE ?)"
            q = f"%{search.lower()}%"
            params.extend([q, q, q])
        if ulos_type:
            sql += " AND LOWER(d.ulos_type) = ?"
            params.append(ulos_type.lower())
        if origin_function:
            sql += " AND LOWER(d.origin_function) = ?"
            params.append(origin_function.lower())
        if dataset_group:
            sql += " AND d.dataset_group = ?"
            params.append(dataset_group)
        if image_format:
            sql += " AND UPPER(COALESCE(i.format, '')) = ?"
            params.append(image_format.upper())
        if verification_status:
            sql += " AND d.verification_status = ?"
            params.append(verification_status)
        sql += " ORDER BY d.created_at DESC"
        return self._fetchall_dicts(sql, params)

    # --- Extraction Runs ---
    def create_extraction_run(self, run_id: str, design_id: str, image_id: str, config_version: str) -> None:
        self._execute(
            """
            INSERT INTO extraction_runs
            (run_id, design_id, image_id, config_version, status, current_stage, progress_pct, error_message, started_at, ended_at)
            VALUES (?, ?, ?, ?, 'running', 'image_validation', 0, NULL, ?, NULL)
            """,
            [run_id, design_id, image_id, config_version, utc_now_iso()],
        )

    def update_extraction_run(
        self,
        run_id: str,
        status: str,
        current_stage: str,
        progress_pct: int,
        error_message: str | None = None,
        finished: bool = False,
    ) -> None:
        ended = utc_now_iso() if finished else None
        self._execute(
            """
            UPDATE extraction_runs
            SET status = ?, current_stage = ?, progress_pct = ?, error_message = ?,
                ended_at = COALESCE(?, ended_at)
            WHERE run_id = ?
            """,
            [status, current_stage, progress_pct, error_message, ended, run_id],
        )

    def list_extraction_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._fetchall_dicts(
            "SELECT * FROM extraction_runs ORDER BY started_at DESC LIMIT ?",
            [limit],
        )

    # --- Feature Profiles ---
    def next_profile_version(self, design_id: str) -> tuple[int, str | None]:
        rows = self._fetchall_dicts(
            "SELECT profile_id, version FROM feature_profiles WHERE design_id = ? ORDER BY version DESC LIMIT 1",
            [design_id],
        )
        if not rows:
            return 1, None
        return int(rows[0]["version"]) + 1, str(rows[0]["profile_id"])

    def save_feature_profile(self, profile: FeatureProfile, json_path: Path, kg_valid: bool = False) -> None:
        now = utc_now_iso()
        with self._lock:
            con = self._connect()
            try:
                con.execute(
                    """
                    INSERT INTO feature_profiles
                    (profile_id, design_id, run_id, version, schema_version, image_hash, ulos_type, origin_function, orientation,
                     recoverability_status, status_reason, config_version, json_path, kg_valid, profile_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        profile.profile_id,
                        profile.design_id,
                        profile.run_id,
                        profile.version,
                        profile.schema_version,
                        profile.image_hash,
                        profile.ulos_type,
                        profile.origin_function,
                        profile.orientation,
                        profile.recoverability_status,
                        profile.status_reason,
                        profile.configuration_version,
                        str(json_path),
                        kg_valid,
                        profile.model_dump_json(),
                        now,
                    ],
                )
                for code, item in profile.structural_features.items():
                    con.execute(
                        """
                        INSERT INTO structural_features
                        (id, profile_id, design_id, code, name, value, formula, recoverability_status, details_json)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            f"sf-{uuid.uuid4().hex[:12]}",
                            profile.profile_id,
                            profile.design_id,
                            code,
                            item.name,
                            float(item.value),
                            item.formula,
                            item.recoverability_status,
                            json.dumps(item.details, ensure_ascii=False),
                        ],
                    )
                for code, item in profile.color_features.items():
                    con.execute(
                        """
                        INSERT INTO color_features
                        (id, profile_id, design_id, code, name, value_json, formula, recoverability_status, details_json)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            f"cf-{uuid.uuid4().hex[:12]}",
                            profile.profile_id,
                            profile.design_id,
                            code,
                            item.name,
                            json.dumps(item.value, ensure_ascii=False),
                            item.formula,
                            item.recoverability_status,
                            json.dumps(item.details, ensure_ascii=False),
                        ],
                    )
                for c in profile.palette:
                    con.execute(
                        """
                        INSERT INTO palette
                        (id, profile_id, design_id, color_index, hex, rgb_json, lab_json, area_ratio, cell_count, role, delta_e00_to_dominant, candidates_json)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            f"pal-{uuid.uuid4().hex[:12]}",
                            profile.profile_id,
                            profile.design_id,
                            c.color_index,
                            c.hex,
                            json.dumps(list(c.rgb)),
                            json.dumps(list(c.lab)),
                            c.area_ratio,
                            c.cell_count,
                            c.role,
                            c.delta_e00_to_dominant,
                            json.dumps([cand.model_dump() for cand in c.digital_candidates], ensure_ascii=False),
                        ],
                    )
                for b in profile.textile_bands:
                    con.execute(
                        """
                        INSERT INTO bands
                        (id, profile_id, design_id, band_id, order_index, row_start, row_end, height_rows, pixel_bbox_json, mean_density, dominant_color_index, recoverability_status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            f"bnd-{uuid.uuid4().hex[:12]}",
                            profile.profile_id,
                            profile.design_id,
                            b.band_id,
                            b.order_index,
                            b.row_start,
                            b.row_end,
                            b.height_rows,
                            json.dumps(list(b.pixel_bbox)),
                            b.mean_density,
                            b.dominant_color_index,
                            b.recoverability_status,
                        ],
                    )
                # one batched insert: per-row execute is slow for fine grids with many motifs
                motif_rows = [
                        [
                            f"mtf-{uuid.uuid4().hex[:12]}",
                            profile.profile_id,
                            profile.design_id,
                            m.motif_id,
                            m.group_id,
                            m.band_id,
                            json.dumps(list(m.grid_bbox)),
                            json.dumps(list(m.pixel_bbox)),
                            m.area_cells,
                            m.area_ratio,
                            m.is_small_motif,
                            m.dominant_color_index,
                            m.similarity_to_group,
                            m.recoverability_status,
                        ]
                    for m in profile.motifs
                ]
                if motif_rows:
                    con.executemany(
                        """
                        INSERT INTO motifs
                        (id, profile_id, design_id, motif_id, group_id, band_id, grid_bbox_json, pixel_bbox_json, area_cells, area_ratio, is_small_motif, dominant_color_index, similarity_to_group, recoverability_status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        motif_rows,
                    )
                for art in profile.artifact_references:
                    con.execute(
                        """
                        INSERT OR IGNORE INTO artifacts
                        (artifact_id, profile_id, design_id, artifact_type, file_path, sha256, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            art.artifact_id,
                            profile.profile_id,
                            profile.design_id,
                            art.artifact_type,
                            art.file_path,
                            art.sha256,
                            art.created_at,
                        ],
                    )
            finally:
                con.close()

    def mark_profile_kg_valid(self, profile_id: str, valid: bool) -> None:
        self._execute(
            "UPDATE feature_profiles SET kg_valid = ? WHERE profile_id = ?",
            [valid, profile_id],
        )

    def get_feature_profile(self, profile_id: str) -> FeatureProfile | None:
        rows = self._fetchall_dicts(
            "SELECT profile_json FROM feature_profiles WHERE profile_id = ?",
            [profile_id],
        )
        if not rows:
            return None
        return FeatureProfile.model_validate_json(rows[0]["profile_json"])

    def get_latest_profile_for_design(self, design_id: str) -> FeatureProfile | None:
        rows = self._fetchall_dicts(
            "SELECT profile_json FROM feature_profiles WHERE design_id = ? ORDER BY version DESC, created_at DESC LIMIT 1",
            [design_id],
        )
        if not rows:
            return None
        return FeatureProfile.model_validate_json(rows[0]["profile_json"])

    def get_latest_profiles_raw_map(self) -> dict[str, dict[str, Any]]:
        """Batch-load all latest FeatureProfile JSON payloads in ONE SQL query (no Pydantic overhead)."""
        rows = self._fetchall_dicts(
            """
            SELECT fp.profile_id, fp.profile_json
            FROM feature_profiles fp
            INNER JOIN (
                SELECT design_id, MAX(version) AS max_ver
                FROM feature_profiles
                GROUP BY design_id
            ) latest ON fp.design_id = latest.design_id AND fp.version = latest.max_ver
            """
        )
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            try:
                out[r["profile_id"]] = json.loads(r["profile_json"])
            except Exception:
                continue
        return out

    def list_feature_profiles(self, design_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        if design_id:
            return self._fetchall_dicts(
                """
                SELECT profile_id, design_id, run_id, version, schema_version, image_hash, ulos_type,
                       origin_function, orientation, recoverability_status, status_reason,
                       config_version, json_path, kg_valid, created_at
                FROM feature_profiles
                WHERE design_id = ?
                ORDER BY version DESC, created_at DESC
                LIMIT ?
                """,
                [design_id, limit],
            )
        return self._fetchall_dicts(
            """
            SELECT profile_id, design_id, run_id, version, schema_version, image_hash, ulos_type,
                   origin_function, orientation, recoverability_status, status_reason,
                   config_version, json_path, kg_valid, created_at
            FROM feature_profiles
            ORDER BY created_at DESC
            LIMIT ?
            """,
            [limit],
        )

    # --- Cultural Claims & Sources ---
    def upsert_source(
        self,
        title: str,
        source_type: str,
        locator: str,
        author: str = "",
        year: str = "",
        notes: str = "",
        source_id: str | None = None,
    ) -> str:
        existing = self._fetchall_dicts(
            "SELECT source_id FROM sources WHERE title = ? AND locator = ? LIMIT 1",
            [title, locator],
        )
        if existing:
            return str(existing[0]["source_id"])
        sid = source_id or f"src-{uuid.uuid4().hex[:10]}"
        self._execute(
            """
            INSERT INTO sources (source_id, title, source_type, locator, author, year, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [sid, title, source_type, locator, author, year, notes, utc_now_iso()],
        )
        return sid

    def create_claim(
        self,
        ulos_type: str,
        category: str,
        statement: str,
        source_id: str,
        page_or_line: str | None,
        quote: str,
        context: str,
        relation_type: str = "mendukung",
        related_claim_id: str | None = None,
        status: str = "Tercatat",
        reviewer: str = "system_import",
        evidence_note: str = "Pencatatan awal klaim.",
    ) -> str:
        if status not in {"Tercatat", "Bersumber", "Terkonfirmasi"}:
            raise ValueError(f"Status klaim tidak valid: {status}")
        claim_id = f"clm-{uuid.uuid4().hex[:10]}"
        now = utc_now_iso()
        self._execute(
            """
            INSERT INTO claims
            (claim_id, ulos_type, category, statement, source_id, page_or_line, quote, context,
             relation_type, related_claim_id, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                claim_id,
                ulos_type,
                category,
                statement,
                source_id,
                page_or_line,
                quote,
                context,
                relation_type,
                related_claim_id,
                status,
                now,
                now,
            ],
        )
        self._execute(
            """
            INSERT INTO claim_history
            (history_id, claim_id, previous_status, new_status, reviewer, evidence_note, changed_at)
            VALUES (?, ?, NULL, ?, ?, ?, ?)
            """,
            [f"ch-{uuid.uuid4().hex[:10]}", claim_id, status, reviewer, evidence_note, now],
        )
        return claim_id

    def update_claim_status(
        self,
        claim_id: str,
        new_status: str,
        reviewer: str,
        evidence_note: str,
    ) -> bool:
        if new_status not in {"Tercatat", "Bersumber", "Terkonfirmasi"}:
            raise ValueError(f"Status klaim tidak valid: {new_status}")
        if not reviewer.strip() or not evidence_note.strip():
            raise ValueError("Perubahan status klaim wajib menyertakan identitas pemeriksa dan catatan bukti.")
        rows = self._fetchall_dicts("SELECT status FROM claims WHERE claim_id = ?", [claim_id])
        if not rows:
            return False
        prev_status = rows[0]["status"]
        now = utc_now_iso()
        self._execute(
            "UPDATE claims SET status = ?, updated_at = ? WHERE claim_id = ?",
            [new_status, now, claim_id],
        )
        self._execute(
            """
            INSERT INTO claim_history
            (history_id, claim_id, previous_status, new_status, reviewer, evidence_note, changed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [f"ch-{uuid.uuid4().hex[:10]}", claim_id, prev_status, new_status, reviewer, evidence_note, now],
        )
        return True

    def list_claims(self, ulos_type: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        sql = """
        SELECT c.*, s.title AS source_title, s.source_type, s.locator AS source_locator, s.author, s.year
        FROM claims c
        LEFT JOIN sources s ON c.source_id = s.source_id
        WHERE 1=1
        """
        params: list[Any] = []
        if ulos_type:
            sql += " AND LOWER(c.ulos_type) = ?"
            params.append(ulos_type.lower())
        if status:
            sql += " AND c.status = ?"
            params.append(status)
        sql += " ORDER BY c.updated_at DESC"
        rows = self._fetchall_dicts(sql, params)
        for r in rows:
            r["history"] = self._fetchall_dicts(
                "SELECT * FROM claim_history WHERE claim_id = ? ORDER BY changed_at DESC",
                [r["claim_id"]],
            )
        return rows

    def list_sources(self) -> list[dict[str, Any]]:
        return self._fetchall_dicts("SELECT * FROM sources ORDER BY created_at DESC")

    # --- Design Reviews (2-Weaver Verification) ---
    def add_design_review(
        self,
        design_id: str,
        reviewer_name: str,
        reviewer_role: str,
        type_verdict: str,
        motif_verdict: str,
        color_verdict: str,
        notes: str = "",
    ) -> str:
        allowed = {"sesuai", "tidak_sesuai", "tidak_yakin"}
        for v in (type_verdict, motif_verdict, color_verdict):
            if v not in allowed:
                raise ValueError(f"Verdict tidak valid: {v}. Harus salah satu dari {allowed}.")
        rid = f"rev-{uuid.uuid4().hex[:10]}"
        self._execute(
            """
            INSERT INTO design_reviews
            (review_id, design_id, reviewer_name, reviewer_role, type_verdict, motif_verdict, color_verdict, notes, reviewed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [rid, design_id, reviewer_name, reviewer_role, type_verdict, motif_verdict, color_verdict, notes, utc_now_iso()],
        )
        # Update verification status: requires 2 distinct reviewers both saying 'sesuai' for type_verdict
        revs = self._fetchall_dicts(
            "SELECT reviewer_name, type_verdict FROM design_reviews WHERE design_id = ?",
            [design_id],
        )
        approved_reviewers = {r["reviewer_name"] for r in revs if r["type_verdict"] == "sesuai"}
        rejected = any(r["type_verdict"] == "tidak_sesuai" for r in revs)
        if len(approved_reviewers) >= 2:
            new_v = "terverifikasi"
        elif rejected:
            new_v = "ditolak"
        else:
            new_v = "belum_diperiksa"
        self._execute("UPDATE designs SET verification_status = ? WHERE design_id = ?", [new_v, design_id])
        return rid

    def list_design_reviews(self, design_id: str) -> list[dict[str, Any]]:
        return self._fetchall_dicts(
            "SELECT * FROM design_reviews WHERE design_id = ? ORDER BY reviewed_at DESC",
            [design_id],
        )

    # --- Pattern Sheet Versions ---
    def save_pattern_sheet(
        self,
        design_id: str,
        profile_id: str,
        pdf_path: Path,
        sha256: str,
        claim_ids: list[str],
        sections: list[dict[str, Any]],
        traceability: dict[str, Any],
    ) -> dict[str, Any]:
        rows = self._fetchall_dicts(
            "SELECT COALESCE(MAX(version), 0) AS max_v FROM pattern_sheet_versions WHERE design_id = ?",
            [design_id],
        )
        version = int(rows[0]["max_v"]) + 1
        sheet_id = f"ps-{design_id}-v{version}-{uuid.uuid4().hex[:6]}"
        now = utc_now_iso()
        self._execute(
            """
            INSERT INTO pattern_sheet_versions
            (sheet_id, design_id, profile_id, version, pdf_path, sha256, claim_ids_json, sections_json, traceability_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                sheet_id,
                design_id,
                profile_id,
                version,
                str(pdf_path),
                sha256,
                json.dumps(claim_ids),
                json.dumps(sections, ensure_ascii=False),
                json.dumps(traceability, ensure_ascii=False),
                now,
            ],
        )
        return {
            "sheet_id": sheet_id,
            "design_id": design_id,
            "profile_id": profile_id,
            "version": version,
            "pdf_path": str(pdf_path),
            "sha256": sha256,
            "created_at": now,
        }

    def list_pattern_sheets(self, design_id: str | None = None) -> list[dict[str, Any]]:
        if design_id:
            rows = self._fetchall_dicts(
                "SELECT * FROM pattern_sheet_versions WHERE design_id = ? ORDER BY version DESC",
                [design_id],
            )
        else:
            rows = self._fetchall_dicts("SELECT * FROM pattern_sheet_versions ORDER BY created_at DESC")
        for r in rows:
            r["claim_ids"] = json.loads(r.pop("claim_ids_json") or "[]")
            r["sections"] = json.loads(r.pop("sections_json") or "[]")
            r["traceability"] = json.loads(r.pop("traceability_json") or "{}")
        return rows

    def delete_pattern_sheet(self, sheet_id: str) -> dict[str, Any] | None:
        """Delete a pattern sheet record from DuckDB and return its metadata (including pdf_path)."""
        rows = self._fetchall_dicts(
            "SELECT sheet_id, design_id, version, pdf_path FROM pattern_sheet_versions WHERE sheet_id = ?",
            [sheet_id],
        )
        if not rows:
            return None
        record = rows[0]
        self._execute("DELETE FROM pattern_sheet_versions WHERE sheet_id = ?", [sheet_id])
        return record

    # --- Evaluation Results (E1-E6) ---
    def save_evaluation_result(
        self,
        experiment_code: str,
        dataset_scope: str,
        status: str,
        passed: bool | None,
        target: dict[str, Any],
        actual: dict[str, Any],
        metrics: dict[str, Any],
        notes: str = "",
    ) -> str:
        eval_id = f"eval-{experiment_code}-{uuid.uuid4().hex[:8]}"
        self._execute(
            """
            INSERT INTO evaluation_results
            (eval_id, experiment_code, dataset_scope, status, passed, target_json, actual_json, metrics_json, notes, executed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                eval_id,
                experiment_code,
                dataset_scope,
                status,
                passed,
                json.dumps(target, ensure_ascii=False),
                json.dumps(actual, ensure_ascii=False),
                json.dumps(metrics, ensure_ascii=False),
                notes,
                utc_now_iso(),
            ],
        )
        return eval_id

    def list_evaluation_results(self, experiment_code: str | None = None) -> list[dict[str, Any]]:
        if experiment_code:
            rows = self._fetchall_dicts(
                "SELECT * FROM evaluation_results WHERE experiment_code = ? ORDER BY executed_at DESC",
                [experiment_code],
            )
        else:
            rows = self._fetchall_dicts("SELECT * FROM evaluation_results ORDER BY executed_at DESC")
        for r in rows:
            r["target"] = json.loads(r.pop("target_json") or "{}")
            r["actual"] = json.loads(r.pop("actual_json") or "{}")
            r["metrics"] = json.loads(r.pop("metrics_json") or "{}")
        return rows

    # --- Dashboard KPI Aggregation (100% real DB queries) ---
    def get_dashboard_summary(self) -> dict[str, Any]:
        with self._lock:
            con = self._connect()
            try:
                total_designs = con.execute("SELECT COUNT(*) FROM designs").fetchone()[0]
                processed_images = con.execute(
                    "SELECT COUNT(*) FROM extraction_runs WHERE status = 'completed'"
                ).fetchone()[0]
                total_profiles = con.execute("SELECT COUNT(*) FROM feature_profiles").fetchone()[0]
                exact_features = con.execute(
                    "SELECT COUNT(*) FROM structural_features WHERE recoverability_status = 'exact'"
                ).fetchone()[0] + con.execute(
                    "SELECT COUNT(*) FROM color_features WHERE recoverability_status = 'exact'"
                ).fetchone()[0]
                approx_features = con.execute(
                    "SELECT COUNT(*) FROM structural_features WHERE recoverability_status = 'approximate'"
                ).fetchone()[0] + con.execute(
                    "SELECT COUNT(*) FROM color_features WHERE recoverability_status = 'approximate'"
                ).fetchone()[0]
                not_rec_features = con.execute(
                    "SELECT COUNT(*) FROM structural_features WHERE recoverability_status = 'not_recoverable'"
                ).fetchone()[0] + con.execute(
                    "SELECT COUNT(*) FROM color_features WHERE recoverability_status = 'not_recoverable'"
                ).fetchone()[0]
                total_claims = con.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
                valid_graphs = con.execute("SELECT COUNT(*) FROM feature_profiles WHERE kg_valid = TRUE").fetchone()[0]
                total_pattern_sheets = con.execute("SELECT COUNT(*) FROM pattern_sheet_versions").fetchone()[0]

                ulos_dist = [
                    {"name": r[0] or "unknown", "count": r[1]}
                    for r in con.execute("SELECT ulos_type, COUNT(*) FROM designs GROUP BY ulos_type ORDER BY COUNT(*) DESC").fetchall()
                ]
                func_dist = [
                    {"name": r[0] or "unknown", "count": r[1]}
                    for r in con.execute("SELECT origin_function, COUNT(*) FROM designs GROUP BY origin_function ORDER BY COUNT(*) DESC").fetchall()
                ]
                rec_dist = [
                    {"name": r[0], "count": r[1]}
                    for r in con.execute("SELECT recoverability_status, COUNT(*) FROM feature_profiles GROUP BY recoverability_status").fetchall()
                ]
                # Lidi (grid rows) distribution per ulos_type from latest feature profiles
                lidi_buckets: dict[str, list[tuple[int, int]]] = {}
                prof_rows = con.execute(
                    """
                    SELECT fp.ulos_type, fp.profile_json
                    FROM feature_profiles fp
                    INNER JOIN (
                        SELECT design_id, MAX(version) AS max_ver
                        FROM feature_profiles
                        GROUP BY design_id
                    ) latest ON fp.design_id = latest.design_id AND fp.version = latest.max_ver
                    """
                ).fetchall()
                for ut, pjson in prof_rows:
                    try:
                        pdata = json.loads(pjson)
                        gr = pdata.get("grid_reference") or {}
                        rows_val = int(gr.get("rows") or 0)
                        cols_val = int(gr.get("cols") or 0)
                        if rows_val > 0:
                            lidi_buckets.setdefault(ut or "unknown", []).append((rows_val, cols_val))
                    except Exception:
                        continue
                lidi_summary = sorted(
                    [
                        {
                            "ulos_type": ut,
                            "count": len(vals),
                            "avg_lidi": round(sum(v[0] for v in vals) / len(vals), 1),
                            "min_lidi": min(v[0] for v in vals),
                            "max_lidi": max(v[0] for v in vals),
                            "avg_cols": round(sum(v[1] for v in vals) / len(vals), 1),
                        }
                        for ut, vals in lidi_buckets.items()
                    ],
                    key=lambda x: -x["count"],
                )
                # Latest E1-E6 status
                eval_status: dict[str, dict[str, Any]] = {}
                for code in ("E1", "E2", "E3", "E4", "E5", "E6"):
                    row = con.execute(
                        "SELECT status, passed, executed_at FROM evaluation_results WHERE experiment_code = ? ORDER BY executed_at DESC LIMIT 1",
                        [code],
                    ).fetchone()
                    if row:
                        eval_status[code] = {"status": row[0], "passed": row[1], "executed_at": row[2]}
                    else:
                        eval_status[code] = {"status": "Not Evaluated", "passed": None, "executed_at": None}

                # Warnings from real data
                warnings: list[str] = []
                incomplete = con.execute(
                    "SELECT COUNT(*) FROM designs WHERE completeness_status != 'lengkap'"
                ).fetchone()[0]
                if incomplete > 0:
                    warnings.append(f"{incomplete} desain memiliki metadata belum lengkap atau invalid.")
                unverified_claims = con.execute(
                    "SELECT COUNT(*) FROM claims WHERE status = 'Tercatat'"
                ).fetchone()[0]
                if unverified_claims > 0:
                    warnings.append(f"{unverified_claims} klaim budaya masih berstatus 'Tercatat' dan memerlukan pemeriksaan sumber.")
                if not_rec_features > 0:
                    warnings.append(f"{not_rec_features} fitur berstatus 'not_recoverable' — periksa kualitas citra sumber.")

                return {
                    "kpis": {
                        "total_designs": total_designs,
                        "processed_images": processed_images,
                        "total_profiles": total_profiles,
                        "exact_features": exact_features,
                        "approximate_features": approx_features,
                        "not_recoverable_features": not_rec_features,
                        "total_claims": total_claims,
                        "valid_graphs": valid_graphs,
                        "total_pattern_sheets": total_pattern_sheets,
                    },
                    "experiment_status": eval_status,
                    "distributions": {
                        "ulos_type": ulos_dist,
                        "origin_function": func_dist,
                        "recoverability": rec_dist,
                    },
                    "lidi_summary": lidi_summary,
                    "warnings": warnings,
                }
            finally:
                con.close()
