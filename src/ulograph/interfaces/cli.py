"""Antarmuka baris perintah (CLI) terpadu sistem UloGraph."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ulograph.extraction.elements import run_extraction_pipeline
from ulograph.knowledge_graph.pipeline import UloGraphKG, load_claims_from_corpus
from ulograph.domain.models import (
    DesignVerification,
    FeatureProfile,
    ModuleFunction,
    UlosType,
    WeaverCheck,
    WeaverDecision,
)
from ulograph.storage.duckdb_store import DuckDBStore
from ulograph.worksheet.pdf_builder import generate_worksheet_pdf


def _make_kg(args: argparse.Namespace) -> UloGraphKG:
    return UloGraphKG(
        store_dir=Path(args.oxigraph_dir),
        reports_dir=Path(args.reports_dir),
    )


def cmd_extract(args: argparse.Namespace) -> None:
    fp, profile_path = run_extraction_pipeline(
        image_path=Path(args.image),
        design_id=args.design_id,
        ulos_type=UlosType(args.ulos_type),
        design_name=args.design_name,
        module_function=ModuleFunction(args.module),
        dataset_group=args.dataset_group,
        config_path=Path(args.config),
        output_root=Path(args.output_root),
    )
    db = DuckDBStore(db_path=Path(args.duckdb))
    db.upsert_profile(fp)
    db.close()
    print(f"[OK EXTRACT] {fp.profile_id} (v{fp.version}) -> {profile_path}")


def cmd_ingest_profile(args: argparse.Namespace) -> None:
    fp = FeatureProfile.model_validate_json(Path(args.profile).read_text(encoding="utf-8"))
    kg = _make_kg(args)
    out_v, out_l = kg.ingest_feature_profile(fp)
    if not (out_v.conforms and out_l.conforms):
        raise SystemExit(f"[GAGAL SHACL]\nVisual: {out_v.report_text}\nLinking: {out_l.report_text}")
    print(f"[OK KG PROFILE] {fp.profile_id} (+{out_v.triples_added} visual, +{out_l.triples_added} linking)")


def cmd_ingest_claims(args: argparse.Namespace) -> None:
    claims, skipped = load_claims_from_corpus(Path(args.claims))
    kg = _make_kg(args)
    out = kg.ingest_claims(claims)
    if not out.conforms:
        raise SystemExit(f"[GAGAL SHACL]\n{out.report_text}")
    print(f"[OK KG CLAIMS] {len(claims)} klaim masuk (+{out.triples_added} triple), {skipped} luar ruang lingkup dilewati")


def cmd_verify(args: argparse.Namespace) -> None:
    ver = DesignVerification(
        design_id=args.design_id,
        checks=[
            WeaverCheck(
                weaver_id=args.p1_id,
                type_decision=WeaverDecision(args.p1_type),
                motif_decision=WeaverDecision(args.p1_motif),
                color_decision=WeaverDecision(args.p1_color),
            ),
            WeaverCheck(
                weaver_id=args.p2_id,
                type_decision=WeaverDecision(args.p2_type),
                motif_decision=WeaverDecision(args.p2_motif),
                color_decision=WeaverDecision(args.p2_color),
            ),
        ],
    )
    kg = _make_kg(args)
    out = kg.ingest_verification(ver)
    if not out.conforms:
        raise SystemExit(f"[GAGAL SHACL]\n{out.report_text}")
    print(f"[OK VERIFY] {args.design_id} -> is_type_verified={ver.is_type_verified}")


def cmd_query(args: argparse.Namespace) -> None:
    kg = _make_kg(args)
    qtxt = Path(args.query_file).read_text(encoding="utf-8")
    rows = kg.run_sparql(qtxt)
    print(json.dumps(rows, indent=2, ensure_ascii=False))
    print(f"\n({len(rows)} baris)")


def cmd_worksheet(args: argparse.Namespace) -> None:
    kg = _make_kg(args)
    rec, pdf_path, trace_path = generate_worksheet_pdf(
        kg=kg,
        design_id=args.design_id,
        output_dir=Path(args.output_dir),
        config_path=Path(args.config),
    )
    print(f"[OK WORKSHEET] {rec.worksheet_id} -> PDF: {pdf_path} | Trace: {trace_path}")


def cmd_export_rdf(args: argparse.Namespace) -> None:
    kg = _make_kg(args)
    trig_p, ttl_p = kg.export_rdf(export_dir=Path(args.export_dir))
    print(f"[OK EXPORT] {trig_p} | {ttl_p}")


def cmd_run_all(args: argparse.Namespace) -> None:
    fp, profile_path = run_extraction_pipeline(
        image_path=Path(args.image),
        design_id=args.design_id,
        ulos_type=UlosType(args.ulos_type),
        design_name=args.design_name,
        module_function=ModuleFunction(args.module),
        dataset_group=args.dataset_group,
        config_path=Path(args.config),
        output_root=Path(args.output_root),
    )
    db = DuckDBStore(db_path=Path(args.duckdb))
    db.upsert_profile(fp)
    db.close()

    kg = _make_kg(args)
    out_v, out_l = kg.ingest_feature_profile(fp)
    if not (out_v.conforms and out_l.conforms):
        raise SystemExit(f"[GAGAL SHACL]\nVisual: {out_v.report_text}\nLinking: {out_l.report_text}")

    if args.claims:
        claims, _ = load_claims_from_corpus(Path(args.claims))
        if claims:
            out_c = kg.ingest_claims(claims)
            if not out_c.conforms:
                raise SystemExit(f"[GAGAL SHACL CLAIMS]\n{out_c.report_text}")

    rec, pdf_path, trace_path = generate_worksheet_pdf(
        kg=kg,
        design_id=args.design_id,
        output_dir=Path(args.output_root) / "worksheets",
        config_path=Path(args.config),
    )
    print(f"[OK RUN-ALL]")
    print(f"  Profile   : {profile_path}")
    print(f"  Worksheet : {pdf_path}")
    print(f"  Trace IRI : {trace_path}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ulograph", description="Pipeline UloGraph (RM1 -> RM2 -> PDF 11 halaman)")
    p.add_argument("--config", default="configs/params_v1.yaml")
    p.add_argument("--output-root", default="data/outputs")
    p.add_argument("--duckdb", default="data/outputs/ulograph.duckdb")
    p.add_argument("--oxigraph-dir", default="data/outputs/oxigraph_db")
    p.add_argument("--reports-dir", default="data/outputs/shacl_reports")

    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("extract", help="Ekstraksi fitur RM1 & simpan ke DuckDB")
    sp.add_argument("--image", required=True)
    sp.add_argument("--design-id", required=True)
    sp.add_argument("--ulos-type", required=True, choices=[u.value for u in UlosType])
    sp.add_argument("--design-name", required=True)
    sp.add_argument("--module", required=True, choices=[m.value for m in ModuleFunction])
    sp.add_argument("--dataset-group", default="B", choices=["A", "B"])
    sp.set_defaults(func=cmd_extract)

    sp = sub.add_parser("kg-ingest-profile", help="Validasi SHACL & simpan Feature Profile ke Oxigraph")
    sp.add_argument("--profile", required=True)
    sp.set_defaults(func=cmd_ingest_profile)

    sp = sub.add_parser("kg-ingest-claims", help="Validasi SHACL & simpan korpus klaim budaya")
    sp.add_argument("--claims", default="data/inputs/claims/corpus_claims.json")
    sp.set_defaults(func=cmd_ingest_claims)

    sp = sub.add_parser("kg-verify", help="Catat verifikasi 2 penenun")
    sp.add_argument("--design-id", required=True)
    sp.add_argument("--p1-id", default="Penenun-1")
    sp.add_argument("--p2-id", default="Penenun-2")
    sp.add_argument("--p1-type", default="sesuai", choices=[d.value for d in WeaverDecision])
    sp.add_argument("--p1-motif", default="sesuai", choices=[d.value for d in WeaverDecision])
    sp.add_argument("--p1-color", default="sesuai", choices=[d.value for d in WeaverDecision])
    sp.add_argument("--p2-type", default="sesuai", choices=[d.value for d in WeaverDecision])
    sp.add_argument("--p2-motif", default="sesuai", choices=[d.value for d in WeaverDecision])
    sp.add_argument("--p2-color", default="sesuai", choices=[d.value for d in WeaverDecision])
    sp.set_defaults(func=cmd_verify)

    sp = sub.add_parser("query", help="Jalankan kueri SPARQL dari berkas .rq")
    sp.add_argument("--query-file", required=True)
    sp.set_defaults(func=cmd_query)

    sp = sub.add_parser("worksheet", help="Hasilkan PDF 11 halaman & trace IRI JSON berversi")
    sp.add_argument("--design-id", required=True)
    sp.add_argument("--output-dir", default="data/outputs/worksheets")
    sp.set_defaults(func=cmd_worksheet)

    sp = sub.add_parser("export-rdf", help="Ekspor KG Oxigraph ke .trig dan .ttl berversi")
    sp.add_argument("--export-dir", default="data/outputs/exports_rdf")
    sp.set_defaults(func=cmd_export_rdf)

    sp = sub.add_parser("run-all", help="Jalankan alur penuh dari gambar sampai PDF 11 halaman")
    sp.add_argument("--image", required=True)
    sp.add_argument("--design-id", required=True)
    sp.add_argument("--ulos-type", required=True, choices=[u.value for u in UlosType])
    sp.add_argument("--design-name", required=True)
    sp.add_argument("--module", required=True, choices=[m.value for m in ModuleFunction])
    sp.add_argument("--dataset-group", default="B", choices=["A", "B"])
    sp.add_argument("--claims", default="data/inputs/claims/corpus_claims.json")
    sp.set_defaults(func=cmd_run_all)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()