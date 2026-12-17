# Repository Audit — TA06

Tanggal audit: 2026-12-17  
Workspace root: `E:\TA06` (Git branch: `feat/tian`)

---

## 1. Existing TA06 Workspace

- **Python environment**: `.venv` (Python 3.13.17) dengan `numpy`, `opencv-python`, `pillow`, `rdflib`, `scikit-image`, `scipy`, `networkx`.
- **Legacy CLI (`src/ulos_extractor/`)**: Prototipe awal ekstraksi warna/tekstur/bentuk/zona dan RDF sederhana. Dipertahankan apa adanya; arsitektur TA06 yang terstruktur dibangun di `backend/src/ta06/` agar tidak merusak artefak sebelumnya.
- **Data (`data/README.md`)**: Menjelaskan struktur dataset DiTenun (`motif_asli`, `d1_lidi`, `d2_pewarnaan`, `manifest.csv`). Direktori `data/raw/` belum terisi dan masuk `.gitignore`.

---

## 2. Audit `ModulLidi` (`E:\TA06\ModulLidi`)

### 2.1 Teknologi & Struktur
- **Backend**: Django 4.1.1 + MySQL 8.0 (`Website/`), dengan `Pillow`, `numpy`, `opencv-python`, `scikit-image`, `pymoo`/`pymoode`, `ACO-Pants`, `reportlab`.
- **Frontend**: Next.js 14.2.10 + React 18 + Konva + Zustand (`editor-ui/`).
- **Status Git**: Bagian dari repo induk (`feat/tian`, working tree bersih). Tidak diubah oleh TA06.

### 2.2 Pemrosesan Gambar & Karakteristik Keluaran
- **`Website/ProcessImage.py`**:
  - Memecah gambar per baris (`1px`) menjadi `Baris{i}.jpg`, binarisasi ambang `R,G,B > 200` (latar) vs gelap (motif).
  - `ProcesImage(img)` mengubah gambar ke PNG RGBA: piksel terang (`R>150, G>150, B>200`) menjadi transparan `(255, 255, 255, 0)`, piksel gelap menjadi hitam `(0, 0, 0, 255)`.
  - `ScaleImage(img)` menskalakan 10x nearest-neighbor (`ImageOps.scale(img, 10, resample=0)`), menghasilkan **sel seragam 10 × 10 piksel** pada keluaran asli.
- **`Website/CreateImageModule.py` & `Website/Function.py`**:
  - Mode `1` = Tabu Search, Mode `2` = Greedy Search, Mode `3` = Random Search, Mode `4` = ACO (`pants`).
  - Mendukung pencerminan genap (`imageEven`) dan ganjil (`imageOdd`).
- **`Website/MotifModule.py`**:
  - `GridLidi()`, `GridMotif()` menggambar grid 10 × 10 piksel, `redLine()` menggambar garis tengah horizontal.
- **`Website/Coloring.py`**:
  - Pewarnaan otomatis multi-objektif (`NSDE`) menggunakan `UlosColorThread` (`C001`–`C035`) dan `UlosCharacteristic` (`Harungguan`, `Sadum`, `Puca`).
- **Kristik**: Tidak ditemukan modul/file `kristik` pada repository `ModulLidi`.

### 2.3 Model Database & Seed Aktual
- `Website/models.py`: `Motif`, `MotifForm`, `MotifForm1`, `Post`, `UlosColorThread` (`CODE`, `hsv`), `UlosCharacteristic` (`NAME`, `garis`, `pola`, `warna_dominasi`, `warna_aksen`, `kontras_warna`).
- `Website/management/commands/seed_colors.py`: 35 warna benang digital aktual **`C001`–`C035`** (format HSV).
- `Website/management/commands/seed_characteristics.py`: Karakteristik visual 3 jenis ulos prioritas (**Harungguan**, **Sadum**, **Puca**).

### 2.4 Inventaris Aset Gambar di Disk
- `static/img/motifs/harungguan/`: 39 file PNG
- `static/img/motifs/puca/`: 28 file PNG
- `static/img/motifs/sadum/`: 27 file PNG  
  *(Total 94 citra motif asli untuk tiga jenis ulos prioritas)*
