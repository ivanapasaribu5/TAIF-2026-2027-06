"""Build the weaver guide PDF for the latest Feature Profile of a design."""

from __future__ import annotations

from pathlib import Path

from ta06.config import RuntimePaths
from ta06.storage.duckdb_store import DuckDBStore
from ta06.weaver_guide.analysis import GuideParams, build_guide
from ta06.weaver_guide.pdf import render_pdf

PUBLIC_CLAIM_STATUSES = {"Bersumber", "Terkonfirmasi"}


def generate_weaver_guide_pdf(
    design_id: str,
    store: DuckDBStore,
    paths: RuntimePaths,
    params: GuideParams | None = None,
) -> Path:
    profile = store.get_latest_profile_for_design(design_id)
    if profile is None:
        raise ValueError(f"Feature Profile tidak ditemukan untuk desain '{design_id}'. Jalankan ekstraksi terlebih dahulu.")
    guide = build_guide(profile, params)
    claims = [
        c for c in store.list_claims(ulos_type=profile.ulos_type)
        if c.get("status") in PUBLIC_CLAIM_STATUSES
    ]
    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in design_id)
    out = paths.pdfs_dir / f"panduan_penenun_{safe_id}_v{profile.version}.pdf"
    return render_pdf(guide, claims, out)
