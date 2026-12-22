# Ulograph

**Ulograph** adalah sistem terpadu untuk mengekstrak fitur visual (struktur dan warna) dari desain kain Ulos digital, memetakannya ke dalam **Knowledge Graph (KG)** semantik berbasis RDF/PROV-O yang divalidasi dengan SHACL, menyimpan ringkasan analitik di **DuckDB**, serta menyusun draf **Lembar Pola Kerja (PDF)** yang siap diverifikasi oleh penenun.

---

## 1. Cara Instalasi Singkat

Pastikan Python **3.10+** sudah terpasang di komputer Anda.

```bash
# 1. Buat dan aktifkan virtual environment
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

# 2. Instal paket ulograph dalam mode editable beserta dependensi pengembangan
pip install -e ".[dev]"

# (Opsional) Jika ingin menjalankan API lokal (FastAPI + Granian):
pip install -e ".[api]"
```

Verifikasi instalasi CLI:

```bash
ulograph --help
```

---

## 2. Alur Perintah CLI (`ulograph`)

Seluruh alur utama sistem dapat dijalankan melalui satu pintu perintah `ulograph`:

1. **Ingesti Data Lokal** (membaca Modul Lidi & Ulospedia dari `data/external/`):
   ```bash
   ulograph ingest --external-dir data/external --config configs/params_v1.yaml
   ```
2. **Ekstraksi Fitur Visual (RM1)** (menghasilkan Feature Profile JSON, grid, artefak motif, dan menyimpannya ke DuckDB):
   ```bash
   ulograph extract --input data/group_a/manifest_a.csv --config configs/params_v1.yaml --out-dir data/output
   ```
3. **Muat & Validasi Knowledge Graph (SHACL -> Oxigraph)**:
   ```bash
   ulograph load-kg --profiles-dir data/output/profiles --claims data/claims/corpus_claims.json --db-dir data/output/oxigraph_db
   ```
4. **Jalankan Kueri SPARQL (CQ1–CQ9 / CB1–CB5)**:
   ```bash
   ulograph query --db-dir data/output/oxigraph_db --query-file kg_assets/queries/cq/cq1.rq
   ```
5. **Susun Draf Lembar Pola Kerja (PDF + Jejak IRI)**:
   ```bash
   ulograph worksheet --db-dir data/output/oxigraph_db --design-id DESIGN_001 --out-dir data/output/worksheets
   ```
6. **Ekspor RDF untuk Ulospedia (`.ttl` / `.trig`)**:
   ```bash
   ulograph export-rdf --db-dir data/output/oxigraph_db --out-file data/output/exports_rdf/ulograph_export.trig
   ```

---

## 3. Struktur Folder Proyek

```text
ulograph/
├── pyproject.toml
├── .gitignore
├── README.md
│
├── configs/
│   ├── params_v1.yaml
│   └── palette_ditenun.json
│
├── kg_assets/
│   ├── schema.ttl
│   ├── shapes.shacl.ttl
│   └── queries/
│       ├── cq/                     # cq1.rq s.d. cq9.rq
│       ├── cb/                     # cb1.rq s.d. cb5.rq
│       ├── prov_comp.rq
│       └── worksheet_bundle.rq
│
├── src/ulograph/
│   ├── __init__.py
│   ├── cli.py
│   ├── models.py
│   ├── extract_struct.py
│   ├── extract_color.py
│   ├── extract_elements.py
│   ├── store_duckdb.py
│   ├── kg_pipeline.py
│   ├── worksheet_pdf.py
│   └── api.py                      # Opsional (FastAPI + Granian)
│
├── scripts/
│   ├── ingest_local_data.py
│   └── harness_group_a.py
│
├── experiments/
│   ├── run_e1_e3_extract.py
│   ├── run_e4_e6_kg_pdf.py
│   └── stats_analysis.py
│
├── tests/
│   └── test_core.py
│
└── data/                           # Folder mentah & output masuk .gitignore
    ├── external/                   # Folder fisik read-only Modul Lidi & Ulospedia
    ├── group_a/                    # Hasil harness D1 & D2 + manifest_a.csv
    ├── group_b/                    # Unduhan webapp + metadata_b.json + weaver_verification.csv
    ├── claims/                     # corpus_claims.json + assessment_history.json
    └── output/                     # profiles/, artifacts/, grids/, ulograph.duckdb, oxigraph_db/, exports_rdf/, shacl_reports/, worksheets/
```

