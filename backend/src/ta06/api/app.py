"""FastAPI application connecting TA06 Research Workspace frontend to real Python backend."""

from __future__ import annotations

from contextlib import asynccontextmanager
import json
import logging
import os
import secrets
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from ta06 import __version__
from ta06.adapters.modullidi_adapter import ModulLidiAdapter
from ta06.adapters.ulospedia_adapter import UlospediaAdapter
from ta06.config import (
    RuntimePaths,
    get_admin_password,
    load_config,
    save_config,
    utc_now_iso,
    validate_config_update,
)
from ta06.cultural_claims.service import CulturalClaimsService
from ta06.evaluation.experiments import EvaluationRunner
from ta06.extraction.pipeline import run_extraction_pipeline
from ta06.features.color_naming import name_from_hex, name_from_lab
from ta06.ingestion.auto_sync import (
    BackgroundAutoSyncManager,
    preview_auto_sync,
    run_incremental_auto_sync,
)
from ta06.knowledge_graph.competency_queries import COMPETENCY_QUERIES, list_competency_queries
from ta06.knowledge_graph.oxigraph_store import OxigraphKGStore
from ta06.pattern_sheet.generator import generate_pattern_sheet_pdf
from ta06.storage.duckdb_store import DuckDBStore
from ta06.weaver_guide.analysis import GuideParams
from ta06.weaver_guide.service import generate_weaver_guide_pdf


# --- Request Models ---
class SparqlQueryRequest(BaseModel):
    sparql: str = Field(..., min_length=10)


class CreateClaimRequest(BaseModel):
    ulos_type: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    statement: str = Field(..., min_length=5)
    source_title: str = Field(..., min_length=2)
    source_type: str = Field(default="literatur_akademik")
    source_locator: str = Field(..., min_length=2)
    page_or_line: str | None = None
    quote: str = Field(..., min_length=2)
    context: str = Field(default="")
    relation_type: str = Field(default="mendukung")
    related_claim_id: str | None = None
    author: str = ""
    year: str = ""
    reviewer: str = Field(default="peneliti")


class TransitionClaimRequest(BaseModel):
    new_status: str = Field(..., pattern="^(Tercatat|Bersumber|Terkonfirmasi)$")
    reviewer: str = Field(..., min_length=2)
    evidence_note: str = Field(..., min_length=5)


class DesignReviewRequest(BaseModel):
    reviewer_name: str = Field(..., min_length=2)
    reviewer_role: str = Field(default="penenun")
    type_verdict: str = Field(..., pattern="^(sesuai|tidak_sesuai|tidak_yakin)$")
    motif_verdict: str = Field(..., pattern="^(sesuai|tidak_sesuai|tidak_yakin)$")
    color_verdict: str = Field(..., pattern="^(sesuai|tidak_sesuai|tidak_yakin)$")
    notes: str = ""


class PatternSheetRequest(BaseModel):
    design_id: str
    physical_params: dict[str, Any] | None = None


class ConfigUpdateRequest(BaseModel):
    updates: dict[str, Any]
    dry_run: bool = False


class ImportModulLidiBatchRequest(BaseModel):
    ulos_types: list[str] = Field(default_factory=lambda: ["Harungguan", "Sadum", "Puca"])
    limit_per_type: int = Field(default=3, ge=1, le=50)
    dataset_group: str = Field(default="A")


class AutoSyncRequest(BaseModel):
    limit_new: int = Field(default=0, ge=0, le=2000)
    include_live_ulospedia_api: bool = True
    include_user_images: bool = True
    include_non_priority: bool = True
    background: bool = False


class AdminLoginRequest(BaseModel):
    password: str = Field(..., min_length=1)


def _enrich_profile_color_names(profile_dict: dict[str, Any] | None) -> dict[str, Any] | None:
    """Ensure every palette color and digital candidate carries a dynamically computed CIELAB color_name."""
    if not profile_dict:
        return profile_dict
    for grp in profile_dict.get("palette") or []:
        if not grp.get("color_name"):
            lab = grp.get("lab")
            grp["color_name"] = name_from_lab(lab) if lab else name_from_hex(grp.get("hex", ""))
        for cand in grp.get("digital_candidates") or []:
            if not cand.get("color_name"):
                cand["color_name"] = name_from_hex(cand.get("hex", ""))
    return profile_dict


