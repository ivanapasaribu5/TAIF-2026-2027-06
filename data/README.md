# Dataset DiTenun

Hanya `motif_asli/` (94 gambar, ~4 MB) yang di-commit, sesuai dataset di dokumen TA. D1 lidi dan D2 pewarnaan (~1,4 GB) tetap di `.gitignore`; ambil dari repo DiTenun (IT Del) bila perlu.

## Sumber

Repo `DiTenun-ModulLidi` (snapshot `DiTenun-ModulLidi-main`, tanpa `.git`).

| Folder lokal | Asal di repo DiTenun | Isi | Jumlah |
|---|---|---|---:|
| `raw/ditenun/motif_asli/{harungguan,puca,sadum}` | `static/img/motifs/<jenis>` | motif asli, PNG grayscale | 94 (39/28/27) |
| `raw/ditenun/d1_lidi` | `harness_kelompok_A/data/D1` | keluaran generator Modul Lidi (`base` + `variations` skala 0,5/0,75/1,5/2 dan JPEG q95/75/50) | 3.008 |
| `raw/ditenun/d2_pewarnaan` | `harness_kelompok_A/data/D2` | keluaran pewarnaan otomatis (`apply_coloring`, palet C001–C035), struktur sama dengan D1 | 3.008 |
| `raw/ditenun/manifest.csv` | `harness_kelompok_A/manifest.csv` | metadata per gambar D1/D2 (parameter, ukuran, sha256, seed) | 6.016 baris |

Data Kristik tidak tersedia di repo DiTenun.

## Menyiapkan ulang

Salin folder di atas dari repo DiTenun ke `data/raw/ditenun/` dengan nama folder lokal pada tabel.

## Pemakaian

```bash
python src/main.py data/raw/ditenun/motif_asli -o output/motif_asli
python src/main.py data/raw/ditenun/d1_lidi/base -o output/d1_lidi
python src/main.py data/raw/ditenun/d2_pewarnaan/base -o output/d2_pewarnaan
```
