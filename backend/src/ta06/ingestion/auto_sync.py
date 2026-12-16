"""Incremental SHA-256 auto-sync orchestrator for ModulLidi and Ulospedia."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ta06.adapters.modullidi_adapter import ModulLidiAdapter
from ta06.config import RuntimePaths, TA06Config
from ta06.cultural_claims.service import CulturalClaimsService
from ta06.extraction.pipeline import run_extraction_pipeline
from ta06.ingestion.loader import compute_sha256
from ta06.knowledge_graph.oxigraph_store import OxigraphKGStore
from ta06.storage.duckdb_store import DuckDBStore


def _safe_stem(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-]+", "_", Path(name).stem).strip("_")[:32] or "img"


def preview_auto_sync(
    store: DuckDBStore,
    paths: RuntimePaths,
    include_user_images: bool = False,
) -> dict[str, Any]:
    """Fast dry-run preview of pending new vs already-synced ModulLidi files (by SHA-256)."""
    modullidi = ModulLidiAdapter(paths.modullidi_dir)
    if not modullidi.is_available():
        return {
            "modullidi_available": False,
            "total_discovered": 0,
            "already_synced": 0,
            "pending_new": 0,
        }

    existing_hashes = store.get_existing_image_hashes()
    discovered = modullidi.discover_all_outputs(include_user_images=include_user_images)
    seen_hashes: set[str] = set()
    already_synced = 0
    pending_new = 0

    for item in discovered:
        p = Path(item["path"])
        if not p.exists():
            continue
        sha = compute_sha256(p)
        if sha in seen_hashes:
            continue
        seen_hashes.add(sha)
        if sha in existing_hashes:
            already_synced += 1
        else:
            pending_new += 1

    return {
        "modullidi_available": True,
        "total_discovered": len(seen_hashes),
        "already_synced": already_synced,
        "pending_new": pending_new,
    }


def run_incremental_auto_sync(
    store: DuckDBStore,
    kg: OxigraphKGStore,
    claims_svc: CulturalClaimsService,
    config: TA06Config,
    paths: RuntimePaths,
    limit_new: int = 12,
    include_live_ulospedia_api: bool = True,
    include_user_images: bool = False,
) -> dict[str, Any]:
    """Execute SHA-256 incremental sync from ModulLidi and Ulospedia into DuckDB + Oxigraph.

    - Skips any image whose SHA-256 is already present in feature_profiles.
    - Deduplicates byte-identical files within the same sync run.
    - Extracts up to `limit_new` new images (0 = unlimited) so UI requests remain responsive.
    - Syncs Ulospedia static repo prose and optionally attempts Ulospedia live REST API.
    """
    modullidi = ModulLidiAdapter(paths.modullidi_dir)
    existing_hashes = store.get_existing_image_hashes()

    discovered = modullidi.discover_all_outputs(include_user_images=include_user_images) if modullidi.is_available() else []
    seen_hashes: set[str] = set()

    skipped_existing = 0
    skipped_duplicate = 0
    extracted: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    pending_remaining = 0

    for item in discovered:
        p = Path(item["path"])
        if not p.exists():
            continue
        sha = compute_sha256(p)
        if sha in seen_hashes:
            skipped_duplicate += 1
            continue
        seen_hashes.add(sha)

        if sha in existing_hashes:
            skipped_existing += 1
            continue

        if limit_new > 0 and len(extracted) >= limit_new:
            pending_remaining += 1
            continue

        did = f"{item['design_id_prefix']}-{_safe_stem(item['filename'])}-{sha[:6]}"
        try:
            profile = run_extraction_pipeline(
                image_path=p,
                design_id=did,
                ulos_type=item["ulos_type"],
                origin_function=item["origin_function"],
                dataset_group=item["dataset_group"],
                config=config,
                store=store,
                paths=paths,
            )
            shacl_res, quads = kg.ingest_feature_profile(profile)
            store.mark_profile_kg_valid(profile.profile_id, shacl_res.conforms)
            existing_hashes.add(sha)
            extracted.append(
                {
                    "design_id": did,
                    "ulos_type": item["ulos_type"],
                    "origin_function": item["origin_function"],
                    "profile_id": profile.profile_id,
                    "recoverability_status": profile.recoverability_status,
                    "shacl_conforms": shacl_res.conforms,
                    "kg_quads_added": quads,
                }
            )
        except Exception as exc:
            errors.append({"file": item["filename"], "error": str(exc)})

    # Sync Ulospedia (repo static prose + optional live API with graceful offline handling)
    repo_res = claims_svc.import_from_ulospedia_repo()
    api_res: dict[str, Any] = {"imported_count": 0, "kg_synced": 0, "warning": None}
    if include_live_ulospedia_api:
        api_res = claims_svc.import_from_ulospedia_api(max_pages=2)

    return {
        "modullidi": {
            "total_discovered_unique": len(seen_hashes),
            "skipped_existing_sha256": skipped_existing,
            "skipped_duplicate_bytes": skipped_duplicate,
            "extracted_new": len(extracted),
            "pending_remaining": pending_remaining,
            "failed": len(errors),
            "items": extracted,
            "errors": errors,
        },
        "ulospedia": {
            "repo_imported_new": repo_res.get("imported_count", 0),
            "repo_kg_synced": repo_res.get("kg_synced", 0),
            "api_imported_new": api_res.get("imported_count", 0),
            "api_kg_synced": api_res.get("kg_synced", 0),
            "api_warning": api_res.get("warning"),
        },
        "kg_stats": kg.stats(),
    }
