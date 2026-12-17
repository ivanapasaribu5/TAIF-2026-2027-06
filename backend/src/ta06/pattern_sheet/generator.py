"""ReportLab Working Pattern Sheet PDF generator sourced from Knowledge Graph via SPARQL."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ta06.config import RuntimePaths, utc_now_iso
from ta06.ingestion.loader import compute_sha256
from ta06.knowledge_graph.competency_queries import COMPETENCY_QUERIES
from ta06.knowledge_graph.oxigraph_store import OxigraphKGStore
from ta06.profiles.schema import FeatureProfile
from ta06.storage.duckdb_store import DuckDBStore


PRIMARY_HEX = "#233B59"
TEAL_HEX = "#39877F"
BORDER_HEX = "#E7EBF0"
MUTED_HEX = "#788596"
WARN_BG_HEX = "#FDF6EC"
WARN_BORDER_HEX = "#C18B43"


def _render_annotated_fabric_image(profile: FeatureProfile) -> bytes | None:
    """Draw actual computed textile bands & motif bounding boxes onto the source image."""
    img_path = Path(profile.image_metadata.file_path)
    if not img_path.exists():
        return None
    with Image.open(img_path) as im:
        base = im.convert("RGBA")
        # Composite transparent background onto clean light canvas for PDF visibility
        bg = Image.new("RGBA", base.size, (247, 248, 250, 255))
        comp = Image.alpha_composite(bg, base).convert("RGB")

    draw = ImageDraw.Draw(comp)
    # Draw fabric bounding box
    fx, fy, fw, fh = profile.grid_reference.fabric_bbox
    draw.rectangle([fx, fy, fx + fw - 1, fy + fh - 1], outline=(35, 59, 89), width=2)

    # Draw textile bands (lajur)
    for b in profile.textile_bands:
        bx, by, bw, bh = b.pixel_bbox
        draw.rectangle([bx, by, bx + bw - 1, by + bh - 1], outline=(57, 135, 127), width=2)

    # Draw motif components (cap at 60 largest to avoid clutter)
    sorted_motifs = sorted(profile.motifs, key=lambda m: -m.area_cells)[:60]
    for m in sorted_motifs:
        mx, my, mw, mh = m.pixel_bbox
        draw.rectangle([mx, my, mx + mw - 1, my + mh - 1], outline=(193, 139, 67), width=1)

    buf = io.BytesIO()
    comp.save(buf, format="PNG")
    return buf.getvalue()


def _render_digital_grid_preview(profile: FeatureProfile) -> bytes | None:
    """Render a crisp digital grid visualization from the saved digital_grid_json artifact."""
    art_path = Path(profile.grid_reference.artifact_path)
    if not art_path.exists():
        return None
    data = json.loads(art_path.read_text(encoding="utf-8"))
    grid = data.get("color_index_grid", [])
    palette = data.get("palette", [])
    if not grid or not palette:
        return None

    rows = len(grid)
    cols = len(grid[0])
    cell = max(2, min(10, 420 // max(1, cols)))
    img = Image.new("RGB", (cols * cell, rows * cell), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    rgb_map = {int(p["color_index"]): tuple(p["rgb"]) for p in palette}

    for r in range(rows):
        for c in range(cols):
            rgb = rgb_map.get(int(grid[r][c]), (240, 240, 240))
            x0, y0 = c * cell, r * cell
            draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], fill=rgb)

    if cell >= 5:
        for r in range(rows + 1):
            draw.line([(0, r * cell), (cols * cell, r * cell)], fill=(210, 215, 222), width=1)
        for c in range(cols + 1):
            draw.line([(c * cell, 0), (c * cell, rows * cell)], fill=(210, 215, 222), width=1)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_pattern_sheet_pdf(
    design_id: str,
    store: DuckDBStore,
    kg: OxigraphKGStore,
    paths: RuntimePaths | None = None,
    physical_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a 9-section Working Pattern Sheet PDF from Knowledge Graph via SPARQL."""
    rt = paths or RuntimePaths()
    rt.ensure_dirs()

    profile = store.get_latest_profile_for_design(design_id)
    if profile is None:
        raise ValueError(f"Feature Profile tidak ditemukan untuk desain '{design_id}'. Jalankan ekstraksi terlebih dahulu.")

    # Query Knowledge Graph via SPARQL for traceability
    cq1_rows = [
        r for r in kg.query_sparql(COMPETENCY_QUERIES["CQ1"]["sparql"])["rows"]
        if r.get("designId") == design_id
    ]
    cq4_rows = [
        r for r in kg.query_sparql(COMPETENCY_QUERIES["CQ4"]["sparql"])["rows"]
        if r.get("designId") == design_id
    ]
    cq8_rows = [
        r for r in kg.query_sparql(COMPETENCY_QUERIES["CQ8"]["sparql"])["rows"]
        if r.get("designId") == design_id
    ]
    cb4_rows = [
        r for r in kg.query_sparql(COMPETENCY_QUERIES["CB4"]["sparql"])["rows"]
        if (r.get("ulosType") or "").lower() in {profile.ulos_type.lower(), "umum (ulos batak)"}
    ]

    prev_sheets = store.list_pattern_sheets(design_id)
    next_version = (prev_sheets[0]["version"] + 1) if prev_sheets else 1
    prev_sheet_id = prev_sheets[0]["sheet_id"] if prev_sheets else None
    pdf_path = rt.pdfs_dir / f"pattern_sheet_{design_id}_v{next_version}.pdf"

    # ReportLab Styles
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TA06Title", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor(PRIMARY_HEX), spaceAfter=4
    )
    subtitle_style = ParagraphStyle(
        "TA06Subtitle", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor(MUTED_HEX), spaceAfter=10
    )
    h2_style = ParagraphStyle(
        "TA06H2", parent=styles["Heading2"], fontSize=11, textColor=colors.HexColor(PRIMARY_HEX), spaceBefore=10, spaceAfter=4
    )
    body_style = ParagraphStyle(
        "TA06Body", parent=styles["Normal"], fontSize=9, leading=13, textColor=colors.HexColor("#263445")
    )
    warn_style = ParagraphStyle(
        "TA06Warn", parent=styles["Normal"], fontSize=8.5, leading=12, textColor=colors.HexColor("#7A5218")
    )

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )

    story: list[Any] = []
    sections_meta: list[dict[str, Any]] = []
    traceability: dict[str, Any] = {
        "profile_id": profile.profile_id,
        "design_id": design_id,
        "kg_queries_used": ["CQ1", "CQ4", "CQ8", "CB4"],
        "cq1_matches": len(cq1_rows),
        "cq4_matches": len(cq4_rows),
        "cq8_matches": len(cq8_rows),
        "cb4_eligible_claims": len(cb4_rows),
        "generated_at": utc_now_iso(),
    }

    # Header & Draft Disclaimer
    story.append(Paragraph(f"Draf Lembar Pola Kerja — {design_id}", title_style))
    story.append(
        Paragraph(
            f"TA06 Research Workspace • Versi {next_version} • Feature Profile: {profile.profile_id} • "
            f"Konfigurasi v{profile.configuration_version}",
            subtitle_style,
        )
    )

    disclaimer_tbl = Table(
        [[Paragraph(
            "<b>PERINGATAN DRAF DIGITAL:</b> Dokumen ini merupakan <b>draf awal hasil ekstraksi komputasional</b> "
            "dan <b>memerlukan pemeriksaan langsung oleh penenun</b> sebelum digunakan untuk produksi. "
            "Informasi fisik (ukuran kain, jumlah benang, kerapatan, lapis benang, waktu penanaman/pengangkatan) "
            "tidak dihasilkan dari tebakan citra.",
            warn_style,
        )]],
        colWidths=[178 * mm],
    )
    disclaimer_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(WARN_BG_HEX)),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor(WARN_BORDER_HEX)),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(disclaimer_tbl)
    story.append(Spacer(1, 6))

    # 1. Identitas Desain
    story.append(Paragraph("1. Identitas Desain", h2_style))
    id_rows = [
        ["Design ID", profile.design_id, "Jenis Ulos (Metadata)", profile.ulos_type],
        ["Fungsi Asal", profile.origin_function, "Kelompok Dataset", profile.dataset_group],
        ["Orientasi", profile.orientation, "Recoverability Status", profile.recoverability_status],
        ["Format Citra", f"{profile.image_metadata.format} ({profile.image_metadata.width}x{profile.image_metadata.height} px)", "SHA-256 (16 char)", profile.image_hash[:16]],
    ]
    t_id = Table(id_rows, colWidths=[34 * mm, 55 * mm, 38 * mm, 51 * mm])
    t_id.setStyle(
        TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F7F8FA")),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F7F8FA")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(BORDER_HEX)),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    story.append(t_id)
    sections_meta.append({"section": 1, "title": "Identitas Desain", "source": "KG:CQ1 + FeatureProfile"})

    # 2. Gambar Kain dengan Lajur dan Motif
    story.append(Paragraph("2. Gambar Kain dengan Lajur dan Motif", h2_style))
    annot_bytes = _render_annotated_fabric_image(profile)
    if annot_bytes:
        rl_img = RLImage(io.BytesIO(annot_bytes))
        max_w, max_h = 160 * mm, 65 * mm
        scale = min(max_w / rl_img.imageWidth, max_h / rl_img.imageHeight, 1.0)
        rl_img.drawWidth = rl_img.imageWidth * scale
        rl_img.drawHeight = rl_img.imageHeight * scale
        story.append(rl_img)
    story.append(
        Paragraph(
            f"Jumlah lajur terdeteksi: <b>{len(profile.textile_bands)}</b> | "
            f"Jumlah komponen motif: <b>{len(profile.motifs)}</b> | "
            f"Kelompok motif: <b>{profile.design_elements.get('motif_group_count', 0)}</b>.",
            body_style,
        )
    )
    sections_meta.append({"section": 2, "title": "Gambar Kain dengan Lajur dan Motif", "source": "KG:CQ4 + BoundingBoxes"})

    # 3. Palet Warna
    story.append(Paragraph("3. Palet Warna & Kandidat Kode Digital", h2_style))
    cell_style = ParagraphStyle("PalCell", parent=body_style, fontSize=8, leading=10, spaceAfter=0, spaceBefore=0)
    pal_rows = [["Nama Warna", "HEX", "Peran", "Luas (%)", "ΔE00 Dominan", "3 Kandidat Digital (C001–C035)"]]
    for p in profile.palette[:12]:
        cands = ", ".join(f"{c.code} {c.name} (ΔE={c.delta_e00:.1f})" for c in p.digital_candidates) or "-"
        pal_rows.append([
            Paragraph(f"<b>{p.name}</b>", cell_style),
            p.hex,
            p.role,
            f"{p.area_ratio * 100:.2f}%",
            f"{p.delta_e00_to_dominant:.2f}",
            Paragraph(cands, cell_style),
        ])
    t_pal = Table(pal_rows, colWidths=[30 * mm, 18 * mm, 18 * mm, 16 * mm, 20 * mm, 76 * mm])
    t_pal.setStyle(
        TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(PRIMARY_HEX)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(BORDER_HEX)),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ])
    )
    story.append(t_pal)
    sections_meta.append({"section": 3, "title": "Palet Warna", "source": "KG:CQ8 + CIELAB/CIEDE2000"})

    # 4. Grid dan Urutan
    story.append(Paragraph("4. Grid Pola Digital dan Urutan", h2_style))
    gr = profile.grid_reference
    story.append(
        Paragraph(
            f"Ukuran grid: <b>{gr.cols} kolom × {gr.rows} baris</b> (ukuran sel {gr.cell_width_px:.2f}×{gr.cell_height_px:.2f} px) • "
            f"Keseragaman kotak: <b>{gr.grid_uniformity_score * 100:.1f}%</b> • "
            f"Proporsi sel ragu: <b>{gr.uncertain_cell_ratio * 100:.2f}%</b> • "
            f"Metode: {gr.detection_method}.",
            body_style,
        )
    )
    grid_bytes = _render_digital_grid_preview(profile)
    if grid_bytes:
        rl_grid = RLImage(io.BytesIO(grid_bytes))
        max_w, max_h = 150 * mm, 55 * mm
        scale = min(max_w / rl_grid.imageWidth, max_h / rl_grid.imageHeight, 1.0)
        rl_grid.drawWidth = rl_grid.imageWidth * scale
        rl_grid.drawHeight = rl_grid.imageHeight * scale
        story.append(Spacer(1, 4))
        story.append(rl_grid)
    sections_meta.append({"section": 4, "title": "Grid dan Urutan", "source": f"Artifact:{gr.artifact_path}"})

    # 5. Skala dan Jumlah Benang (NO GUESSING)
    story.append(Paragraph("5. Skala dan Jumlah Benang", h2_style))
    if physical_params:
        phys_text = "; ".join(f"{k}: {v}" for k, v in physical_params.items())
        story.append(Paragraph(f"Parameter fisik dari sumber terverifikasi: {phys_text}", body_style))
    else:
        story.append(
            Paragraph(
                "Informasi fisik (ukuran kain dalam cm, jumlah benang lungsi/pakan, kerapatan benang, lapis benang) "
                "<b>tidak tersedia dari citra digital</b>. Nilai fisik tidak diestimasi secara otomatis dan harus "
                "diisi oleh penenun atau sumber spesifikasi fisik resmi.",
                body_style,
            )
        )
    sections_meta.append({"section": 5, "title": "Skala dan Jumlah Benang", "source": "PhysicalParams_Or_NotAvailable"})

    # 6. Instruksi Pengerjaan
    story.append(Paragraph("6. Ringkasan Lajur & Catatan Pengerjaan", h2_style))
    band_rows = [["Lajur", "Baris Mulai", "Baris Akhir", "Tinggi (Baris)", "Kepadatan", "Status"]]
    for b in profile.textile_bands[:15]:
        band_rows.append([b.band_id, str(b.row_start), str(b.row_end), str(b.height_rows), f"{b.mean_density:.3f}", b.recoverability_status])
    t_band = Table(band_rows, colWidths=[28 * mm, 26 * mm, 26 * mm, 30 * mm, 28 * mm, 40 * mm])
    t_band.setStyle(
        TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(TEAL_HEX)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(BORDER_HEX)),
        ])
    )
    story.append(t_band)
    story.append(
        Paragraph(
            "Catatan: Waktu penanaman dan pengangkatan lidi fisik tidak diestimasi dari gambar dan memerlukan validasi penenun.",
            body_style,
        )
    )
    sections_meta.append({"section": 6, "title": "Instruksi Pengerjaan", "source": "KG:CQ4"})

    # 7. Panduan Warna Benang
    story.append(Paragraph("7. Panduan Warna Benang (Kandidat Digital)", h2_style))
    story.append(
        Paragraph(
            "Kode C001–C035 pada Bagian 3 merupakan <b>kandidat warna digital terdekat</b> berdasarkan jarak CIEDE2000 "
            "terhadap palet ModulLidi dan <b>bukan verifikasi warna benang fisik</b>. Penenun wajib mencocokkan "
            "kode benang dengan sampel benang fisik aktual.",
            body_style,
        )
    )
    sections_meta.append({"section": 7, "title": "Panduan Warna Benang", "source": "ModulLidi:C001-C035"})

    # 8. Keterangan Budaya (ONLY CB4 eligible claims)
    story.append(Paragraph("8. Keterangan Budaya (Klaim Memenuhi Syarat — CB4)", h2_style))
    claim_ids_used: list[str] = []
    if cb4_rows:
        for r in cb4_rows[:8]:
            cid = r.get("claimId") or ""
            claim_ids_used.append(cid)
            story.append(
                Paragraph(
                    f"• <b>[{r.get('status')}] {r.get('ulosType')} ({r.get('category')}):</b> "
                    f"{r.get('statement')} <i>(Sumber: {r.get('sourceTitle')}; ID: {cid})</i>",
                    body_style,
                )
            )
    else:
        story.append(
            Paragraph(
                "Belum terdapat klaim budaya berstatus 'Bersumber' atau 'Terkonfirmasi' pada Knowledge Graph "
                f"untuk jenis ulos '{profile.ulos_type}'. Sistem tidak menyimpulkan makna budaya dari fitur visual.",
                body_style,
            )
        )
    sections_meta.append({"section": 8, "title": "Keterangan Budaya", "source": "KG:CB4"})

    # 9. Validasi, Provenance & Traceability
    story.append(Paragraph("9. Validasi, Provenance, dan Traceability", h2_style))
    prov = profile.provenance
    story.append(
        Paragraph(
            f"Activity ID: <code>{prov.activity_id}</code> • Agent: <code>{prov.agent_id}</code> • "
            f"Config Hash: <code>{prov.config_hash}</code> • Diekstrak: {prov.ended_at} • "
            f"SPARQL Traceability: CQ1 ({len(cq1_rows)}), CQ4 ({len(cq4_rows)}), CQ8 ({len(cq8_rows)}), CB4 ({len(cb4_rows)}).",
            body_style,
        )
    )
    sections_meta.append({"section": 9, "title": "Validasi dan Catatan", "source": f"PROV-O:{prov.activity_id}"})

    doc.build(story)

    sha = compute_sha256(pdf_path)
    sheet_rec = store.save_pattern_sheet(
        design_id=design_id,
        profile_id=profile.profile_id,
        pdf_path=pdf_path,
        sha256=sha,
        claim_ids=claim_ids_used,
        sections=sections_meta,
        traceability=traceability,
    )
    kg.ingest_pattern_sheet(sheet_rec, previous_sheet_id=prev_sheet_id)
    sheet_rec["sections"] = sections_meta
    sheet_rec["traceability"] = traceability
    sheet_rec["claim_ids"] = claim_ids_used
    return sheet_rec
