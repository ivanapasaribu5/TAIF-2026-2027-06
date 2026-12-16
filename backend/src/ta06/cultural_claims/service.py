"""Service for managing cultural claims with provenance and SHACL-validated KG sync."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ta06.adapters.ulospedia_adapter import ImportedCulturalClaim, UlospediaAdapter
from ta06.knowledge_graph.oxigraph_store import OxigraphKGStore
from ta06.storage.duckdb_store import DuckDBStore


class CulturalClaimsService:
    """Coordinates cultural claims between UlospediaAdapter, DuckDB, and Oxigraph KG."""

    def __init__(
        self,
        store: DuckDBStore,
        kg: OxigraphKGStore,
        ulospedia_dir: Path | None = None,
    ) -> None:
        self.store = store
        self.kg = kg
        self.adapter = UlospediaAdapter(ulospedia_dir)

    def _persist_imported_claims(self, items: list[ImportedCulturalClaim]) -> dict[str, Any]:
        created_ids: list[str] = []
        kg_synced = 0
        kg_rejected = 0
        existing = self.store.list_claims()
        existing_sigs = {(c["ulos_type"], c["category"], c["statement"]) for c in existing}

        for item in items:
            sig = (item.ulos_type, item.category, item.statement)
            if sig in existing_sigs:
                continue
            src_id = self.store.upsert_source(
                title=item.source_title,
                source_type=item.source_type,
                locator=item.source_locator,
                notes="Diimpor melalui UlospediaAdapter (sumber awal klaim, bukan bukti akademik otomatis).",
            )
            cid = self.store.create_claim(
                ulos_type=item.ulos_type,
                category=item.category,
                statement=item.statement,
                source_id=src_id,
                page_or_line=item.page_or_line,
                quote=item.quote,
                context=item.context,
                status="Tercatat",
                reviewer="ulospedia_adapter",
                evidence_note="Impor awal dari Ulospedia; memerlukan pemeriksaan sumber akademik.",
            )
            created_ids.append(cid)
            existing_sigs.add(sig)

        # Sync newly created claims to Oxigraph through SHACL gate
        if created_ids:
            all_claims = {c["claim_id"]: c for c in self.store.list_claims()}
            for cid in created_ids:
                val, quads = self.kg.ingest_cultural_claim(all_claims[cid])
                if val.conforms and quads > 0:
                    kg_synced += 1
                else:
                    kg_rejected += 1

        return {
            "imported_count": len(created_ids),
            "claim_ids": created_ids,
            "kg_synced": kg_synced,
            "kg_rejected": kg_rejected,
        }

    def import_from_ulospedia_repo(self) -> dict[str, Any]:
        items = self.adapter.extract_static_repo_claims()
        res = self._persist_imported_claims(items)
        res["source"] = "ulospedia_static_repo"
        return res

    def import_from_ulospedia_api(self, max_pages: int = 2) -> dict[str, Any]:
        items, err = self.adapter.fetch_from_live_api(max_pages=max_pages)
        res = self._persist_imported_claims(items)
        res["source"] = "ulospedia_live_api"
        res["warning"] = err
        return res

    def import_from_json(self, json_path: Path) -> dict[str, Any]:
        items = self.adapter.import_from_json_file(json_path)
        res = self._persist_imported_claims(items)
        res["source"] = str(json_path)
        return res

    def add_claim(
        self,
        ulos_type: str,
        category: str,
        statement: str,
        source_title: str,
        source_type: str,
        source_locator: str,
        page_or_line: str | None,
        quote: str,
        context: str,
        relation_type: str = "mendukung",
        related_claim_id: str | None = None,
        author: str = "",
        year: str = "",
        reviewer: str = "peneliti",
    ) -> dict[str, Any]:
        src_id = self.store.upsert_source(
            title=source_title,
            source_type=source_type,
            locator=source_locator,
            author=author,
            year=year,
        )
        cid = self.store.create_claim(
            ulos_type=ulos_type,
            category=category,
            statement=statement,
            source_id=src_id,
            page_or_line=page_or_line,
            quote=quote,
            context=context,
            relation_type=relation_type,
            related_claim_id=related_claim_id,
            status="Tercatat",
            reviewer=reviewer,
            evidence_note="Pencatatan klaim manual dengan sumber terdokumentasi.",
        )
        claim = next(c for c in self.store.list_claims() if c["claim_id"] == cid)
        val, quads = self.kg.ingest_cultural_claim(claim)
        return {
            "claim": claim,
            "shacl_conforms": val.conforms,
            "kg_quads_added": quads,
            "violations": val.violations,
        }

    def transition_status(
        self,
        claim_id: str,
        new_status: str,
        reviewer: str,
        evidence_note: str,
    ) -> dict[str, Any]:
        ok = self.store.update_claim_status(claim_id, new_status, reviewer, evidence_note)
        if not ok:
            raise KeyError(f"Klaim tidak ditemukan: {claim_id}")
        claim = next(c for c in self.store.list_claims() if c["claim_id"] == claim_id)
        val, quads = self.kg.ingest_cultural_claim(claim)
        return {
            "claim": claim,
            "shacl_conforms": val.conforms,
            "kg_quads_added": quads,
        }
