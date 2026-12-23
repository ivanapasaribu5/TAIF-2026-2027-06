"""Penyimpanan analitik satu berkas DuckDB untuk Feature Profile berversi dan hasil eksperimen (Subbab 2.4.3)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb

from ulograph.domain.models import FeatureMeasurement, FeatureProfile


class DuckDBStore:
    def __init__(self, db_path: Path = Path("data/outputs/ulograph.duckdb")) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.con = duckdb.connect(str(self.db_path))
        self._init_schema()

    def close(self) -> None:
        self.con.close()

    def _init_schema(self) -> None:
        self.con.execute(
            """
            CREATE TABLE IF NOT EXISTS designs (
                design_id VARCHAR PRIMARY KEY,
                ulos_type VARCHAR,
                design_name VARCHAR,
                module_function VARCHAR,
                dataset_group VARCHAR,
                image_format VARCHAR,
                width_px INTEGER,
                height_px INTEGER,
                has_alpha BOOLEAN,
                compression_detected BOOLEAN,
                source_file_path VARCHAR,
                source_file_sha256 VARCHAR
            );

            CREATE TABLE IF NOT EXISTS extraction_runs (
                activity_id VARCHAR PRIMARY KEY,
                profile_id VARCHAR,
                design_id VARCHAR,
                version INTEGER,
                previous_profile_id VARCHAR,
                method_version VARCHAR,
                config_version VARCHAR,
                random_seed INTEGER,
                parameters_json VARCHAR,
                executed_at TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS feature_values (
                profile_id VARCHAR,
                design_id VARCHAR,
                feature_code VARCHAR,
                feature_group VARCHAR,
                numeric_value DOUBLE,
                text_value VARCHAR,
                unit VARCHAR,
                status VARCHAR,
                status_reason VARCHAR,
                PRIMARY KEY (profile_id, feature_code)
            );

            CREATE TABLE IF NOT EXISTS palette_colors (
                profile_id VARCHAR,
                design_id VARCHAR,
                color_index INTEGER,
                hex_code VARCHAR,
                area_ratio DOUBLE,
                roles_json VARCHAR,
                lajur_ids_json VARCHAR,
                top_palette_code VARCHAR,
                top_delta_e00 DOUBLE,
                has_close_match BOOLEAN,
                PRIMARY KEY (profile_id, color_index)
            );

            CREATE TABLE IF NOT EXISTS lajurs (
                profile_id VARCHAR,
                design_id VARCHAR,
                lajur_id VARCHAR,
                order_index INTEGER,
                row_start INTEGER,
                row_end INTEGER,
                height_rows INTEGER,
                kind VARCHAR,
                gap_from_previous_rows INTEGER,
                PRIMARY KEY (profile_id, lajur_id)
            );

            CREATE TABLE IF NOT EXISTS motifs (
                profile_id VARCHAR,
                design_id VARCHAR,
                motif_group_id VARCHAR,
                lajur_id VARCHAR,
                occurrence_count INTEGER,
                relative_size_in_lajur DOUBLE,
                geometric_shape_desc VARCHAR,
                orientation VARCHAR,
                repeat_unit_cols INTEGER,
                repeat_distance_cols INTEGER,
                symmetric_horizontal BOOLEAN,
                symmetric_vertical BOOLEAN,
                is_main_motif_candidate BOOLEAN,
                is_distinct_non_repeating BOOLEAN,
                PRIMARY KEY (profile_id, motif_group_id)
            );

            CREATE TABLE IF NOT EXISTS robustness_results (
                run_id VARCHAR,
                design_id VARCHAR,
                dataset_group VARCHAR,
                module_function VARCHAR,
                transform_name VARCHAR,
                feature_code VARCHAR,
                orig_value DOUBLE,
                trans_value DOUBLE,
                delta_f DOUBLE,
                orig_status VARCHAR,
                trans_status VARCHAR,
                dropped_to_not_recoverable BOOLEAN,
                lajur_count_same BOOLEAN,
                motif_count_same BOOLEAN
            );
            """
        )
        # Migrasi aman bila membuka berkas .duckdb versi lama yang belum punya kolom versi
        self.con.execute("ALTER TABLE extraction_runs ADD COLUMN IF NOT EXISTS version INTEGER")
        self.con.execute(
            "ALTER TABLE extraction_runs ADD COLUMN IF NOT EXISTS previous_profile_id VARCHAR"
        )

    def upsert_profile(self, profile: FeatureProfile) -> None:
        dm = profile.design_metadata
        prov = profile.provenance
        pid = profile.profile_id
        did = dm.design_id

        # 1. designs
        self.con.execute("DELETE FROM designs WHERE design_id = ?", [did])
        self.con.execute(
            "INSERT INTO designs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                did,
                dm.ulos_type.value,
                dm.design_name,
                dm.module_function.value,
                dm.dataset_group,
                dm.image_format,
                dm.width_px,
                dm.height_px,
                dm.has_alpha,
                dm.compression_detected,
                dm.source_file_path,
                dm.source_file_sha256,
            ],
        )

        # 2. extraction_runs (berversi: v1, v2, ...)
        self.con.execute("DELETE FROM extraction_runs WHERE profile_id = ?", [pid])
        self.con.execute(
            """
            INSERT INTO extraction_runs (
                activity_id, profile_id, design_id, version, previous_profile_id,
                method_version, config_version, random_seed, parameters_json, executed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                prov.activity_id,
                pid,
                did,
                profile.version,
                profile.previous_profile_id,
                prov.method_version,
                prov.config_version,
                prov.random_seed,
                json.dumps(prov.parameters),
                prov.executed_at.replace(tzinfo=None),
            ],
        )

        # 3. feature_values (10 struktural + 5 warna = 15 baris per profil)
        self.con.execute("DELETE FROM feature_values WHERE profile_id = ?", [pid])
        sf = profile.structural_features
        cf = profile.color_features
        measurements: list[tuple[str, FeatureMeasurement]] = [
            ("structural", sf.s1_density),
            ("structural", sf.s2h_horizontal_thickness),
            ("structural", sf.s2v_vertical_thickness),
            ("structural", sf.s3h_horizontal_periodicity),
            ("structural", sf.s3v_vertical_periodicity),
            ("structural", sf.s4_component_count),
            ("structural", sf.s4_small_motif_ratio),
            ("structural", sf.s4_shape_diversity),
            ("structural", sf.s5_unique_row_ratio),
            ("structural", sf.s5_mean_hamming_distance),
            ("color", cf.c1_color_distribution),
            ("color", cf.c2_dominant_color),
            ("color", cf.c3_accent_colors),
            ("color", cf.c4_max_contrast_delta_e00),
            ("color", cf.c4_weighted_mean_contrast_delta_e00),
        ]
        for grp, fm in measurements:
            num_val = float(fm.value) if isinstance(fm.value, (int, float)) else None
            txt_val = (
                None
                if num_val is not None or fm.value is None
                else json.dumps(fm.value, ensure_ascii=False)
            )
            self.con.execute(
                "INSERT INTO feature_values VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [pid, did, fm.code, grp, num_val, txt_val, fm.unit, fm.status.value, fm.status_reason],
            )

        # 4. palette_colors
        self.con.execute("DELETE FROM palette_colors WHERE profile_id = ?", [pid])
        for sw in profile.design_elements.palette.colors:
            top = sw.nearest_candidates[0] if sw.nearest_candidates else None
            self.con.execute(
                "INSERT INTO palette_colors VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    pid,
                    did,
                    sw.color_index,
                    sw.hex_code,
                    sw.area_ratio,
                    json.dumps([r.value for r in sw.roles]),
                    json.dumps(sw.lajur_ids),
                    top.palette_code if top else None,
                    top.delta_e00 if top else None,
                    sw.has_close_palette_match,
                ],
            )

        # 5. lajurs
        self.con.execute("DELETE FROM lajurs WHERE profile_id = ?", [pid])
        for lj in profile.design_elements.fabric_area_division.lajurs:
            self.con.execute(
                "INSERT INTO lajurs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    pid,
                    did,
                    lj.lajur_id,
                    lj.order_index,
                    lj.row_start,
                    lj.row_end,
                    lj.height_rows,
                    lj.kind.value,
                    lj.gap_from_previous_rows,
                ],
            )

        # 6. motifs
        self.con.execute("DELETE FROM motifs WHERE profile_id = ?", [pid])
        for mt in profile.design_elements.motif_detail.motif_groups:
            self.con.execute(
                "INSERT INTO motifs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    pid,
                    did,
                    mt.motif_group_id,
                    mt.lajur_id,
                    mt.occurrence_count,
                    mt.relative_size_in_lajur,
                    mt.geometric_shape_desc,
                    mt.orientation,
                    mt.repeat_unit_cols,
                    mt.repeat_distance_cols,
                    mt.symmetric_horizontal,
                    mt.symmetric_vertical,
                    mt.is_main_motif_candidate,
                    mt.is_distinct_non_repeating,
                ],
            )

    def delete_design(self, design_id: str) -> int:
        """Hapus seluruh baris milik satu design_id di semua tabel DuckDB (untuk timpa/hapus versi)."""
        total_deleted = 0
        for tbl in (
            "designs",
            "extraction_runs",
            "feature_values",
            "palette_colors",
            "lajurs",
            "motifs",
            "robustness_results",
        ):
            cnt = int(self.con.execute(f"SELECT COUNT(*) FROM {tbl} WHERE design_id = ?", [design_id]).fetchone()[0])
            if cnt > 0:
                self.con.execute(f"DELETE FROM {tbl} WHERE design_id = ?", [design_id])
                total_deleted += cnt
        return total_deleted

    def insert_robustness_rows(self, rows: list[tuple[Any, ...]]) -> None:
        if not rows:
            return
        self.con.executemany(
            "INSERT INTO robustness_results VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )