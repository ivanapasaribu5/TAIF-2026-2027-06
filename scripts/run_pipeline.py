"""Runner demo bertahap UloGraph (Tahap 1-10) berbasis pasangan di configs/input_pairs.yaml."""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from PIL import Image
from pydantic import ValidationError
from rdflib import Graph, Literal as RDFLiteral, RDF, XSD
from skimage.color import deltaE_ciede2000

from ulograph.extraction.color import extract_color_features
from ulograph.extraction.elements import run_extraction_pipeline
from ulograph.extraction.struct import (
    extract_structural_features,
    inspect_image_file,
    recover_cell_grid,
)
from ulograph.knowledge_graph.pipeline import (
    DATA,
    GRAPH_VISUAL,
    PROV,
    ULO,
    UloGraphKG,
    load_claims_from_corpus,
)
from ulograph.domain.models import (
    ClaimStatus,
    CulturalClaim,
    DesignVerification,
    FabricAreaDivisionElement,
    FeatureMeasurement,
    FeatureProfile,
    LajurItem,
    LajurKind,
    ModuleFunction,
    ProductionScaleParams,
    RecoverabilityStatus,
    UlosType,
    WeaverCheck,
    WeaverDecision,
)
from ulograph.storage.duckdb_store import DuckDBStore
from ulograph.worksheet.weaving_plan import compress_lidi_rle
from ulograph.worksheet.pdf_builder import generate_worksheet_pdf

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Toggle sementara untuk Tahap 9 (ubah ke True bila ingin mengaktifkan kembali)
ENABLE_STAGE_9 = False

STAGE_TITLES: dict[str, str] = {
    "1": "Tahap 1 — Cek Lingkungan & Konfigurasi",
    "2": "Tahap 2 — Cek Palet Warna & Data Klaim",
    "3": "Tahap 3 — Validasi Skema Data",
    "4": "Tahap 4 — Inspeksi Berkas Gambar",
    "5": "Tahap 5 — Ekstraksi Struktur & Grid (S1–S5)",
    "6": "Tahap 6 — Ekstraksi Warna & Palet (C1–C4)",
    "7": "Tahap 7 — Simpan Profil Desain & DuckDB",
    "8": "Tahap 8 — Bangun Knowledge Graph & Validasi SHACL",
    "9": "Tahap 9 — Uji 16 Kueri SPARQL & Provenance",
    "10": "Tahap 10 — Cetak Draf Lembar Kerja (PDF 11 Halaman)",
}

def _get_stage_files(stage_num: str, pair: dict[str, Any] | None = None) -> list[tuple[str, str]]:
    p = pair or {}
    cfg_p = str(p.get("config_path", "configs/params_v1.yaml"))
    img_p = str(p.get("image_path", "-"))
    clm_p = str(p.get("claims_file", "data/inputs/claims/corpus_claims.json"))
    out_p = Path(str(p.get("output_root", "data/outputs/runs"))).as_posix()
    db_p = Path(str(p.get("shared_duckdb", "data/outputs/shared/ulograph.duckdb"))).as_posix()
    ox_p = Path(str(p.get("shared_oxigraph_dir", "data/outputs/shared/oxigraph_db"))).as_posix()

    mapping: dict[str, list[tuple[str, str]]] = {
        "1": [
            ("pyproject.toml", "Daftar 15 dependensi inti & 3 dependensi opsional sistem"),
            (cfg_p, "Buku aturan parameter ekstraksi & ukuran default lembar kerja"),
        ],
        "2": [
            ("configs/palette_ditenun.json", "Katalog 35 warna resmi DiTenun (cek C003=C005 & Delta E00)"),
            (clm_p, "Korpus klaim budaya Ulospedia & seed karakteristik Modul Lidi"),
        ],
        "3": [
            ("src/ulograph/domain/models.py", "Kontrak skema Pydantic & aturan penolakan data tidak valid"),
        ],
        "4": [
            (img_p, "Berkas gambar masukan yang diperiksa (format, dimensi, alpha, SHA-256)"),
            ("src/ulograph/extraction/struct.py", "Fungsi inspeksi metadata & sidik jari SHA-256 gambar"),
        ],
        "5": [
            (img_p, "Berkas gambar masukan untuk pemulihan grid & fitur S1-S5"),
            (cfg_p, "Parameter ambang keseragaman kotak & rasio sel ragu"),
            ("src/ulograph/extraction/struct.py", "Modul pemulihan grid sel & perhitungan fitur struktural S1-S5"),
        ],
        "6": [
            (img_p, "Berkas gambar masukan untuk analisis distribusi warna C1-C4"),
            ("configs/palette_ditenun.json", "Referensi pencocokan kandidat warna terdekat (Delta E00)"),
            ("src/ulograph/extraction/color.py", "Modul konversi CIELAB, perhitungan Delta E00, & fitur C1-C4"),
        ],
        "7": [
            ("src/ulograph/extraction/elements.py", "Orkestrator pembuat Feature Profile JSON, grid, & artefak motif"),
            ("src/ulograph/storage/duckdb_store.py", "Penyimpan tabel analitik ke basis data DuckDB terpadu"),
            (db_p, "Database DuckDB terpadu lintas semua desain & modul"),
            (out_p, "Folder versi desain (profiles/, artifacts/, grids/)"),
        ],
        "8": [
            ("knowledge_graph_assets/ontology/schema.ttl", "Ontologi 3 lapisan Knowledge Graph (PROV-O)"),
            ("knowledge_graph_assets/validation/shapes.shacl.ttl", "7 aturan gerbang validasi SHACL"),
            ("src/ulograph/knowledge_graph/pipeline.py", "Modul muat Oxigraph, validasi SHACL, & ekspor RDF"),
            (ox_p, "Graf Oxigraph terpadu lintas semua desain & modul"),
            (clm_p, "Sumber klaim budaya yang dimasukkan ke graf budaya"),
        ],
        "9": [
            ("knowledge_graph_assets/queries/", "16 kueri SPARQL (visual_cq, cultural_cb, audit, worksheet)"),
            (ox_p, "Graf Oxigraph terpadu yang dikueri (lintas semua desain)"),
        ],
        "10": [
            ("src/ulograph/worksheet/weaving_plan.py", "Penyusun rencana tenun, daftar benang, & notasi hitungan lidi"),
            ("src/ulograph/worksheet/pdf_builder.py", "Generator draf PDF 11 halaman & berkas jejak IRI JSON"),
            (f"{out_p}/worksheets", "Folder keluaran file PDF & trace_iri JSON"),
        ],
    }
    return mapping.get(stage_num, [])


STAGE_META: dict[str, tuple[str, str]] = {
    "1": (
        "Mandiri — tidak membuat file keluaran",
        "configs/params_v1.yaml dipakai ulang oleh Tahap 5, 6, 7, dan 10.",
    ),
    "2": (
        "Mandiri — tidak membuat file keluaran",
        "palette_ditenun.json dipakai di Tahap 6 & 7; corpus_claims.json dipakai di Tahap 8.",
    ),
    "3": (
        "Mandiri — uji kontrak di memori (tanpa file keluaran)",
        "models.py menjadi kontrak skema wajib bagi Tahap 4-8 dan 10.",
    ),
    "4": (
        "Baca-saja — tidak membuat file keluaran",
        "inspect_image_file() dipanggil ulang di Tahap 5, 6, dan 7 (metadata masuk ke profil, KG, & PDF hlm. 1).",
    ),
    "5": (
        "Pratinjau — menulis 2 artefak ke preview_stage5/ (bila ada grid)",
        "preview_stage5/ tidak dibaca hilir; struct.py dipanggil ulang resmi di Tahap 7 ke grids/ & artifacts/.",
    ),
    "6": (
        "Pratinjau — hanya terminal, tidak membuat file keluaran",
        "extract_color_features() dipanggil ulang utuh di Tahap 7 untuk menyimpan semua swatch & 3 kandidat DiTenun.",
    ),
    "7": (
        "Titik awal rantai file permanen (wajib sebelum Tahap 8)",
        "profiles/ -> input Tahap 8; grids/ -> dibaca Tahap 10; artifacts/ -> KG & trace_iri; ulograph.duckdb -> analisis E1-E3.",
    ),
    "8": (
        "Bangun graf permanen (wajib sebelum Tahap 9 & 10)",
        "oxigraph_db/ -> sumber tunggal Tahap 9 & 10; shacl_reports/ -> bukti audit; exports_rdf/ -> paket RDF Ulospedia.",
    ),
    "9": (
        "Baca-saja Oxigraph — tidak membuat file keluaran",
        "Kueri worksheet/ dipakai Tahap 10; hasil Tahap 10 (WorksheetDraft) memperbarui cq5.rq & prov_comp.rq.",
    ),
    "10": (
        "Membaca Tahap 7 & 8 — menulis PDF, trace_iri, & revisi balik ke Oxigraph",
        "WorksheetDraft tersimpan ke oxigraph_db/ (revisi prov:wasRevisionOf) dan terbaca ulang di Tahap 9.",
    ),
}


def _print_stage_header(stage_num: str, pair: dict[str, Any] | None = None) -> None:
    print(f"=== {STAGE_TITLES[stage_num]} ===")
    sifat, relasi = STAGE_META[stage_num]
    print(f"  Sifat Tahap     : {sifat}")
    files = _get_stage_files(stage_num, pair)
    if files:
        print("  File dipakai    :")
        for fpath, purpose in files:
            print(f"    - {fpath:<50} : {purpose}")
    print(f"  Hubungan Alur   : {relasi}")

ULOS_PREFIX_MAP: dict[str, tuple[str, str, list[str]]] = {
    "harungguan": ("Harungguan", "REAL-HAR", ["C006", "C001", "C019"]),
    "sadum": ("Sadum", "REAL-SAD", ["C007", "C001", "C018"]),
    "puca": ("Puca", "REAL-PUC", ["C010", "C020", "C031"]),
}


def load_manifest(manifest_path: Path) -> dict[str, Any]:
    if not manifest_path.exists():
        raise FileNotFoundError(f"Berkas pasangan data tidak ditemukan: {manifest_path}")
    return yaml.safe_load(manifest_path.read_text(encoding="utf-8"))


