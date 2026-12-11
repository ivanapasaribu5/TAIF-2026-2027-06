
# TAIF-2026-2027-06

## Ulos Visual Feature Extraction and Knowledge Graph

This project is developed as part of an undergraduate thesis
at Institut Teknologi Del.

### Description

A Python-based CLI application for extracting visual features
from traditional Batak Ulos designs and representing visual
features and cultural knowledge using Knowledge Graph.

### Technology

- Python
- OpenCV
- NumPy
- Pillow
- RDFLib
- SHACL

### Project Status

Under Development

### Instalasi

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### Penggunaan

```bash
python src/main.py <file_atau_folder_dataset> -o output
```

Opsi: `-k` jumlah warna dominan (default 5), `--max-side` resize sisi terpanjang (default 1024),
`--no-crop` tanpa crop latar, `--no-rdf` tanpa knowledge graph, `--manifest` manifest.csv DiTenun
untuk identifikasi lidi (default dicari otomatis di folder input dan induknya).

### Fitur yang diekstraksi

Untuk seluruh kain dan tiap zona (rambu, ujung atas/bawah, pinggir kiri/kanan, badan):

- Warna: warna dominan (k-means LAB) + nama warna, histogram hue, statistik HSV/LAB, colorfulness
- Tekstur: GLCM (contrast, dissimilarity, homogeneity, energy, correlation, ASM, entropy), LBP, energi Gabor 4 arah
- Bentuk/motif: jumlah dan jenis bentuk (segitiga, belah ketupat, persegi, zigzag, dll.), Hu moments, orientasi garis (Hough), simetri, periode pengulangan motif

Untuk seluruh gambar (resolusi asli):

- Grid/kristik: ukuran sel (px, boleh pecahan), jumlah kolom/baris sel, palet per sel, rasio sel motif, run-length, unit ulang dalam sel, simetri per sel
- Lidi: satu pola baris biner = satu lidi (aturan Modul Lidi DiTenun, RGB > 200 = putih).
  Jika gambar ada di manifest (keluaran D1), tiap baris dicocokkan ke baris motif sumber dengan jarak Hamming
  dan aturan cermin (`a + a[::-1]`); hasil: urutan lidi, jumlah lidi unik, confidence, kecocokan dengan `lidi_order`.
  Tanpa manifest: jumlah pola baris unik, urutan pemakaian, rasio pakai ulang, status cermin.

### Output

- `output/json/<nama>.json` fitur per gambar
- `output/zones/<nama>_zones.png` visualisasi segmentasi zona
- `output/grid/<nama>_cells.csv` matriks indeks warna per sel
- `output/grid/<nama>_kristik.png` pola kristik penuh, `<nama>_kristik_unit.png` satu unit ulang (jika ada), `<nama>_kristik_zona.png` kristik dengan pembagian zona (bbox per sel ada di json `zones.*.cells_bbox`)
- `output/ulos_features.ttl` knowledge graph (RDF Turtle, PROV-O)
- `output/summary.json` ringkasan proses
