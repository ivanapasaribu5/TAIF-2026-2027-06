"""Skrip offline satu kali untuk membaca folder fisik lokal Modul Lidi dan Ulospedia di data/external/.

Prinsip:
- Folder data/external/ diperlakukan 100% read-only (tidak pernah dimodifikasi).
- Membaca seed_colors.py (35 kode warna digital DiTenun C001-C035, menandai kesamaan C003 & C005)
  dan menghasilkan configs/palette_ditenun.json.
- Membaca seed_characteristics.py (karakteristik visual Harungguan, Sadum, Puca) dan folder fisik
  Ulospedia (otomatis mengenali .json, .csv, .txt, serta .vue) lalu menghasilkan draf awal
  data/inputs/claims/corpus_claims.json berstatus 'Tercatat' (asal 'Ulospedia').
"""

from __future__ import annotations

import argparse
import ast
import colorsys
import csv
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Utilitas konversi warna HSV (0-360, 0-100, 0-100) -> RGB -> HEX -> CIELAB
# ---------------------------------------------------------------------------

def hsv_to_rgb255(h_deg: float, s_pct: float, v_pct: float) -> tuple[int, int, int]:
    h = (h_deg % 360.0) / 360.0
    s = max(0.0, min(100.0, s_pct)) / 100.0
    v = max(0.0, min(100.0, v_pct)) / 100.0
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return (int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))


def rgb_to_lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    r, g, b = [c / 255.0 for c in rgb]

    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    rl, gl, bl = _lin(r), _lin(g), _lin(b)
    x = (rl * 0.4124564 + gl * 0.3575761 + bl * 0.1804375) / 0.95047
    y = (rl * 0.2126729 + gl * 0.7151522 + bl * 0.0721750) / 1.00000
    z = (rl * 0.0193339 + gl * 0.1191920 + bl * 0.9503041) / 1.08883

    def _f(t: float) -> float:
        return t ** (1.0 / 3.0) if t > 0.008856 else (7.787 * t) + (16.0 / 116.0)

    fx, fy, fz = _f(x), _f(y), _f(z)
    L = (116.0 * fy) - 16.0
    a = 500.0 * (fx - fy)
    b_val = 200.0 * (fy - fz)
    return (round(L, 4), round(a, 4), round(b_val, 4))


# ---------------------------------------------------------------------------
# Parser AST aman untuk seed_colors.py & seed_characteristics.py (tanpa Django)
# ---------------------------------------------------------------------------

def _extract_assigned_literal(py_path: Path, var_name: str) -> Any:
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == var_name:
                    return ast.literal_eval(node.value)
    raise ValueError(f"Variabel '{var_name}' tidak ditemukan di {py_path}")


def parse_seed_colors(seed_colors_path: Path, external_dir: Path) -> dict[str, Any]:
    raw_colors: list[tuple[str, str]] = _extract_assigned_literal(seed_colors_path, "colors_to_seed")

    hsv_groups: dict[tuple[int, int, int], list[str]] = defaultdict(list)
    parsed_rows: list[tuple[str, tuple[int, int, int]]] = []
    for code, hsv_str in raw_colors:
        parts = [int(x.strip()) for x in hsv_str.split(",")]
        if len(parts) != 3:
            raise ValueError(f"Format HSV tidak valid untuk {code}: {hsv_str}")
        hsv_tuple = (parts[0], parts[1], parts[2])
        hsv_groups[hsv_tuple].append(code)
        parsed_rows.append((code, hsv_tuple))

    identical_groups = [
        {"hsv": list(hsv), "codes": codes}
        for hsv, codes in hsv_groups.items()
        if len(codes) > 1
    ]

    entries: list[dict[str, Any]] = []
    for code, hsv_tuple in parsed_rows:
        rgb = hsv_to_rgb255(*hsv_tuple)
        hex_code = "#{:02X}{:02X}{:02X}".format(*rgb)
        lab = rgb_to_lab(rgb)
        twins = [c for c in hsv_groups[hsv_tuple] if c != code]
        entries.append(
            {
                "code": code,
                "hsv": list(hsv_tuple),
                "rgb": list(rgb),
                "hex": hex_code,
                "lab": list(lab),
                "identical_to": twins,
            }
        )

    rel_source = seed_colors_path.relative_to(external_dir).as_posix()
    return {
        "source": f"data/external/{rel_source}",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_colors": len(entries),
        "identical_hsv_groups": identical_groups,
        "colors": entries,
    }