def create_app(
    paths: RuntimePaths | None = None,
    enable_background_sync: bool | None = None,
) -> FastAPI:
    rt = paths or RuntimePaths()
    rt.ensure_dirs()

    # File + console logging
    log_file = rt.logs_dir / "ta06_api.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler()],
    )
    logger = logging.getLogger("ta06.api")

    store = DuckDBStore(rt.duckdb_path)
    kg = OxigraphKGStore(rt.oxigraph_dir)
    claims_svc = CulturalClaimsService(store, kg, rt.ulospedia_dir)
    modullidi = ModulLidiAdapter(rt.modullidi_dir)
    ulospedia = UlospediaAdapter(rt.ulospedia_dir)
    state: dict[str, Any] = {
        "config": load_config(),
        "showcase_cache": None,  # (timestamp, sync_runs, payload)
        "dashboard_cache": None,  # (timestamp, sync_runs, payload)
    }

    def _invalidate_caches() -> None:
        state["showcase_cache"] = None
        state["dashboard_cache"] = None

    store.record_config(state["config"])
    active_sessions: set[str] = set()

    sync_manager = BackgroundAutoSyncManager(
        store=store,
        kg=kg,
        claims_svc=claims_svc,
        get_config=lambda: state["config"],
        paths=rt,
        poll_interval_seconds=120,
    )
    auto_sync_enabled = (
        enable_background_sync
        if enable_background_sync is not None
        else not bool(os.environ.get("PYTEST_CURRENT_TEST"))
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if auto_sync_enabled:
            logger.info("Starting automatic background synchronization for ModulLidi & Ulospedia")
            sync_manager.start()
        try:
            yield
        finally:
            sync_manager.stop()
            store.close()

    app = FastAPI(
        title="TA06 Research Workspace API",
        description="Visual Feature Extraction & Cultural Knowledge Graph for DiTenun",
        version=__version__,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ------------------------------------------------------------------
    # 0. Admin Authentication & Public Showcase (1-to-1 ModulLidi + Ulospedia)
    # ------------------------------------------------------------------
    @app.post("/api/auth/login")
    def admin_login(req: AdminLoginRequest) -> dict[str, Any]:
        expected = get_admin_password()
        if not secrets.compare_digest(req.password, expected):
            raise HTTPException(status_code=401, detail="Password admin salah.")
        token = secrets.token_urlsafe(32)
        active_sessions.add(token)
        return {"authenticated": True, "token": token, "role": "admin"}

    @app.get("/api/auth/me")
    def admin_me(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        token = (authorization or "").replace("Bearer ", "").strip()
        if not token or token not in active_sessions:
            return {"authenticated": False}
        return {"authenticated": True, "role": "admin"}

    @app.post("/api/auth/logout")
    def admin_logout(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        token = (authorization or "").replace("Bearer ", "").strip()
        active_sessions.discard(token)
        return {"authenticated": False}

    def _build_showcase_base() -> dict[str, Any]:
        """Build full showcase dataset using a single batch SQL query (no N+1 DuckDB/Pydantic overhead)."""
        sync_st = sync_manager.status()
        sync_sig = (sync_st.get("runs_completed", 0), sync_st.get("extracted_new", 0), sync_st.get("state"))
        now = time.monotonic()
        cached = state.get("showcase_cache")
        if cached is not None:
            ts, prev_sig, payload = cached
            if (now - ts) < 30.0 and prev_sig == sync_sig:
                return payload

        designs = store.list_designs()
        extracted_designs = [d for d in designs if d.get("latest_profile_id")]
        profiles_map = store.get_latest_profiles_raw_map()
        all_claims = store.list_claims()
        all_sheets = store.list_pattern_sheets()
        latest_sheet_by_design: dict[str, dict[str, Any]] = {}
        for sh in all_sheets:
            if sh["design_id"] not in latest_sheet_by_design:
                latest_sheet_by_design[sh["design_id"]] = sh

        # Rank claims by verification level (Terkonfirmasi > Bersumber > Tercatat)
        status_rank = {"Terkonfirmasi": 0, "Bersumber": 1, "Tercatat": 2}
        sorted_claims = sorted(
            all_claims,
            key=lambda c: (status_rank.get(c.get("status", "Tercatat"), 3), c.get("claim_id", "")),
        )

        # Group claims by normalized ulos_type
        claims_by_type: dict[str, list[dict[str, Any]]] = {}
        general_claims: list[dict[str, Any]] = []
        for c in sorted_claims:
            ut_key = (c.get("ulos_type") or "").strip().lower()
            if ut_key in {"umum (ulos batak)", "umum", ""}:
                general_claims.append(c)
            else:
                claims_by_type.setdefault(ut_key, []).append(c)

        type_cursor: dict[str, int] = {}
        general_cursor = 0
        ml_meta = modullidi.full_metadata(include_mysql=False)
        char_map = {c["name"].lower(): c for c in ml_meta["characteristics"]}
        items: list[dict[str, Any]] = []

        for d in extracted_designs:
            prof = profiles_map.get(d["latest_profile_id"])
            if not prof:
                continue
            ut_key = (d.get("ulos_type") or "").strip().lower()
            paired_claim = None
            pair_match_type = "none"

            if ut_key in claims_by_type and claims_by_type[ut_key]:
                pool = claims_by_type[ut_key]
                idx = type_cursor.get(ut_key, 0) % len(pool)
                type_cursor[ut_key] = idx + 1
                c = pool[idx]
                pair_match_type = "exact_ulos_type"
                paired_claim = {
                    "claim_id": c["claim_id"],
                    "ulos_type": c["ulos_type"],
                    "category": c["category"],
                    "statement": c["statement"],
                    "status": c["status"],
                    "source_title": c.get("source_title"),
                    "source_type": c.get("source_type"),
                    "source_locator": c.get("source_locator"),
                    "page_or_line": c.get("page_or_line"),
                    "quote": c.get("quote"),
                }
            elif general_claims:
                c = general_claims[general_cursor % len(general_claims)]
                general_cursor += 1
                pair_match_type = "general_ulospedia_context"
                paired_claim = {
                    "claim_id": c["claim_id"],
                    "ulos_type": c["ulos_type"],
                    "category": c["category"],
                    "statement": c["statement"],
                    "status": c["status"],
                    "source_title": c.get("source_title"),
                    "source_type": c.get("source_type"),
                    "source_locator": c.get("source_locator"),
                    "page_or_line": c.get("page_or_line"),
                    "quote": c.get("quote"),
                }

            sheet = latest_sheet_by_design.get(d["design_id"])
            matched_char = char_map.get(ut_key)
            img_meta = prof.get("image_metadata") or {}
            gr = prof.get("grid_reference") or {}
            sf = prof.get("structural_features") or {}
            cf = prof.get("color_features") or {}
            pal_list = []
            for p in (prof.get("palette") or [])[:6]:
                cands = p.get("digital_candidates") or []
                top_c = cands[0] if cands else None
                lab = p.get("lab")
                pal_list.append(
                    {
                        "hex": p.get("hex"),
                        "color_name": p.get("color_name") or (name_from_lab(lab) if lab else name_from_hex(p.get("hex", ""))),
                        "role": p.get("role"),
                        "area_ratio": p.get("area_ratio", 0.0),
                        "top_candidate": top_c.get("code") if top_c else None,
                        "top_candidate_hex": top_c.get("hex") if top_c else None,
                        "top_candidate_name": (
                            (top_c.get("color_name") or name_from_hex(top_c.get("hex", ""))) if top_c else None
                        ),
                        "top_candidate_delta_e00": top_c.get("delta_e00") if top_c else None,
                    }
                )

            items.append(
                {
                    "design_id": d["design_id"],
                    "profile_id": prof.get("profile_id"),
                    "ulos_type": prof.get("ulos_type"),
                    "origin_function": prof.get("origin_function"),
                    "dataset_group": prof.get("dataset_group"),
                    "orientation": prof.get("orientation"),
                    "recoverability_status": prof.get("recoverability_status"),
                    "image_url": f"/api/designs/{d['design_id']}/image",
                    "image_format": img_meta.get("format"),
                    "filename": d.get("filename"),
                    "dimensions": [img_meta.get("width"), img_meta.get("height")],
                    "sha256": prof.get("image_hash"),
                    "grid": {
                        "rows": gr.get("rows", 0),
                        "cols": gr.get("cols", 0),
                        "uniformity": gr.get("grid_uniformity_score", 0.0),
                    },
                    "row_activity_profile": [round(float(v), 4) for v in (prof.get("row_activity_profile") or [])],
                    "features": {
                        "S1": (sf.get("S1") or {}).get("value", 0.0),
                        "S2": (sf.get("S2") or {}).get("value", 0.0),
                        "S3": (sf.get("S3") or {}).get("value", 0.0),
                        "S4": (sf.get("S4") or {}).get("value", 0.0),
                        "S5": (sf.get("S5") or {}).get("value", 0.0),
                        "C2_dominant": (cf.get("C2") or {}).get("value", ""),
                        "C4_contrast": (cf.get("C4") or {}).get("value", 0.0),
                    },
                    "bands_count": len(prof.get("textile_bands") or []),
                    "motifs_count": len(prof.get("motifs") or []),
                    "palette": pal_list,
                    "modullidi_characteristic": matched_char,
                    "pattern_sheet_id": sheet["sheet_id"] if sheet else None,
                    "pair_match_type": pair_match_type,
                    "paired_ulospedia": paired_claim,
                }
            )

        payload = {
            "total": len(items),
            "ulos_types": sorted({it["ulos_type"] for it in items if it.get("ulos_type")}),
            "items": items,
            "modullidi_characteristics": ml_meta["characteristics"],
            "modullidi_palette": ml_meta["palette"],
            "modullidi_palette_count": len(ml_meta["palette"]),
            "modullidi_inventory": ml_meta["inventory"],
            "modullidi_supported_modes": ml_meta["supported_modes"],
            "ulospedia_claims_total": len(all_claims),
            "ulospedia_status": ulospedia.status(),
            "auto_sync": sync_st,
        }
        state["showcase_cache"] = (now, sync_sig, payload)
        return payload

    @app.get("/api/public/showcase")
    def public_showcase(
        ulos_type: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        """Public endpoint returning extracted ModulLidi outputs paired 1-to-1 with ONE related Ulospedia claim."""
        base = _build_showcase_base()
        items = base["items"]
        if ulos_type and ulos_type.lower() != "all":
            ut_l = ulos_type.strip().lower()
            items = [it for it in items if (it.get("ulos_type") or "").strip().lower() == ut_l]
        if search and search.strip():
            q = search.strip().lower()
            items = [
                it
                for it in items
                if q in (it.get("design_id") or "").lower()
                or q in (it.get("ulos_type") or "").lower()
                or q in (it.get("filename") or "").lower()
            ]
        return {
            **base,
            "total": len(items),
            "items": items,
            "auto_sync": sync_manager.status(),
        }

    # ------------------------------------------------------------------
    # 1. Health, Metadata, Auto-Sync & Dashboard Overview
    # ------------------------------------------------------------------
    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "healthy",
            "version": __version__,
            "config_version": state["config"].config_version,
            "timestamp": utc_now_iso(),
            "duckdb_exists": rt.duckdb_path.exists(),
            "oxigraph_stats": kg.stats(),
            "auto_sync": sync_manager.status(),
        }

    @app.get("/api/modullidi/metadata")
    def modullidi_metadata(include_mysql: bool = False) -> dict[str, Any]:
        return modullidi.full_metadata(include_mysql=include_mysql)

    @app.get("/api/dashboard/summary")
    def dashboard_summary() -> dict[str, Any]:
        sync_st = sync_manager.status()
        sync_sig = (sync_st.get("runs_completed", 0), sync_st.get("extracted_new", 0), sync_st.get("state"))
        now = time.monotonic()
        cached = state.get("dashboard_cache")
        if cached is not None:
            ts, prev_sig, payload = cached
            if (now - ts) < 15.0 and prev_sig == sync_sig:
                return {**payload, "auto_sync": sync_st}

        summary = store.get_dashboard_summary()
        summary["kg_stats"] = kg.stats()
        summary["recent_runs"] = store.list_extraction_runs(limit=10)
        summary["config_version"] = state["config"].config_version
        summary["auto_sync"] = sync_st
        summary["modullidi_metadata"] = modullidi.full_metadata(include_mysql=False)
        summary["ulospedia_status"] = ulospedia.status()
        state["dashboard_cache"] = (now, sync_sig, summary)
        return summary

    @app.get("/api/sync/status")
    def sync_status() -> dict[str, Any]:
        return {
            "auto_sync": sync_manager.status(),
            "modullidi": modullidi.status(),
            "ulospedia": ulospedia.status(),
        }

    @app.get("/api/sync/preview")
    def sync_preview(
        include_user_images: bool = True,
        include_non_priority: bool = True,
    ) -> dict[str, Any]:
        return preview_auto_sync(
            store=store,
            paths=rt,
            include_user_images=include_user_images,
            include_non_priority=include_non_priority,
        )

    @app.post("/api/sync/auto")
    def sync_auto(req: AutoSyncRequest) -> dict[str, Any]:
        if req.background:
            return sync_manager.trigger_background(
                limit_new=req.limit_new,
                include_live_ulospedia_api=req.include_live_ulospedia_api,
                include_user_images=req.include_user_images,
                include_non_priority=req.include_non_priority,
            )
        return run_incremental_auto_sync(
            store=store,
            kg=kg,
            claims_svc=claims_svc,
            config=state["config"],
            paths=rt,
            limit_new=req.limit_new,
            include_live_ulospedia_api=req.include_live_ulospedia_api,
            include_user_images=req.include_user_images,
            include_non_priority=req.include_non_priority,
        )

    # ------------------------------------------------------------------
    # 2. Dataset & Designs
    # ------------------------------------------------------------------
    @app.get("/api/designs")
    def list_designs(
        search: str | None = None,
        ulos_type: str | None = None,
        origin_function: str | None = None,
        dataset_group: str | None = None,
        image_format: str | None = None,
        verification_status: str | None = None,
    ) -> dict[str, Any]:
        items = store.list_designs(
            search=search,
            ulos_type=ulos_type,
            origin_function=origin_function,
            dataset_group=dataset_group,
            image_format=image_format,
            verification_status=verification_status,
        )
        return {"items": items, "total": len(items)}

    @app.get("/api/designs/{design_id}")
    def get_design_detail(design_id: str) -> dict[str, Any]:
        designs = store.list_designs(search=design_id)
        match = next((d for d in designs if d["design_id"] == design_id), None)
        if not match:
            raise HTTPException(status_code=404, detail=f"Desain '{design_id}' tidak ditemukan.")
        profiles = store.list_feature_profiles(design_id=design_id)
        latest = store.get_latest_profile_for_design(design_id)
        reviews = store.list_design_reviews(design_id)
        sheets = store.list_pattern_sheets(design_id)
        return {
            "design": match,
            "profiles": profiles,
            "latest_profile": _enrich_profile_color_names(latest.model_dump()) if latest else None,
            "reviews": reviews,
            "pattern_sheets": sheets,
        }

    @app.get("/api/designs/{design_id}/image")
    def get_design_image(design_id: str):
        designs = store.list_designs(search=design_id)
        match = next((d for d in designs if d["design_id"] == design_id), None)
        if not match or not match.get("file_path"):
            raise HTTPException(status_code=404, detail="Gambar desain tidak ditemukan.")
        p = Path(match["file_path"])
        if not p.exists():
            raise HTTPException(status_code=404, detail=f"File gambar tidak ditemukan di disk: {p}")
        return FileResponse(str(p), headers={"Cache-Control": "public, max-age=86400"})

    @app.post("/api/designs/{design_id}/reviews")
    def add_review(design_id: str, req: DesignReviewRequest) -> dict[str, Any]:
        rid = store.add_design_review(
            design_id=design_id,
            reviewer_name=req.reviewer_name,
            reviewer_role=req.reviewer_role,
            type_verdict=req.type_verdict,
            motif_verdict=req.motif_verdict,
            color_verdict=req.color_verdict,
            notes=req.notes,
        )
        _invalidate_caches()
        return {"review_id": rid, "reviews": store.list_design_reviews(design_id)}

    # ------------------------------------------------------------------
    # 3. Extraction (Single, Batch Upload, & ModulLidi Repo Batch)
    # ------------------------------------------------------------------
    @app.post("/api/extract/upload")
    async def extract_uploaded_image(
        file: UploadFile = File(...),
        design_id: str = Form(""),
        ulos_type: str = Form("Harungguan"),
        origin_function: str = Form("modul_lidi"),
        dataset_group: str = Form("A"),
    ) -> dict[str, Any]:
        orig_name = file.filename or f"upload_{uuid.uuid4().hex[:8]}.png"
        did = design_id.strip() or f"DSN-{Path(orig_name).stem}-{uuid.uuid4().hex[:4]}"
        save_path = rt.uploads_dir / f"{did}_{orig_name}"
        with save_path.open("wb") as f:
            shutil.copyfileobj(file.file, f)

        try:
            profile = run_extraction_pipeline(
                image_path=save_path,
                design_id=did,
                ulos_type=ulos_type,
                origin_function=origin_function,
                dataset_group=dataset_group,
                config=state["config"],
                store=store,
                paths=rt,
            )
            shacl_res, quads = kg.ingest_feature_profile(profile)
            store.mark_profile_kg_valid(profile.profile_id, shacl_res.conforms)
            _invalidate_caches()
            logger.info("Extracted %s -> %s (SHACL=%s, quads=%d)", did, profile.profile_id, shacl_res.conforms, quads)
            return {
                "profile": profile.model_dump(),
                "shacl": shacl_res.model_dump(),
                "kg_quads_added": quads,
            }
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            logger.exception("Extraction failed for %s", did)
            raise HTTPException(status_code=500, detail=str(exc))

    @app.post("/api/extract/batch-upload")
    async def extract_batch_upload(
        files: list[UploadFile] = File(...),
        ulos_type: str = Form("Harungguan"),
        origin_function: str = Form("modul_lidi"),
        dataset_group: str = Form("A"),
    ) -> dict[str, Any]:
        results = []
        errors = []
        for file in files:
            orig_name = file.filename or f"upload_{uuid.uuid4().hex[:8]}.png"
            did = f"DSN-{Path(orig_name).stem}-{uuid.uuid4().hex[:4]}"
            save_path = rt.uploads_dir / f"{did}_{orig_name}"
            with save_path.open("wb") as f:
                shutil.copyfileobj(file.file, f)
            try:
                profile = run_extraction_pipeline(
                    image_path=save_path,
                    design_id=did,
                    ulos_type=ulos_type,
                    origin_function=origin_function,
                    dataset_group=dataset_group,
                    config=state["config"],
                    store=store,
                    paths=rt,
                )
                shacl_res, quads = kg.ingest_feature_profile(profile)
                store.mark_profile_kg_valid(profile.profile_id, shacl_res.conforms)
                results.append(
                    {
                        "design_id": did,
                        "profile_id": profile.profile_id,
                        "recoverability_status": profile.recoverability_status,
                        "shacl_conforms": shacl_res.conforms,
                        "kg_quads_added": quads,
                    }
                )
            except Exception as exc:
                errors.append({"filename": orig_name, "error": str(exc)})
        return {"processed": len(results), "failed": len(errors), "results": results, "errors": errors}

    @app.post("/api/extract/from-modullidi")
    def extract_from_modullidi(req: ImportModulLidiBatchRequest) -> dict[str, Any]:
        """Extract real motif images directly from the local ModulLidi repository."""
        if not modullidi.is_available():
            raise HTTPException(status_code=404, detail="Repository ModulLidi tidak ditemukan.")
        assets = modullidi.list_motif_assets(priority_only=True)
        colored = modullidi.list_colored_outputs()
        by_type: dict[str, list[Any]] = {}
        for a in assets:
            if a.ulos_type in req.ulos_types:
                by_type.setdefault(a.ulos_type, []).append(a)

        results = []
        errors = []
        for ut, items in by_type.items():
            for asset in items[: req.limit_per_type]:
                did = f"ML-{ut[:3].upper()}-{Path(asset.filename).stem}"
                try:
                    profile = run_extraction_pipeline(
                        image_path=Path(asset.path),
                        design_id=did,
                        ulos_type=ut,
                        origin_function="modul_lidi",
                        dataset_group=req.dataset_group,
                        config=state["config"],
                        store=store,
                        paths=rt,
                    )
                    shacl_res, quads = kg.ingest_feature_profile(profile)
                    store.mark_profile_kg_valid(profile.profile_id, shacl_res.conforms)
                    results.append(
                        {
                            "design_id": did,
                            "ulos_type": ut,
                            "profile_id": profile.profile_id,
                            "recoverability_status": profile.recoverability_status,
                            "shacl_conforms": shacl_res.conforms,
                        }
                    )
                except Exception as exc:
                    errors.append({"file": asset.filename, "error": str(exc)})

        for c_asset in colored:
            if c_asset.ulos_type in req.ulos_types:
                did = f"ML-CLR-{c_asset.ulos_type[:3].upper()}"
                try:
                    profile = run_extraction_pipeline(
                        image_path=Path(c_asset.path),
                        design_id=did,
                        ulos_type=c_asset.ulos_type,
                        origin_function="modul_pewarnaan",
                        dataset_group=req.dataset_group,
                        config=state["config"],
                        store=store,
                        paths=rt,
                    )
                    shacl_res, quads = kg.ingest_feature_profile(profile)
                    store.mark_profile_kg_valid(profile.profile_id, shacl_res.conforms)
                    results.append(
                        {
                            "design_id": did,
                            "ulos_type": c_asset.ulos_type,
                            "profile_id": profile.profile_id,
                            "recoverability_status": profile.recoverability_status,
                            "shacl_conforms": shacl_res.conforms,
                        }
                    )
                except Exception as exc:
                    errors.append({"file": c_asset.filename, "error": str(exc)})

        return {"processed": len(results), "failed": len(errors), "results": results, "errors": errors}

    @app.get("/api/runs")
    def list_runs(limit: int = Query(default=50, ge=1, le=500)) -> dict[str, Any]:
        return {"items": store.list_extraction_runs(limit=limit)}

    # ------------------------------------------------------------------
    # 4. Feature Profiles & Inspector Data
    # ------------------------------------------------------------------
    @app.get("/api/profiles")
    def list_profiles(design_id: str | None = None, limit: int = 200) -> dict[str, Any]:
        return {"items": store.list_feature_profiles(design_id=design_id, limit=limit)}

    @app.get("/api/profiles/{profile_id}")
    def get_profile(profile_id: str) -> dict[str, Any]:
        prof = store.get_feature_profile(profile_id)
        if not prof:
            raise HTTPException(status_code=404, detail=f"Feature Profile '{profile_id}' tidak ditemukan.")
        return _enrich_profile_color_names(prof.model_dump()) or {}

    @app.get("/api/profiles/{profile_id}/grid")
    def get_profile_grid(profile_id: str) -> dict[str, Any]:
        prof = store.get_feature_profile(profile_id)
        if not prof:
            raise HTTPException(status_code=404, detail="Feature Profile tidak ditemukan.")
        art_path = Path(prof.grid_reference.artifact_path)
        if not art_path.exists():
            raise HTTPException(status_code=404, detail="Artefak grid digital tidak ditemukan.")
        return json.loads(art_path.read_text(encoding="utf-8"))

    @app.get("/api/profiles/{profile_id}/download")
    def download_profile_json(profile_id: str):
        prof = store.get_feature_profile(profile_id)
        if not prof:
            raise HTTPException(status_code=404, detail="Feature Profile tidak ditemukan.")
        p = rt.profiles_dir / f"{profile_id}.json"
        if not p.exists():
            p.write_text(prof.model_dump_json(indent=2), encoding="utf-8")
        return FileResponse(str(p), filename=f"{profile_id}.json", media_type="application/json")

    # ------------------------------------------------------------------
    # 5. Knowledge Graph, SPARQL & RDF Export
    # ------------------------------------------------------------------
    @app.get("/api/kg/stats")
    def kg_stats() -> dict[str, Any]:
        return kg.stats()

    @app.get("/api/kg/graph")
    def kg_graph(
        layer: str | None = None,
        entity_type: str | None = None,
        limit: int = Query(default=200, ge=10, le=1000),
    ) -> dict[str, Any]:
        return kg.to_cytoscape_elements(layer_filter=layer, entity_type_filter=entity_type, limit=limit)

    @app.get("/api/kg/competency-queries")
    def get_competency_queries() -> dict[str, Any]:
        return {"queries": list_competency_queries()}

    @app.post("/api/kg/competency-queries/{code}/run")
    def run_competency_query(code: str) -> dict[str, Any]:
        q = COMPETENCY_QUERIES.get(code.upper())
        if not q:
            raise HTTPException(status_code=404, detail=f"Competency query '{code}' tidak ditemukan.")
        res = kg.query_sparql(q["sparql"])
        return {"code": q["code"], "title": q["title"], "domain": q["domain"], "sparql": q["sparql"].strip(), "result": res}

    @app.post("/api/kg/sparql")
    def execute_sparql(req: SparqlQueryRequest) -> dict[str, Any]:
        try:
            return kg.query_sparql(req.sparql)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Kesalahan SPARQL: {exc}")

    @app.get("/api/kg/export")
    def export_rdf(fmt: str = Query(default="nquads", pattern="^(nquads|trig)$")):
        data = kg.export_rdf(fmt=fmt)
        ext = "trig" if fmt == "trig" else "nq"
        return PlainTextResponse(
            content=data,
            headers={"Content-Disposition": f'attachment; filename="ta06_knowledge_graph.{ext}"'},
        )

    # ------------------------------------------------------------------
    # 6. Cultural Claims & Ulospedia Import
    # ------------------------------------------------------------------
    @app.get("/api/claims")
    def list_claims(ulos_type: str | None = None, status: str | None = None) -> dict[str, Any]:
        items = store.list_claims(ulos_type=ulos_type, status=status)
        return {"items": items, "total": len(items), "sources": store.list_sources()}

    @app.post("/api/claims")
    def create_claim(req: CreateClaimRequest) -> dict[str, Any]:
        res = claims_svc.add_claim(**req.model_dump())
        _invalidate_caches()
        return res

    @app.post("/api/claims/{claim_id}/status")
    def transition_claim_status(claim_id: str, req: TransitionClaimRequest) -> dict[str, Any]:
        try:
            res = claims_svc.transition_status(
                claim_id=claim_id,
                new_status=req.new_status,
                reviewer=req.reviewer,
                evidence_note=req.evidence_note,
            )
            _invalidate_caches()
            return res
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/claims/import/ulospedia-repo")
    def import_ulospedia_repo() -> dict[str, Any]:
        res = claims_svc.import_from_ulospedia_repo()
        _invalidate_caches()
        return res

    @app.post("/api/claims/import/ulospedia-api")
    def import_ulospedia_api() -> dict[str, Any]:
        res = claims_svc.import_from_ulospedia_api()
        _invalidate_caches()
        return res

    # ------------------------------------------------------------------
    # 7. Working Pattern Sheet PDF
    # ------------------------------------------------------------------
    @app.get("/api/pattern-sheets")
    def list_pattern_sheets(design_id: str | None = None) -> dict[str, Any]:
        return {"items": store.list_pattern_sheets(design_id=design_id)}

    @app.post("/api/pattern-sheets/generate")
    def generate_pattern_sheet(req: PatternSheetRequest) -> dict[str, Any]:
        try:
            res = generate_pattern_sheet_pdf(
                design_id=req.design_id,
                store=store,
                kg=kg,
                paths=rt,
                physical_params=req.physical_params,
            )
            _invalidate_caches()
            return res
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/pattern-sheets/{sheet_id}/preview")
    def preview_pattern_sheet(sheet_id: str):
        sheets = store.list_pattern_sheets()
        match = next((s for s in sheets if s["sheet_id"] == sheet_id), None)
        if not match:
            raise HTTPException(status_code=404, detail="Lembar pola tidak ditemukan.")
        p = Path(match["pdf_path"])
        if not p.exists():
            raise HTTPException(status_code=404, detail="File PDF tidak ditemukan di disk.")
        return FileResponse(
            str(p),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="{p.name}"',
                "Cache-Control": "private, max-age=3600",
            },
        )

    @app.get("/api/pattern-sheets/{sheet_id}/download")
    def download_pattern_sheet(sheet_id: str):
        sheets = store.list_pattern_sheets()
        match = next((s for s in sheets if s["sheet_id"] == sheet_id), None)
        if not match:
            raise HTTPException(status_code=404, detail="Lembar pola tidak ditemukan.")
        p = Path(match["pdf_path"])
        if not p.exists():
            raise HTTPException(status_code=404, detail="File PDF tidak ditemukan di disk.")
        return FileResponse(str(p), filename=p.name, media_type="application/pdf")

    @app.delete("/api/pattern-sheets/{sheet_id}")
    def delete_pattern_sheet(sheet_id: str) -> dict[str, Any]:
        record = store.delete_pattern_sheet(sheet_id)
        if not record:
            raise HTTPException(status_code=404, detail="Lembar pola tidak ditemukan.")
        file_deleted = False
        pdf_path = record.get("pdf_path")
        if pdf_path:
            p = Path(pdf_path)
            if p.exists() and p.is_file():
                p.unlink()
                file_deleted = True
        _invalidate_caches()
        return {
            "deleted": True,
            "sheet_id": sheet_id,
            "design_id": record.get("design_id"),
            "file_deleted": file_deleted,
        }

    @app.get("/api/weaver-guide/{design_id}/download")
    def download_weaver_guide(
        design_id: str,
        kerapatan_lungsi: float = Query(12.0, gt=0, le=100),
        kerapatan_pakan: float = Query(10.0, gt=0, le=100),
        lebih_ikatan_cm: float = Query(30.0, ge=0, le=500),
        ujung_cm: float = Query(6.0, ge=0, le=200),
    ):
        params = GuideParams(kerapatan_lungsi, kerapatan_pakan, lebih_ikatan_cm, ujung_cm)
        try:
            p = generate_weaver_guide_pdf(design_id, store, rt, params)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return FileResponse(str(p), filename=p.name, media_type="application/pdf")

    # ------------------------------------------------------------------
    # 8. Experiments E1-E6 & Evaluation Reports
    # ------------------------------------------------------------------
    @app.get("/api/experiments")
    def list_experiments() -> dict[str, Any]:
        return {"items": store.list_evaluation_results()}

    @app.post("/api/experiments/{code}/run")
    def run_experiment(code: str) -> dict[str, Any]:
        runner = EvaluationRunner(store, kg, state["config"], rt)
        try:
            return runner.run_experiment(code)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/experiments/run-all")
    def run_all_experiments() -> dict[str, Any]:
        runner = EvaluationRunner(store, kg, state["config"], rt)
        results = {}
        for code in ("E1", "E2", "E3", "E4", "E5", "E6"):
            results[code] = runner.run_experiment(code)
        return {"results": results}

    @app.get("/api/reports/evaluation")
    def get_evaluation_report() -> dict[str, Any]:
        runner = EvaluationRunner(store, kg, state["config"], rt)
        return runner.build_full_statistical_report()

    @app.get("/api/reports/evaluation/export")
    def export_evaluation_report():
        runner = EvaluationRunner(store, kg, state["config"], rt)
        rep = runner.build_full_statistical_report()
        return PlainTextResponse(
            content=json.dumps(rep, indent=2, ensure_ascii=False),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="ta06_evaluation_report.json"'},
        )

    # ------------------------------------------------------------------
    # 9. Configuration & System Info
    # ------------------------------------------------------------------
    @app.get("/api/system/info")
    def system_info() -> dict[str, Any]:
        logs_tail = []
        if log_file.exists():
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            logs_tail = lines[-40:]
        ml_meta = modullidi.full_metadata(include_mysql=True)
        return {
            "pipeline_version": __version__,
            "config": state["config"].model_dump(),
            "config_hash": state["config"].config_hash(),
            "config_history": store.list_config_history(),
            "database": {"path": str(rt.duckdb_path), "exists": rt.duckdb_path.exists()},
            "oxigraph": kg.stats(),
            "auto_sync": sync_manager.status(),
            "repositories": {
                "modullidi": modullidi.status(),
                "ulospedia": ulospedia.status(),
            },
            "modullidi_metadata": ml_meta,
            "palette_reference_count": len(ml_meta["palette"]),
            "storage_paths": {
                "outputs": str(rt.outputs_dir),
                "profiles": str(rt.profiles_dir),
                "artifacts": str(rt.artifacts_dir),
                "pattern_sheets": str(rt.pdfs_dir),
            },
            "logs_tail": logs_tail,
        }

    @app.post("/api/system/config")
    def update_system_config(req: ConfigUpdateRequest) -> dict[str, Any]:
        ok, errs, new_cfg = validate_config_update(state["config"], req.updates)
        if not ok or new_cfg is None:
            raise HTTPException(status_code=400, detail={"errors": errs})
        if req.dry_run:
            return {"valid": True, "dry_run": True, "preview_config": new_cfg.model_dump(), "config_hash": new_cfg.config_hash()}
        save_config(new_cfg)
        store.record_config(new_cfg)
        state["config"] = new_cfg
        return {"valid": True, "dry_run": False, "config": new_cfg.model_dump(), "config_hash": new_cfg.config_hash()}

    return app


_DEFAULT_APP: FastAPI | None = None


def __getattr__(name: str) -> Any:
    global _DEFAULT_APP
    if name == "app":
        if _DEFAULT_APP is None:
            _DEFAULT_APP = create_app()
        return _DEFAULT_APP
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
