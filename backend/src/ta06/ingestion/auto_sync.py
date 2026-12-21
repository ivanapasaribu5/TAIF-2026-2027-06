"""Incremental SHA-256 auto-sync orchestrator & background worker for ModulLidi and Ulospedia."""

from __future__ import annotations

import logging
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from ta06.adapters.modullidi_adapter import ModulLidiAdapter
from ta06.config import RuntimePaths, TA06Config, utc_now_iso
from ta06.cultural_claims.service import CulturalClaimsService
from ta06.extraction.pipeline import run_extraction_pipeline
from ta06.ingestion.loader import compute_sha256
from ta06.knowledge_graph.oxigraph_store import OxigraphKGStore
from ta06.storage.duckdb_store import DuckDBStore

logger = logging.getLogger("ta06.auto_sync")


def _safe_stem(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-]+", "_", Path(name).stem).strip("_")[:32] or "img"


def preview_auto_sync(
    store: DuckDBStore,
    paths: RuntimePaths,
    include_user_images: bool = True,
    include_non_priority: bool = True,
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
    discovered = modullidi.discover_all_outputs(
        include_user_images=include_user_images,
        include_non_priority=include_non_priority,
    )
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
    limit_new: int = 0,
    include_live_ulospedia_api: bool = True,
    include_user_images: bool = True,
    include_non_priority: bool = True,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Execute SHA-256 incremental sync from ModulLidi and Ulospedia into DuckDB + Oxigraph.

    - Syncs Ulospedia static repo prose and attempts Ulospedia live REST API first.
    - Skips any image whose SHA-256 is already present in feature_profiles.
    - Deduplicates byte-identical files within the same sync run.
    - Extracts up to `limit_new` new images (0 = unlimited, all discovered images).
    """
    # 1. Sync Ulospedia first (fast, ensures cultural claims are ready immediately)
    repo_res = claims_svc.import_from_ulospedia_repo()
    api_res: dict[str, Any] = {"imported_count": 0, "kg_synced": 0, "warning": None}
    if include_live_ulospedia_api:
        api_res = claims_svc.import_from_ulospedia_api(max_pages=2)

    if progress_callback:
        progress_callback(
            {
                "phase": "ulospedia_synced",
                "ulospedia_repo_imported": repo_res.get("imported_count", 0),
                "ulospedia_api_imported": api_res.get("imported_count", 0),
                "ulospedia_api_warning": api_res.get("warning"),
            }
        )

    # 2. Discover & sync ModulLidi outputs
    modullidi = ModulLidiAdapter(paths.modullidi_dir)
    existing_hashes = store.get_existing_image_hashes()

    discovered = (
        modullidi.discover_all_outputs(
            include_user_images=include_user_images,
            include_non_priority=include_non_priority,
        )
        if modullidi.is_available()
        else []
    )
    seen_hashes: set[str] = set()

    skipped_existing = 0
    skipped_duplicate = 0
    extracted: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    pending_remaining = 0

    total_candidates = len(discovered)
    for idx, item in enumerate(discovered, start=1):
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

        if progress_callback:
            progress_callback(
                {
                    "phase": "extracting_modullidi",
                    "total_discovered": total_candidates,
                    "processed_index": idx,
                    "current_file": item["filename"],
                    "extracted_new": len(extracted),
                    "skipped_existing": skipped_existing,
                    "failed": len(errors),
                }
            )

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
                    "category": item.get("category", ""),
                    "profile_id": profile.profile_id,
                    "recoverability_status": profile.recoverability_status,
                    "shacl_conforms": shacl_res.conforms,
                    "kg_quads_added": quads,
                }
            )
        except Exception as exc:
            errors.append({"file": item["filename"], "error": str(exc)})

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


class BackgroundAutoSyncManager:
    """Runs automatic startup & periodic background synchronization without manual triggers."""

    def __init__(
        self,
        store: DuckDBStore,
        kg: OxigraphKGStore,
        claims_svc: CulturalClaimsService,
        get_config: Callable[[], TA06Config],
        paths: RuntimePaths,
        poll_interval_seconds: int = 120,
    ) -> None:
        self._store = store
        self._kg = kg
        self._claims_svc = claims_svc
        self._get_config = get_config
        self._paths = paths
        self._poll_interval = poll_interval_seconds
        self._run_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker_thread: threading.Thread | None = None
        self._state: dict[str, Any] = {
            "enabled": False,
            "state": "idle",
            "phase": "idle",
            "auto_poll_interval_seconds": poll_interval_seconds,
            "started_at": None,
            "finished_at": None,
            "total_discovered": 0,
            "processed_index": 0,
            "current_file": None,
            "extracted_new": 0,
            "skipped_existing": 0,
            "failed": 0,
            "ulospedia_repo_imported": 0,
            "ulospedia_api_imported": 0,
            "ulospedia_api_warning": None,
            "last_error": None,
            "runs_completed": 0,
            "last_summary": None,
        }

    def status(self) -> dict[str, Any]:
        with self._state_lock:
            return dict(self._state)

    def _update(self, updates: dict[str, Any]) -> None:
        with self._state_lock:
            self._state.update(updates)

    def run_once(
        self,
        limit_new: int = 0,
        include_live_ulospedia_api: bool = True,
        include_user_images: bool = True,
        include_non_priority: bool = True,
    ) -> dict[str, Any] | None:
        if not self._run_lock.acquire(blocking=False):
            return None
        try:
            self._update(
                {
                    "state": "running",
                    "phase": "starting",
                    "started_at": utc_now_iso(),
                    "last_error": None,
                    "current_file": None,
                }
            )
            res = run_incremental_auto_sync(
                store=self._store,
                kg=self._kg,
                claims_svc=self._claims_svc,
                config=self._get_config(),
                paths=self._paths,
                limit_new=limit_new,
                include_live_ulospedia_api=include_live_ulospedia_api,
                include_user_images=include_user_images,
                include_non_priority=include_non_priority,
                progress_callback=lambda upd: self._update(upd),
            )
            self._update(
                {
                    "state": "completed",
                    "phase": "completed",
                    "finished_at": utc_now_iso(),
                    "current_file": None,
                    "total_discovered": res["modullidi"]["total_discovered_unique"],
                    "extracted_new": res["modullidi"]["extracted_new"],
                    "skipped_existing": res["modullidi"]["skipped_existing_sha256"],
                    "failed": res["modullidi"]["failed"],
                    "ulospedia_repo_imported": res["ulospedia"]["repo_imported_new"],
                    "ulospedia_api_imported": res["ulospedia"]["api_imported_new"],
                    "ulospedia_api_warning": res["ulospedia"]["api_warning"],
                    "runs_completed": self._state["runs_completed"] + 1,
                    "last_summary": {
                        "modullidi_extracted": res["modullidi"]["extracted_new"],
                        "modullidi_skipped": res["modullidi"]["skipped_existing_sha256"],
                        "modullidi_total_unique": res["modullidi"]["total_discovered_unique"],
                        "modullidi_failed": res["modullidi"]["failed"],
                        "ulospedia_repo_new": res["ulospedia"]["repo_imported_new"],
                        "ulospedia_api_new": res["ulospedia"]["api_imported_new"],
                        "ulospedia_api_warning": res["ulospedia"]["api_warning"],
                    },
                }
            )
            logger.info(
                "Background auto-sync finished: extracted=%d skipped=%d failed=%d ulospedia_repo=%d",
                res["modullidi"]["extracted_new"],
                res["modullidi"]["skipped_existing_sha256"],
                res["modullidi"]["failed"],
                res["ulospedia"]["repo_imported_new"],
            )
            return res
        except Exception as exc:
            logger.exception("Background auto-sync error")
            self._update(
                {
                    "state": "error",
                    "phase": "error",
                    "finished_at": utc_now_iso(),
                    "last_error": str(exc),
                }
            )
            return None
        finally:
            self._run_lock.release()

    def trigger_background(
        self,
        limit_new: int = 0,
        include_live_ulospedia_api: bool = True,
        include_user_images: bool = True,
        include_non_priority: bool = True,
    ) -> dict[str, Any]:
        if self._run_lock.locked():
            return {"started": False, "message": "Sinkronisasi otomatis sedang berjalan.", "status": self.status()}
        t = threading.Thread(
            target=self.run_once,
            kwargs={
                "limit_new": limit_new,
                "include_live_ulospedia_api": include_live_ulospedia_api,
                "include_user_images": include_user_images,
                "include_non_priority": include_non_priority,
            },
            daemon=True,
            name="ta06-manual-bg-sync",
        )
        t.start()
        return {"started": True, "message": "Sinkronisasi penuh dimulai di latar belakang.", "status": self.status()}

    def start(self) -> None:
        if self._worker_thread and self._worker_thread.is_alive():
            return
        self._stop_event.clear()
        self._update({"enabled": True})

        def _loop() -> None:
            # Immediate automatic sync on startup
            self.run_once(
                limit_new=0,
                include_live_ulospedia_api=True,
                include_user_images=True,
                include_non_priority=True,
            )
            while not self._stop_event.wait(self._poll_interval):
                self.run_once(
                    limit_new=0,
                    include_live_ulospedia_api=False,
                    include_user_images=True,
                    include_non_priority=True,
                )

        self._worker_thread = threading.Thread(target=_loop, daemon=True, name="ta06-auto-sync-daemon")
        self._worker_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._update({"enabled": False})
