# Knowledge Graph, SHACL, SPARQL & Working Pattern Sheet — TA06

## 1. Arsitektur Tiga Lapisan (Oxigraph Named Graphs)
1. **Visual Features Layer** (`<http://ta06.ditenun.id/graph/visual-features>`): `ta06:Design`, `ta06:SourceImage`, `ta06:FeatureProfile`, `ta06:StructuralFeature`, `ta06:ColorFeature`, `ta06:PaletteColor`, `ta06:PaletteCandidate`, `ta06:TextileBand`, `ta06:MotifGroup`, `ta06:DigitalArtifact`, `ta06:PatternSheet`, `ta06:FeatureRelationship`, dan PROV-O (`prov:Entity`, `prov:Activity`, `prov:Agent`, `prov:used`, `prov:wasGeneratedBy`, `prov:wasDerivedFrom`, `prov:wasAttributedTo`, `prov:wasAssociatedWith`, `prov:wasRevisionOf`).
2. **Cultural Claims Layer** (`<http://ta06.ditenun.id/graph/cultural-claims>`): `ta06:CulturalClaim`, `ta06:CulturalSource`, `ta06:ClaimStatusEvent`, `ta06:UlosType`. Terpisah tegas dari fitur visual — sistem tidak pernah menyimpulkan makna budaya dari piksel.
3. **Linking Layer** (`<http://ta06.ditenun.id/graph/linking>`): Menghubungkan `ta06:Design -> ta06:hasUlosType -> ta06:UlosType`, `ta06:CulturalClaim -> ta06:aboutUlosType -> ta06:UlosType`, serta `ta06:eligibleForPatternSheet` (`true` hanya bila status `Bersumber` atau `Terkonfirmasi`).

## 2. Validasi SHACL (`ontology/ta06_shapes.ttl`)
Enam `sh:NodeShape` ditegakkan melalui `pyshacl` sebelum penyimpanan ke Oxigraph:
- `FeatureProfileShape`, `ExtractionActivityShape`, `TextileBandShape`, `CulturalClaimShape`, `DigitalArtifactShape`, dan `FeatureRelationshipShape`.
- Graf yang tidak memenuhi SHACL (`conforms=False`) ditolak dan tidak disimpan ke Oxigraph.

## 3. Competency Questions (`backend/src/ta06/knowledge_graph/competency_queries.py`)
Seluruh 14 query SPARQL (Visual **CQ1–CQ9** dan Budaya **CB1–CB5**) tersedia melalui CLI (`ta06 kg-query`), API (`/api/kg/competency-queries`), dan halaman **Knowledge Graph Explorer**.

## 4. Working Pattern Sheet PDF (`backend/src/ta06/pattern_sheet/generator.py`)
Dibangkitkan per desain dari Knowledge Graph menggunakan SPARQL (`CQ1`, `CQ4`, `CQ8`, `CB4`) dalam 9 bagian wajib:
1. Identitas desain.
2. Gambar kain dengan anotasi lajur & motif (koordinat komputasi aktual).
3. Palet warna & 3 kandidat kode digital `C001–C035`.
4. Grid pola digital & urutan.
5. Skala dan jumlah benang (tidak ditebak dari gambar; hanya ditampilkan jika parameter fisik diberikan).
6. Instruksi pengerjaan & ringkasan lajur.
7. Panduan warna benang (dengan disclaimer kandidat digital).
8. Keterangan budaya (hanya klaim `CB4` berstatus `Bersumber`/`Terkonfirmasi`).
9. Validasi, provenance PROV-O, traceability SPARQL, dan peringatan draf digital yang memerlukan pemeriksaan penenun.