---

## 4. Penjelasan Tugas & Kegunaan Setiap Folder dan File

### A. Root, Konfigurasi (`configs/`), dan Aset Semantik (`kg_assets/`)

| Folder / File | Kegunaan |
| :--- | :--- |
| `pyproject.toml` | Mendefinisikan paket `ulograph`, perintah CLI (`ulograph`), serta seluruh dependensi utama (`pillow`, `numpy`, `opencv-python`, `scikit-image`, `numba`, `duckdb`, `rdflib`, `pyshacl`, `pyoxigraph`, `pydantic`, `pyyaml`, `reportlab`). |
| `.gitignore` | Mengecualikan gambar berukuran besar di `data/external/`, `data/group_a/`, `data/group_b/`, serta berkas biner keluaran di `data/output/` agar repositori Git tetap ringan; hanya manifest, metadata ringan, dan kode yang di-commit. |
| `README.md` | Dokumentasi ringkas cara instalasi, alur perintah CLI, penjelasan struktur folder, serta spesifikasi format data. |
| `configs/params_v1.yaml` | Satu berkas konfigurasi berversi yang menyatukan profil keluaran 5 fungsi modul (Tabel 2.2), seluruh nilai awal parameter ekstraksi (Tabel 3.8), dan target ambang evaluasi (Tabel 3.13) agar siap dibekukan setelah kalibrasi Kelompok A. |
| `configs/palette_ditenun.json` | Hasil konversi `seed_colors.py` berisi 35 kode warna digital DiTenun (`C001`–`C035`), termasuk penanda kesamaan nilai `C003` dan `C005` (`18, 75, 44` HSV) sebagai daftar referensi pencocokan $\Delta E00$. |
| `kg_assets/schema.ttl` | Ontologi Knowledge Graph 3 lapisan (fitur visual, klaim budaya, penghubung) beserta kelas/properti PROV-O, simpul relasi fitur, dan entitas ringkasan S1–S5 per jenis ulos. |
| `kg_assets/shapes.shacl.ttl` | Seluruh 7 aturan validasi SHACL (Subbab 3.8.4) dalam satu berkas agar mudah dikelola sendiri: asal proses ekstraksi & fungsi, aturan nilai status fitur, urutan lajur tanpa tumpang tindih, syarat status klaim (`Tercatat`/`Bersumber`/`Terkonfirmasi`), revisi lembar pola kerja, jalur & hash artefak motif, serta aturan relasi fitur. |
| `kg_assets/queries/cq/` & `cb/` | 14 berkas kueri SPARQL terpisah untuk **CQ1–CQ9** (fitur visual) dan **CB1–CB5** (klaim budaya) sesuai Tabel 3.10. |
| `kg_assets/queries/prov_comp.rq` | Kueri SPARQL independen (terpisah dari SHACL) untuk menghitung kelengkapan provenance `ProvComp` (Persamaan 3.4) pada eksperimen E4. |
| `kg_assets/queries/worksheet_bundle.rq` | Kueri SPARQL penarik paket lengkap satu desain dari Oxigraph (metadata, fitur, elemen, artefak, klaim berstatus `Bersumber`/`Terkonfirmasi` pada desain terverifikasi, dan IRI sumber) untuk penyusun PDF. |

### B. Kode Inti Sistem (`src/ulograph/`)