def parse_seed_characteristics(seed_char_path: Path) -> list[dict[str, Any]]:
    return list(_extract_assigned_literal(seed_char_path, "characteristics_to_seed"))


# ---------------------------------------------------------------------------
# Parser folder fisik Ulospedia: otomatis mengenali .json, .csv, .txt, & .vue
# ---------------------------------------------------------------------------

class _VueTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._active_tag: str | None = None
        self._buf: list[str] = []
        self.blocks: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"h1", "h2", "h3", "p", "li"}:
            self._active_tag = tag
            self._buf = []

    def handle_endtag(self, tag: str) -> None:
        if self._active_tag == tag:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if text and "{{" not in text and "}}" not in text:
                self.blocks.append((tag, text))
            self._active_tag = None
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._active_tag:
            self._buf.append(data)


def _infer_ulos_type(text: str, heading: str = "") -> str:
    combined = f"{heading} {text}".lower()
    for name in ("Harungguan", "Sadum", "Puca", "Ragidup", "Ragi Hotang", "Sibolang", "Mangiring", "Bintang Maratur"):
        if name.lower() in combined:
            return name
    return "Umum"


def _extract_claims_from_json(path: Path, rel_path: str) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else raw.get("data", raw.get("claims", raw.get("ulos", [])))
    if not isinstance(items, list):
        return []
    out: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, dict):
            text = (
                item.get("claim_text")
                or item.get("description")
                or item.get("deskripsi")
                or item.get("makna")
                or item.get("text")
            )
            if text and isinstance(text, str) and len(text.strip()) >= 20:
                ulos_type = str(item.get("ulos_type") or item.get("name") or _infer_ulos_type(text))
                out.append(
                    {
                        "ulos_type": ulos_type,
                        "topic": str(item.get("topic") or item.get("category") or path.stem),
                        "claim_text": re.sub(r"\s+", " ", text).strip(),
                        "source_file": rel_path,
                    }
                )
    return out


def _extract_claims_from_csv(path: Path, rel_path: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            text = (
                row.get("claim_text")
                or row.get("description")
                or row.get("deskripsi")
                or row.get("makna")
                or row.get("text")
                or ""
            ).strip()
            if len(text) >= 20:
                ulos_type = (row.get("ulos_type") or row.get("name") or _infer_ulos_type(text)).strip()
                out.append(
                    {
                        "ulos_type": ulos_type,
                        "topic": (row.get("topic") or path.stem).strip(),
                        "claim_text": re.sub(r"\s+", " ", text),
                        "source_file": rel_path,
                    }
                )
    return out


def _extract_claims_from_txt(path: Path, rel_path: str) -> list[dict[str, Any]]:
    content = path.read_text(encoding="utf-8", errors="ignore")
    out: list[dict[str, Any]] = []
    for para in re.split(r"\n\s*\n", content):
        cleaned = re.sub(r"\s+", " ", para).strip()
        if len(cleaned) >= 30 and not cleaned.startswith("{"):
            out.append(
                {
                    "ulos_type": _infer_ulos_type(cleaned),
                    "topic": path.stem,
                    "claim_text": cleaned,
                    "source_file": rel_path,
                }
            )
    return out


def _extract_claims_from_vue(path: Path, rel_path: str) -> list[dict[str, Any]]:
    content = path.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"<template>(.*?)</template>", content, flags=re.DOTALL | re.IGNORECASE)
    if not m:
        return []
    parser = _VueTextExtractor()
    parser.feed(m.group(1))
    out: list[dict[str, Any]] = []
    current_heading = path.stem
    for tag, text in parser.blocks:
        if tag in {"h1", "h2", "h3"}:
            current_heading = text
        elif len(text) >= 40:
            out.append(
                {
                    "ulos_type": _infer_ulos_type(text, current_heading),
                    "topic": current_heading,
                    "claim_text": text,
                    "source_file": rel_path,
                }
            )
    return out


