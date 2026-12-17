"""Comprehensive unit, integration, SHACL, SPARQL, PDF, E1-E6, and API tests for TA06."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from rdflib import Graph, Literal, RDF

from ta06.adapters.modullidi_adapter import ModulLidiAdapter
from ta06.adapters.ulospedia_adapter import UlospediaAdapter
from ta06.api.app import create_app
from ta06.config import RuntimePaths, TA06Config
from ta06.cultural_claims.service import CulturalClaimsService
from ta06.evaluation.experiments import EvaluationRunner
from ta06.extraction.pipeline import run_extraction_pipeline
from ta06.knowledge_graph.competency_queries import COMPETENCY_QUERIES
from ta06.knowledge_graph.oxigraph_store import OxigraphKGStore
from ta06.knowledge_graph.rdf_builder import RES, TA06
from ta06.knowledge_graph.shacl_validator import validate_graph_shacl
from ta06.pattern_sheet.generator import generate_pattern_sheet_pdf
from ta06.storage.duckdb_store import DuckDBStore


def _create_modullidi_10x10_png(path: Path, rows: int = 12, cols: int = 16) -> Path:
    """Create a crisp synthetic 10x10 PNG RGBA test fixture matching ModulLidi output."""
    cell = 10
    arr = np.zeros((rows * cell, cols * cell, 4), dtype=np.uint8)
    # Build two distinct horizontal bands with repeating geometric motif
    for r in range(rows):
        for c in range(cols):
            if r < 6:
                active = (r + c) % 2 == 0
                color = (140, 28, 36, 255)  # deep red
            else:
                active = (c % 3 == 0) or (r % 2 == 0)
                color = (30, 30, 30, 255)  # black
            if active:
                arr[r * cell : (r + 1) * cell, c * cell : (c + 1) * cell] = color
            else:
                arr[r * cell : (r + 1) * cell, c * cell : (c + 1) * cell] = (255, 255, 255, 0)
    Image.fromarray(arr, mode="RGBA").save(path, format="PNG")
    return path


def _make_runtime_paths(tmp_path: Path) -> RuntimePaths:
    out = tmp_path / "outputs"
    rt = RuntimePaths(
        outputs_dir=out,
        duckdb_path=out / "ta06_test.duckdb",
        oxigraph_dir=out / "oxigraph_test",
        profiles_dir=out / "profiles",
        artifacts_dir=out / "artifacts",
        pdfs_dir=out / "pattern_sheets",
        uploads_dir=out / "uploads",
        logs_dir=out / "logs",
    )
    rt.ensure_dirs()
    return rt


def test_modullidi_adapter_reads_real_palette_and_motifs():
    adapter = ModulLidiAdapter()
    assert adapter.is_available()
    palette = adapter.load_palette()
    assert len(palette) == 35
    assert palette[0].code == "C001"
    assert palette[-1].code == "C035"
    chars = adapter.load_characteristics()
    assert {c.name for c in chars} == {"Harungguan", "Sadum", "Puca"}
    motifs = adapter.list_motif_assets(priority_only=True)
    assert len(motifs) == 94


def test_ulospedia_adapter_reads_static_repo_prose():
    adapter = UlospediaAdapter()
    assert adapter.is_available()
    claims = adapter.extract_static_repo_claims()
    assert len(claims) >= 3
    assert all(c.initial_status == "Tercatat" for c in claims)
    assert all(c.page_or_line and c.page_or_line.startswith("L") for c in claims)


def test_full_extraction_shacl_kg_sparql_pdf_and_e1_to_e6(tmp_path: Path):
    rt = _make_runtime_paths(tmp_path)
    cfg = TA06Config()
    store = DuckDBStore(rt.duckdb_path)
    kg = OxigraphKGStore(rt.oxigraph_dir)

    img_path = _create_modullidi_10x10_png(tmp_path / "synth_harungguan_10x10.png")

    # 1. Run real CV pipeline
    profile = run_extraction_pipeline(
        image_path=img_path,
        design_id="TEST-HAR-001",
        ulos_type="Harungguan",
        origin_function="modul_lidi",
        dataset_group="A",
        config=cfg,
        store=store,
        paths=rt,
    )
    assert profile.recoverability_status == "exact"
    assert profile.grid_reference.rows == 12
    assert profile.grid_reference.cols == 16
    assert 0.0 < profile.structural_features["S1"].value < 1.0
    assert profile.structural_features["S2h"].value >= 1.0
    assert profile.structural_features["S2v"].value >= 1.0
    assert len(profile.palette) >= 2
    assert len(profile.palette[0].digital_candidates) == 3
    assert profile.consistency_check.passed is True

    # 2. Validate & ingest into Oxigraph KG
    val, quads = kg.ingest_feature_profile(profile)
    assert val.conforms is True
    assert quads > 20
    store.mark_profile_kg_valid(profile.profile_id, True)

    # 3. Negative SHACL graph MUST be rejected
    bad_g = Graph()
    bad_g.add((RES["bad/fp"], RDF.type, TA06.FeatureProfile))
    bad_g.add((RES["bad/fp"], TA06.recoverabilityStatus, Literal("invalid_value")))
    bad_val = validate_graph_shacl(bad_g)
    assert bad_val.conforms is False
    assert bad_val.violation_count >= 1

    # 4. Cultural claims + manual transition to Bersumber
    c_svc = CulturalClaimsService(store, kg, rt.ulospedia_dir)
    imp = c_svc.import_from_ulospedia_repo()
    assert imp["imported_count"] >= 3
    first_cid = imp["claim_ids"][0]
    tr = c_svc.transition_status(
        claim_id=first_cid,
        new_status="Bersumber",
        reviewer="peneliti_uji",
        evidence_note="Terverifikasi pada berkas sumber Ulospedia SejarahUlos.vue.",
    )
    assert tr["shacl_conforms"] is True
    assert tr["claim"]["status"] == "Bersumber"

    # 5. Pattern Sheet PDF generated from KG via SPARQL
    sheet = generate_pattern_sheet_pdf("TEST-HAR-001", store, kg, rt)
    assert Path(sheet["pdf_path"]).exists()
    assert len(sheet["sections"]) == 9
    assert first_cid in sheet["claim_ids"]

    # 6. Execute all 14 Competency Questions (CQ1-CQ9, CB1-CB5)
    for code, q in COMPETENCY_QUERIES.items():
        res = kg.query_sparql(q["sparql"])
        assert res["type"] == "select"
        assert "rows" in res

    # 7. Run E1-E6 evaluation suite
    runner = EvaluationRunner(store, kg, cfg, rt)
    e1 = runner.run_e1()
    assert e1["passed"] is True
    e2 = runner.run_e2()
    assert e2["passed"] is True
    e3 = runner.run_e3()
    assert e3["status"] == "Evaluated"
    e4 = runner.run_e4()
    assert e4["passed"] is True
    e5 = runner.run_e5()
    assert e5["passed"] is True
    e6 = runner.run_e6()
    assert e6["passed"] is True


def test_fastapi_endpoints_end_to_end(tmp_path: Path):
    rt = _make_runtime_paths(tmp_path)
    app = create_app(rt)
    client = TestClient(app)

    # Empty state KPIs must be 0
    r = client.get("/api/dashboard/summary")
    assert r.status_code == 200
    assert r.json()["kpis"]["total_designs"] == 0

    # Upload real image & extract
    img_path = _create_modullidi_10x10_png(tmp_path / "api_upload.png")
    with img_path.open("rb") as f:
        resp = client.post(
            "/api/extract/upload",
            files={"file": ("api_upload.png", f, "image/png")},
            data={"design_id": "API-001", "ulos_type": "Sadum", "origin_function": "modul_lidi", "dataset_group": "A"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["shacl"]["conforms"] is True
    assert body["profile"]["design_id"] == "API-001"

    # Dashboard KPIs now reflect actual DB count = 1
    r2 = client.get("/api/dashboard/summary")
    assert r2.json()["kpis"]["total_designs"] == 1
    assert r2.json()["kpis"]["valid_graphs"] == 1

    # Cytoscape graph returns real nodes & edges from Oxigraph
    rg = client.get("/api/kg/graph")
    assert rg.status_code == 200
    assert rg.json()["node_count"] > 5

    # System info works
    rs = client.get("/api/system/info")
    assert rs.status_code == 200
    assert rs.json()["palette_reference_count"] == 35

    # Weaver work guide PDF with weaver-supplied densities
    rw = client.get("/api/weaver-guide/API-001/download", params={"kerapatan_lungsi": 8, "kerapatan_pakan": 8})
    assert rw.status_code == 200
    assert rw.headers["content-type"] == "application/pdf"
    assert rw.content[:4] == b"%PDF"
    assert client.get("/api/weaver-guide/TIDAK-ADA/download").status_code == 400
    assert client.get("/api/weaver-guide/API-001/download", params={"kerapatan_lungsi": 0}).status_code == 422


def test_weaver_guide_lidi_notation():
    from ta06.weaver_guide.analysis import lidi_notation

    assert lidi_notation("1100" * 4) == "(2 tinggal 2) ×4"
    assert lidi_notation("0011100") == "tinggal 2, 3 tinggal 2"
    assert lidi_notation("00000" + "110100000" * 8 + "11000") == "tinggal 5, (2 tinggal 1, 1 tinggal 5) ×8, 2 tinggal 3"


def test_weaver_guide_splits_motif_columns_into_jalur():
    from types import SimpleNamespace

    import numpy as np

    from ta06.weaver_guide.analysis import _lajur_type, _match_type

    profile = SimpleNamespace(grid_reference=SimpleNamespace(recoverability_status="exact"))
    rows, cols = 90, 30
    block = np.zeros((rows, cols), dtype=bool)
    block[np.arange(rows) % 7 == 0, 2:5] = True  # jalur 1 repeats every 7 rows
    block[np.arange(rows) % 13 < 2, 20:24] = True  # jalur 2 repeats every 13 rows
    grid = block.astype(int)

    lt = _lajur_type("A", grid, block, profile)
    assert lt.mode == "jalur"
    assert [(u.col_start, u.col_end, u.unit_rows) for u in lt.units] == [(2, 5, 7), (20, 24, 13)]

    # a non-repeating figure and its upside-down copy are one lajur type, woven in reverse
    fig = np.zeros((12, 20), dtype=bool)
    for r in range(12):
        fig[r, 3:3 + r + 1] = True
    top = _lajur_type("B", fig.astype(int), fig, profile)
    bottom = _lajur_type("?", fig[::-1].astype(int), fig[::-1], profile)
    assert _match_type(bottom, {"B": top}, 0.0) == ("B", True)


def test_incremental_auto_sync_sha256(tmp_path: Path):
    rt = _make_runtime_paths(tmp_path)
    app = create_app(rt)
    client = TestClient(app)

    # Preview before sync
    p1 = client.get("/api/sync/preview")
    assert p1.status_code == 200
    assert p1.json()["modullidi_available"] is True
    assert p1.json()["pending_new"] >= 90

    # First incremental sync (extract 3 new images + Ulospedia repo; skip live API for offline determinism)
    r1 = client.post("/api/sync/auto", json={"limit_new": 3, "include_live_ulospedia_api": False})
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["modullidi"]["extracted_new"] == 3
    assert b1["modullidi"]["skipped_existing_sha256"] == 0
    assert b1["ulospedia"]["repo_imported_new"] >= 3

    # Second incremental sync MUST skip the 3 already-extracted images via SHA-256
    r2 = client.post("/api/sync/auto", json={"limit_new": 2, "include_live_ulospedia_api": False})
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["modullidi"]["skipped_existing_sha256"] == 3
    assert b2["modullidi"]["extracted_new"] == 2
    assert b2["ulospedia"]["repo_imported_new"] == 0

    # Admin auth with .env password 'admin06'
    bad_login = client.post("/api/auth/login", json={"password": "wrong"})
    assert bad_login.status_code == 401
    ok_login = client.post("/api/auth/login", json={"password": "admin06"})
    assert ok_login.status_code == 200
    tok = ok_login.json()["token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"})
    assert me.json()["authenticated"] is True

    # Public showcase returns extracted ModulLidi items paired 1-to-1 with ONE Ulospedia entry
    sc = client.get("/api/public/showcase")
    assert sc.status_code == 200
    sc_body = sc.json()
    assert sc_body["total"] == 5
    for item in sc_body["items"]:
        assert isinstance(item["paired_ulospedia"], dict)
        assert "statement" in item["paired_ulospedia"]