| File | Kegunaan |
| :--- | :--- |
| `__init__.py` | Inisialisasi paket Python `ulograph` dan ekspos versi paket. |
| `cli.py` | Titik masuk Command-Line Interface tunggal dengan sub-perintah `ingest`, `extract`, `load-kg`, `query`, `worksheet`, dan `export-rdf`. |
| `models.py` | Definisi skema data terketik (Pydantic) sekaligus validasi JSON untuk Feature Profile, `recoverability status` (`exact`, `approximate`, `not_recoverable`, `not_applicable`), elemen desain, korpus klaim budaya, dan jejak IRI lembar. |
| `extract_struct.py` | Inspeksi berkas gambar (format, kanal alfa, kompresi, rasterisasi SVG bila ada), pemisahan motif-latar, pemulihan grid sel (dengan percepatan opsional Numba & penandaan sel ragu `-1`), perhitungan fitur struktural S1–S5 (termasuk pemetaan satuan lidi `approximate`), cek hubungan turunan $S1 = N_{\text{rangkaian}} \times S2_h / N_{\text{tidak\_ragu}}$ (toleransi `0,001`), serta ekspor artefak motif (JSON koordinat + atlas PNG + hash SHA-256). |
| `extract_color.py` | Konversi ruang warna CIELAB, perhitungan $\Delta E00$ (CIEDE2000), penentuan kelompok warna `exact` ($\le 16$ warna) vs penggabungan `approximate` ($\Delta E00 < 2,5$, k-means ber-seed tetap yang dicatat di provenance), penandaan piksel ragu, perhitungan C1–C4, dan pencarian 3 kandidat terdekat dari `palette_ditenun.json` (menampilkan `C003` & `C005` bersamaan). |
| `extract_elements.py` | Orkestrator pipeline RM1 yang merangkai `extract_struct.py` & `extract_color.py` menjadi 5 kelompok elemen desain (identitas/orientasi + bingkai/non-pola, palet & peran warna, pembagian lajur & tepi-tengah, rincian motif per lajur dengan IoU $\ge 0,9$ & simetri cermin H/V, serta grid pola digital lengkap/ringkas/sederhana) lalu menulis Feature Profile JSON dan berkas grid eksternal. |
| `store_duckdb.py` | Menulis dan membaca satu berkas basis data DuckDB (`ulograph.duckdb`) berisi tabel metadata gambar, proses, nilai & status fitur, palet, lajur, motif, dan hasil uji robustness untuk analisis eksperimen serta perbandingan E5. |
| `kg_pipeline.py` | Pemetaan Feature Profile, metadata/verifikasi penenun, dan `corpus_claims.json` ke graf sementara RDFLib (PROV-O); menjalankan gerbang validasi pySHACL (menolak & mencatat laporan kesalahan jika gagal); menyimpan ke Oxigraph (`pyoxigraph`) dalam named graph terpisah (visual, budaya, sementara); menjalankan kueri SPARQL; serta mengekspor berkas RDF (`.ttl`/`.trig`) siap pakai Ulospedia. |
| `worksheet_pdf.py` | Menjalankan `worksheet_bundle.rq` ke Oxigraph, menghitung konversi opsional ukuran & kerapatan benang bila diberikan, menyusun 9 bagian draf lembar pola kerja (Tabel 3.11) lengkap dengan label sumber, `recoverability status`, catatan keterbatasan pengerjaan fisik (lapis benang, waktu penanaman/pengangkatan), dan peringatan wajib periksa penenun, lalu merender PDF beserta berkas daftar jejak IRI JSON dan mencatat versi revisi (`prov:wasRevisionOf`) ke KG. |
| `api.py` *(opsional)* | Pembungkus tipis FastAPI + Granian yang memanggil fungsi di `extract_elements.py` dan `kg_pipeline.py`. Bersifat opsional dan aman dikembangkan belakangan setelah inti CLI stabil. |

### C. Skrip Data (`scripts/`), Eksperimen (`experiments/`), Uji (`tests/`), dan Data (`data/`)

