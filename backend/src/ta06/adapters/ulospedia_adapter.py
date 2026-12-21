"""Read-only adapter for the Ulospedia repository and its API schema.

Supports:
1. Importing from live Ulospedia REST API (http://company.ditenun.com/api/v1) when accessible.
2. Importing from local JSON export matching the exact Ulospedia API schema.
3. Extracting verified static cultural prose present in ulospedia/src/views/EndUser/.

All imported records start with verification status 'Tercatat' (never automatically
verified) and preserve exact source provenance.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

from ta06.config import DEFAULT_ULOSPEDIA_DIR


ULOSPEDIA_API_BASE = "http://company.ditenun.com/api/v1"


class ImportedCulturalClaim(BaseModel):
    ulos_type: str
    category: str
    statement: str
    source_title: str
    source_type: str
    source_locator: str
    page_or_line: str | None = None
    quote: str
    context: str
    initial_status: str = "Tercatat"


class UlospediaAdapter:
    """Adapter for Ulospedia SPA repo and its documented external REST API."""

    def __init__(self, repo_dir: Path | None = None, api_base: str = ULOSPEDIA_API_BASE) -> None:
        self.repo_dir = Path(repo_dir or DEFAULT_ULOSPEDIA_DIR)
        self.api_base = api_base.rstrip("/")

    def is_available(self) -> bool:
        return self.repo_dir.exists() and (self.repo_dir / "src").exists()

    def status(self) -> dict[str, Any]:
        return {
            "available": self.is_available(),
            "repo_path": str(self.repo_dir),
            "api_base": self.api_base,
            "has_local_database": False,
            "note": (
                "Ulospedia adalah frontend Vue 3 SPA tanpa database lokal. "
                "Data jenis ulos (Harungguan, Sadum, Puca) tersedia melalui API eksternal "
                "atau impor JSON eksternal; teks budaya umum diekstrak dari template Vue lokal."
            ),
        }

    def extract_static_repo_claims(self) -> list[ImportedCulturalClaim]:
        """Extract actual cultural prose present in ulospedia Vue templates with file/line provenance."""
        claims: list[ImportedCulturalClaim] = []
        if not self.is_available():
            return claims

        targets = [
            (
                self.repo_dir / "src" / "views" / "EndUser" / "SejarahUlos.vue",
                "Umum (Ulos Batak)",
                "sejarah",
                "Ulospedia Repository — SejarahUlos.vue",
            ),
            (
                self.repo_dir / "src" / "views" / "EndUser" / "HomeView.vue",
                "Umum (Ulos Batak)",
                "makna_umum",
                "Ulospedia Repository — HomeView.vue",
            ),
            (
                self.repo_dir / "src" / "components" / "EndUser" / "JenisUlos.vue",
                "Umum (Ulos Batak)",
                "klasifikasi",
                "Ulospedia Repository — JenisUlos.vue",
            ),
            (
                self.repo_dir / "src" / "views" / "EndUser" / "Penenun.vue",
                "Umum (Ulos Batak)",
                "teknik_tenun",
                "Ulospedia Repository — Penenun.vue",
            ),
            (
                self.repo_dir / "src" / "views" / "EndUser" / "PenenunGedogan.vue",
                "Umum (Ulos Batak)",
                "alat_tenun_gedogan",
                "Ulospedia Repository — PenenunGedogan.vue",
            ),
            (
                self.repo_dir / "src" / "views" / "EndUser" / "PenenunATBM.vue",
                "Umum (Ulos Batak)",
                "alat_tenun_atbm",
                "Ulospedia Repository — PenenunATBM.vue",
            ),
            (
                self.repo_dir / "src" / "views" / "EndUser" / "PenenunATM.vue",
                "Umum (Ulos Batak)",
                "alat_tenun_atm",
                "Ulospedia Repository — PenenunATM.vue",
            ),
            (
                self.repo_dir / "src" / "components" / "EndUser" / "RagamUlos.vue",
                "Umum (Ulos Batak)",
                "ragam_ulos",
                "Ulospedia Repository — RagamUlos.vue",
            ),
        ]

        seen_texts: set[str] = set()
        for file_path, ulos_type, category, source_title in targets:
            if not file_path.exists():
                continue
            lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
            # Extract <p ...>...</p> blocks with line numbers
            content = "\n".join(lines)
            for match in re.finditer(r"<p[^>]*>(.*?)</p>", content, flags=re.DOTALL | re.IGNORECASE):
                raw_inner = re.sub(r"<[^>]+>", " ", match.group(1))
                cleaned = re.sub(r"\s+", " ", raw_inner).strip()
                # Filter out short UI labels or template expressions
                if len(cleaned) < 60 or "{{" in cleaned:
                    continue
                if cleaned in seen_texts:
                    continue
                seen_texts.add(cleaned)
                start_line = content[: match.start()].count("\n") + 1
                end_line = content[: match.end()].count("\n") + 1
                claims.append(
                    ImportedCulturalClaim(
                        ulos_type=ulos_type,
                        category=category,
                        statement=cleaned,
                        source_title=source_title,
                        source_type="repository_vue_template",
                        source_locator=str(file_path),
                        page_or_line=f"L{start_line}-L{end_line}",
                        quote=cleaned,
                        context="Konten statis repositori Ulospedia (sumber awal klaim, belum diverifikasi akademik).",
                        initial_status="Tercatat",
                    )
                )
        return claims

    def parse_ulos_detail_payload(
        self, payload: dict[str, Any], source_locator: str
    ) -> list[ImportedCulturalClaim]:
        """Convert an Ulospedia ulosDetail object into provenance-tracked cultural claims."""
        detail = payload.get("ulosDetail") or payload.get("ulos") or payload
        name = str(detail.get("name") or "").strip()
        if not name:
            return []

        ethnic = str(detail.get("ethnic") or detail.get("originEthnic") or "").strip()
        location = str(detail.get("location") or "").strip()
        technique = str(detail.get("technique") or "").strip()
        meaning = str(detail.get("meaning") or "").strip()
        func = str(detail.get("func") or "").strip()

        claims: list[ImportedCulturalClaim] = []
        field_map = [
            ("makna", meaning, "Bidang 'meaning' pada Ulospedia API."),
            ("fungsi", func, "Bidang 'func' pada Ulospedia API."),
            ("teknik", technique, "Bidang 'technique' pada Ulospedia API."),
            ("daerah_asal", f"Suku: {ethnic}; Lokasi: {location}".strip("; "), "Bidang 'ethnic' dan 'location' pada Ulospedia API."),
        ]
        for category, text, ctx in field_map:
            if not text or text in {"Suku: ; Lokasi:", "Suku:", "Lokasi:"}:
                continue
            claims.append(
                ImportedCulturalClaim(
                    ulos_type=name,
                    category=category,
                    statement=text,
                    source_title=f"Ulospedia API — {name}",
                    source_type="ulospedia_api",
                    source_locator=source_locator,
                    page_or_line=None,
                    quote=text,
                    context=f"{ctx} Sumber awal klaim (bukan otomatis bukti akademik).",
                    initial_status="Tercatat",
                )
            )
        return claims

    def import_from_json_file(self, json_path: Path) -> list[ImportedCulturalClaim]:
        """Import Ulospedia records from a local JSON dump."""
        raw = json.loads(json_path.read_text(encoding="utf-8"))
        items: list[dict[str, Any]]
        if isinstance(raw, list):
            items = raw
        elif isinstance(raw, dict):
            if "data" in raw and isinstance(raw["data"], dict):
                items = [raw["data"]]
            else:
                items = [raw]
        else:
            items = []

        claims: list[ImportedCulturalClaim] = []
        for item in items:
            claims.extend(self.parse_ulos_detail_payload(item, str(json_path)))
        return claims

    def fetch_from_live_api(self, timeout_s: float = 8.0, max_pages: int = 3) -> tuple[list[ImportedCulturalClaim], str | None]:
        """Attempt to fetch Ulos records from the live Ulospedia REST API."""
        claims: list[ImportedCulturalClaim] = []
        try:
            with httpx.Client(timeout=timeout_s) as client:
                for page_no in range(1, max_pages + 1):
                    list_url = f"{self.api_base}/ulospedia/client/ulos"
                    resp = client.get(list_url, params={"pageNo": page_no})
                    resp.raise_for_status()
                    body = resp.json()
                    ulos_list = body.get("data", {}).get("ulosList", {})
                    items = ulos_list.get("clientUlosResponseList", []) or []
                    for item in items:
                        uid = item.get("id")
                        if uid is None:
                            continue
                        detail_url = f"{self.api_base}/ulospedia/client/ulos/{uid}"
                        d_resp = client.get(detail_url)
                        if d_resp.status_code == 200:
                            d_body = d_resp.json().get("data", {})
                            claims.extend(self.parse_ulos_detail_payload(d_body, detail_url))
                    if ulos_list.get("isLastPage", True) or not items:
                        break
            return claims, None
        except Exception as exc:
            return claims, f"API Ulospedia tidak dapat dijangkau ({exc})"
