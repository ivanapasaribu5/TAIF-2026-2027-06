"""Command-line interface for TA06 Visual Feature Extraction & Knowledge Graph."""

from __future__ import annotations

import json
from pathlib import Path

import typer
import uvicorn

from ta06.config import RuntimePaths, load_config
from ta06.cultural_claims.service import CulturalClaimsService
from ta06.evaluation.experiments import EvaluationRunner
from ta06.extraction.pipeline import run_extraction_pipeline
from ta06.knowledge_graph.competency_queries import COMPETENCY_QUERIES
from ta06.knowledge_graph.oxigraph_store import OxigraphKGStore
from ta06.pattern_sheet.generator import generate_pattern_sheet_pdf
from ta06.storage.duckdb_store import DuckDBStore

app = typer.Typer(name="ta06", help="TA06 Research CLI — Visual Feature Extraction & Cultural KG for DiTenun.")


@app.command()
def extract(
    image: Path = typer.Argument(..., help="Path ke file gambar ulos/motif."),
    design_id: str = typer.Option("", "--design-id", "-d", help="ID desain unik."),
    ulos_type: str = typer.Option("Harungguan", "--ulos-type", "-u", help="Jenis ulos dari metadata."),
    origin_function: str = typer.Option("modul_lidi", "--origin", "-o", help="Fungsi asal (modul_lidi, modul_pewarnaan, dll)."),
    dataset_group: str = typer.Option("A", "--group", "-g", help="Kelompok dataset (A/B/unassigned)."),
) -> None:
    """Ekstrak fitur visual (S1-S5, C1-C4), simpan Feature Profile ke DuckDB & validasi SHACL ke Oxigraph."""
    rt = RuntimePaths()
    cfg = load_config()
    store = DuckDBStore(rt.duckdb_path)
    kg = OxigraphKGStore(rt.oxigraph_dir)
    did = design_id or f"DSN-{image.stem}"
    profile = run_extraction_pipeline(
        image_path=image,
        design_id=did,
        ulos_type=ulos_type,
        origin_function=origin_function,
        dataset_group=dataset_group,
        config=cfg,
        store=store,
        paths=rt,
    )
    shacl_res, quads = kg.ingest_feature_profile(profile)
    store.mark_profile_kg_valid(profile.profile_id, shacl_res.conforms)
    typer.echo(
        json.dumps(
            {
                "design_id": profile.design_id,
                "profile_id": profile.profile_id,
                "recoverability_status": profile.recoverability_status,
                "S1": profile.structural_features["S1"].value,
                "C2_dominant": profile.color_features["C2"].value,
                "bands": len(profile.textile_bands),
                "motifs": len(profile.motifs),
                "shacl_conforms": shacl_res.conforms,
                "kg_quads_added": quads,
            },
            indent=2,
            ensure_ascii=False,
        )
    )


@app.command("import-ulospedia")
def import_ulospedia() -> None:
    """Impor klaim budaya awal dari repositori lokal Ulospedia (status awal: Tercatat)."""
    rt = RuntimePaths()
    store = DuckDBStore(rt.duckdb_path)
    kg = OxigraphKGStore(rt.oxigraph_dir)
    svc = CulturalClaimsService(store, kg, rt.ulospedia_dir)
    res = svc.import_from_ulospedia_repo()
    typer.echo(json.dumps(res, indent=2, ensure_ascii=False))


@app.command("kg-query")
def kg_query(code: str = typer.Argument(..., help="Kode query: CQ1-CQ9 atau CB1-CB5.")) -> None:
    """Jalankan Competency Question SPARQL pada Oxigraph."""
    q = COMPETENCY_QUERIES.get(code.upper())
    if not q:
        typer.echo(f"Kode query tidak dikenal: {code}", err=True)
        raise typer.Exit(1)
    kg = OxigraphKGStore()
    res = kg.query_sparql(q["sparql"])
    typer.echo(json.dumps({"code": q["code"], "title": q["title"], "result": res}, indent=2, ensure_ascii=False))


@app.command("pattern-sheet")
def pattern_sheet(design_id: str = typer.Argument(..., help="Design ID.")) -> None:
    """Bangkitkan draf lembar pola kerja PDF dari Knowledge Graph via SPARQL."""
    rt = RuntimePaths()
    store = DuckDBStore(rt.duckdb_path)
    kg = OxigraphKGStore(rt.oxigraph_dir)
    res = generate_pattern_sheet_pdf(design_id=design_id, store=store, kg=kg, paths=rt)
    typer.echo(json.dumps(res, indent=2, ensure_ascii=False))


@app.command()
def evaluate(code: str = typer.Argument("ALL", help="E1..E6 atau ALL.")) -> None:
    """Jalankan eksperimen evaluasi E1-E6 pada data aktual."""
    rt = RuntimePaths()
    store = DuckDBStore(rt.duckdb_path)
    kg = OxigraphKGStore(rt.oxigraph_dir)
    runner = EvaluationRunner(store, kg, load_config(), rt)
    if code.upper() == "ALL":
        out = {c: runner.run_experiment(c) for c in ("E1", "E2", "E3", "E4", "E5", "E6")}
    else:
        out = runner.run_experiment(code)
    typer.echo(json.dumps(out, indent=2, ensure_ascii=False))


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="Host bind."),
    port: int = typer.Option(8001, help="Port FastAPI."),
) -> None:
    """Jalankan server FastAPI TA06."""
    uvicorn.run("ta06.api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    app()