- `static/img/motifs/{admin_collection,geometric,pro_geometric,generated}/`: 51 file
- `static/ColoringFile/output/`: 3 contoh hasil pewarnaan (`colored_ulos_Harungguan.png`, `colored_ulos_Puca.png`, `colored_ulos_Sadum.png`)
- `Image/`: 249 gambar keluaran pengguna
- `motif_awal/slices/`: 81 potongan baris

---

## 3. Audit `ulospedia` (`E:\TA06\ulospedia`)

### 3.1 Teknologi & Struktur
- **Frontend-only SPA**: Vue 3 (`^3.2.47`) + Vite (`^4.1.4`) + Tailwind CSS + Pinia + Axios.
- **Database/Backend lokal**: Tidak ada database, migrasi, model ORM, maupun file seed SQL/JSON/CSV di dalam repository ini.

### 3.2 API Eksternal & Skema Data Aktual
- Base URL (`axios.js`): `http://company.ditenun.com/api/v1`
- Endpoint publik:
  - `GET /ulospedia/client/ulos` (filter: `pageNo`, `ethnic`, `type`, `colors`, `search`) -> `data.ulosList.clientUlosResponseList` (`id`, `name`, `originEthnic`, `imageUrl`, `isAvailableOnEcommerce`).
  - `GET /ulospedia/client/ulos/{id}` -> `data.ulosDetail` (`name`, `ethnic`, `location`, `technique`, `length`, `width`, `meaning`, `func`, `clientUlosRelatedImageResponseList`, `availabilityOfProduct`, `clientProductDetailResponseList`).
  - `GET /ulospedia/client/weavers?theLoom={Gedogan|ATBM|ATM}` & `/ulospedia/client/weavers/{id}` (`id`, `name`, `theLoom`, `ethnic`, `age`, `domicile`, `story`).
- Tidak terdapat kolom `sejarah` maupun `references`/`sources` per jenis ulos pada skema API `ulosDetail`.

### 3.3 Konten Budaya Statis di Repository
- Tidak ada rekaman terstruktur untuk Harungguan/Sadum/Puca di dalam repo (`Harungguan` hanya muncul sebagai placeholder input dan aset gambar).
- Teks budaya umum yang benar-benar ada di template Vue:
  - `src/views/EndUser/HomeView.vue`: definisi umum Ulos dan siklus *lahir, hidup, dan mati*.
  - `src/views/EndUser/SejarahUlos.vue`: sejarah umum Ulos (merujuk *Hasibuan dan Rochmat, "Ulos sebagai Kearifan Budaya Batak Menuju Warisan Dunia"*), arti Ulos, dan Ulos di zaman modern.
  - `src/components/EndUser/JenisUlos.vue`: definisi Ulos Tradisional vs Ulos Pengembangan.
  - `src/views/EndUser/Penenun.vue`: deskripsi alat tenun Gedogan, ATBM, dan ATM.

---

## 4. Implikasi Arsitektur Integrasi TA06

1. **ModulLidi Adapter (`backend/src/ta06/adapters/modullidi_adapter.py`)**:
   - Membaca palet `C001`–`C035` langsung dari `ModulLidi/Website/management/commands/seed_colors.py` (konversi HSV ke sRGB, HEX, dan CIELAB).
   - Membaca daftar motif dari `ModulLidi/static/img/motifs/{harungguan,puca,sadum}` dan karakteristik dari `seed_characteristics.py`.
   - Tidak memodifikasi kode sumber maupun database MySQL `ModulLidi`.
2. **Ulospedia Adapter (`backend/src/ta06/adapters/ulospedia_adapter.py`)**:
   - Mendukung impor dari endpoint live `http://company.ditenun.com/api/v1/ulospedia/client/ulos` (opsional/online), impor berkas JSON sesuai skema `ulosDetail`, serta ekstraksi teks statis terverifikasi dari `ulospedia/src/views/EndUser/` dengan provenance file/baris dan status awal `Tercatat`.
   - Tidak mengarang klaim budaya Harungguan/Sadum/Puca yang tidak bersumber.