def scan_ulospedia_folder(ulospedia_dir: Path, external_dir: Path) -> list[dict[str, Any]]:
    raw_claims: list[dict[str, Any]] = []
    for path in sorted(ulospedia_dir.rglob("*")):
        if not path.is_file():
            continue
        ext = path.suffix.lower()
        rel_path = f"data/external/{path.relative_to(external_dir).as_posix()}"
        if ext == ".json":
            raw_claims.extend(_extract_claims_from_json(path, rel_path))
        elif ext == ".csv":
            raw_claims.extend(_extract_claims_from_csv(path, rel_path))
        elif ext == ".txt":
            raw_claims.extend(_extract_claims_from_txt(path, rel_path))
        elif ext == ".vue":
            raw_claims.extend(_extract_claims_from_vue(path, rel_path))

    # Deduplikasi berdasarkan teks klaim
    seen: set[str] = set()
    final_claims: list[dict[str, Any]] = []
    for item in raw_claims:
        key = item["claim_text"].lower()
        if key in seen:
            continue
        seen.add(key)
        idx = len(final_claims) + 1
        final_claims.append(
            {
                "claim_id": f"CLM_{idx:03d}",
                "ulos_type": item["ulos_type"],
                "topic": item["topic"],
                "claim_text": item["claim_text"],
                "status": "Tercatat",
                "origin": "Ulospedia",
                "source_file": item["source_file"],
                "source_citation": None,
                "verifier_name": None,
            }
        )
    return final_claims


def ingest_local_data(external_dir: Path, palette_out: Path, claims_out: Path) -> None:
    if not external_dir.exists():
        raise FileNotFoundError(f"Folder read-only tidak ditemukan: {external_dir}")

    # 1. Modul Lidi: seed_colors.py -> configs/palette_ditenun.json
    seed_colors_matches = list(external_dir.rglob("seed_colors.py"))
    if not seed_colors_matches:
        raise FileNotFoundError(f"seed_colors.py tidak ditemukan di bawah {external_dir}")
    palette_data = parse_seed_colors(seed_colors_matches[0], external_dir)
    palette_out.parent.mkdir(parents=True, exist_ok=True)
    palette_out.write_text(json.dumps(palette_data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[OK] {palette_out} ditulis ({palette_data['total_colors']} warna, "
        f"grup HSV identik: {palette_data['identical_hsv_groups']})"
    )

    # 2. Modul Lidi: seed_characteristics.py (metadata referensi karakteristik visual)
    characteristics: list[dict[str, Any]] = []
    seed_char_matches = list(external_dir.rglob("seed_characteristics.py"))
    if seed_char_matches:
        characteristics = parse_seed_characteristics(seed_char_matches[0])
        print(f"[OK] {seed_char_matches[0].name} terbaca ({len(characteristics)} jenis ulos prioritas)")

    # 3. Ulospedia: scan .json, .csv, .txt, .vue -> data/inputs/claims/corpus_claims.json
    ulospedia_dir = external_dir / "ulospedia"
    claims: list[dict[str, Any]] = []
    if ulospedia_dir.exists():
        claims = scan_ulospedia_folder(ulospedia_dir, external_dir)
    else:
        print(f"[INFO] Folder {ulospedia_dir} belum ada; korpus klaim akan dibuat kosong.")

    corpus_payload = {
        "origin": "Ulospedia",
        "default_status": "Tercatat",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_claims": len(claims),
        "modul_lidi_characteristics": characteristics,
        "claims": claims,
    }
    claims_out.parent.mkdir(parents=True, exist_ok=True)
    claims_out.write_text(json.dumps(corpus_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] {claims_out} ditulis ({len(claims)} klaim berstatus 'Tercatat' asal 'Ulospedia')")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ingesti offline read-only Modul Lidi & Ulospedia dari data/external/"
    )
    parser.add_argument("--external-dir", type=Path, default=Path("data/external"))
    parser.add_argument("--palette-out", type=Path, default=Path("configs/palette_ditenun.json"))
    parser.add_argument("--claims-out", type=Path, default=Path("data/inputs/claims/corpus_claims.json"))
    args = parser.parse_args()
    ingest_local_data(args.external_dir, args.palette_out, args.claims_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
