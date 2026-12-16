# TA06 — Visual Feature Extraction & Cultural Knowledge Graph for DiTenun

**TA06 Research Workspace** adalah sistem perangkat lunak penelitian untuk mengekstrak fitur visual kain/motif Ulos Batak (terintegrasi secara *read-only* dengan `ModulLidi` dan `ulospedia`), memvalidasi dan menyimpan graf pengetahuan tiga lapisan berbasis PROV-O & SHACL di Oxigraph, menyusun draf lembar pola kerja PDF melalui SPARQL, serta menjalankan evaluasi E1–E6 secara reproduksibel.

---

## Arsitektur Singkat

```text
TA06/
├── configs/extraction_v1.0.0.yaml        # Parameter ekstraksi berversi
├── ontology/
│   ├── ta06_ontology.ttl                 # Ontologi OWL/RDFS 3 lapisan + PROV-O
│   └── ta06_shapes.ttl                   # Aturan validasi SHACL (6 NodeShape)
├── backend/src/ta06/
│   ├── adapters/                         # ModulLidiAdapter (C001-C035, 94 motif) & UlospediaAdapter
│   ├── ingestion/                        # Validasi citra, SHA-256, manifest A/B
│   ├── extraction/                       # Pemisahan latar, pemulihan grid 10x10, pipeline 8 tahap
│   ├── features/                         # Struktural (S1-S5), Warna CIELAB/CIEDE2000 (C1-C4), Lajur & Motif
│   ├── profiles/                         # Feature Profile JSON schema (Pydantic) + consistency check
│   ├── provenance/                       # Pencatatan PROV-O (Entity, Activity, Agent)
│   ├── storage/                          # DuckDB (17 tabel operasional & analitik, tanpa menimpa versi)
│   ├── knowledge_graph/                  # RDFLib, pySHACL gate, Oxigraph 3 named graphs, CQ1-CQ9 & CB1-CB5
│   ├── cultural_claims/                  # Korpus klaim budaya (Tercatat/Bersumber/Terkonfirmasi) + audit trail
│   ├── pattern_sheet/                    # Generator PDF 9 bagian (ReportLab) berbasis SPARQL
│   ├── evaluation/                       # Eksperimen E1-E6, Bootstrap 1.000x CI 95%, Spearman
│   ├── api/                              # FastAPI REST API
│   └── cli/                              # Typer CLI
├── frontend/                             # React + TypeScript + Vite + Tailwind + Recharts + Cytoscape.js
├── tests/                                # Unit, integration, SHACL negative, SPARQL, PDF, E1-E6, & API tests
├── docs/                                 # Dokumentasi teknis lengkap
├── ModulLidi/                            # Repository DiTenun ModulLidi (read-only)
└── ulospedia/                            # Repository Ulospedia Vue 3 SPA (read-only)
```

---

## Instalasi & Menjalankan Sistem

### 1. Backend (Python 3.11+ / `.venv`)

```powershell
# Aktifkan virtual environment yang tersedia
.\.venv\Scripts\Activate.ps1

# Jalankan pengujian backend
pytest -v tests/test_ta06_backend.py

# Jalankan FastAPI backend (port 8001)
$env:PYTHONPATH = "backend/src"
uvicorn ta06.api.app:app --host 127.0.0.1 --port 8001
```

### 2. CLI (`ta06`)

```powershell
$env:PYTHONPATH = "backend/src"
python -m ta06.cli.main extract ModulLidi/static/ColoringFile/output/colored_ulos_Harungguan.png -d HAR-001 -u Harungguan -o modul_pewarnaan -g A
python -m ta06.cli.main import-ulospedia
python -m ta06.cli.main kg-query CQ1
python -m ta06.cli.main pattern-sheet HAR-001
python -m ta06.cli.main evaluate ALL
```

### 3. Frontend (`TA06 Research Workspace`)

```powershell
cd frontend
npm install
npm run dev
# Buka http://localhost:5180 (proxy /api otomatis ke http://127.0.0.1:8001)
```

---

## Dokumentasi Teknis

- [Repository Audit](docs/repository_audit.md)
- [Architecture, Database & API](docs/architecture_and_api.md)
- [Extraction Methods, Feature Profile & Evaluation Protocol](docs/methods_and_evaluation.md)
- [Knowledge Graph, Ontology, SHACL, SPARQL & Pattern Sheet PDF](docs/knowledge_graph_and_pdf.md)
