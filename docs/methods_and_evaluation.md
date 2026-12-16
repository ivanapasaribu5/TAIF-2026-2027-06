# Extraction Methods, Feature Profile & Evaluation Protocol — TA06

## 1. Metode Ekstraksi Fitur Visual (`configs/extraction_v1.0.0.yaml`)

### 1.1 Pemisahan Latar & Pemulihan Grid
- Citra PNG RGBA dari `ModulLidi` dipisahkan menggunakan kanal alpha (`alpha >= 128`). Citra opak menggunakan deteksi margin putih atau warna tepi dominan.
- Untuk gambar asli `ModulLidi` yang habis dibagi 10 piksel, sistem memeriksa sel seragam `10 × 10` piksel dengan ambang keseragaman isi sel `0.80` dan keseragaman kotak `0.90`.
- Untuk variasi ukuran/kompresi, jarak sel diestimasi melalui periodisitas gradien tepi 1D.
- **Recoverability Status**: `exact` (keseragaman kotak >= 0.90, sel ragu <= 1%), `approximate` (sel ragu <= 0.20), `not_recoverable` (sel ragu > 0.20 atau keseragaman kotak < 0.50).

### 1.2 Fitur Struktural (S1–S5)
- **S1 (Density)**: `Naktif / Ntidak_ragu`
- **S2h (Horizontal Thickness)**: `Naktif / Nrangkaian_horizontal`
- **S2v (Vertical Thickness)**: `Naktif / Nrangkaian_vertikal`
- **S2 (Motif Thickness)**: `(S2h + S2v) / 2`
- **S3 (Periodicity)**: Nilai maksimum autokorelasi ternormalisasi vertikal dan horizontal (ambang pengulangan `0.80`).
- **S4 (Fragmentation)**: `Nkomponen / Naktif`, jumlah motif kecil (`area < 0.005 * Ntidak_ragu`), dan entropi keragaman rasio aspek.
- **S5 (Row Activity)**: Rasio baris unik (`Nbaris_unik / Nbaris`) dan jarak Hamming rata-rata antarbaris bersebelahan.

### 1.3 Fitur Warna (C1–C4, CIELAB & CIEDE2000)
- **C1**: Proporsi luas per kelompok warna (maksimal 16 kelompok untuk `exact`; penggabungan ΔE00 < `2.5` menurunkan status menjadi `approximate`).
- **C2**: Warna dominan (luas terbesar).
- **C3**: Warna aksen dengan luas >= `2%` dan `ΔE00 >= 10` terhadap warna dominan.
- **C4**: Kontras `ΔE00` warna dominan terhadap aksen serta rata-rata berbobot luas.
- Pencocokan 3 kandidat warna digital terdekat dilakukan terhadap 35 kode aktual `C001–C035` dari `ModulLidi/Website/management/commands/seed_colors.py` (secara eksplisit ditandai bukan warna benang fisik terverifikasi).

## 2. Protokol Evaluasi E1–E6 & Keterbatasan
- **E1**: 100% kelulusan pipeline & determinisme pengulangan 2x pada citra aktual.
- **E2**: Konsistensi internal (`exact` 100%, `approximate` >= 0.95) & keseragaman rekonstruksi grid.
- **E3**: Robustness terhadap variasi resize (`0.5, 0.75, 1.5, 2.0`, target ΔfT <= 0.02) dan JPEG (`95, 75, 50`, target ΔfT <= 0.05), drop rate <= 0.05, stabilitas lajur >= 90%.
- **E4**: Validasi SHACL graf positif (100%), penolakan graf negatif (100%), kelengkapan PROV-O (1.00).
- **E5**: Precision & Recall (target 1.00) untuk CQ1–CQ9 dan CB1–CB5 serta perbandingan nilai tambah KG vs DuckDB/JSON.
- **E6**: Kelengkapan 9 bagian wajib PDF, kesesuaian isi, dan traceability SPARQL (100%).
- **Statistik**: Mean, Median, IQR, 95% CI (Bootstrap 1.000×), dan korelasi Spearman (`S2h vs S1`, `S3v vs S2v`). Jika jumlah sampel per jenis ulos < 10, sistem secara eksplisit menyatakan *data tidak mencukupi*.

### Keterbatasan Aktual
1. `data/raw/ditenun` (6.016 gambar Kelompok A) belum tersalin ke workspace lokal; sistem menyediakan impor langsung 94 motif asli + 3 keluaran pewarnaan dari `ModulLidi/` serta unggahan batch.
2. Repository `ulospedia` tidak memiliki database lokal; klaim Harungguan/Sadum/Puca spesifik memerlukan impor dari API eksternal atau korpus literatur akademik terverifikasi.
3. Modul `Kristik` tidak ditemukan pada snapshot repository `ModulLidi`.
