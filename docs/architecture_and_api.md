# Architecture, DuckDB Schema, CLI & FastAPI Reference — TA06

## 1. Modular Architecture
TA06 memisahkan secara tegas komputasi penelitian (`backend/src/ta06`) dari antarmuka visual (`frontend/`). Kedua repository eksternal (`ModulLidi/` dan `ulospedia/`) tetap terpisah dan hanya diakses melalui *read-only adapters*.

## 2. DuckDB Schema (`outputs/ta06.duckdb`)
Seluruh hasil disimpan dengan ID unik dan versi tanpa menimpa riwayat sebelumnya:
1. `designs` — Identitas desain, jenis ulos, fungsi asal, Kelompok A/B, status kelengkapan & verifikasi.
2. `images` — Path, SHA-256, format, dimensi, alpha channel, validasi.
3. `parameters` — Riwayat konfigurasi berversi (`config_version`, `config_hash`, `frozen`).
4. `extraction_runs` — Status progres real-time 8 tahap ekstraksi.
5. `feature_profiles` — Feature Profile JSON tervalidasi Pydantic + status `kg_valid`.
6. `structural_features` — Nilai & formula S1, S2, S2h, S2v, S3, S4, S5.
7. `color_features` — Nilai & formula C1–C4 (CIELAB/CIEDE2000).
8. `palette` — Warna terkelompok, peran (`dominant`/`accent`/`secondary`), luas, ΔE00, dan 3 kandidat digital `C001–C035`.
9. `bands` — Lajur kain (`BAND-01..`) beserta koordinat piksel & baris.
10. `motifs` — Komponen motif terhubung, `group_id`, koordinat grid & piksel, flag motif kecil.
11. `artifacts` — Referensi artefak terpisah (`digital_grid_json`) dengan SHA-256.
12. `sources` — Sumber dokumen/URL/file untuk klaim budaya.
13. `claims` — Pernyataan klaim budaya (`Tercatat`, `Bersumber`, `Terkonfirmasi`).
14. `claim_history` — Audit trail perubahan status klaim (pemeriksa & catatan bukti).
15. `design_reviews` — Pemeriksaan dua penenun (`sesuai` / `tidak_sesuai` / `tidak_yakin`).
16. `evaluation_results` — Riwayat hasil aktual E1–E6.
17. `pattern_sheet_versions` — Versi PDF lembar pola kerja beserta traceability SPARQL.

## 3. FastAPI Endpoints (`/api/...`)
- `GET /api/health` & `GET /api/dashboard/summary`
- `GET /api/designs`, `GET /api/designs/{id}`, `GET /api/designs/{id}/image`, `POST /api/designs/{id}/reviews`
- `POST /api/extract/upload`, `POST /api/extract/batch-upload`, `POST /api/extract/from-modullidi`, `GET /api/runs`
- `GET /api/profiles`, `GET /api/profiles/{id}`, `GET /api/profiles/{id}/grid`, `GET /api/profiles/{id}/download`
- `GET /api/kg/stats`, `GET /api/kg/graph`, `GET /api/kg/competency-queries`, `POST /api/kg/sparql`, `GET /api/kg/export`
- `GET /api/claims`, `POST /api/claims`, `POST /api/claims/{id}/status`, `POST /api/claims/import/ulospedia-repo`, `POST /api/claims/import/ulospedia-api`
- `GET /api/pattern-sheets`, `POST /api/pattern-sheets/generate`, `GET /api/pattern-sheets/{id}/download`
- `GET /api/experiments`, `POST /api/experiments/{code}/run`, `POST /api/experiments/run-all`
- `GET /api/reports/evaluation`, `GET /api/reports/evaluation/export`
- `GET /api/system/info`, `POST /api/system/config`