| Folder / File | Kegunaan |
| :--- | :--- |
| `scripts/ingest_local_data.py` | Skrip offline satu kali untuk membaca folder fisik lokal Modul Lidi (`seed_colors.py`, `seed_characteristics.py`) dan folder fisik Ulospedia di `data/external/` lalu menghasilkan `configs/palette_ditenun.json` dan draf awal `data/claims/corpus_claims.json` berstatus `Tercatat` (asal `"Ulospedia"`). |
| `scripts/harness_group_a.py` | Menjalankan salinan lokal kode Modul Lidi (mode 2, 3, 4 $\rightarrow$ D1) dan `apply_coloring` 4 palet tetap ($\rightarrow$ D2), membangkitkan variasi skala & kompresi, menghapus duplikat identik byte-per-byte PNG$\rightarrow$JPG Q95, serta mencatat `versi_kode` dan SHA-256 ke `data/group_a/manifest_a.csv` (total 6.016 gambar). |
| `experiments/run_e1_e3_extract.py` | Menjalankan **E1** (uji fungsi & determinisme 5 kali + 5 seed), **E2** (konsistensi Persamaan 3.1 & rekonstruksi grid Persamaan 3.2 mengecualikan sel $1\times 1$), dan **E3** (robustness $\Delta f_T$ Persamaan 3.3, laju turun ke `not_recoverable`, dan kestabilan jumlah lajur/motif). |
| `experiments/run_e4_e6_kg_pdf.py` | Menjalankan **E4** (kesesuaian SHACL, penolakan kasus negatif, & `ProvComp` Persamaan 3.4), **E5** (precision/recall CQ1–CQ9 & CB1–CB5 Persamaan 3.5–3.6 terhadap jawaban acuan independen dari JSON/korpus + pembandingan DuckDB & JSON pada CQ2, CQ5, CB2, CB4), dan **E6** (kelengkapan, kesesuaian isi, dan traceability draf PDF). |
| `experiments/stats_analysis.py` | Statistik deskriptif dari DuckDB (rerata, median, IQR), bootstrap persentil 1.000 kali untuk CI 95%, serta korelasi Spearman ($\rho$) pasangan $S2_h$–$S1$ dan $S3_v$–$S2_v$ pada desain Kelompok B terverifikasi ($n \ge 10$) dan subset Lidi `exact`. |
| `tests/test_core.py` | Uji unit rumus S1–S5 pada kasus batas, verifikasi $\Delta E00$ memakai data uji Sharma dkk. [22], uji kesetaraan Numba, uji kasus negatif SHACL (minimal 1 pelanggaran per aturan), dan uji fungsional CLI. |
| `data/` | Pemisahan tegas antara folder mentah (`external/`, `group_a/`, `group_b/`, `claims/`) dan seluruh keluaran tergenerasi (`output/`), termasuk direktori lokal `oxigraph_db/`, `ulograph.duckdb`, berkas ekspor RDF Ulospedia, dan PDF lembar kerja. |

---

## 5. Spesifikasi Singkat Format Data

- **Feature Profile (`data/output/profiles/<design_id>.json`)**: Divalsidasi menggunakan `FeatureProfile` di `src/ulograph/models.py`. Setiap fitur (S1–S5, C1–C4) memiliki `value`, `status` (`exact`, `approximate`, `not_recoverable`, `not_applicable`), dan metadata `provenance`.
- **Korpus Klaim Budaya (`data/claims/corpus_claims.json`)**: Daftar klaim budaya berstatus `Tercatat`, `Bersumber`, atau `Terkonfirmasi` beserta IRI sumber dan riwayat penilaian (`assessment_history.json`).
- **Manifest Kelompok A (`data/group_a/manifest_a.csv`)**: Kolom utama meliputi `image_id`, `dataset_split` (`D1`/`D2`), `source_function`, `file_path`, `sha256`, `code_version`, `scale`, dan `compression`.
- **Pengujian**: Jalankan `pytest` dari direktori root proyek untuk memverifikasi rumus inti, $\Delta E00$, SHACL, dan CLI.