def save_active_pair_to_manifest(manifest_path: Path, pair_key: str, pair_entry: dict[str, Any] | None = None) -> None:
    """Memperbarui active_pair (dan menambahkan entri jika dari pindai otomatis) di configs/input_pairs.yaml."""
    raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    pairs = raw.setdefault("pairs", {})
    if pair_key not in pairs and pair_entry is not None:
        clean_entry = {
            k: v
            for k, v in pair_entry.items()
            if k not in {"_source", "version", "design_id", "output_root", "config_path", "weaver_verification_csv"}
        }
        pairs[pair_key] = clean_entry
    raw["active_pair"] = pair_key
    manifest_path.write_text(
        yaml.safe_dump(raw, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    print(f"[CONFIG] active_pair di {manifest_path.as_posix()} diperbarui ke: '{pair_key}'")


def build_all_pairs_catalog(manifest: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], int, int]:
    """Menggabungkan pasangan dari YAML + seluruh gambar nyata di data/external/ModulLidi/data."""
    defaults = manifest.get("defaults", {})
    catalog: dict[str, dict[str, Any]] = {}
    used_img_paths: set[str] = set()

    yaml_pairs = manifest.get("pairs", {})
    for key, val in yaml_pairs.items():
        entry = dict(val)
        entry.setdefault("output_root", defaults.get("output_root", "data/outputs/runs"))
        entry.setdefault("shared_duckdb", defaults.get("shared_duckdb", "data/outputs/shared/ulograph.duckdb"))
        entry.setdefault("shared_oxigraph_dir", defaults.get("shared_oxigraph_dir", "data/outputs/shared/oxigraph_db"))
        entry.setdefault("config_path", defaults.get("config_path", "configs/params_v1.yaml"))
        entry.setdefault("claims_file", defaults.get("claims_file", "data/inputs/claims/corpus_claims.json"))
        entry.setdefault("weaver_verification_csv", defaults.get("weaver_verification_csv", "data/inputs/group_b/weaver_verification.csv"))
        entry["_source"] = "YAML"
        catalog[key] = entry
        used_img_paths.add(Path(entry["image_path"]).as_posix().lower())

    yaml_count = len(catalog)
    auto_count = 0
    lidi_data_root = Path("data/external/ModulLidi/data")
    if lidi_data_root.exists():
        imgs = [p for p in sorted(lidi_data_root.rglob("*")) if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".svg"}]
        for img in imgs:
            norm = img.as_posix()
            if norm.lower() in used_img_paths:
                continue
            folder_key = img.parent.name.lower()
            ulos_type, base_pref, palette_codes = ULOS_PREFIX_MAP.get(
                folder_key, ("Harungguan", "REAL-ULO", ["C006", "C001", "C019"])
            )
            stem_slug = re.sub(r"[^a-zA-Z0-9]+", "_", img.stem).strip("_").lower()
            num_m = re.search(r"(\d+)$", img.stem)
            num_suffix = f"-{num_m.group(1)}" if num_m else f"-{stem_slug.upper()[:6]}"
            auto_key = f"auto_{stem_slug}"
            if auto_key in catalog:
                auto_key = f"auto_{folder_key}_{stem_slug}"
            catalog[auto_key] = {
                "description": f"Data nyata {ulos_type} ({img.name}) dari data/external/ModulLidi/data",
                "design_id_prefix": f"{base_pref}{num_suffix}",
                "design_name": f"Ulos {ulos_type} {img.stem}",
                "ulos_type": ulos_type,
                "module_function": "modul_lidi",
                "dataset_group": "B",
                "image_path": norm,
                "claims_file": defaults.get("claims_file", "data/inputs/claims/corpus_claims.json"),
                "extra_claims_file": defaults.get("extra_claims_file"),
                "yarn_palette_codes": palette_codes,
                "output_root": defaults.get("output_root", "data/outputs/runs"),
                "shared_duckdb": defaults.get("shared_duckdb", "data/outputs/shared/ulograph.duckdb"),
                "shared_oxigraph_dir": defaults.get("shared_oxigraph_dir", "data/outputs/shared/oxigraph_db"),
                "config_path": defaults.get("config_path", "configs/params_v1.yaml"),
                "weaver_verification_csv": defaults.get("weaver_verification_csv", "data/inputs/group_b/weaver_verification.csv"),
                "_source": "AUTO",
            }
            used_img_paths.add(norm.lower())
            auto_count += 1

    return catalog, yaml_count, auto_count


