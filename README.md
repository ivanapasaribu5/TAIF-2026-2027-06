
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
`--no-crop` tanpa crop latar, `--no-rdf` tanpa knowledge graph.

### Fitur yang diekstraksi

Untuk seluruh kain dan tiap zona (rambu, ujung atas/bawah, pinggir kiri/kanan, badan):

- Warna: warna dominan (k-means LAB) + nama warna, histogram hue, statistik HSV/LAB, colorfulness
- Tekstur: GLCM (contrast, dissimilarity, homogeneity, energy, correlation, ASM, entropy), LBP, energi Gabor 4 arah
- Bentuk/motif: jumlah dan jenis bentuk (segitiga, belah ketupat, persegi, zigzag, dll.), Hu moments, orientasi garis (Hough), simetri, periode pengulangan motif

### Output

- `output/json/<nama>.json` fitur per gambar
- `output/zones/<nama>_zones.png` visualisasi segmentasi zona
- `output/ulos_features.ttl` knowledge graph (RDF Turtle, PROV-O)
- `output/summary.json` ringkasan proses
