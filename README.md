# UloGraph

**UloGraph** adalah sistem terpadu untuk mengekstrak fitur visual (struktur S1–S5 dan warna C1–C4) dari desain kain Ulos digital, memetakannya ke dalam **Knowledge Graph (KG)** semantik berbasis RDF/PROV-O yang divalidasi dengan 7 aturan SHACL, menyimpan ringkasan analitik di **DuckDB**, serta menyusun draf **Lembar Panduan Kerja Penenun (PDF 11 Halaman)**.

---

## 1. Cara Instalasi Singkat

Pastikan Python **3.11+** sudah terpasang.

```powershell
# 1. Buat dan aktifkan virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instal paket ulograph dalam mode editable
pip install -e ".[dev]"

# (Opsional) Jika ingin menjalankan API lokal (FastAPI + Granian):
pip install -e ".[api]"
```

---

## 2. Cara Menjalankan Pipeline (Tahap 1–10)

Seluruh alur 10 tahap dapat dijalankan secara interaktif lewat `scripts/run_pipeline.py` (dengan menu angka `0–10` dan sistem versi otomatis `v1`, `v2`, ...):

```powershell
# Jalankan SEMUA tahap (Tahap 1 s.d. 10) dengan menu pemilih pasangan di awal
.\.venv\Scripts\python.exe scripts\run_pipeline.py --all

# Jalankan SATU tahap tertentu (mis. Tahap 1, Tahap 5, atau Tahap 9)
.\.venv\Scripts\python.exe scripts\run_pipeline.py --stage 1
.\.venv\Scripts\python.exe scripts\run_pipeline.py --stage 9

# Langsung jalankan tanpa menu (pakai pilihan default di configs/input_pairs.yaml)
.\.venv\Scripts\python.exe scripts\run_pipeline.py --all --use-active

# Lihat daftar pasangan & pindai data nyata
.\.venv\Scripts\python.exe scripts\run_pipeline.py --list
.\.venv\Scripts\python.exe scripts\run_pipeline.py --discover

# Ingesti satu kali dari folder read-only data/external/
.\.venv\Scripts\python.exe scripts\ingest_local_data.py
```

Atau gunakan antarmuka CLI utama `ulograph --help`.

---

## 3. Struktur Folder (Prinsip 1 Folder = 1 Fungsi)

```text
ulograph/
├── pyproject.toml
├── .gitignore
├── README.md
│
├── configs/                             # KHUSUS konfigurasi & referensi statis
│   ├── params_v1.yaml                   # Buku aturan & ambang parameter
│   ├── palette_ditenun.json             # Katalog 35 warna resmi DiTenun (C001-C035)
│   └── input_pairs.yaml                 # Daftar pasangan input & pengaturan default
│
├── knowledge_graph_assets/                           # KHUSUS aset semantik RDF/SHACL/SPARQL
│   ├── ontology/
│   │   └── schema.ttl                   # Skema & ontologi 3 lapisan (PROV-O)
│   ├── validation/
│   │   └── shapes.shacl.ttl             # 7 aturan gerbang validasi SHACL
│   └── queries/
│       ├── visual_cq/                   # cq1.rq - cq9.rq (pertanyaan visual)
│       ├── cultural_cb/                 # cb1.rq - cb5.rq (pertanyaan budaya)
│       ├── audit/
│       │   └── prov_comp.rq             # Audit kelengkapan provenance (ProvComp)
│       └── worksheet/                   # worksheet_bundle.rq + ws_*.rq (paket PDF)
│
├── src/ulograph/                        # KHUSUS kode inti aplikasi (dipecah per peran)
│   ├── __init__.py
│   ├── domain/                          # 1. Kontrak data & validasi Pydantic
│   │   └── models.py
│   ├── extraction/                      # 2. Ekstraksi visual citra (Tahap 4-7)
│   │   ├── struct.py                    #    Fitur struktural S1-S5 & pemulihan grid
│   │   ├── color.py                     #    CIELAB, Delta E00, fitur warna C1-C4
│   │   └── elements.py                  #    Orkestrator 5 kelompok elemen & profil JSON
│   ├── storage/                         # 3. Database analitik lokal
│   │   └── duckdb_store.py              #    Penyimpanan tabel DuckDB
│   ├── kg/                              # 4. Knowledge Graph, SHACL & SPARQL (Tahap 8-9)
│   │   └── pipeline.py                  #    RDFLib, pySHACL, Oxigraph, ekspor RDF
│   ├── worksheet/                       # 5. Rencana tenun & generator PDF (Tahap 10)
│   │   ├── weaving_plan.py              #    Penyusun rencana tenun & notasi lidi
│   │   └── pdf_builder.py               #    Generator draf PDF 11 halaman + trace IRI
│   └── interfaces/                      # 6. Titik masuk pengguna
│       ├── cli.py                       #    CLI utama (ulograph)
│       └── api.py                       #    API opsional (FastAPI + Granian)
│
├── scripts/                             # KHUSUS skrip eksekusi operasional
│   ├── run_pipeline.py                  # Runner interaktif Tahap 1-10 berversi
│   ├── ingest_local_data.py             # Ingesti satu kali dari data/external/
│   └── harness_group_a.py               # Pembangkitan dataset Kelompok A
│
├── experiments/                         # KHUSUS eksperimen & analisis ilmiah (E1-E6)
│   ├── run_e1_e3_extract.py
│   ├── run_e4_e6_knowledge_graph_pdf.py
│   └── stats_analysis.py
│
├── tests/                               # KHUSUS uji otomatis (pytest)
│   └── test_core.py
│
└── data/                                # KHUSUS data, dipisah tegas 3 area
    ├── external/                        # 1. Sumber mentah READ-ONLY (ModulLidi & ulospedia)
    ├── inputs/                          # 2. Input kerja & kurasi (group_a, group_b, claims)
    └── outputs/                         # 3. Seluruh keluaran tergenerasi sistem
        ├── runs/<pasangan>/v<N>/        #    Output nyata berversi (profiles, artifacts, grids, oxigraph_db, worksheets, ...)
        └── selftest/                    #    Khusus output uji mandiri
```