def interactive_pick_pair(
    manifest: dict[str, Any],
    manifest_path: Path,
    catalog: dict[str, dict[str, Any]],
    yaml_count: int,
    auto_count: int,
    stage_label: str,
    stage_arg: str = "all",
    page_size: int = 5,
) -> str | None:
    """Menu pemilih pasangan rapi serba angka 0-10 (1-5 pilih data, 6-10 navigasi/aksi)."""
    active = str(manifest.get("active_pair") or "")
    base_out = Path(manifest.get("defaults", {}).get("output_root", "data/outputs/runs"))
    all_keys = list(catalog.keys())

    # Urutkan pasangan paling relevan di atas sesuai fungsi tahap:
    # - Tahap 6 (Warna C1-C4): prioritaskan pasangan berwarna (non-modul_lidi) di atas
    # - Tahap 8, 9, 10: prioritaskan pasangan yang sudah punya folder versi (v1, v2, ...) di atas
    if stage_arg == "6":
        all_keys.sort(key=lambda k: (0 if catalog[k].get("module_function") != "modul_lidi" else 1))
    elif stage_arg in {"8", "9", "10"}:
        all_keys.sort(key=lambda k: (0 if list_existing_versions(base_out, k) else 1))

    page_size = max(1, min(page_size, 5))
    query = ""
    page = 0

    while True:
        if query:
            q = query.lower()
            filtered = [
                k for k in all_keys
                if q in k.lower()
                or q in str(catalog[k].get("ulos_type", "")).lower()
                or q in str(catalog[k].get("image_path", "")).lower()
                or q in str(catalog[k].get("design_id_prefix", "")).lower()
            ]
        else:
            filtered = all_keys

        total = len(filtered)
        total_pages = max(1, (total + page_size - 1) // page_size)
        page = max(0, min(page, total_pages - 1))
        start = page * page_size
        end = min(total, start + page_size)
        page_keys = filtered[start:end]

        print("=" * 92)
        picker_title = "PILIH GAMBAR INPUT" if stage_arg in {"4", "5", "6"} else "PILIH PASANGAN INPUT"
        print(f"{picker_title} | Target: {stage_label}")
        if stage_arg == "6":
            print("Catatan Tahap 6 : Gambar berwarna (modul_pewarnaan) diprioritaskan di atas; modul_lidi berstatus not_applicable.")
        elif stage_arg in {"8", "9", "10"}:
            print(f"Catatan Tahap {stage_arg:<2}: Pasangan yang sudah punya output versi (v1/v2) ditampilkan paling atas.")
        print(f"Total gambar  : {len(all_keys)} ({yaml_count} dari YAML + {auto_count} otomatis dari ModulLidi/data)")
        if query:
            print(f"Filter aktif  : '{query}' -> cocok {total} gambar")
        disp_start = start + 1 if total > 0 else 0
        active_img = Path(catalog[active]["image_path"]).name if active in catalog else "-"
        print(f"Default YAML  : {active_img} ({active} di {manifest_path.as_posix()})  |  Hal. {page + 1}/{total_pages} ({disp_start}-{end}/{total})")
        print("-" * 92)
        print(f"  [0] Pakai default dari {manifest_path.as_posix()} -> {active_img} ({active})")
        print("-" * 92)
        print(f"  {'No':<3} | {'Nama File Gambar':<21} | {'Jenis Ulos':<10} | {'ID Desain (Versi)':<18} | {'Modul & Sumber'}")
        print(f"  {'-' * 3}-+-{'-' * 21}-+-{'-' * 10}-+-{'-' * 18}-+-{'-' * 28}")
        for local_idx, k in enumerate(page_keys, start=1):
            item = catalog[k]
            src = item.get("_source", "YAML")
            mod_fn = item.get("module_function", "modul_lidi")
            pref = get_design_id_prefix(item, k)
            vers = list_existing_versions(base_out, k)
            v_txt = f"v{max(vers)}" if vers else "baru"
            id_ver = f"{pref} ({v_txt})"
            mark = " *AKTIF*" if k == active else ""
            img_name = Path(item["image_path"]).name
            print(f"  [{local_idx}] | {img_name:<21} | {item['ulos_type']:<10} | {id_ver:<18} | {mod_fn} [{src}]{mark}")
        if not page_keys:
            print("  (Tidak ada gambar yang cocok dengan filter)")
        print("-" * 92)
        max_item = len(page_keys)
        item_hint = f"[1-{max_item}]=Pilih" if max_item > 0 else "[0]=Pakai Default"
        print(f"Menu Angka (0-10): {item_hint} | [0/Enter]=Pakai Default ({manifest_path.as_posix()})")
        print("  [6]=Hal. Berikutnya | [7]=Hal. Sebelumnya | [8]=Cari/Reset | [9]=Simpan Default ke YAML | [10]=Batal")
        raw_in = input("Masukkan angka (0-10): ").strip()

        if raw_in == "" or raw_in == "0":
            return active
        if not raw_in.isdigit():
            print("  [PERINGATAN] Harap masukkan angka 0-10 saja.")
            continue

        choice = int(raw_in)
        if choice == 10:
            print("[BATAL] Proses dibatalkan oleh pengguna.")
            return None
        if choice == 6:
            if page + 1 < total_pages:
                page += 1
            else:
                print("  [INFO] Sudah berada di halaman terakhir.")
            continue
        if choice == 7:
            if page > 0:
                page -= 1
            else:
                print("  [INFO] Sudah berada di halaman pertama.")
            continue
        if choice == 8:
            query = input("Kata kunci pencarian (Enter kosong untuk reset): ").strip()
            page = 0
            continue
        if choice == 9:
            if not page_keys:
                print("  [PERINGATAN] Tidak ada pasangan di halaman ini untuk disimpan.")
                continue
            save_in = input(f"Masukkan nomor pasangan [1-{max_item}] yang ingin dipakai & disimpan ke YAML: ").strip()
            if save_in.isdigit():
                sel = int(save_in)
                if 1 <= sel <= max_item:
                    chosen_key = page_keys[sel - 1]
                    save_active_pair_to_manifest(manifest_path, chosen_key, catalog[chosen_key])
                    return chosen_key
            print(f"  [PERINGATAN] Nomor tidak valid. Pilih angka 1-{max_item}.")
            continue
        if 1 <= choice <= max_item:
            return page_keys[choice - 1]

        print(f"  [PERINGATAN] Angka '{choice}' tidak ada di menu. Gunakan angka 0-10.")


def resolve_pair(
    manifest: dict[str, Any],
    pair_key: str | None,
    catalog: dict[str, dict[str, Any]] | None = None,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    key = pair_key or manifest.get("active_pair")
    pairs = catalog if catalog is not None else manifest.get("pairs", {})
    if not key or key not in pairs:
        avail = ", ".join(list(pairs.keys())[:10])
        raise ValueError(f"Pasangan '{key}' tidak ditemukan. Contoh pilihan tersedia: {avail} ...")
    defaults = manifest.get("defaults", {})
    pair = dict(pairs[key])
    pair.setdefault("output_root", defaults.get("output_root", "data/outputs/runs"))
    pair.setdefault("shared_duckdb", defaults.get("shared_duckdb", "data/outputs/shared/ulograph.duckdb"))
    pair.setdefault("shared_oxigraph_dir", defaults.get("shared_oxigraph_dir", "data/outputs/shared/oxigraph_db"))
    pair.setdefault("config_path", defaults.get("config_path", "configs/params_v1.yaml"))
    pair.setdefault("claims_file", defaults.get("claims_file", "data/inputs/claims/corpus_claims.json"))
    pair.setdefault("weaver_verification_csv", defaults.get("weaver_verification_csv", "data/inputs/group_b/weaver_verification.csv"))
    return key, pair, defaults


def ensure_image_path(pair: dict[str, Any]) -> Path:
    img_path = Path(pair["image_path"])
    if img_path.exists():
        return img_path

    synth = pair.get("synthetic_if_missing")
    if not synth:
        raise FileNotFoundError(
            f"Gambar '{img_path}' tidak ditemukan. Jalankan: "
            ".\\.venv\\Scripts\\python.exe scripts\\run_pipeline.py --discover "
            "lalu perbarui image_path di configs/input_pairs.yaml."
        )

    img_path.parent.mkdir(parents=True, exist_ok=True)
    if synth == "lidi_10x":
        pat = np.array([
            [0, 0, 1, 1, 0, 0, 0, 0, 1, 1, 0, 0],
            [0, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 0],
            [1, 1, 0, 0, 1, 1, 1, 1, 0, 0, 1, 1],
            [0, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 0],
            [0, 0, 1, 1, 0, 0, 0, 0, 1, 1, 0, 0],
            [0, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 0],
            [1, 1, 0, 0, 1, 1, 1, 1, 0, 0, 1, 1],
            [0, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 0],
        ], dtype=np.uint8)
        up = np.repeat(np.repeat(pat, 10, axis=0), 10, axis=1)
        rgba = np.zeros((up.shape[0], up.shape[1], 4), dtype=np.uint8)
        rgba[up == 1] = [20, 20, 20, 255]
        Image.fromarray(rgba, "RGBA").save(img_path, format="PNG")
    elif synth == "color_3":
        colors = json.loads(Path("configs/palette_ditenun.json").read_text(encoding="utf-8"))["colors"]
        by_code = {c["code"]: c for c in colors}
        arr = np.zeros((100, 100, 3), dtype=np.uint8)
        arr[:60, :] = by_code["C001"]["rgb"]
        arr[60:90, :] = by_code["C003"]["rgb"]
        arr[90:, :] = by_code["C035"]["rgb"]
        Image.fromarray(arr, "RGB").save(img_path, format="PNG")
    else:
        raise ValueError(f"Tipe synthetic_if_missing tidak dikenal: {synth}")
    print(f"  [INFO] Sampel uji dibuat otomatis: {img_path}")
    return img_path


def find_profile_versions(profiles_dir: Path, design_id: str) -> list[tuple[int, Path]]:
    if not profiles_dir.exists():
        return []
    prefix = f"{design_id}_v"
    suffix = "_profile.json"
    found: list[tuple[int, Path]] = []
    for p in profiles_dir.glob(f"{prefix}*{suffix}"):
        mid = p.name[len(prefix) : -len(suffix)]
        if mid.isdigit():
            found.append((int(mid), p))
    found.sort(key=lambda x: x[0])
    return found


def count_pdf_pages(pdf_path: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf_path.read_bytes()))


def get_design_id_prefix(pair: dict[str, Any], pair_key: str) -> str:
    raw = str(pair.get("design_id_prefix") or pair.get("design_id") or pair_key.upper()).strip()
    return re.sub(r"-v\d+$", "", raw, flags=re.IGNORECASE)


def list_existing_versions(base_output_root: Path, pair_key: str) -> list[int]:
    pair_root = base_output_root / pair_key
    if not pair_root.exists():
        return []
    versions: list[int] = []
    for child in pair_root.iterdir():
        if child.is_dir():
            m = re.fullmatch(r"v(\d+)", child.name, flags=re.IGNORECASE)
            if m:
                versions.append(int(m.group(1)))
    return sorted(versions)


def _wipe_version_dir(version_dir: Path) -> None:
    if version_dir.exists():
        shutil.rmtree(version_dir)


def _purge_design_from_shared_stores(design_id: str, pair: dict[str, Any]) -> tuple[int, int]:
    """Bersihkan data lama design_id dari DuckDB & Oxigraph terpadu saat versi ditimpa atau dihapus."""
    removed_db = 0
    removed_quads = 0

    db_path = Path(pair.get("shared_duckdb", "data/outputs/shared/ulograph.duckdb"))
    if db_path.exists():
        db = DuckDBStore(db_path=db_path)
        try:
            removed_db = db.delete_design(design_id)
        finally:
            db.close()

    ox_dir = Path(pair.get("shared_oxigraph_dir", "data/outputs/shared/oxigraph_db"))
    if ox_dir.exists() and any(ox_dir.iterdir()):
        _release_kg_cache()
        kg = UloGraphKG(store_dir=ox_dir)
        try:
            removed_quads = kg.purge_design(design_id)
        finally:
            del kg
            _release_kg_cache()

    return removed_db, removed_quads


def resolve_versioned_pair(
    manifest: dict[str, Any],
    pair_key: str | None,
    version_arg: str = "auto",
    on_exists: str = "ask",
    stage_arg: str = "all",
    catalog: dict[str, dict[str, Any]] | None = None,
    isolated_db: bool = False,
) -> tuple[str, dict[str, Any] | None]:
    """Menentukan design_id berversi (otomatis/eksplisit) serta folder output berversi vN.

    Jika versi sudah ada, menawarkan pilihan di terminal:
      - Buat versi baru (v{next})
      - Timpa versi yang ada (hapus seluruh isi lama di folder + DuckDB + Oxigraph lalu tulis ulang)
      - Hapus versi yang sudah ada (bersihkan folder + DuckDB + Oxigraph lalu keluar)
    """
    key, pair, defaults = resolve_pair(manifest, pair_key, catalog=catalog)
    base_output_root = Path(pair["output_root"])
    prefix = get_design_id_prefix(pair, key)
    existing = list_existing_versions(base_output_root, key)
    next_v = (max(existing) + 1) if existing else 1

    explicit = version_arg.lower() != "auto"
    explicit_v: int | None = None
    if explicit:
        m = re.fullmatch(r"v?(\d+)", version_arg.strip(), flags=re.IGNORECASE)
        if not m or int(m.group(1)) < 1:
            raise ValueError(f"--version tidak valid: '{version_arg}'. Gunakan 'auto' atau angka >= 1 (mis. 1, v2).")
        explicit_v = int(m.group(1))

    # Tahap baca-saja (1, 2, 3, 4, 6) tidak membuat folder versi baru atau menimpa output
    if stage_arg in {"1", "2", "3", "4", "6"} and on_exists.lower() != "delete":
        chosen_v = explicit_v if explicit_v is not None else (max(existing) if existing else 1)
        ver_dir = base_output_root / key / f"v{chosen_v}"
        pair["version"] = chosen_v
        pair["design_id_prefix"] = prefix
        pair["design_id"] = f"{prefix}-v{chosen_v}"
        pair["output_root"] = str(ver_dir)
        return key, pair

    # Tahap lanjutan (8, 9, 10) selalu membaca folder versi yang sudah ada (jangan hapus/timpa profil Tahap 7)
    if stage_arg in {"8", "9", "10"} and on_exists.lower() != "delete":
        chosen_v = explicit_v if explicit_v is not None else (max(existing) if existing else None)
        if chosen_v is None or not (base_output_root / key / f"v{chosen_v}").exists():
            raise FileNotFoundError(
                f"Belum ada versi output untuk '{key}' (v{chosen_v or 1}) di {base_output_root / key}. "
                "Jalankan Tahap 7 atau '--all' dahulu."
            )
        ver_dir = base_output_root / key / f"v{chosen_v}"
        pair["version"] = chosen_v
        pair["design_id_prefix"] = prefix
        pair["design_id"] = f"{prefix}-v{chosen_v}"
        pair["output_root"] = str(ver_dir)
        return key, pair

    target_v = explicit_v if explicit_v is not None else (max(existing) if existing else 1)

    target_dir = base_output_root / key / f"v{target_v}"
    already_exists = target_dir.exists()

    if not already_exists:
        chosen_v = target_v
    else:
        action = on_exists.lower()
        if action == "ask":
            if sys.stdin.isatty():
                vers_str = ", ".join(f"v{v}" for v in existing)
                print(f"[VERSI] Pasangan '{key}' sudah memiliki versi: {vers_str}")
                print(f"        Versi terdeteksi: v{target_v} ({prefix}-v{target_v}) -> {target_dir.as_posix()}")
                if explicit:
                    print("Pilih tindakan:")
                    print(f"  [1] Timpa versi v{target_v} (hapus & ganti semua isi lama v{target_v})")
                    print(f"  [2] Hapus versi v{target_v} yang sudah ada (lalu keluar)")
                    print(f"  [3] Buat versi baru berikutnya (v{next_v} -> {prefix}-v{next_v})")
                    ans = input("Pilihan [1/2/3] (default 1): ").strip() or "1"
                    action = {"1": "overwrite", "2": "delete", "3": "new"}.get(ans, "overwrite")
                else:
                    print("Pilih tindakan:")
                    print(f"  [1] Buat versi baru (v{next_v} -> {prefix}-v{next_v})")
                    print(f"  [2] Timpa versi v{target_v} (hapus & ganti semua isi lama v{target_v})")
                    print(f"  [3] Hapus versi v{target_v} yang sudah ada (lalu keluar)")
                    ans = input("Pilihan [1/2/3] (default 1): ").strip() or "1"
                    action = {"1": "new", "2": "overwrite", "3": "delete"}.get(ans, "new")
            else:
                action = "overwrite" if explicit else "new"
                print(f"[VERSI] Mode non-interaktif: otomatis memilih '{action}' untuk '{key}' (v{target_v}).")

        old_design_id = f"{prefix}-v{target_v}"
        if action == "delete":
            _wipe_version_dir(target_dir)
            if not isolated_db:
                rm_db, rm_ox = _purge_design_from_shared_stores(old_design_id, pair)
                print(
                    f"[VERSI] Versi v{target_v} ({old_design_id}) telah DIHAPUS "
                    f"(folder {target_dir.as_posix()} | DuckDB -{rm_db} baris | Oxigraph -{rm_ox} quad)."
                )
            else:
                print(f"[VERSI] Versi v{target_v} ({old_design_id}) beserta seluruh outputnya di {target_dir.as_posix()} telah DIHAPUS.")
            return key, None
        elif action == "overwrite":
            _wipe_version_dir(target_dir)
            if not isolated_db:
                rm_db, rm_ox = _purge_design_from_shared_stores(old_design_id, pair)
                print(
                    f"[VERSI] Versi v{target_v} ({old_design_id}) ditimpa: "
                    f"isi lama dihapus (DuckDB -{rm_db} baris | Oxigraph -{rm_ox} quad) & akan diganti baru."
                )
            else:
                print(f"[VERSI] Versi v{target_v} ({old_design_id}) ditimpa: seluruh isi lama dihapus & akan diganti baru.")
            chosen_v = target_v
        elif action == "new":
            chosen_v = next_v
            print(f"[VERSI] Membuat versi baru: v{chosen_v} ({prefix}-v{chosen_v}).")
        else:
            raise ValueError(f"--on-exists tidak valid: '{on_exists}'. Gunakan ask | new | overwrite | delete.")

    ver_dir = base_output_root / key / f"v{chosen_v}"
    ver_dir.mkdir(parents=True, exist_ok=True)
    pair["version"] = chosen_v
    pair["design_id_prefix"] = prefix
    pair["design_id"] = f"{prefix}-v{chosen_v}"
    pair["output_root"] = str(ver_dir)
    return key, pair


def cmd_list(manifest: dict[str, Any], catalog: dict[str, dict[str, Any]], yaml_count: int, auto_count: int) -> None:
    active = manifest.get("active_pair")
    base_out = Path(manifest.get("defaults", {}).get("output_root", "data/outputs/runs"))
    print(f"=== DAFTAR PASANGAN DATA ({yaml_count} di YAML + {auto_count} otomatis dari ModulLidi/data) ===")
    for key, val in manifest.get("pairs", {}).items():
        mark = " *AKTIF*" if key == active else ""
        prefix = get_design_id_prefix(val, key)
        existing = list_existing_versions(base_out, key)
        next_v = (max(existing) + 1) if existing else 1
        vers_label = ", ".join(f"v{v}" for v in existing) if existing else "belum ada"
        print(f"  - {key}{mark}")
        print(f"      design_id={prefix}-v{next_v} (auto) | versi_ada=[{vers_label}] | ulos={val['ulos_type']} | modul={val['module_function']}")
        print(f"      gambar   ={val['image_path']}")
        print(f"      klaim    ={val.get('claims_file', manifest['defaults'].get('claims_file'))}")
    if auto_count > 0:
        print(f"\n  + {auto_count} pasangan gambar nyata tambahan tersedia otomatis di menu interaktif terminal (--all / --stage N).")


def cmd_discover(claims_path: Path) -> None:
    print("=== PEMINDAIAN DATA NYATA ===")
    lidi_root = Path("data/external/ModulLidi")
    if lidi_root.exists():
        imgs = [p for p in sorted(lidi_root.rglob("*")) if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".svg"}]
        print(f"Ditemukan {len(imgs)} gambar di {lidi_root} (menampilkan maks. 30):")
        for p in imgs[:30]:
            print(f"  {p.as_posix()}")
    else:
        print(f"Folder {lidi_root} tidak ditemukan.")

    ulospedia_root = Path("data/external/ulospedia")
    if ulospedia_root.exists():
        up_files = [
            p for p in sorted(ulospedia_root.rglob("*"))
            if p.is_file() and p.suffix.lower() in {".json", ".csv", ".txt", ".vue"}
        ]
        print(f"\nDitemukan {len(up_files)} berkas sumber Ulospedia di {ulospedia_root}:")
        for p in up_files[:20]:
            print(f"  {p.as_posix()}")
    else:
        print(f"\nFolder {ulospedia_root} tidak ditemukan.")

    if claims_path.exists():
        doc = json.loads(claims_path.read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            seed_names = [x.get("NAME") for x in doc.get("modul_lidi_characteristics", [])]
            type_cnt = Counter(c.get("ulos_type", "?") for c in doc.get("claims", []))
            status_cnt = Counter(c.get("status", "?") for c in doc.get("claims", []))
            print(f"\nKorpus klaim: {claims_path}")
            print(f"  Seed Modul Lidi ({len(seed_names)}): {seed_names}")
            print(f"  Klaim Ulospedia ({len(doc.get('claims', []))}) per ulos_type: {dict(type_cnt)}")
            print(f"  Klaim Ulospedia per status: {dict(status_cnt)}")


def stage_1(pair: dict[str, Any]) -> None:
    import importlib
    from importlib import metadata as importlib_metadata

    core_deps = [
        ("pillow", "PIL", "Citra & gambar"),
        ("numpy", "numpy", "Komputasi matriks grid"),
        ("opencv-python", "cv2", "Pemrosesan citra"),
        ("scikit-image", "skimage", "CIELAB & Delta E00"),
        ("scikit-learn", "sklearn", "Klasterisasi warna"),
        ("scipy", "scipy", "Statistik & analisis"),
        ("numba", "numba", "Percepatan komputasi grid"),
        ("duckdb", "duckdb", "Database analitik lokal"),
        ("rdflib", "rdflib", "Graf RDF & PROV-O"),
        ("pyshacl", "pyshacl", "Validasi 7 aturan SHACL"),
        ("pyoxigraph", "pyoxigraph", "Triple store Oxigraph"),
        ("pydantic", "pydantic", "Validasi kontrak data"),
        ("pyyaml", "yaml", "Konfigurasi YAML"),
        ("typer", "typer", "Antarmuka CLI"),
        ("reportlab", "reportlab", "Generator PDF 11 halaman"),
    ]
    optional_deps = [
        ("fastapi", "fastapi", "API opsional"),
        ("granian", "granian", "Server ASGI opsional"),
        ("cairosvg", "cairosvg", "Rasterisasi SVG opsional"),
    ]

    cfg = yaml.safe_load(Path(pair["config_path"]).read_text(encoding="utf-8"))
    ext = cfg["extraction"]
    _print_stage_header("1", pair)
    print(f"  Python          : {sys.version.split()[0]} ({sys.executable})")
    print(f"  Pasangan aktif  : {pair['design_id']} ({pair['ulos_type']} / {pair['module_function']})")
    print(f"  Buku aturan     : {pair['config_path']} (versi={cfg['config_version']} | status={cfg['status']})")
    print(f"  Jenis ulos      : {cfg['domain']['ulos_types']}")
    print(f"  Parameter kunci : max_ambig={ext['max_ambiguous_cell_ratio']['value']}, max_exact_colors={ext['max_exact_color_count']['value']}, merge_dE00={ext['color_merge_delta_e00']['value']}")
    print(f"  Defaults lembar : {cfg.get('worksheet_defaults', {})}")

    print("\n  [Pengecekan 15 Dependensi Inti (pyproject.toml)]")
    missing_core: list[str] = []
    for pkg_name, import_name, role in core_deps:
        try:
            importlib.import_module(import_name)
            try:
                ver = importlib_metadata.version(pkg_name)
            except importlib_metadata.PackageNotFoundError:
                ver = "terpasang"
            print(f"    [OK]     {pkg_name:<15} v{ver:<10} - {role}")
        except Exception:
            missing_core.append(pkg_name)
            print(f"    [HILANG] {pkg_name:<15} {'-':<11} - {role}")

    print("\n  [Dependensi Opsional]")
    for pkg_name, import_name, role in optional_deps:
        try:
            importlib.import_module(import_name)
            try:
                ver = importlib_metadata.version(pkg_name)
            except importlib_metadata.PackageNotFoundError:
                ver = "terpasang"
            print(f"    [OK]       {pkg_name:<13} v{ver:<10} - {role}")
        except Exception:
            print(f"    [OPSIONAL] {pkg_name:<13} {'belum ada':<11} - {role}")

    if missing_core:
        raise RuntimeError(f"Dependensi inti belum terpasang: {', '.join(missing_core)}. Jalankan: pip install -e .")
    print(f"\n  [OK] Semua {len(core_deps)}/{len(core_deps)} dependensi inti siap dipakai.")


def stage_2(pair: dict[str, Any]) -> None:
    _print_stage_header("2", pair)
    pal_doc = json.loads(Path("configs/palette_ditenun.json").read_text(encoding="utf-8"))
    colors = pal_doc["colors"]
    by_code = {c["code"]: c for c in colors}
    pairs = []
    for i in range(len(colors)):
        for j in range(i + 1, len(colors)):
            if colors[i]["hsv"] == colors[j]["hsv"]:
                continue
            de = float(deltaE_ciede2000(np.array(colors[i]["lab"], float), np.array(colors[j]["lab"], float)))
            pairs.append((de, colors[i]["code"], colors[j]["code"]))
    pairs.sort()
    lt10 = sum(1 for de, *_ in pairs if de < 10.0)
    c35_ok = by_code["C003"]["hsv"] == by_code["C005"]["hsv"]
    print(f"  Palet DiTenun   : {len(colors)} warna | Cek C003 & C005: {'[OK] Identik (18, 75, 44)' if c35_ok else '[PERINGATAN] Berbeda'}")
    print(f"  Delta E00 min   : {pairs[0][0]:.2f} ({pairs[0][1]}-{pairs[0][2]}) | pasangan <10: {lt10}")

    claims_path = Path(pair["claims_file"])
    claims, skipped = load_claims_from_corpus(claims_path)
    matching = [c for c in claims if c.ulos_type.value == pair["ulos_type"]]
    print(f"  Valid lingkup   : {len(claims)} klaim (dilewati luar lingkup/Umum: {skipped})")
    print(f"  Cocok {pair['ulos_type']:<10}: {len(matching)} klaim")
    for mc in matching[:3]:
        snip = (mc.statement[:82] + "...") if len(mc.statement) > 85 else mc.statement
        print(f"    - [{mc.claim_id}] ({mc.status.value} | asal={mc.origin or '-'}): {snip}")
    if pair.get("extra_claims_file"):
        ep = Path(pair["extra_claims_file"])
        extra = json.loads(ep.read_text(encoding="utf-8"))
        print(f"  Klaim tambahan  : {ep} ({len(extra)} entri)")
    print("  [OK] Katalog warna & korpus klaim berhasil diverifikasi.")


def stage_3() -> None:
    _print_stage_header("3")
    assert "version" in FeatureProfile.model_fields and "previous_profile_id" in FeatureProfile.model_fields

    checks = [
        ("exact tanpa nilai", lambda: FeatureMeasurement(code="S1", value=None, status=RecoverabilityStatus.EXACT)),
        ("not_recoverable bernilai", lambda: FeatureMeasurement(code="S1", value=0.5, status=RecoverabilityStatus.NOT_RECOVERABLE)),
        ("lajur tumpang tindih", lambda: FabricAreaDivisionElement(
            lajurs=[
                LajurItem(lajur_id="LAJ-01", order_index=0, row_start=0, row_end=5, kind=LajurKind.TEPI),
                LajurItem(lajur_id="LAJ-02", order_index=1, row_start=5, row_end=10, kind=LajurKind.BADAN),
            ],
            status=RecoverabilityStatus.EXACT,
        )),
        ("Bersumber tanpa kutipan", lambda: CulturalClaim(
            claim_id="CLM-BAD", ulos_type=UlosType.HARUNGGUAN, category="fungsi",
            statement="Uji tanpa kutipan", status=ClaimStatus.BERSUMBER, evidences=[],
        )),
    ]
    for label, fn in checks:
        try:
            fn()
            raise AssertionError(f"'{label}' seharusnya ditolak!")
        except ValidationError:
            print(f"  [OK ditolak] {label}")

    v_ok = DesignVerification(design_id="D1", checks=[
        WeaverCheck(weaver_id="P1", type_decision=WeaverDecision.SESUAI, motif_decision=WeaverDecision.SESUAI, color_decision=WeaverDecision.SESUAI),
        WeaverCheck(weaver_id="P2", type_decision=WeaverDecision.SESUAI, motif_decision=WeaverDecision.SESUAI, color_decision=WeaverDecision.TIDAK_YAKIN),
    ])
    v_no = DesignVerification(design_id="D2", checks=[
        WeaverCheck(weaver_id="P1", type_decision=WeaverDecision.SESUAI, motif_decision=WeaverDecision.SESUAI, color_decision=WeaverDecision.SESUAI),
        WeaverCheck(weaver_id="P2", type_decision=WeaverDecision.TIDAK_SESUAI, motif_decision=WeaverDecision.SESUAI, color_decision=WeaverDecision.SESUAI),
    ])
    assert v_ok.is_type_verified and not v_no.is_type_verified
    print("  [OK] Logika verifikasi 2 penenun & field versioning aktif.")


def stage_4(pair: dict[str, Any]) -> None:
    _print_stage_header("4", pair)
    img_path = ensure_image_path(pair)
    insp = inspect_image_file(img_path)
    alpha_txt = "Ya (RGBA / berlatar transparan)" if insp.has_alpha else "Tidak (RGB / Grayscale)"
    jpeg_txt = "Ya (Lossy JPEG)" if insp.compression_detected else "Tidak (Lossless PNG)"
    print(f"  Nama File        : {img_path.name}")
    print(f"  Lokasi Lengkap   : {img_path.as_posix()}")
    print(f"  Format & Dimensi : {insp.image_format} | {insp.width_px}x{insp.height_px} px")
    print(f"  Kanal Transparan : {alpha_txt}")
    print(f"  Kompresi JPEG    : {jpeg_txt}")
    print(f"  SHA-256          : {insp.sha256[:24]}... (panjang={len(insp.sha256)} karakter)")
    print("  [OK] Berkas gambar valid, utuh, dan siap masuk ke tahap ekstraksi.")


def stage_5(pair: dict[str, Any]) -> None:
    _print_stage_header("5", pair)
    cfg = yaml.safe_load(Path(pair["config_path"]).read_text(encoding="utf-8"))
    ext = cfg["extraction"]
    insp = inspect_image_file(ensure_image_path(pair))
    mod = ModuleFunction(pair["module_function"])
    rec = recover_cell_grid(insp, mod, ext)
    preview_art = Path(pair["output_root"]) / "preview_stage5"
    sf, art = extract_structural_features(
        insp=insp, recovery=rec, params=ext,
        design_id=pair["design_id"], activity_id=f"ACT-PREVIEW-S5-v{pair.get('version', 1)}",
        artifacts_dir=preview_art, version=int(pair.get("version", 1)),
    )
    print(f"  Status grid : {rec.status.value} | Catatan: {rec.status_reason or 'grid seragam penuh'}")
    if rec.grid is not None and rec.status in (RecoverabilityStatus.EXACT, RecoverabilityStatus.APPROXIMATE):
        print(f"  Sel & grid  : {rec.cell_w}x{rec.cell_h} px | matriks={rec.grid.shape} | rasio ragu={rec.ambiguous_ratio}")
        struct_items = [
            ("Kepadatan motif (S1)", sf.s1_density),
            ("Ketebalan garis horizontal (S2h)", sf.s2h_horizontal_thickness),
            ("Ketebalan garis vertikal (S2v)", sf.s2v_vertical_thickness),
            ("Periodisitas horizontal (S3h)", sf.s3h_horizontal_periodicity),
            ("Periodisitas vertikal (S3v)", sf.s3v_vertical_periodicity),
            ("Jumlah komponen motif (S4_count)", sf.s4_component_count),
            ("Proporsi motif kecil (S4_small_ratio)", sf.s4_small_motif_ratio),
            ("Keragaman bentuk motif (S4_shape_diversity)", sf.s4_shape_diversity),
            ("Rasio baris unik (S5_unique_row_ratio)", sf.s5_unique_row_ratio),
            ("Rata-rata jarak Hamming antarbaris (S5_hamming)", sf.s5_mean_hamming_distance),
        ]
        print("  Fitur Struktural (S1–S5):")
        for label, meas in struct_items:
            val_txt = "-" if meas.value is None else f"{meas.value}"
            print(f"    - {label:<48} : {val_txt} ({meas.status.value})")
        if sf.n_horizontal_runs and sf.n_non_ambiguous_cells:
            derived = (sf.n_horizontal_runs * float(sf.s2h_horizontal_thickness.value)) / sf.n_non_ambiguous_cells
            print(f"  Cek turunan : |S1 - N_runs*S2h/N_valid| = {abs(float(sf.s1_density.value) - derived):.8f}")
        if art:
            print(f"  Output Folder : {preview_art.as_posix()}/")
            print(f"    - JSON Komponen : {Path(art.components_json_path).as_posix()}")
            print(f"    - Atlas PNG     : {Path(art.atlas_png_path).as_posix()}")
        print("  [OK] Ekstraksi struktur & grid S1-S5 berhasil (2 file artefak pratinjau tersimpan).")
    else:
        print(f"  Kepadatan motif (S1) : {sf.s1_density.value} ({sf.s1_density.status.value}) | Artefak: {art}")
        print("  [OK] Tahap 5 selesai (fitur struktural memang tidak berlaku untuk modul ini).")


def stage_6(pair: dict[str, Any]) -> None:
    _print_stage_header("6", pair)
    cfg = yaml.safe_load(Path(pair["config_path"]).read_text(encoding="utf-8"))
    ext = cfg["extraction"]
    pal_path = Path(cfg["domain"]["palette_reference"]["file"])
    insp = inspect_image_file(ensure_image_path(pair))
    res = extract_color_features(insp, ModuleFunction(pair["module_function"]), ext, pal_path)
    print(f"  Status palet: {res.palette_element.status.value} | Alasan: {res.palette_element.status_reason}")
    if res.palette_element.colors:
        c1_sum = sum(res.color_features.c1_color_distribution.value.values())
        print(f"  C1 sum={c1_sum:.6f} | C2={res.color_features.c2_dominant_color.value} | C3={res.color_features.c3_accent_colors.value}")
        print(f"  C4 max={res.color_features.c4_max_contrast_delta_e00.value} | C4 mean={res.color_features.c4_weighted_mean_contrast_delta_e00.value}")
        for sw in res.palette_element.colors[:6]:
            top = sw.nearest_candidates[0] if sw.nearest_candidates else None
            cand_txt = f"{top.palette_code} eq={top.equivalent_codes} dE00={top.delta_e00}" if top else "-"
            print(f"    Swatch {sw.hex_code} ({sw.area_ratio:.1%}) -> {cand_txt}")
        print("  [OK] Ekstraksi warna C1-C4 & pencocokan palet DiTenun berhasil.")
    else:
        print("  [OK] Normal untuk gambar hitam-putih/grayscale Modul Lidi (warna C1-C4 berstatus not_applicable).")


def stage_7(pair: dict[str, Any]) -> None:
    _print_stage_header("7", pair)
    out_root = Path(pair["output_root"])
    db_path = Path(pair["shared_duckdb"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    fp, profile_path = run_extraction_pipeline(
        image_path=ensure_image_path(pair),
        design_id=pair["design_id"],
        ulos_type=UlosType(pair["ulos_type"]),
        design_name=pair["design_name"],
        module_function=ModuleFunction(pair["module_function"]),
        dataset_group=pair.get("dataset_group", "B"),
        config_path=Path(pair["config_path"]),
        output_root=out_root,
    )
    db = DuckDBStore(db_path=db_path)
    db.upsert_profile(fp)
    counts = {
        tbl: db.con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        for tbl in ("designs", "extraction_runs", "feature_values", "palette_colors", "lajurs", "motifs")
    }
    vers = db.con.execute(
        "SELECT profile_id, version, previous_profile_id FROM extraction_runs WHERE design_id = ? ORDER BY version",
        [pair["design_id"]],
    ).fetchall()
    db.close()
    s1_ok = fp.check_derived_s1_s2h_consistency()
    s1_txt = "[OK] Konsisten (lulus toleransi 0.001)" if s1_ok is True else ("- (tidak berlaku)" if s1_ok is None else "[PERINGATAN] Selisih di atas toleransi")
    print(f"  Profile JSON   : {profile_path.as_posix()}")
    dg = fp.design_elements.digital_grid
    if dg.grid_file_path:
        print(f"  Grid JSON      : {Path(dg.grid_file_path).as_posix()} (SHA={(dg.grid_file_sha256 or '-')[:12]}...)")
    art_ref = getattr(fp.design_elements.motif_detail, "artifact", None)
    if art_ref is not None:
        print(f"  Artefak JSON   : {Path(art_ref.components_json_path).as_posix()}")
        print(f"  Artefak Atlas  : {Path(art_ref.atlas_png_path).as_posix()}")
    print(f"  DuckDB Terpadu : {db_path.as_posix()}")
    print(f"  Versi desain   : {vers}")
    print(f"  Total DuckDB   : {counts}")
    print(f"  Cek S1-S2h     : {s1_txt}")
    print("  [OK] Feature Profile JSON & database DuckDB terpadu berhasil diperbarui.")


def _load_weaver_verification_from_csv(csv_path: Path, design_id: str, prefix: str) -> dict[str, Any] | None:
    """Membaca verifikasi 2 penenun dari data/inputs/group_b/weaver_verification.csv bila baris tersedia."""
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return None
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            row_key = str(row.get("design_id_prefix") or row.get("design_id") or "").strip()
            if row_key in {design_id, prefix}:
                if not row.get("p1_id") or not row.get("p2_id"):
                    continue
                return {
                    "enabled": True,
                    "p1": {
                        "id": row["p1_id"].strip(),
                        "type": row["p1_type"].strip(),
                        "motif": row["p1_motif"].strip(),
                        "color": row["p1_color"].strip(),
                    },
                    "p2": {
                        "id": row["p2_id"].strip(),
                        "type": row["p2_type"].strip(),
                        "motif": row["p2_motif"].strip(),
                        "color": row["p2_color"].strip(),
                    },
                }
    return None


_KG_CACHE: dict[str, UloGraphKG] = {}


def _release_kg_cache() -> None:
    """Lepaskan seluruh handle Oxigraph/RocksDB segera agar tidak menahan file LOCK di Windows."""
    import gc

    _KG_CACHE.clear()
    gc.collect()


def _get_kg(pair: dict[str, Any]) -> UloGraphKG:
    out_root = Path(pair["output_root"])
    store_dir = Path(pair["shared_oxigraph_dir"])
    store_dir.parent.mkdir(parents=True, exist_ok=True)
    cache_key = str(store_dir.resolve())
    if cache_key not in _KG_CACHE:
        _KG_CACHE[cache_key] = UloGraphKG(
            store_dir=store_dir,
            reports_dir=out_root / "shacl_reports",
        )
    else:
        _KG_CACHE[cache_key].reports_dir = out_root / "shacl_reports"
    return _KG_CACHE[cache_key]


def stage_8(pair: dict[str, Any]) -> None:
    _print_stage_header("8", pair)
    out_root = Path(pair["output_root"])
    versions = find_profile_versions(out_root / "profiles", pair["design_id"])
    if not versions:
        raise FileNotFoundError(f"Belum ada Feature Profile untuk '{pair['design_id']}'. Jalankan Tahap 7 dahulu.")

    kg = _get_kg(pair)
    for ver_num, ppath in versions:
        fp = FeatureProfile.model_validate_json(ppath.read_text(encoding="utf-8"))
        out_v, out_l = kg.ingest_feature_profile(fp)
        assert out_v.conforms, f"Visual SHACL gagal (v{ver_num}):\n{out_v.report_text}"
        assert out_l.conforms, f"Linking SHACL gagal (v{ver_num}):\n{out_l.report_text}"
        print(f"  [OK KG] {fp.profile_id} (+{out_v.triples_added} visual, +{out_l.triples_added} linking)")

    wv = pair.get("weaver_verification") or _load_weaver_verification_from_csv(
        Path(pair.get("weaver_verification_csv", "data/inputs/group_b/weaver_verification.csv")),
        pair["design_id"],
        pair.get("design_id_prefix", pair["design_id"]),
    ) or {}
    if wv.get("enabled"):
        p1, p2 = wv["p1"], wv["p2"]
        ver = DesignVerification(
            design_id=pair["design_id"],
            checks=[
                WeaverCheck(weaver_id=p1["id"], type_decision=WeaverDecision(p1["type"]), motif_decision=WeaverDecision(p1["motif"]), color_decision=WeaverDecision(p1["color"])),
                WeaverCheck(weaver_id=p2["id"], type_decision=WeaverDecision(p2["type"]), motif_decision=WeaverDecision(p2["motif"]), color_decision=WeaverDecision(p2["color"])),
            ],
        )
        out_ver = kg.ingest_verification(ver)
        assert out_ver.conforms, out_ver.report_text
        print(f"  [OK VERIFY] {pair['design_id']} -> is_type_verified={ver.is_type_verified}")

    claims, skipped = load_claims_from_corpus(Path(pair["claims_file"]))
    out_c = kg.ingest_claims(claims, label=f"claims_{pair['design_id']}")
    assert out_c.conforms, out_c.report_text
    print(f"  [OK CLAIMS] {len(claims)} klaim masuk (dilewati luar lingkup/Umum: {skipped})")

    if pair.get("extra_claims_file"):
        ep = Path(pair["extra_claims_file"])
        extra_claims, _ = load_claims_from_corpus(ep)
        out_ec = kg.ingest_claims(extra_claims, label=f"extra_claims_{pair['design_id']}")
        assert out_ec.conforms, out_ec.report_text
        print(f"  [OK EXTRA CLAIMS] {len(extra_claims)} klaim dari {ep}")

    # Uji 7 kasus negatif SHACL (R1-R7)
    did = pair["design_id"]
    neg_cases: list[tuple[str, Graph]] = []

    g1 = Graph()
    g1.add((DATA["bad/fp1"], RDF.type, ULO.FeatureProfile))
    g1.add((DATA["bad/fp1"], ULO.profileVersion, RDFLiteral(1, datatype=XSD.integer)))
    neg_cases.append(("r1_fp_tanpa_aktivitas", g1))

    g2 = Graph()
    g2.add((DATA["bad/f1"], RDF.type, ULO.Feature))
    g2.add((DATA["bad/f1"], ULO.recoverabilityStatus, RDFLiteral("not_recoverable")))
    g2.add((DATA["bad/f1"], ULO.featureValue, RDFLiteral(0.5, datatype=XSD.double)))
    neg_cases.append(("r2_nr_bernilai", g2))

    g3 = Graph()
    g3.add((DATA["bad/fp3"], RDF.type, ULO.FeatureProfile))
    g3.add((DATA["bad/fp3"], ULO.profileVersion, RDFLiteral(1, datatype=XSD.integer)))
    g3.add((DATA["bad/act3"], RDF.type, ULO.ExtractionActivity))
    g3.add((DATA["bad/fp3"], PROV.wasGeneratedBy, DATA["bad/act3"]))
    for idx, (s, e) in enumerate([(0, 5), (5, 9)]):
        lu = DATA[f"bad/laj{idx}"]
        g3.add((lu, RDF.type, ULO.Lajur))
        g3.add((lu, ULO.orderIndex, RDFLiteral(idx, datatype=XSD.integer)))
        g3.add((lu, ULO.rowStart, RDFLiteral(s, datatype=XSD.integer)))
        g3.add((lu, ULO.rowEnd, RDFLiteral(e, datatype=XSD.integer)))
        g3.add((DATA["bad/fp3"], ULO.hasLajur, lu))
    neg_cases.append(("r3_lajur_overlap", g3))

    g4 = Graph()
    g4.add((DATA["bad/clm4"], RDF.type, ULO.CulturalClaim))
    g4.add((DATA["bad/clm4"], ULO.claimStatus, RDFLiteral("Bersumber")))
    neg_cases.append(("r4_bersumber_tanpa_bukti", g4))

    g5 = Graph()
    g5.add((DATA["bad/ws2"], RDF.type, ULO.WorksheetDraft))
    g5.add((DATA["bad/ws2"], ULO.worksheetVersion, RDFLiteral(2, datatype=XSD.integer)))
    g5.add((DATA["bad/ws2"], ULO.derivedFromProfile, DATA[f"profile/FP-{did}-v1"]))
    neg_cases.append(("r5_revisi_lembar_tanpa_prev", g5))

    g6 = Graph()
    g6.add((DATA["bad/art6"], RDF.type, ULO.MotifArtifact))
    g6.add((DATA["bad/art6"], ULO.componentsJsonPath, RDFLiteral("x.json")))
    g6.add((DATA["bad/art6"], ULO.atlasPngPath, RDFLiteral("x.png")))
    g6.add((DATA["bad/art6"], PROV.wasGeneratedBy, DATA["bad/act6"]))
    neg_cases.append(("r6_artefak_tanpa_hash", g6))

    g7 = Graph()
    g7.add((DATA["bad/f7a"], RDF.type, ULO.Feature))
    g7.add((DATA["bad/f7a"], ULO.recoverabilityStatus, RDFLiteral("not_recoverable")))
    g7.add((DATA["bad/f7b"], RDF.type, ULO.Feature))
    g7.add((DATA["bad/f7b"], ULO.recoverabilityStatus, RDFLiteral("exact")))
    g7.add((DATA["bad/f7b"], ULO.featureValue, RDFLiteral(0.3, datatype=XSD.double)))
    g7.add((DATA["bad/rel7"], RDF.type, ULO.FeatureRelation))
    g7.add((DATA["bad/rel7"], ULO.sourceFeature, DATA["bad/f7a"]))
    g7.add((DATA["bad/rel7"], ULO.targetFeature, DATA["bad/f7b"]))
    g7.add((DATA["bad/rel7"], ULO.relationType, RDFLiteral("turunan")))
    g7.add((DATA["bad/rel7"], ULO.relationValue, RDFLiteral(0.0, datatype=XSD.double)))
    g7.add((DATA["bad/rel7"], ULO.relationMethod, RDFLiteral("test")))
    g7.add((DATA["bad/rel7"], PROV.wasGeneratedBy, DATA["bad/act7"]))
    neg_cases.append(("r7_relasi_libatkan_nr", g7))

    for name, g in neg_cases:
        res = kg.validate_and_commit(g, GRAPH_VISUAL, label=f"neg_{name}")
        assert not res.conforms, f"GAGAL: kasus negatif '{name}' seharusnya ditolak!"
        print(f"  [OK ditolak] {name} -> {res.report_file.name if res.report_file else '-'}")

    trig_p, ttl_p = kg.export_rdf(
        export_dir=out_root / "exports_rdf",
        stem=f"ulograph_knowledge_graph_{pair['design_id']}",
    )
    print(f"  [OK EXPORT] {trig_p} | {ttl_p}")
    _render_oxigraph_ascii_graph(kg, pair, trig_path=trig_p, ttl_path=ttl_p)


def _render_oxigraph_ascii_graph(
    kg: UloGraphKG,
    pair: dict[str, Any],
    trig_path: Path | None = None,
    ttl_path: Path | None = None,
) -> None:
    """Menampilkan visualisasi struktur graf Oxigraph (ASCII tree) lengkap dengan bukti file, warna, & klaim budaya."""
    did = pair["design_id"]
    ox_path = Path(pair["shared_oxigraph_dir"]).as_posix()
    total_quads = len(kg.store)
    ulo_ns = str(ULO)
    design_rows = kg.run_sparql(
        f"PREFIX ulo: <{ulo_ns}> SELECT (COUNT(DISTINCT ?d) AS ?n) WHERE {{ ?d a ulo:DesignImage . }}"
    )
    total_designs = int(design_rows[0]["n"]) if design_rows else 0

    bundle = kg.fetch_worksheet_bundle(did)
    hdr = bundle.get("header", {})
    feats = bundle.get("features", {})
    lajurs = bundle.get("lajurs", [])
    motifs = bundle.get("motifs", [])
    palette = bundle.get("palette", [])

    # Tarik bukti klaim budaya nyata yang terhubung ke jenis ulos desain ini
    claim_rows = kg.run_sparql(
        f"""
        PREFIX ulo: <{ulo_ns}>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        SELECT ?cid ?st ?orig ?cat ?stmt WHERE {{
            ?c a ulo:CulturalClaim ;
               ulo:claimId ?cid ;
               ulo:claimStatus ?st ;
               ulo:claimCategory ?cat ;
               ulo:claimStatement ?stmt ;
               ulo:aboutUlosType ?ut .
            ?ut rdfs:label ?lbl .
            OPTIONAL {{ ?c ulo:claimOrigin ?orig . }}
            FILTER(LCASE(STR(?lbl)) = "{pair['ulos_type'].lower()}")
        }} ORDER BY ?cid
        """
    )

    def _fmt_f(code: str, display: str | None = None) -> str:
        lbl = display or code
        f = feats.get(code)
        if not f:
            return f"{lbl}=-"
        val = f.get("featureValue")
        st = f.get("recoverabilityStatus", "-")
        if val is None or val == "":
            return f"{lbl}={st}"
        try:
            num = float(val)
            num_s = f"{int(num)}" if num.is_integer() and lbl == "S4" else f"{num:.3f}"
            return f"{lbl}={num_s}({st[:3]})"
        except (TypeError, ValueError):
            return f"{lbl}={val}"

    struct_specs = [
        ("S1", "Kepadatan motif (S1)"),
        ("S2h", "Ketebalan garis horizontal (S2h)"),
        ("S2v", "Ketebalan garis vertikal (S2v)"),
        ("S3h", "Periodisitas horizontal (S3h)"),
        ("S3v", "Periodisitas vertikal (S3v)"),
        ("S4_count", "Jumlah komponen motif (S4_count)"),
        ("S4_small_ratio", "Proporsi motif kecil (S4_small_ratio)"),
        ("S4_shape_diversity", "Keragaman bentuk motif (S4_shape_diversity)"),
        ("S5_unique_row_ratio", "Rasio baris unik (S5_unique_row_ratio)"),
        ("S5_hamming", "Rata-rata jarak Hamming antarbaris (S5_hamming)"),
    ]

    prof_iri = str(hdr.get("profile", "-")).split("/")[-1]
    act_iri = str(hdr.get("activity", "-")).split("/")[-1]
    grid_st = hdr.get("gridStatus") or "-"
    grid_file = Path(str(hdr["gridFilePath"])).name if hdr.get("gridFilePath") else "-"
    grid_sha = (hdr.get("gridFileSha256") or "-")[:12]
    art_json = Path(str(hdr["componentsJsonPath"])).name if hdr.get("componentsJsonPath") else "-"
    art_png = Path(str(hdr["atlasPngPath"])).name if hdr.get("atlasPngPath") else "-"
    art_sha = (hdr.get("artifactSha256") or "-")[:12]
    img_name = Path(pair["image_path"]).name
    img_sha = (hdr.get("imageSha256") or "-")[:12]
    verified = hdr.get("isTypeVerified")
    ver_txt = "Terverifikasi 2 Penenun" if str(verified).lower() == "true" else "Belum diverifikasi penenun"

    print("\n  --- VISUALISASI GRAF OXIGRAPH (BUKTI DATA NYATA) ---")
    print(f"  Store Terpadu : {ox_path} (Total Desain: {total_designs} | Total Quad: {total_quads})")
    print(f"  [ulo:DesignImage] data:image/{did}  (Ulos={pair['ulos_type']} | Modul={pair['module_function']})")
    print(f"   |-- Berkas Gambar       --> {img_name} ({Path(pair['image_path']).as_posix()} | SHA={img_sha}...)")
    print(f"   |-- prov:wasGeneratedBy --> [ulo:ExtractionActivity] {act_iri}")
    print(f"   |-- ulo:hasProfile      --> [ulo:FeatureProfile] {prof_iri}")
    print("   |    |-- Struktur (S1–S5):")
    for fcode, flabel in struct_specs:
        fobj = feats.get(fcode)
        if not fobj:
            continue
        fval = fobj.get("featureValue")
        fst = fobj.get("recoverabilityStatus", "-")
        if fval is None or fval == "":
            val_disp = fst
        else:
            try:
                num = float(fval)
                num_s = f"{int(num)}" if num.is_integer() and fcode == "S4_count" else f"{num:.4f}"
                val_disp = f"{num_s} ({fst})"
            except (TypeError, ValueError):
                val_disp = f"{fval} ({fst})"
        print(f"   |    |    * {flabel:<48} : {val_disp}")
    if palette:
        print(f"   |    |-- Warna Terhubung : {len(palette)} swatch (katalog configs/palette_ditenun.json):")
        for sw in palette[:5]:
            cands = sw.get("candidates") or []
            if cands:
                top = cands[0]
                eq_list = top.get("equivalent_codes") or []
                eq_txt = f" [={','.join(eq_list)}]" if eq_list else ""
                cand_txt = f"-> {top['palette_code']}{eq_txt} (dE00={top['delta_e00']})"
            else:
                cand_txt = "-> -"
            print(f"   |    |    * {sw['hex_code']} ({sw['area_ratio']*100:.1f}%) {cand_txt}")
    else:
        yp = pair.get("yarn_palette_codes") or []
        yp_txt = f" | Palet benang lembar: {', '.join(yp)} (configs/palette_ditenun.json)" if yp else ""
        print(f"   |    |-- Warna Terhubung : not_applicable (Modul Lidi / grayscale){yp_txt}")
    print(f"   |    |-- Grid & Artefak  : {len(lajurs)} lajur | {len(motifs)} motif | Grid={grid_st}")
    if grid_file != "-":
        print(f"   |    |    * Grid File    : {grid_file} (SHA={grid_sha}...)")
    if art_json != "-":
        print(f"   |    |    * Artefak Motif: {art_json} & {art_png} (SHA={art_sha}...)")
    print(f"   |-- ulo:aboutUlosType   --> [ulo:UlosType] {pair['ulos_type']}")
    print(f"   |    `-- Korpus Budaya   : {len(claim_rows)} klaim terhubung (sumber: {Path(pair['claims_file']).as_posix()}):")
    for cr in claim_rows[:3]:
        stmt = str(cr.get("stmt", ""))
        snip = (stmt[:78] + "...") if len(stmt) > 81 else stmt
        print(f"   |         * [{cr['cid']}] ({cr['st']} | asal={cr.get('orig') or '-'} | {cr['cat']}): {snip}")
    if not claim_rows:
        print("   |         * (belum ada klaim budaya untuk jenis ulos ini)")
    print(f"   |-- Verifikasi Penenun  --> {ver_txt}")
    if ttl_path and trig_path:
        print(f"   `-- Ekspor Fisik RDF    --> {ttl_path.name} & {trig_path.name}")
    print("  ----------------------------------------------------")


def stage_9(pair: dict[str, Any]) -> None:
    _print_stage_header("9", pair)
    ox_dir = Path(pair["shared_oxigraph_dir"])
    if not ox_dir.exists() or not any(ox_dir.iterdir()):
        print(f"  [PERINGATAN] Knowledge Graph terpadu belum dibangun di {ox_dir.as_posix()}. Jalankan Tahap 8 dahulu.")
        return
    kg = _get_kg(pair)
    qroot = Path("knowledge_graph_assets/queries")
    rels = [
        "visual_cq/cq1.rq", "visual_cq/cq2.rq", "visual_cq/cq3.rq", "visual_cq/cq4.rq", "visual_cq/cq5.rq",
        "visual_cq/cq6.rq", "visual_cq/cq7.rq", "visual_cq/cq8.rq", "visual_cq/cq9.rq",
        "cultural_cb/cb1.rq", "cultural_cb/cb2.rq", "cultural_cb/cb3.rq", "cultural_cb/cb4.rq", "cultural_cb/cb5.rq",
        "audit/prov_comp.rq", "worksheet/worksheet_bundle.rq",
    ]
    for rel in rels:
        rows = kg.run_sparql((qroot / rel).read_text(encoding="utf-8"))
        note = ""
        if len(rows) == 0:
            if rel == "visual_cq/cq5.rq":
                note = " (normal bila Tahap 10 belum dijalankan)"
            elif rel in ("cultural_cb/cb4.rq", "cultural_cb/cb5.rq"):
                note = " (normal bila belum ada klaim Bersumber/Terkonfirmasi atau belum diverifikasi penenun)"
        print(f"  {rel:<22} -> {len(rows):>3} baris{note}")

    pc_rows = kg.run_sparql((qroot / "audit/prov_comp.rq").read_text(encoding="utf-8"))
    if pc_rows:
        pc = pc_rows[0]
        print(f"  ProvComp (P.3.4)       -> {pc['traceableEntities']}/{pc['totalEntities']} = {float(pc['provComp']):.2f}")

    # Tampilkan bukti cuplikan hasil kueri nyata (desain & klaim budaya di Oxigraph)
    cq1_rows = kg.run_sparql((qroot / "visual_cq/cq1.rq").read_text(encoding="utf-8"))
    if cq1_rows:
        d_ids = [str(r.get("designId", "-")) for r in cq1_rows[-5:]]
        print(f"  Bukti Desain di KG     : {len(cq1_rows)} desain (terbaru: {', '.join(d_ids)})")
    cb1_rows = kg.run_sparql((qroot / "cultural_cb/cb1.rq").read_text(encoding="utf-8"))
    if cb1_rows:
        c_list = [f"{r.get('claimId')}({r.get('ulosLabel')}/{r.get('status')})" for r in cb1_rows[:5]]
        print(f"  Bukti Klaim di KG      : {', '.join(c_list)}")
    print("  [OK] 16 kueri SPARQL & audit provenance selesai dijalankan.")


def _print_worksheet_summary(pdf_path: Path, trace_path: Path, pair: dict[str, Any], pages: int) -> None:
    """Tampilkan ringkasan isi 9 bagian draf lembar pola kerja & jejak IRI langsung di terminal."""
    print("\n" + "=" * 78)
    print(f"RINGKASAN ISI DRAF LEMBAR POLA KERJA — {pair['design_id']} ({pair['ulos_type']})")
    print("=" * 78)
    print(f"  Berkas PDF : {pdf_path.resolve()} ({pages} halaman)")
    print(f"  Trace IRI  : {trace_path.resolve()}")
    if trace_path.exists():
        doc = json.loads(trace_path.read_text(encoding="utf-8"))
        print(f"  Worksheet  : {doc.get('worksheet_id', '-')} | versi={doc.get('version', '-')} | prev={doc.get('previous_version_iri', '-')}")
        sections = doc.get("sections", [])
        print(f"\n  Daftar Bagian Draf ({len(sections)} bagian memetakan {pages} halaman PDF):")
        for sec in sections:
            num = sec.get("section_number", "?")
            title = sec.get("section_title", "-")
            status = sec.get("recoverability_status") or "-"
            sources = ", ".join(sec.get("info_sources", [])) or "-"
            iris = sec.get("source_iris", [])
            print(f"    [{num}] {title}")
            print(f"        status={status} | sumber={sources} | jumlah_IRI={len(iris)}")
        warnings = doc.get("warnings") or doc.get("notes") or []
        if warnings:
            print("\n  Catatan / Peringatan:")
            for w in warnings[:5]:
                print(f"    - {w}")
    print("=" * 78)


def _prompt_view_worksheet(pdf_path: Path, trace_path: Path, pair: dict[str, Any], pages: int) -> None:
    """Menu interaktif serba angka di akhir Tahap 10 untuk melihat isi draf lembar pola kerja."""
    if not sys.stdin.isatty():
        return
    import os

    while True:
        print("\n=== PILIHAN TINJAU DRAF LEMBAR POLA KERJA ===")
        print("  [1] Buka file PDF di aplikasi penampil PDF Windows")
        print("  [2] Lihat ringkasan isi draf (9 bagian & jejak IRI) di terminal")
        print("  [3] Buka folder output PDF di File Explorer")
        print("  [0] Selesai / keluar")
        raw = input("Masukkan angka (0-3) [Enter=0]: ").strip()

        if raw == "" or raw == "0":
            return
        if raw == "1":
            try:
                os.startfile(str(pdf_path.resolve()))
                print(f"  [OK] Membuka PDF: {pdf_path.resolve()}")
            except Exception as exc:
                print(f"  [PERINGATAN] Gagal membuka PDF otomatis: {exc}")
                print(f"               Buka manual di: {pdf_path.resolve()}")
        elif raw == "2":
            _print_worksheet_summary(pdf_path, trace_path, pair, pages)
        elif raw == "3":
            try:
                os.startfile(str(pdf_path.parent.resolve()))
                print(f"  [OK] Membuka folder: {pdf_path.parent.resolve()}")
            except Exception as exc:
                print(f"  [PERINGATAN] Gagal membuka folder otomatis: {exc}")
        else:
            print("  [PERINGATAN] Masukkan angka 0, 1, 2, atau 3.")


def stage_10(pair: dict[str, Any]) -> None:
    _print_stage_header("10", pair)
    ox_dir = Path(pair["shared_oxigraph_dir"])
    if not ox_dir.exists() or not any(ox_dir.iterdir()):
        print(f"  [PERINGATAN] Knowledge Graph terpadu belum dibangun di {ox_dir.as_posix()}. Jalankan Tahap 8 dahulu sebelum mencetak PDF.")
        return
    assert compress_lidi_rle([1, 1, 0, 0] * 8) == "(2 tinggal 2) \u00d78"
    assert compress_lidi_rle([0, 0] + [1, 1, 0, 0] * 7 + [1, 1]) == "tinggal 2, (2 tinggal 2) \u00d77, 2"
    assert compress_lidi_rle([0] * 7 + [1] * 2 + [0] * 14 + [1] * 2 + [0] * 7) == "tinggal 7, 2 tinggal 14, 2 tinggal 7"
    print("  [OK] Notasi hitungan lidi sesuai referensi.")

    kg = _get_kg(pair)
    scale_override = ProductionScaleParams(**pair["scale_params"]) if pair.get("scale_params") else None
    ws_dir = Path(pair["output_root"]) / "worksheets"
    rec, pdf_path, trace_path = generate_worksheet_pdf(
        kg=kg,
        design_id=pair["design_id"],
        output_dir=ws_dir,
        config_path=Path(pair["config_path"]),
        scale_override=scale_override,
        yarn_palette_codes=pair.get("yarn_palette_codes"),
    )
    pages = count_pdf_pages(pdf_path)
    print(f"  PDF        : {pdf_path} ({pages} halaman)")
    print(f"  Trace IRI  : {trace_path}")
    print(f"  Worksheet  : {rec.worksheet_id} (prev={rec.previous_version_iri})")
    _release_kg_cache()
    _prompt_view_worksheet(pdf_path, trace_path, pair, pages)


def main() -> None:
    parser = argparse.ArgumentParser(description="Runner pipeline UloGraph berbasis konfigurasi pasangan")
    parser.add_argument("--manifest", default="configs/input_pairs.yaml")
    parser.add_argument("--pair", default=None, help="Override pasangan data (key dari YAML atau auto_<nama>)")
    parser.add_argument("--all", dest="run_all", action="store_true", help="Perintah khusus menjalankan seluruh Tahap 1 sampai 10")
    parser.add_argument("--stage", default=None, help="Jalankan satu tahap (1..10) atau 'all'")
    parser.add_argument("--version", default="auto", help="Nomor versi (auto, 1, v2, ...)")
    parser.add_argument(
        "--on-exists",
        default="ask",
        choices=["ask", "new", "overwrite", "delete"],
        help="Tindakan bila versi sudah ada: ask (tanya di terminal), new (versi baru), overwrite (timpa semua), delete (hapus)",
    )
    parser.add_argument("--use-active", action="store_true", help="Langsung pakai active_pair di YAML tanpa menu interaktif")
    parser.add_argument("--isolated-db", action="store_true", help="Gunakan DuckDB & Oxigraph terpisah di dalam folder vN (bukan database terpadu)")
    parser.add_argument("--set-active", default=None, help="Perbarui active_pair di configs/input_pairs.yaml lalu keluar")
    parser.add_argument("--page-size", type=int, default=5, help="Jumlah pasangan per halaman pada menu interaktif (1-5)")
    parser.add_argument("--list", action="store_true", help="Tampilkan daftar pasangan data")
    parser.add_argument("--discover", action="store_true", help="Pindai gambar ModulLidi, berkas Ulospedia, & ringkasan corpus_claims.json")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    manifest = load_manifest(manifest_path)
    catalog, yaml_count, auto_count = build_all_pairs_catalog(manifest)

    if args.set_active:
        if args.set_active not in catalog:
            raise ValueError(f"Pasangan '{args.set_active}' tidak ditemukan di katalog.")
        save_active_pair_to_manifest(manifest_path, args.set_active, catalog[args.set_active])
        return
    if args.list:
        cmd_list(manifest, catalog, yaml_count, auto_count)
        return
    if args.discover:
        cmd_discover(Path(manifest.get("defaults", {}).get("claims_file", "data/inputs/claims/corpus_claims.json")))
        return

    stage_arg = "all" if args.run_all else (args.stage or "all")
    if stage_arg == "9" and not ENABLE_STAGE_9:
        print(f"[NONAKTIF] {STAGE_TITLES['9']} sedang dinonaktifkan sementara (ENABLE_STAGE_9 = False).")
        return
    stage_label = "SEMUA TAHAP (1-8, 10)" if (stage_arg == "all" and not ENABLE_STAGE_9) else (
        "SEMUA TAHAP (1-10)" if stage_arg == "all" else STAGE_TITLES.get(stage_arg, f"Tahap {stage_arg}")
    )

    selected_pair_key = args.pair
    # Tahap 1, 2, 3 adalah pengecekan global (lingkungan, katalog, skema) -> langsung jalan tanpa menu pilih pasangan
    needs_pair_picker = stage_arg not in {"1", "2", "3"}
    if needs_pair_picker and not selected_pair_key and not args.use_active and sys.stdin.isatty():
        selected_pair_key = interactive_pick_pair(
            manifest=manifest,
            manifest_path=manifest_path,
            catalog=catalog,
            yaml_count=yaml_count,
            auto_count=auto_count,
            stage_label=stage_label,
            stage_arg=stage_arg,
            page_size=max(1, min(args.page_size, 5)),
        )
        if selected_pair_key is None:
            return

    key, pair = resolve_versioned_pair(
        manifest=manifest,
        pair_key=selected_pair_key,
        version_arg=args.version,
        on_exists=args.on_exists,
        stage_arg=stage_arg,
        catalog=catalog,
        isolated_db=args.isolated_db,
    )
    if pair is None:
        return
    if args.isolated_db:
        pair["shared_duckdb"] = str(Path(pair["output_root"]) / "ulograph.duckdb")
        pair["shared_oxigraph_dir"] = str(Path(pair["output_root"]) / "oxigraph_db")
    print(f"[PASANGAN] {key} | design_id={pair['design_id']} | output={pair['output_root']}")
    print(f"           {pair['description']}\n")

    handlers = {
        "1": lambda: stage_1(pair),
        "2": lambda: stage_2(pair),
        "3": stage_3,
        "4": lambda: stage_4(pair),
        "5": lambda: stage_5(pair),
        "6": lambda: stage_6(pair),
        "7": lambda: stage_7(pair),
        "8": lambda: stage_8(pair),
        "9": lambda: stage_9(pair),
        "10": lambda: stage_10(pair),
    }

    if stage_arg == "all":
        for k in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10"):
            if k == "9" and not ENABLE_STAGE_9:
                print(f"[LEWATI] {STAGE_TITLES['9']} dinonaktifkan sementara.\n")
                continue
            handlers[k]()
            print()
    elif stage_arg in handlers:
        handlers[stage_arg]()
    else:
        raise ValueError(f"--stage tidak valid: {stage_arg}. Gunakan 1..10 atau 'all' (atau --all).")


if __name__ == "__main__":
    main()