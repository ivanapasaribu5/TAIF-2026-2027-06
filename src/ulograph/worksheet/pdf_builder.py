"""Generator PDF Draf Lembar Panduan Kerja Penenun 11 halaman berbasis ReportLab + PROV-O."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from ulograph.knowledge_graph.pipeline import DATA, UloGraphKG
from ulograph.domain.models import (
    ProductionScaleParams,
    RecoverabilityStatus,
    WorksheetInfoSource,
    WorksheetRecord,
    WorksheetSectionTrace,
)
from ulograph.worksheet.weaving_plan import (
    LajurPlan,
    SectionSpec,
    WeavingPlan,
    build_weaving_plan,
)

# ============================================================================
# Palet warna & konstanta halaman (selaras dengan Lembar_Panduan_Kerja_Penenun.pdf)
# ============================================================================

PAGE_W, PAGE_H = A4  # 595.27 x 841.89 pt
MARGIN_X = 36
CONTENT_W = PAGE_W - 2 * MARGIN_X

C_NAVY = "#1E3A5F"
C_BLUE_DARK = "#1E40AF"
C_BLUE_BG = "#EBF2FA"
C_BLUE_BORDER = "#93B4D8"

C_TEXT = "#1E293B"
C_MUTED = "#64748B"
C_BORDER = "#CBD5E1"
C_ROW_ALT = "#F8FAFC"
C_WHITE = "#FFFFFF"

C_GREEN_BG = "#DCFCE7"
C_GREEN_FG = "#166534"
C_GREEN_BD = "#86EFAC"

C_AMBER_BG = "#FEF3C7"
C_AMBER_FG = "#92400E"
C_AMBER_BD = "#F59E0B"

C_RED_BG = "#FEE2E2"
C_RED_FG = "#991B1B"
C_RED_BD = "#FCA5A5"

C_KG_BG = "#EDE9FE"
C_KG_FG = "#5B21B6"
C_KG_BD = "#C4B5FD"

C_GRAY_BG = "#F1F5F9"
C_GRAY_FG = "#334155"
C_GRAY_BD = "#94A3B8"

FONT_REG = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
FONT_ITALIC = "Helvetica-Oblique"
UNICODE_OK = False


def _init_fonts() -> None:
    """Daftarkan font TTF Unicode lintas OS jika tersedia; fallback aman ke Helvetica."""
    global FONT_REG, FONT_BOLD, FONT_ITALIC, UNICODE_OK
    candidates = [
        (
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("C:/Windows/Fonts/arialbd.ttf"),
            Path("C:/Windows/Fonts/ariali.ttf"),
        ),
        (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"),
        ),
        (
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf"),
        ),
        (
            Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial Italic.ttf"),
        ),
    ]
    for reg_p, bold_p, ital_p in candidates:
        if reg_p.exists() and bold_p.exists():
            try:
                pdfmetrics.registerFont(TTFont("UloSans", str(reg_p)))
                pdfmetrics.registerFont(TTFont("UloSans-Bold", str(bold_p)))
                if ital_p.exists():
                    pdfmetrics.registerFont(TTFont("UloSans-Italic", str(ital_p)))
                    FONT_ITALIC = "UloSans-Italic"
                else:
                    FONT_ITALIC = "UloSans"
                FONT_REG = "UloSans"
                FONT_BOLD = "UloSans-Bold"
                UNICODE_OK = True
                return
            except Exception:
                continue


def _txt(s: str) -> str:
    """Ganti glif yang tidak didukung Helvetica bila fallback aktif."""
    if UNICODE_OK:
        return s
    return (
        s.replace("→", "->")
        .replace("ΔΕ", "Delta E")
        .replace("ΔE", "Delta E")
        .replace("Δ", "Delta ")
        .replace("₀", "0")
        .replace("₁", "1")
        .replace("₂", "2")
        .replace("☐", "[ ]")
        .replace("■", "#")
        .replace("□", ".")
        .replace("•", "-")
        .replace("—", "-")
    )


def _fmt_num_id(val: float, decimals: int = 0) -> str:
    if decimals == 0:
        return f"{int(round(val)):,}".replace(",", ".")
    s = f"{val:,.{decimals}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def _wrap_text(text: str, font_name: str, font_size: float, max_w: float) -> list[str]:
    clean = _txt(str(text))
    words = clean.split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        trial = f"{cur} {w}"
        if pdfmetrics.stringWidth(trial, font_name, font_size) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _draw_wrapped(
    c: Canvas,
    text: str,
    x: float,
    y_top: float,
    max_w: float,
    font_name: str = "",
    font_size: float = 8.0,
    leading: float = 10.5,
    color_hex: str = C_TEXT,
    max_lines: int | None = None,
) -> float:
    fn = font_name or FONT_REG
    lines = _wrap_text(text, fn, font_size, max_w)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        if len(lines[-1]) > 3:
            lines[-1] = lines[-1][:-3] + "..."
    c.setFont(fn, font_size)
    c.setFillColor(HexColor(color_hex))
    y = y_top
    for ln in lines:
        c.drawString(x, y - font_size, ln)
        y -= leading
    return y


def _draw_pill(
    c: Canvas,
    x: float,
    y_center: float,
    label: str,
    bg_hex: str,
    fg_hex: str,
    border_hex: str | None = None,
    font_size: float = 6.5,
    height: float = 13.0,
    pad_x: float = 6.5,
) -> float:
    txt = _txt(label)
    tw = pdfmetrics.stringWidth(txt, FONT_BOLD, font_size)
    pw = tw + 2 * pad_x
    c.setFillColor(HexColor(bg_hex))
    c.setStrokeColor(HexColor(border_hex or bg_hex))
    c.setLineWidth(0.6)
    c.roundRect(x, y_center - height / 2, pw, height, height / 2, stroke=1, fill=1)
    c.setFillColor(HexColor(fg_hex))
    c.setFont(FONT_BOLD, font_size)
    c.drawCentredString(x + pw / 2, y_center - font_size * 0.34, txt)
    return pw


def _status_colors(status: str) -> tuple[str, str, str]:
    st = (status or "").lower()
    if st == "exact":
        return C_GREEN_BG, C_GREEN_FG, C_GREEN_BD
    if st in ("approximate", "relasi approximate"):
        return C_AMBER_BG, C_AMBER_FG, C_AMBER_BD
    if st == "not_recoverable":
        return C_RED_BG, C_RED_FG, C_RED_BD
    return C_GRAY_BG, C_GRAY_FG, C_GRAY_BD


def _draw_checkbox(c: Canvas, x: float, y_center: float, size: float = 8.5, stroke: str = C_MUTED) -> None:
    c.setStrokeColor(HexColor(stroke))
    c.setFillColor(HexColor(C_WHITE))
    c.setLineWidth(0.75)
    c.rect(x, y_center - size / 2, size, size, stroke=1, fill=1)


def _draw_swatch(c: Canvas, x: float, y_center: float, size: float = 9.0, hex_code: str = "#000000") -> None:
    safe_hex = hex_code if isinstance(hex_code, str) and hex_code.startswith("#") and len(hex_code) == 7 else "#CCCCCC"
    c.setStrokeColor(HexColor("#475569"))
    c.setFillColor(HexColor(safe_hex))
    c.setLineWidth(0.5)
    c.rect(x, y_center - size / 2, size, size, stroke=1, fill=1)


def _draw_lidi_strip(c: Canvas, x: float, y_center: float, bits: list[int], max_w: float, cell_h: float = 7.5) -> None:
    if not bits:
        return
    n = len(bits)
    step = min(6.2, max_w / max(1, n))
    cw = max(1.6, step - 0.6)
    y0 = y_center - cell_h / 2
    c.setLineWidth(0.35)
    for i, b in enumerate(bits):
        cx = x + i * step
        if cx + cw > x + max_w + 0.5:
            break
        if b == 1:
            c.setFillColor(HexColor("#1E293B"))
            c.setStrokeColor(HexColor("#1E293B"))
        elif b == 0:
            c.setFillColor(HexColor(C_WHITE))
            c.setStrokeColor(HexColor("#64748B"))
        else:
            c.setFillColor(HexColor("#94A3B8"))
            c.setStrokeColor(HexColor("#64748B"))
        c.rect(cx, y0, cw, cell_h, stroke=1, fill=1)


def _draw_page_chrome(
    c: Canvas,
    page_num: int,
    design_id: str,
    ws_version: int,
    title: str | None = None,
    subtitle: str | None = None,
    right_pill: tuple[str, str, str, str] | None = None,
) -> float:
    """Gambar header biru navy ringan + footer di setiap halaman, mengembalikan y awal konten."""
    # Pita tipis aksen navy di tepi atas
    c.setFillColor(HexColor(C_NAVY))
    c.rect(0, PAGE_H - 6, PAGE_W, 6, stroke=0, fill=1)

    # Footer
    c.setStrokeColor(HexColor(C_BORDER))
    c.setLineWidth(0.5)
    c.line(MARGIN_X, 28, PAGE_W - MARGIN_X, 28)
    c.setFont(FONT_REG, 6.8)
    c.setFillColor(HexColor(C_MUTED))
    c.drawString(
        MARGIN_X,
        17,
        _txt(f"UloGraph - Draf otomatis, perlu pemeriksaan penenun | ID: {design_id} | Versi lembar: v{ws_version}"),
    )
    c.drawRightString(PAGE_W - MARGIN_X, 17, f"Halaman {page_num} / 11")

    y = PAGE_H - 28
    if title:
        c.setFont(FONT_BOLD, 15.5)
        c.setFillColor(HexColor(C_NAVY))
        c.drawString(MARGIN_X, y - 14, _txt(title))
        if right_pill:
            lbl, bg, fg, bd = right_pill
            pw = pdfmetrics.stringWidth(_txt(lbl), FONT_BOLD, 6.5) + 13
            _draw_pill(c, PAGE_W - MARGIN_X - pw, y - 9, lbl, bg, fg, bd)
        y -= 20
        if subtitle:
            c.setFont(FONT_REG, 8.2)
            c.setFillColor(HexColor(C_MUTED))
            c.drawString(MARGIN_X, y - 8, _txt(subtitle))
            y -= 13
        c.setStrokeColor(HexColor(C_NAVY))
        c.setLineWidth(1.0)
        c.line(MARGIN_X, y, PAGE_W - MARGIN_X, y)
        y -= 12
    return y


def _draw_section_header(
    c: Canvas,
    y_top: float,
    text: str,
    pills: list[tuple[str, str, str, str]] | None = None,
) -> float:
    c.setFont(FONT_BOLD, 10.2)
    c.setFillColor(HexColor(C_NAVY))
    c.drawString(MARGIN_X, y_top - 10, _txt(text))
    if pills:
        px = PAGE_W - MARGIN_X
        for lbl, bg, fg, bd in reversed(pills):
            pw = pdfmetrics.stringWidth(_txt(lbl), FONT_BOLD, 6.5) + 13
            px -= pw
            _draw_pill(c, px, y_top - 6.5, lbl, bg, fg, bd)
            px -= 5
    return y_top - 17


def _draw_callout(
    c: Canvas,
    x: float,
    y_top: float,
    w: float,
    text: str,
    bg_hex: str = C_AMBER_BG,
    border_hex: str = C_AMBER_BD,
    fg_hex: str = C_AMBER_FG,
    font_size: float = 7.4,
    pad: float = 7.0,
) -> float:
    lines = _wrap_text(text, FONT_REG, font_size, w - 2 * pad - 4)
    leading = font_size + 2.8
    h = len(lines) * leading + 2 * pad - 1.5
    c.setFillColor(HexColor(bg_hex))
    c.setStrokeColor(HexColor(border_hex))
    c.setLineWidth(0.5)
    c.rect(x, y_top - h, w, h, stroke=1, fill=1)
    c.setFillColor(HexColor(border_hex))
    c.rect(x, y_top - h, 3.0, h, stroke=0, fill=1)
    _draw_wrapped(c, text, x + pad + 2, y_top - pad, w - 2 * pad - 4, FONT_REG, font_size, leading, fg_hex)
    return y_top - h


def _draw_motif_grid(
    c: Canvas,
    x: float,
    y_top: float,
    max_w: float,
    max_h: float,
    lp: LajurPlan,
) -> float:
    mat = lp.display_matrix
    if not mat:
        c.setFont(FONT_ITALIC, 7.5)
        c.setFillColor(HexColor(C_MUTED))
        c.drawString(x, y_top - 12, "Grid tidak tersedia.")
        return y_top - 22

    n_rows = len(mat)
    n_cols = len(mat[0]) if mat else 1
    right_label_w = 56
    top_label_h = 11
    avail_w = max(80, max_w - right_label_w)
    avail_h = max(36, max_h - top_label_h)

    cell_size = min(avail_w / max(1, n_cols), avail_h / max(1, n_rows), 14.0)
    grid_w = cell_size * n_cols
    grid_h = cell_size * n_rows
    start_x = x + (avail_w - grid_w) / 2
    grid_top_y = y_top - top_label_h

    # Label nomor kolom (1, 5, 9, ...)
    c.setFont(FONT_REG, 6.2)
    c.setFillColor(HexColor(C_MUTED))
    step_lbl = 1 if n_cols <= 12 else (4 if n_cols <= 40 else 8)
    for col in range(0, n_cols, step_lbl):
        c.drawCentredString(start_x + col * cell_size + cell_size / 2, grid_top_y + 2.5, str(col + 1))

    # Sel warna vektor
    c.setLineWidth(0.35)
    c.setStrokeColor(HexColor("#475569"))
    for r in range(n_rows):
        cy = grid_top_y - (r + 1) * cell_size
        for col in range(n_cols):
            val = mat[r][col]
            if val == 1:
                fill_hex = lp.accent_hex
            elif val == 0:
                fill_hex = lp.base_hex
            else:
                fill_hex = "#CBD5E1"
            c.setFillColor(HexColor(fill_hex))
            c.rect(start_x + col * cell_size, cy, cell_size, cell_size, stroke=1, fill=1)

        # Label kanan "B1 · A1"
        if r < len(lp.row_steps):
            lbl = _txt(f"B{lp.row_steps[r].row_num} · {lp.row_steps[r].lidi_id}")
        else:
            lbl = f"B{r + 1}"
        c.setFont(FONT_REG, 6.3 if n_rows <= 16 else 5.2)
        c.setFillColor(HexColor(C_TEXT))
        c.drawString(start_x + grid_w + 5, cy + cell_size * 0.28, lbl)

    return grid_top_y - grid_h - 6


def _draw_fabric_diagram(
    c: Canvas,
    x: float,
    y_top: float,
    w: float,
    h: float,
    sections: list[SectionSpec],
) -> None:
    """Gambar 1: Tata letak kain dari ujung ke ujung (U1 -> U2) secara proporsional."""
    total_len = sum(max(0.1, s.length_cm) for s in sections) or 1.0
    box_x = x + 36
    box_w = w - 90
    cur_y = y_top

    c.setStrokeColor(HexColor(C_NAVY))
    c.setLineWidth(0.9)
    c.rect(box_x, y_top - h, box_w, h, stroke=1, fill=0)

    for sc in sections:
        bh = h * (max(0.1, sc.length_cm) / total_len)
        by = cur_y - bh
        if sc.kind == "ujung":
            c.setFillColor(HexColor("#E2E8F0"))
        elif sc.kind == "polos":
            c.setFillColor(HexColor(sc.color_hex))
        elif sc.kind == "lajur_c":
            c.setFillColor(HexColor(sc.color_hex))
        else:
            c.setFillColor(HexColor(sc.color_hex))

        c.setStrokeColor(HexColor("#475569"))
        c.setLineWidth(0.4)
        c.rect(box_x, by, box_w, bh, stroke=1, fill=1)

        # Pola garis arsir ringan untuk membedakan lajur motif A/B
        if sc.kind in ("lajur_a", "lajur_b"):
            c.setStrokeColor(HexColor("#1E293B"))
            c.setLineWidth(0.3)
            step = 8 if sc.kind == "lajur_a" else 12
            sx = box_x + 4
            while sx < box_x + box_w - 4:
                c.line(sx, by + 2, sx + (4 if sc.kind == "lajur_b" else 0), cur_y - 2)
                sx += step

        if bh >= 10:
            c.setFont(FONT_BOLD, 6.2)
            txt_color = "#1E293B" if sc.kind in ("ujung", "lajur_a", "lajur_b") else C_WHITE
            if sc.color_hex.upper() in ("#FFFFFF", "#FFF1B8", "#FEF3C7", "#E2E8F0"):
                txt_color = C_NAVY
            c.setFillColor(HexColor(txt_color))
            c.drawCentredString(box_x + box_w / 2, by + bh / 2 - 2.2, sc.code)

        # Label panjang di sisi kanan
        if bh >= 9:
            c.setFont(FONT_REG, 5.8)
            c.setFillColor(HexColor(C_MUTED))
            c.drawString(box_x + box_w + 5, by + bh / 2 - 2, f"{sc.code}: {sc.length_cm:.1f} cm")
        cur_y = by


def _draw_lidi_table(c: Canvas, y_top: float, lp: LajurPlan, row_h: float = 18.0) -> float:
    cols = [42, 128, 224, 92, CONTENT_W - 486]
    headers = ["Lidi", "Pola (■ angkat, □ tinggal)", "Hitungan", "Dipakai di baris", "Frek."]
    x = MARGIN_X
    hh = 17.0
    c.setFillColor(HexColor(C_BLUE_BG))
    c.setStrokeColor(HexColor(C_BORDER))
    c.setLineWidth(0.5)
    c.rect(x, y_top - hh, CONTENT_W, hh, stroke=1, fill=1)
    cx = x
    c.setFont(FONT_BOLD, 7.2)
    c.setFillColor(HexColor(C_NAVY))
    for hd, cw in zip(headers, cols):
        c.drawString(cx + 4, y_top - 11.5, _txt(hd))
        cx += cw

    y = y_top - hh
    for idx, ld in enumerate(lp.lidis):
        lines = _wrap_text(ld.notation, FONT_REG, 6.8, cols[2] - 8)
        rh = max(row_h, len(lines) * 9.0 + 6.0)
        bg = C_WHITE if idx % 2 == 0 else C_ROW_ALT
        c.setFillColor(HexColor(bg))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(x, y - rh, CONTENT_W, rh, stroke=1, fill=1)
        cx = x
        # Kolom Lidi
        c.setFont(FONT_BOLD, 7.5)
        c.setFillColor(HexColor(C_BLUE_DARK))
        c.drawString(cx + 5, y - rh / 2 - 2.6, ld.lidi_id)
        cx += cols[0]
        # Kolom Pola vektor
        _draw_lidi_strip(c, cx + 4, y - rh / 2, ld.bits, cols[1] - 8, cell_h=7.2)
        cx += cols[1]
        # Kolom Hitungan
        _draw_wrapped(c, ld.notation, cx + 4, y - 4, cols[2] - 8, FONT_REG, 6.8, 9.0, C_TEXT)
        cx += cols[2]
        # Kolom Dipakai di baris
        used_str = ", ".join(str(r) for r in ld.used_in_rows[:6])
        if len(ld.used_in_rows) > 6:
            used_str += f", +{len(ld.used_in_rows) - 6}"
        c.setFont(FONT_REG, 6.8)
        c.setFillColor(HexColor(C_TEXT))
        c.drawString(cx + 4, y - rh / 2 - 2.4, used_str)
        cx += cols[3]
        # Kolom Frek.
        c.drawCentredString(cx + cols[4] / 2, y - rh / 2 - 2.4, str(ld.frequency))
        y -= rh
    return y


def _draw_steps_table(
    c: Canvas,
    y_top: float,
    lp: LajurPlan,
    row_h: float = 24.0,
    plain_between: bool = True,
) -> float:
    cols = [38, 42, CONTENT_W - 122, 42]
    headers = ["Baris", "Lidi", "Langkah", "Selesai"]
    x = MARGIN_X
    hh = 17.0
    c.setFillColor(HexColor(C_BLUE_BG))
    c.setStrokeColor(HexColor(C_BORDER))
    c.rect(x, y_top - hh, CONTENT_W, hh, stroke=1, fill=1)
    cx = x
    c.setFont(FONT_BOLD, 7.2)
    c.setFillColor(HexColor(C_NAVY))
    for hd, cw in zip(headers, cols):
        c.drawString(cx + 4, y_top - 11.5, hd)
        cx += cw

    y = y_top - hh
    for idx, st in enumerate(lp.row_steps):
        if plain_between:
            desc = (
                f"Angkat lidi {st.lidi_id} → masukkan pakan sungkit {lp.accent_yarn_code} → "
                f"turunkan lidi → masukkan 1 pakan dasar {lp.base_yarn_code} → rapatkan dengan balobas"
            )
        else:
            desc = (
                f"Angkat lidi {st.lidi_id} → masukkan pakan sungkit {lp.accent_yarn_code} → "
                f"turunkan lidi → rapatkan dengan balobas"
            )
        bg = C_WHITE if idx % 2 == 0 else C_ROW_ALT
        c.setFillColor(HexColor(bg))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(x, y - row_h, CONTENT_W, row_h, stroke=1, fill=1)
        cx = x
        c.setFont(FONT_REG, 7.3)
        c.setFillColor(HexColor(C_TEXT))
        c.drawCentredString(cx + cols[0] / 2, y - row_h / 2 - 2.5, str(st.row_num))
        cx += cols[0]
        c.setFont(FONT_BOLD, 7.4)
        c.setFillColor(HexColor(C_BLUE_DARK))
        c.drawCentredString(cx + cols[1] / 2, y - row_h / 2 - 2.5, st.lidi_id)
        cx += cols[1]
        _draw_wrapped(c, desc, cx + 5, y - 4, cols[2] - 10, FONT_REG, 6.9, 9.0, C_TEXT, max_lines=2)
        cx += cols[2]
        _draw_checkbox(c, cx + cols[3] / 2 - 4.2, y - row_h / 2, 8.4)
        y -= row_h
    return y


def _draw_section_card(c: Canvas, y_top: float, sc: SectionSpec, card_h: float) -> float:
    x = MARGIN_X
    w = CONTENT_W
    header_h = 19.0
    meta_h = 18.0
    footer_h = 17.0
    body_h = card_h - header_h - meta_h - footer_h

    # Frame luar
    c.setFillColor(HexColor(C_WHITE))
    c.setStrokeColor(HexColor(C_BORDER))
    c.setLineWidth(0.7)
    c.rect(x, y_top - card_h, w, card_h, stroke=1, fill=1)

    # Header bar
    c.setFillColor(HexColor(C_BLUE_BG))
    c.rect(x, y_top - header_h, w, header_h, stroke=1, fill=1)
    c.setFillColor(HexColor(C_NAVY))
    c.rect(x, y_top - header_h, 28, header_h, stroke=0, fill=1)
    c.setFont(FONT_BOLD, 8.0)
    c.setFillColor(HexColor(C_WHITE))
    c.drawCentredString(x + 14, y_top - 12.2, sc.code)

    baris_txt = f" · {sc.weft_rows} baris" if sc.weft_rows > 0 else ""
    htitle = f"{sc.name}   |   {sc.start_cm:.1f}-{sc.end_cm:.1f} cm dari ujung awal   |   {sc.length_cm:.1f} cm{baris_txt}"
    c.setFont(FONT_BOLD, 7.6)
    c.setFillColor(HexColor(C_NAVY))
    c.drawString(x + 34, y_top - 12.0, _txt(htitle))
    _draw_checkbox(c, x + w - 16, y_top - header_h / 2, 8.5)

    # Strip metadata: Teknik | Pakan | Lidi
    my = y_top - header_h
    mcols = [w * 0.30, w * 0.45, w * 0.25]
    c.setFillColor(HexColor(C_ROW_ALT))
    c.rect(x, my - meta_h, w, meta_h, stroke=1, fill=1)
    mx = x
    for lbl, val, mw in zip(["Teknik", "Pakan", "Lidi"], [sc.technique, sc.weft_desc, sc.lidi_desc], mcols):
        c.setFont(FONT_BOLD, 6.2)
        c.setFillColor(HexColor(C_MUTED))
        c.drawString(mx + 4, my - 7.0, lbl)
        c.setFont(FONT_REG, 6.7)
        c.setFillColor(HexColor(C_TEXT))
        _draw_wrapped(c, val, mx + 4, my - 7.8, mw - 8, FONT_REG, 6.6, 8.0, C_TEXT, max_lines=1)
        mx += mw
        if mx < x + w - 1:
            c.setStrokeColor(HexColor(C_BORDER))
            c.line(mx, my, mx, my - meta_h)

    # Body 2 kolom: Persiapan | Langkah
    by = my - meta_h
    half = w * 0.44
    c.setStrokeColor(HexColor(C_BORDER))
    c.line(x + half, by, x + half, by - body_h)

    c.setFont(FONT_BOLD, 6.6)
    c.setFillColor(HexColor(C_NAVY))
    c.drawString(x + 5, by - 9.0, "Persiapan")
    c.drawString(x + half + 6, by - 9.0, "Langkah")

    py = by - 12
    for line in sc.prep_steps:
        py = _draw_wrapped(c, line, x + 5, py, half - 10, FONT_REG, 6.5, 8.6, C_TEXT, max_lines=2) - 1.5
    ly = by - 12
    for line in sc.work_steps:
        ly = _draw_wrapped(c, line, x + half + 6, ly, w - half - 11, FONT_REG, 6.5, 8.6, C_TEXT, max_lines=2) - 1.5

    # Footer card: Periksa + Lanjut ke
    fy = by - body_h
    c.setFillColor(HexColor("#F8FAFC"))
    c.rect(x, fy - footer_h, w, footer_h, stroke=1, fill=1)
    foot_txt = f"Periksa: {sc.check_text}   →   Lanjut ke: {sc.next_label}"
    _draw_wrapped(c, foot_txt, x + 5, fy - 3.5, w - 10, FONT_REG, 6.3, 8.0, C_MUTED, max_lines=1)

    return y_top - card_h - 9.0


# ============================================================================
# Render 11 halaman sesuai struktur Lembar_Panduan_Kerja_Penenun.pdf
# ============================================================================


def _render_pdf_11_pages(
    pdf_path: Path,
    bundle: dict[str, Any],
    plan: WeavingPlan,
    ws_version: int,
    config_version: str,
) -> None:
    _init_fonts()
    header = bundle["header"]
    design_id = header["designId"]
    ulos_label = header.get("ulosLabel") or "(belum ditetapkan)"
    verified = str(header.get("isTypeVerified")).lower() == "true"
    ver_tag = "terverifikasi 2 penenun" if verified else "belum terverifikasi 2 penenun"
    src_name = Path((header.get("sourceFilePath") or "").replace("\\", "/")).name or "-"
    alpha_txt = "RGBA" if str(header.get("hasAlpha")).lower() == "true" else "RGB"
    dims_txt = f"{header.get('widthPx', '-')}×{header.get('heightPx', '-')} px"
    now_str = datetime.now(timezone.utc).strftime("%d-%m-%Y")

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    c = Canvas(str(pdf_path), pagesize=A4)
    c.setTitle(f"Lembar Panduan Kerja Penenun - {design_id} v{ws_version}")

    # ------------------------------------------------------------------
    # HALAMAN 1: Sampul, Ringkasan Desain, Cara Membaca, Daftar Isi
    # ------------------------------------------------------------------
    y = _draw_page_chrome(c, 1, design_id, ws_version)
    c.setFillColor(HexColor(C_BLUE_BG))
    c.setStrokeColor(HexColor(C_BLUE_BORDER))
    c.setLineWidth(0.7)
    c.rect(MARGIN_X, y - 62, CONTENT_W, 62, stroke=1, fill=1)
    c.setFont(FONT_BOLD, 18.0)
    c.setFillColor(HexColor(C_NAVY))
    c.drawString(MARGIN_X + 12, y - 26, "LEMBAR PANDUAN KERJA PENENUN")
    c.setFont(FONT_REG, 8.6)
    c.setFillColor(HexColor(C_MUTED))
    c.drawString(
        MARGIN_X + 12,
        y - 43,
        _txt("Draf otomatis dari sistem ekstraksi fitur dan knowledge graph - harus dikonfirmasi penenun"),
    )
    pill_lbl = "DATA NYATA + ASUMSI" if plan.scale.is_default_assumption else "DATA NYATA + PARAMETER PENGGUNA"
    _draw_pill(c, PAGE_W - MARGIN_X - 132, y - 22, pill_lbl, C_AMBER_BG, C_AMBER_FG, C_AMBER_BD, font_size=6.2)
    y -= 76

    y = _draw_section_header(
        c, y, "Ringkasan desain", [("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER)]
    )
    summary_rows = [
        ("ID desain", design_id, None),
        ("Jenis ulos", f"{ulos_label} ({ver_tag})", None),
        ("Berkas sumber", f"{src_name}  ({header.get('imageFormat', '-') } {alpha_txt}, {dims_txt})", None),
        ("Teknik utama", plan.scale.base_technique, ("Asumsi", C_AMBER_BG, C_AMBER_FG, C_AMBER_BD) if plan.scale.is_default_assumption else None),
        ("Ukuran jadi", f"±{_fmt_num_id(plan.scale.fabric_length_cm)} × {_fmt_num_id(plan.scale.fabric_width_cm)} cm", ("Asumsi", C_AMBER_BG, C_AMBER_FG, C_AMBER_BD) if plan.scale.is_default_assumption else ("Parameter", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER)),
        ("Jumlah lajur motif", f"{plan.motif_lajur_count} lajur terdeteksi ({len(plan.sections)} bagian U1-U2)", None),
        ("Jumlah lidi", f"{plan.total_lidi_count} lidi unik" if plan.has_grid else "Tidak berlaku (grid not_applicable)", None),
        ("Status grid", plan.grid_status, (plan.grid_status, *_status_colors(plan.grid_status))),
        ("Status lidi", plan.lidi_status, (plan.lidi_status, *_status_colors(plan.lidi_status))),
        ("Kerapatan benang", "Diisi penenun pada hlm. 2 (bawaan sementara dipakai untuk hitung awal)", ("not_recoverable", C_RED_BG, C_RED_FG, C_RED_BD)),
        ("Dibuat", f"{now_str} · {header.get('profileId', '-')} · {config_version}", None),
    ]
    rh = 18.5
    for idx, (k, v, pill) in enumerate(summary_rows):
        bg = C_WHITE if idx % 2 == 0 else C_ROW_ALT
        c.setFillColor(HexColor(bg))
        c.setStrokeColor(HexColor(C_BORDER))
        c.setLineWidth(0.45)
        c.rect(MARGIN_X, y - rh, CONTENT_W, rh, stroke=1, fill=1)
        c.setFont(FONT_BOLD, 7.6)
        c.setFillColor(HexColor(C_NAVY))
        c.drawString(MARGIN_X + 7, y - 12.2, k)
        c.setFont(FONT_REG, 7.6)
        c.setFillColor(HexColor(C_TEXT))
        c.drawString(MARGIN_X + 135, y - 12.2, _txt(v))
        if pill:
            pl, pbg, pfg, pbd = pill
            pw = pdfmetrics.stringWidth(_txt(pl), FONT_BOLD, 6.2) + 12
            _draw_pill(c, PAGE_W - MARGIN_X - pw - 6, y - rh / 2, pl, pbg, pfg, pbd, font_size=6.2)
        y -= rh
    y -= 14

    # Cara membaca lembar ini
    y = _draw_section_header(c, y, "Cara membaca lembar ini")
    box_h = 108
    half_w = (CONTENT_W - 10) / 2
    # Kotak kiri: Label sumber
    c.setFillColor(HexColor(C_ROW_ALT))
    c.setStrokeColor(HexColor(C_BORDER))
    c.rect(MARGIN_X, y - box_h, half_w, box_h, stroke=1, fill=1)
    c.setFont(FONT_BOLD, 7.8)
    c.setFillColor(HexColor(C_NAVY))
    c.drawString(MARGIN_X + 8, y - 13, "Label sumber di setiap bagian")
    legend_src = [
        ("Otomatis", "dihitung dari gambar desain", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER),
        ("Knowledge Graph", "diambil dari korpus budaya", C_KG_BG, C_KG_FG, C_KG_BD),
        ("Asumsi", "nilai bawaan, mohon diperiksa", C_AMBER_BG, C_AMBER_FG, C_AMBER_BD),
        ("Diisi penenun", "kolom kosong untuk penenun", C_GRAY_BG, C_GRAY_FG, C_GRAY_BD),
    ]
    ly = y - 31
    for lbl, desc, bg, fg, bd in legend_src:
        pw = _draw_pill(c, MARGIN_X + 8, ly, lbl, bg, fg, bd, font_size=6.1)
        c.setFont(FONT_REG, 7.1)
        c.setFillColor(HexColor(C_TEXT))
        c.drawString(MARGIN_X + 12 + pw, ly - 2.3, desc)
        ly -= 20

    # Kotak kanan: Status hasil + Notasi
    rx = MARGIN_X + half_w + 10
    c.setFillColor(HexColor(C_ROW_ALT))
    c.setStrokeColor(HexColor(C_BORDER))
    c.rect(rx, y - box_h, half_w, box_h, stroke=1, fill=1)
    c.setFont(FONT_BOLD, 7.8)
    c.setFillColor(HexColor(C_NAVY))
    c.drawString(rx + 8, y - 13, "Status hasil & notasi hitungan")
    legend_st = [
        ("exact", "pasti sesuai gambar", C_GREEN_BG, C_GREEN_FG, C_GREEN_BD),
        ("approximate", "perkiraan, periksa sebelum menenun", C_AMBER_BG, C_AMBER_FG, C_AMBER_BD),
        ("not_recoverable", "tidak dapat dibaca dari gambar", C_RED_BG, C_RED_FG, C_RED_BD),
    ]
    ry = y - 30
    for lbl, desc, bg, fg, bd in legend_st:
        pw = _draw_pill(c, rx + 8, ry, lbl, bg, fg, bd, font_size=6.0)
        c.setFont(FONT_REG, 6.8)
        c.setFillColor(HexColor(C_TEXT))
        c.drawString(rx + 12 + pw, ry - 2.2, desc)
        ry -= 18

    _draw_wrapped(
        c,
        '"2 tinggal 3" = angkat 2 helai lungsi, lewati 3 helai. "(...) ×4" = ulangi isi kurung 4 kali. '
        "Hitungan dimulai dari helai pertama bagian badan, kiri ke kanan.",
        rx + 8, ry + 5, half_w - 16, FONT_REG, 6.6, 8.8, C_MUTED,
    )
    # Mini legend ■ / □
    _draw_lidi_strip(c, rx + 8, y - box_h + 10, [1], 10, 6.5)
    c.setFont(FONT_REG, 6.4)
    c.setFillColor(HexColor(C_TEXT))
    c.drawString(rx + 17, y - box_h + 8, "= angkat (disungkit)")
    _draw_lidi_strip(c, rx + 96, y - box_h + 10, [0], 10, 6.5)
    c.drawString(rx + 105, y - box_h + 8, "= tinggal")
    y -= box_h + 16

    # Daftar isi pekerjaan
    y = _draw_section_header(c, y, "Daftar isi pekerjaan")
    toc_cols = [32, CONTENT_W - 150, 68, 50]
    toc_headers = ["No", "Tahap", "Halaman", "Selesai"]
    c.setFillColor(HexColor(C_BLUE_BG))
    c.setStrokeColor(HexColor(C_BORDER))
    c.rect(MARGIN_X, y - 18, CONTENT_W, 18, stroke=1, fill=1)
    cx = MARGIN_X
    c.setFont(FONT_BOLD, 7.5)
    c.setFillColor(HexColor(C_NAVY))
    for hd, cw in zip(toc_headers, toc_cols):
        c.drawString(cx + 5, y - 12, hd)
        cx += cw
    y -= 18

    toc_rows = [
        ("1", "Persiapan ukuran, alat, dan bahan", "2"),
        ("2", "Mangani: menyusun lungsi", "3"),
        ("3", "Lajur A: tanam lidi dan tenun per baris", "4"),
        ("4", "Lajur B: penanaman lidi", "5"),
        ("5", "Lajur B: tenun per baris & penghitung pengulangan", "6"),
        ("6", "Urutan menenun seluruh kain, lajur C, dan ujung kain", "7"),
        ("7", "U1 → U2 Panduan per bagian kain", "8-10"),
        ("8", "Catatan budaya, koreksi penenun, jejak data", "11"),
    ]
    trh = 20.5
    for idx, (no, tahap, hlm) in enumerate(toc_rows):
        bg = C_WHITE if idx % 2 == 0 else C_ROW_ALT
        c.setFillColor(HexColor(bg))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(MARGIN_X, y - trh, CONTENT_W, trh, stroke=1, fill=1)
        cx = MARGIN_X
        c.setFont(FONT_BOLD, 7.6)
        c.setFillColor(HexColor(C_NAVY))
        c.drawCentredString(cx + toc_cols[0] / 2, y - 13, no)
        cx += toc_cols[0]
        c.setFont(FONT_REG, 7.6)
        c.setFillColor(HexColor(C_TEXT))
        c.drawString(cx + 6, y - 13, _txt(tahap))
        cx += toc_cols[1]
        c.drawCentredString(cx + toc_cols[2] / 2, y - 13, hlm)
        cx += toc_cols[2]
        _draw_checkbox(c, cx + toc_cols[3] / 2 - 4.3, y - trh / 2, 8.6)
        y -= trh

    if plan.notes:
        y -= 10
        _draw_callout(c, MARGIN_X, y, CONTENT_W, "Catatan data: " + " ".join(plan.notes), font_size=6.8)

    c.showPage()

    # ------------------------------------------------------------------
    # HALAMAN 2: 1. Persiapan (Ukuran, Alat, Bahan)
    # ------------------------------------------------------------------
    y = _draw_page_chrome(
        c, 2, design_id, ws_version,
        "1. Persiapan", "Ukuran, kerapatan, alat, dan bahan",
        ("Asumsi + diisi penenun", C_AMBER_BG, C_AMBER_FG, C_AMBER_BD),
    )
    y = _draw_section_header(c, y, "Ukuran dan kerapatan")
    uk_cols = [150, 95, 95, CONTENT_W - 340]
    uk_headers = ["Ukuran", "Nilai bawaan", "Nilai penenun", "Keterangan"]
    c.setFillColor(HexColor(C_BLUE_BG))
    c.setStrokeColor(HexColor(C_BORDER))
    c.rect(MARGIN_X, y - 18, CONTENT_W, 18, stroke=1, fill=1)
    cx = MARGIN_X
    c.setFont(FONT_BOLD, 7.4)
    c.setFillColor(HexColor(C_NAVY))
    for hd, cw in zip(uk_headers, uk_cols):
        c.drawString(cx + 5, y - 12, hd)
        cx += cw
    y -= 18
    uk_rows = [
        ("Panjang kain jadi", f"{_fmt_num_id(plan.scale.fabric_length_cm)} cm", f"Bawaan jenis produk {plan.scale.product_type}"),
        ("Lebar kain jadi", f"{_fmt_num_id(plan.scale.fabric_width_cm)} cm", ""),
        ("Kerapatan lungsi", f"{_fmt_num_id(plan.scale.warp_density_per_cm)} helai/cm", "Menentukan jumlah helai di hlm. 3"),
        ("Kerapatan pakan", f"{_fmt_num_id(plan.scale.weft_density_per_cm)} baris/cm", "Menentukan jumlah baris di hlm. 7"),
        ("Lebih panjang lungsi untuk ikatan", f"{_fmt_num_id(plan.scale.tie_allowance_cm)} cm", "Untuk ikatan di alat dan rambu"),
    ]
    for idx, (nm, val, ket) in enumerate(uk_rows):
        rh = 22.0
        c.setFillColor(HexColor(C_WHITE if idx % 2 == 0 else C_ROW_ALT))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(MARGIN_X, y - rh, CONTENT_W, rh, stroke=1, fill=1)
        cx = MARGIN_X
        c.setFont(FONT_REG, 7.6)
        c.setFillColor(HexColor(C_TEXT))
        c.drawString(cx + 5, y - 14, nm)
        cx += uk_cols[0]
        c.drawString(cx + 5, y - 14, val)
        cx += uk_cols[1]
        # Kolom kosong untuk diisi penenun
        cx += uk_cols[2]
        c.setFillColor(HexColor(C_MUTED))
        c.setFont(FONT_REG, 7.0)
        c.drawString(cx + 5, y - 14, ket)
        y -= rh
    y -= 8
    y = _draw_callout(
        c, MARGIN_X, y, CONTENT_W,
        "Kerapatan benang tidak dapat dibaca dari gambar desain (not_recoverable). "
        "Bila nilai penenun berbeda, jumlah helai dan baris pada halaman berikutnya dihitung ulang oleh sistem.",
    )
    y -= 16

    y = _draw_section_header(c, y, "Alat", [("Otomatis dari teknik", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER)])
    al_cols = [175, 48, CONTENT_W - 268, 45]
    al_headers = ["Alat", "Jumlah", "Fungsi pada desain ini", "Siap"]
    c.setFillColor(HexColor(C_BLUE_BG))
    c.rect(MARGIN_X, y - 18, CONTENT_W, 18, stroke=1, fill=1)
    cx = MARGIN_X
    c.setFont(FONT_BOLD, 7.4)
    c.setFillColor(HexColor(C_NAVY))
    for hd, cw in zip(al_headers, al_cols):
        c.drawString(cx + 5, y - 12, hd)
        cx += cw
    y -= 18
    weft_yarns = [yy.code for yy in plan.yarns if yy.weft_rows > 0]
    n_hasoli = max(1, len(weft_yarns))
    al_rows = [
        ("Alat tenun gedogan (pamunggungan)", "1", "Tenun dasar polos"),
        ("Hasoli (gulungan pakan)", str(n_hasoli), f"Pakan {', '.join(weft_yarns) or 'W1'}"),
        ("Turak / sisir", "1", f"Lebar ±{_fmt_num_id(plan.scale.fabric_width_cm)} cm, {_fmt_num_id(plan.total_warp_threads)} lungsi"),
        ("Balobas (pemukul pakan)", "1", "Merapatkan setiap baris"),
        ("Lidi motif", str(plan.total_lidi_count), "Sesuai halaman lajur motif; panjang >= lebar kain" if plan.has_grid else "Tidak dibutuhkan (tanpa grid motif)"),
    ]
    for idx, (al, jml, fn) in enumerate(al_rows):
        rh = 22.0
        c.setFillColor(HexColor(C_WHITE if idx % 2 == 0 else C_ROW_ALT))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(MARGIN_X, y - rh, CONTENT_W, rh, stroke=1, fill=1)
        cx = MARGIN_X
        c.setFont(FONT_REG, 7.5)
        c.setFillColor(HexColor(C_TEXT))
        c.drawString(cx + 5, y - 14, al)
        cx += al_cols[0]
        c.drawCentredString(cx + al_cols[1] / 2, y - 14, jml)
        cx += al_cols[1]
        c.drawString(cx + 5, y - 14, fn)
        cx += al_cols[2]
        _draw_checkbox(c, cx + al_cols[3] / 2 - 4.3, y - rh / 2, 8.6)
        y -= rh
    y -= 16

    y = _draw_section_header(c, y, "Bahan benang (perkiraan)", [("Dari grid + asumsi kerapatan", C_AMBER_BG, C_AMBER_FG, C_AMBER_BD)])
    bn_cols = [38, 125, CONTENT_W - 355, 62, 68, 62]
    bn_headers = ["Kode", "Warna", "Dipakai untuk", "Lungsi", "Panjang lungsi", "Baris pakan"]
    c.setFillColor(HexColor(C_BLUE_BG))
    c.rect(MARGIN_X, y - 18, CONTENT_W, 18, stroke=1, fill=1)
    cx = MARGIN_X
    c.setFont(FONT_BOLD, 7.1)
    c.setFillColor(HexColor(C_NAVY))
    for hd, cw in zip(bn_headers, bn_cols):
        c.drawString(cx + 4, y - 12, hd)
        cx += cw
    y -= 18
    for idx, yy in enumerate(plan.yarns):
        rh = 24.0
        c.setFillColor(HexColor(C_WHITE if idx % 2 == 0 else C_ROW_ALT))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(MARGIN_X, y - rh, CONTENT_W, rh, stroke=1, fill=1)
        cx = MARGIN_X
        c.setFont(FONT_BOLD, 7.4)
        c.setFillColor(HexColor(C_BLUE_DARK))
        c.drawCentredString(cx + bn_cols[0] / 2, y - 14, yy.code)
        cx += bn_cols[0]
        _draw_swatch(c, cx + 5, y - rh / 2, 9.5, yy.hex_code)
        c.setFont(FONT_REG, 6.9)
        c.setFillColor(HexColor(C_TEXT))
        _draw_wrapped(c, f"{yy.name} {yy.hex_code}", cx + 19, y - 4, bn_cols[1] - 22, FONT_REG, 6.7, 8.6, C_TEXT, max_lines=2)
        cx += bn_cols[1]
        _draw_wrapped(c, yy.usage, cx + 4, y - 4, bn_cols[2] - 8, FONT_REG, 6.8, 8.6, C_TEXT, max_lines=2)
        cx += bn_cols[2]
        c.drawRightString(cx + bn_cols[3] - 6, y - 14, _fmt_num_id(yy.warp_threads) if yy.warp_threads else "-")
        cx += bn_cols[3]
        c.drawRightString(cx + bn_cols[4] - 6, y - 14, f"±{_fmt_num_id(yy.warp_length_m)} m" if yy.warp_length_m else "-")
        cx += bn_cols[4]
        c.drawRightString(cx + bn_cols[5] - 6, y - 14, _fmt_num_id(yy.weft_rows) if yy.weft_rows else "-")
        y -= rh
    y -= 6
    _draw_wrapped(
        c,
        "Panjang lungsi = jumlah helai × (panjang kain + lebih ikatan). Kode warna adalah warna digital pada gambar; padanan benang dipilih penenun.",
        MARGIN_X, y, CONTENT_W, FONT_ITALIC, 6.8, 9.0, C_MUTED,
    )
    c.showPage()

    # ------------------------------------------------------------------
    # HALAMAN 3: 2. Mangani (menyusun lungsi) + Gambar 1
    # ------------------------------------------------------------------
    y = _draw_page_chrome(
        c, 3, design_id, ws_version,
        "2. Mangani (menyusun lungsi)", "Susun lungsi dari tepi kiri ke kanan",
        ("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER),
    )
    y = _draw_section_header(c, y, "Susunan lungsi")
    mg_cols = [34, 155, 110, 82, 82, CONTENT_W - 463]
    mg_headers = ["No", "Bagian", "Warna", "Lebar", "Helai", "Selesai"]
    c.setFillColor(HexColor(C_BLUE_BG))
    c.rect(MARGIN_X, y - 18, CONTENT_W, 18, stroke=1, fill=1)
    cx = MARGIN_X
    c.setFont(FONT_BOLD, 7.4)
    c.setFillColor(HexColor(C_NAVY))
    for hd, cw in zip(mg_headers, mg_cols):
        c.drawString(cx + 5, y - 12, hd)
        cx += cw
    y -= 18
    for idx, mr in enumerate(plan.mangani_rows):
        rh = 23.0
        c.setFillColor(HexColor(C_WHITE if idx % 2 == 0 else C_ROW_ALT))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(MARGIN_X, y - rh, CONTENT_W, rh, stroke=1, fill=1)
        cx = MARGIN_X
        c.setFont(FONT_REG, 7.6)
        c.setFillColor(HexColor(C_TEXT))
        c.drawCentredString(cx + mg_cols[0] / 2, y - 14, str(mr.no))
        cx += mg_cols[0]
        c.drawString(cx + 5, y - 14, mr.part_name)
        cx += mg_cols[1]
        _draw_swatch(c, cx + 6, y - rh / 2, 9.5, mr.hex_code)
        c.setFont(FONT_BOLD, 7.4)
        c.setFillColor(HexColor(C_BLUE_DARK))
        c.drawString(cx + 20, y - 14, mr.yarn_code)
        cx += mg_cols[2]
        c.setFont(FONT_REG, 7.6)
        c.setFillColor(HexColor(C_TEXT))
        c.drawRightString(cx + mg_cols[3] - 8, y - 14, f"{_fmt_num_id(mr.width_cm, 1)} cm")
        cx += mg_cols[3]
        c.drawRightString(cx + mg_cols[4] - 8, y - 14, _fmt_num_id(mr.threads))
        cx += mg_cols[4]
        _draw_checkbox(c, cx + mg_cols[5] / 2 - 4.3, y - rh / 2, 8.6)
        y -= rh
    # Baris Total
    rh = 21.0
    c.setFillColor(HexColor(C_BLUE_BG))
    c.rect(MARGIN_X, y - rh, CONTENT_W, rh, stroke=1, fill=1)
    c.setFont(FONT_BOLD, 7.8)
    c.setFillColor(HexColor(C_NAVY))
    c.drawString(MARGIN_X + 39, y - 13.5, "Total")
    c.drawRightString(MARGIN_X + sum(mg_cols[:4]) - 8, y - 13.5, f"{_fmt_num_id(plan.scale.fabric_width_cm, 1)} cm")
    c.drawRightString(MARGIN_X + sum(mg_cols[:5]) - 8, y - 13.5, _fmt_num_id(plan.total_warp_threads))
    y -= rh + 10

    _draw_pill(c, MARGIN_X, y - 6, "approximate", C_AMBER_BG, C_AMBER_FG, C_AMBER_BD, font_size=6.2)
    c.setFont(FONT_REG, 7.3)
    c.setFillColor(HexColor(C_MUTED))
    c.drawString(
        MARGIN_X + 60, y - 8.5,
        f"Badan = {plan.body_unit_repeats} unit motif × {plan.body_unit_cols} helai (proporsi tepi memakai asumsi jenis produk {plan.scale.product_type}).",
    )
    y -= 20
    y = _draw_callout(
        c, MARGIN_X, y, CONTENT_W,
        f"Pemeriksaan: setelah mangani, hitung ulang helai bagian badan. Jumlahnya harus kelipatan {plan.body_unit_cols} "
        "agar motif tidak terpotong di tepi.",
        bg_hex=C_BLUE_BG, border_hex=C_BLUE_BORDER, fg_hex=C_NAVY,
    )
    y -= 22

    # Gambar 1. Tata letak kain dari ujung ke ujung
    c.setFont(FONT_BOLD, 9.6)
    c.setFillColor(HexColor(C_NAVY))
    c.drawCentredString(PAGE_W / 2, y - 10, "Gambar 1. Tata letak kain dari ujung ke ujung")
    c.setFont(FONT_REG, 7.3)
    c.setFillColor(HexColor(C_MUTED))
    c.drawCentredString(PAGE_W / 2, y - 21, "(U = ujung, P = badan polos, A/B/C = lajur motif)")
    _draw_fabric_diagram(c, MARGIN_X + 20, y - 34, CONTENT_W - 40, min(390, y - 78), plan.sections)
    c.showPage()

    # ------------------------------------------------------------------
    # HALAMAN 4: 3. Lajur A
    # ------------------------------------------------------------------
    la = plan.lajur_a
    sub_a = (
        f"{la.motif_desc} · diulang {la.repeat_count} kali"
        if la else f"Grid {plan.grid_status} - lajur motif tidak direkonstruksi otomatis"
    )
    y = _draw_page_chrome(c, 4, design_id, ws_version, "3. Lajur A", sub_a, ("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER))
    if la:
        y = _draw_section_header(c, y, "Grid unit motif", [("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER)])
        y = _draw_motif_grid(c, MARGIN_X, y, CONTENT_W, 130, la)
        y -= 10
        y = _draw_section_header(c, y, "Penanaman lidi", [("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER), (la.status, *_status_colors(la.status))])
        y = _draw_lidi_table(c, y, la, row_h=17.5)
        y -= 12
        y = _draw_section_header(c, y, "Tenun per baris (1 unit)", [("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER)])
        y = _draw_steps_table(c, y, la, row_h=24.0, plain_between=plan.scale.plain_weft_between_sungkit)
        y -= 8
        _draw_callout(
            c, MARGIN_X, y, CONTENT_W,
            f"Ulangi baris 1-{la.unit_rows} sebanyak {la.repeat_count} kali (±{la.repeat_len_cm:.1f} cm). "
            "Tanam lidi sekali sebelum lajur dimulai dan cabut setelah lajur selesai."
            + (f" (Menampilkan {len(la.lidis)}/{la.all_lidi_count} lidi & {len(la.row_steps)}/{la.all_row_count} baris; lengkap di grid.json.)"
               if la.all_lidi_count > len(la.lidis) or la.all_row_count > len(la.row_steps) else ""),
            bg_hex=C_BLUE_BG, border_hex=C_BLUE_BORDER, fg_hex=C_NAVY, font_size=7.0,
        )
    else:
        _draw_callout(
            c, MARGIN_X, y, CONTENT_W,
            f"Keluaran ini berstatus '{plan.grid_status}' untuk grid sel sehingga grid unit motif, "
            "penanaman lidi, dan tabel tenun per baris Lajur A tidak dapat dibuat otomatis dari gambar.",
        )
    c.showPage()

    # ------------------------------------------------------------------
    # HALAMAN 5: 4. Lajur B: penanaman lidi
    # ------------------------------------------------------------------
    lb = plan.lajur_b
    b_title = "4. Lajur B: penanaman lidi" if not (lb and lb.is_mirror_fallback) else "4. Lajur A (ulangan): penanaman lidi"
    sub_b = (
        f"{lb.motif_desc} · diulang {lb.repeat_count} kali"
        if lb else f"Grid {plan.grid_status} - penanaman lidi tidak direkonstruksi otomatis"
    )
    y = _draw_page_chrome(c, 5, design_id, ws_version, b_title, sub_b, ("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER))
    if lb:
        y = _draw_section_header(c, y, "Grid unit motif", [("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER)])
        y = _draw_motif_grid(c, MARGIN_X, y, CONTENT_W, 250, lb)
        c.setFont(FONT_ITALIC, 6.8)
        c.setFillColor(HexColor(C_MUTED))
        c.drawString(MARGIN_X, y, "Warna terang = benang disungkit, warna dasar = ditinggal. B = baris pakan, L = lidi.")
        y -= 14
        y = _draw_section_header(c, y, "Penanaman lidi", [("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER), (lb.status, *_status_colors(lb.status))])
        y = _draw_lidi_table(c, y, lb, row_h=17.0)
        y -= 8
        note_b = (
            f"Tanam lidi berurutan dari bawah ke atas di belakang sisir, lalu ulangi pola tiap {lb.unit_cols} helai "
            f"sepanjang badan ({plan.body_unit_repeats} kali)."
        )
        if lb.is_mirror_fallback:
            note_b = "Desain hanya memiliki 1 kelompok lajur motif; halaman ini menampilkan lanjutan pengulangan unit motif yang sama. " + note_b
        _draw_callout(c, MARGIN_X, y, CONTENT_W, note_b, bg_hex=C_BLUE_BG, border_hex=C_BLUE_BORDER, fg_hex=C_NAVY, font_size=7.0)
    else:
        _draw_callout(
            c, MARGIN_X, y, CONTENT_W,
            f"Grid sel berstatus '{plan.grid_status}'. Lidi Lajur B tidak dapat diturunkan tanpa berkas grid.json.",
        )
    c.showPage()

    # ------------------------------------------------------------------
    # HALAMAN 6: 5. Lajur B: tenun per baris + Penghitung pengulangan
    # ------------------------------------------------------------------
    p6_title = "5. Lajur B: tenun per baris" if not (lb and lb.is_mirror_fallback) else "5. Lajur A (ulangan): tenun per baris"
    sub_6 = (
        f"1 unit = {lb.unit_rows} baris · ulangi {lb.repeat_count} kali (±{lb.repeat_len_cm:.1f} cm)"
        if lb else f"Grid {plan.grid_status}"
    )
    y = _draw_page_chrome(c, 6, design_id, ws_version, p6_title, sub_6, ("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER))
    if lb:
        rh6 = 23.0 if len(lb.row_steps) <= 16 else 18.0
        y = _draw_steps_table(c, y, lb, row_h=rh6, plain_between=plan.scale.plain_weft_between_sungkit)
        y -= 14

        y = _draw_section_header(c, y, "Penghitung pengulangan", [("Diisi penenun", C_GRAY_BG, C_GRAY_FG, C_GRAY_BD)])
        n_rep = min(10, max(1, lb.repeat_count))
        c_w_lbl = 48
        c_w_box = (CONTENT_W - c_w_lbl) / n_rep
        c.setFillColor(HexColor(C_BLUE_BG))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(MARGIN_X, y - 16, CONTENT_W, 16, stroke=1, fill=1)
        c.setFont(FONT_BOLD, 7.0)
        c.setFillColor(HexColor(C_NAVY))
        c.drawString(MARGIN_X + 6, y - 10.5, "Lajur")
        for j in range(n_rep):
            c.drawCentredString(MARGIN_X + c_w_lbl + (j + 0.5) * c_w_box, y - 10.5, str(j + 1))
        y -= 16
        for rlbl in ["B1", "B2"]:
            c.setFillColor(HexColor(C_WHITE if rlbl == "B1" else C_ROW_ALT))
            c.rect(MARGIN_X, y - 20, CONTENT_W, 20, stroke=1, fill=1)
            c.setFont(FONT_BOLD, 7.4)
            c.setFillColor(HexColor(C_NAVY))
            c.drawCentredString(MARGIN_X + c_w_lbl / 2, y - 12.5, rlbl)
            for j in range(n_rep):
                _draw_checkbox(c, MARGIN_X + c_w_lbl + (j + 0.5) * c_w_box - 4.3, y - 10, 8.6)
            y -= 20
        y -= 8
        _draw_callout(
            c, MARGIN_X, y, CONTENT_W,
            "Pakan dasar antara baris sungkit adalah asumsi — hapus langkah ini bila penenun tidak memakainya.",
            font_size=7.0,
        )
    else:
        _draw_callout(c, MARGIN_X, y, CONTENT_W, f"Langkah baris tidak tersedia karena grid berstatus '{plan.grid_status}'.")
    c.showPage()

    # ------------------------------------------------------------------
    # HALAMAN 7: 6. Urutan menenun seluruh kain
    # ------------------------------------------------------------------
    y = _draw_page_chrome(
        c, 7, design_id, ws_version,
        "6. Urutan menenun seluruh kain", "Dari ujung awal ke ujung akhir",
        ("Otomatis + Asumsi kerapatan", C_AMBER_BG, C_AMBER_FG, C_AMBER_BD),
    )
    y = _draw_section_header(c, y, "Urutan bagian")
    sq_cols = [34, 90, 96, 58, 56, CONTENT_W - 376, 42]
    sq_headers = ["Kode", "Bagian", "Teknik", "Panjang", "Baris", "Keterangan", "Selesai"]
    c.setFillColor(HexColor(C_BLUE_BG))
    c.rect(MARGIN_X, y - 18, CONTENT_W, 18, stroke=1, fill=1)
    cx = MARGIN_X
    c.setFont(FONT_BOLD, 7.1)
    c.setFillColor(HexColor(C_NAVY))
    for hd, cw in zip(sq_headers, sq_cols):
        c.drawString(cx + 4, y - 12, hd)
        cx += cw
    y -= 18
    for idx, sc in enumerate(plan.sections):
        rh = 22.0
        c.setFillColor(HexColor(C_WHITE if idx % 2 == 0 else C_ROW_ALT))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(MARGIN_X, y - rh, CONTENT_W, rh, stroke=1, fill=1)
        cx = MARGIN_X
        c.setFont(FONT_BOLD, 7.4)
        c.setFillColor(HexColor(C_BLUE_DARK))
        c.drawCentredString(cx + sq_cols[0] / 2, y - 13.5, sc.code)
        cx += sq_cols[0]
        c.setFont(FONT_REG, 7.2)
        c.setFillColor(HexColor(C_TEXT))
        c.drawString(cx + 4, y - 13.5, sc.name)
        cx += sq_cols[1]
        c.drawString(cx + 4, y - 13.5, _txt(sc.technique))
        cx += sq_cols[2]
        c.drawRightString(cx + sq_cols[3] - 6, y - 13.5, f"{sc.length_cm:.1f} cm")
        cx += sq_cols[3]
        c.drawRightString(cx + sq_cols[4] - 6, y - 13.5, _fmt_num_id(sc.weft_rows) if sc.weft_rows else "-")
        cx += sq_cols[4]
        _draw_wrapped(c, sc.note, cx + 4, y - 4, sq_cols[5] - 8, FONT_REG, 6.7, 8.6, C_MUTED, max_lines=2)
        cx += sq_cols[5]
        _draw_checkbox(c, cx + sq_cols[6] / 2 - 4.2, y - rh / 2, 8.4)
        y -= rh
    # Baris Total
    tot_cm = sum(s.length_cm for s in plan.sections)
    tot_rows = sum(s.weft_rows for s in plan.sections)
    c.setFillColor(HexColor(C_BLUE_BG))
    c.rect(MARGIN_X, y - 20, CONTENT_W, 20, stroke=1, fill=1)
    c.setFont(FONT_BOLD, 7.5)
    c.setFillColor(HexColor(C_NAVY))
    c.drawString(MARGIN_X + 38, y - 13, "Total")
    c.drawRightString(MARGIN_X + sum(sq_cols[:4]) - 6, y - 13, f"{tot_cm:.1f} cm")
    c.drawRightString(MARGIN_X + sum(sq_cols[:5]) - 6, y - 13, _fmt_num_id(tot_rows))
    y -= 34

    # Kotak Lajur C
    y = _draw_section_header(c, y, "Lajur C (pembatas)", [("Otomatis", C_BLUE_BG, C_BLUE_DARK, C_BLUE_BORDER)])
    c_msg = (
        f"Tenun polos dengan pakan {plan.divider_c_yarn or 'pembatas'} sebanyak {plan.divider_c_rows} baris "
        f"(±{plan.divider_c_cm:.1f} cm) tanpa lidi. Lajur ini menjadi pembatas di tengah kain."
        if plan.has_divider_c
        else "Tidak ditemukan lajur pembatas seragam terpisah pada gambar sumber; urutan langsung menghubungkan lajur motif utama."
    )
    y = _draw_callout(c, MARGIN_X, y, CONTENT_W, c_msg, bg_hex=C_BLUE_BG, border_hex=C_BLUE_BORDER, fg_hex=C_NAVY)
    y -= 16

    # Kotak Ujung kain
    y = _draw_section_header(
        c, y, "Ujung kain",
        [("Asumsi", C_AMBER_BG, C_AMBER_FG, C_AMBER_BD), ("Diisi penenun", C_GRAY_BG, C_GRAY_FG, C_GRAY_BD)],
    )
    y = _draw_callout(
        c, MARGIN_X, y, CONTENT_W,
        f"Sisakan ±{plan.scale.end_fringe_cm:.1f} cm lungsi tanpa tenunan di kedua ujung untuk sirat atau rambu. "
        "Teknik sirat tidak terbaca dari gambar desain.",
    )
    y -= 14
    c.setFont(FONT_BOLD, 7.6)
    c.setFillColor(HexColor(C_NAVY))
    c.drawString(MARGIN_X, y - 10, "Teknik ujung yang dipakai:")
    c.setStrokeColor(HexColor(C_MUTED))
    c.setLineWidth(0.6)
    c.line(MARGIN_X + 112, y - 11, PAGE_W - MARGIN_X, y - 11)
    c.showPage()

    # ------------------------------------------------------------------
    # HALAMAN 8-10: 6b. Panduan per bagian kain (kartu berurutan U1 -> U2)
    # ------------------------------------------------------------------
    n_sec = len(plan.sections)
    # Distribusi seimbang di 3 halaman (13 kartu -> 4, 5, 4 identik Template!)
    if n_sec == 13:
        chunks = [plan.sections[:4], plan.sections[4:9], plan.sections[9:]]
    else:
        c1 = math.ceil(n_sec / 3)
        c2 = math.ceil((n_sec - c1) / 2)
        chunks = [plan.sections[:c1], plan.sections[c1 : c1 + c2], plan.sections[c1 + c2 :]]

    for p_offset, chunk in enumerate(chunks):
        pnum = 8 + p_offset
        sub = "Kerjakan berurutan dari U1 sampai U2 — centang setiap bagian yang selesai"
        y = _draw_page_chrome(
            c, pnum, design_id, ws_version,
            "6b. Panduan per bagian kain" if p_offset == 0 else "6b. Panduan per bagian kain (lanjutan)",
            sub,
        )
        if p_offset == 0:
            y = _draw_callout(
                c, MARGIN_X, y, CONTENT_W,
                "Lungsi mangani dan lidi ditanam per lajur. Bagian P (badan polos) berada di antara lajur motif. "
                "Panjang dihitung dari kerapatan pakan di hlm. 2; bila nilai penenun berbeda, sistem menghitung ulang.",
                bg_hex=C_BLUE_BG, border_hex=C_BLUE_BORDER, fg_hex=C_NAVY, font_size=6.9, pad=5.5,
            )
            y -= 8

        if chunk:
            avail_h = y - 40
            card_h = min(132.0, max(106.0, (avail_h - (len(chunk) - 1) * 9.0) / len(chunk)))
            for sc in chunk:
                y = _draw_section_card(c, y, sc, card_h)
        else:
            c.setFont(FONT_ITALIC, 8.0)
            c.setFillColor(HexColor(C_MUTED))
            c.drawString(MARGIN_X, y - 16, "Tidak ada bagian tambahan pada halaman ini.")
        c.showPage()

    # ------------------------------------------------------------------
    # HALAMAN 11: 7. Catatan budaya, Koreksi penenun, & Jejak data
    # ------------------------------------------------------------------
    y = _draw_page_chrome(
        c, 11, design_id, ws_version,
        "7. Catatan budaya dan koreksi",
        "Hanya klaim berstatus Bersumber atau Terkonfirmasi",
        ("Knowledge Graph", C_KG_BG, C_KG_FG, C_KG_BD),
    )
    y = _draw_section_header(c, y, "Catatan budaya", [("Knowledge Graph", C_KG_BG, C_KG_FG, C_KG_BD)])
    cb_cols = [CONTENT_W - 210, 82, 128]
    cb_headers = ["Klaim", "Status", "Sumber"]
    c.setFillColor(HexColor(C_KG_BG))
    c.setStrokeColor(HexColor(C_KG_BD))
    c.rect(MARGIN_X, y - 17, CONTENT_W, 17, stroke=1, fill=1)
    cx = MARGIN_X
    c.setFont(FONT_BOLD, 7.2)
    c.setFillColor(HexColor(C_KG_FG))
    for hd, cw in zip(cb_headers, cb_cols):
        c.drawString(cx + 5, y - 11.5, hd)
        cx += cw
    y -= 17

    culture_rows: list[tuple[str, str, str]] = []
    for cl in bundle.get("claims", [])[:6]:
        if cl["evidences"]:
            ev = cl["evidences"][0]
            sumber = f"{ev['citation']}, hlm. {ev['page']}"
        elif cl["reviewers"]:
            rv = cl["reviewers"][0]
            sumber = f"Peninjau: {rv['reviewer']} ({rv['decision']})"
        else:
            sumber = "Korpus budaya"
        culture_rows.append((cl["statement"], cl["status"], sumber))

    if bundle.get("palette"):
        sw0 = bundle["palette"][0]
        if sw0.get("candidates"):
            top = sw0["candidates"][0]
            eq_str = f" (={','.join(top['equivalent_codes'])})" if top["equivalent_codes"] else ""
            culture_rows.append(
                (
                    f"Warna dominan desain (W1 {sw0['hex_code']}) terdekat dengan palet digital DiTenun {top['palette_code']}{eq_str}.",
                    "Relasi approximate",
                    f"C1-C2 vs palet, dE00 = {top['delta_e00']:.2f}",
                )
            )

    if not culture_rows:
        culture_rows.append(
            (
                "Belum ada klaim budaya berstatus Bersumber atau Terkonfirmasi yang tertaut ke desain terverifikasi penenun.",
                "Tercatat saja",
                "Klaim Tercatat tidak ditampilkan di lembar",
            )
        )

    for idx, (stmt, st, src) in enumerate(culture_rows):
        lines = _wrap_text(stmt, FONT_REG, 6.8, cb_cols[0] - 10)
        rh = max(24.0, len(lines) * 8.6 + 8.0)
        c.setFillColor(HexColor(C_WHITE if idx % 2 == 0 else C_ROW_ALT))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(MARGIN_X, y - rh, CONTENT_W, rh, stroke=1, fill=1)
        _draw_wrapped(c, stmt, MARGIN_X + 5, y - 5, cb_cols[0] - 10, FONT_REG, 6.8, 8.6, C_TEXT, max_lines=4)
        pbg, pfg, pbd = _status_colors("approximate" if "approximate" in st.lower() else ("exact" if st in ("Bersumber", "Terkonfirmasi") else ""))
        _draw_pill(c, MARGIN_X + cb_cols[0] + 6, y - rh / 2, st, pbg, pfg, pbd, font_size=5.8)
        _draw_wrapped(c, src, MARGIN_X + cb_cols[0] + cb_cols[1] + 5, y - 5, cb_cols[2] - 10, FONT_REG, 6.4, 8.2, C_MUTED, max_lines=3)
        y -= rh
    y -= 14

    # Koreksi penenun
    y = _draw_section_header(c, y, "Koreksi penenun", [("Diisi penenun", C_GRAY_BG, C_GRAY_FG, C_GRAY_BD)])
    kr_cols = [105, CONTENT_W - 225, 120]
    kr_headers = ["Halaman / bagian", "Koreksi", "Nama / tanggal"]
    c.setFillColor(HexColor(C_GRAY_BG))
    c.setStrokeColor(HexColor(C_BORDER))
    c.rect(MARGIN_X, y - 17, CONTENT_W, 17, stroke=1, fill=1)
    cx = MARGIN_X
    c.setFont(FONT_BOLD, 7.2)
    c.setFillColor(HexColor(C_NAVY))
    for hd, cw in zip(kr_headers, kr_cols):
        c.drawString(cx + 5, y - 11.5, hd)
        cx += cw
    y -= 17
    for _ in range(5):
        rh = 28.0
        c.setFillColor(HexColor(C_WHITE))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(MARGIN_X, y - rh, CONTENT_W, rh, stroke=1, fill=1)
        c.line(MARGIN_X + kr_cols[0], y, MARGIN_X + kr_cols[0], y - rh)
        c.line(MARGIN_X + kr_cols[0] + kr_cols[1], y, MARGIN_X + kr_cols[0] + kr_cols[1], y - rh)
        y -= rh
    y -= 5
    c.setFont(FONT_ITALIC, 6.6)
    c.setFillColor(HexColor(C_MUTED))
    c.drawString(MARGIN_X, y - 4, "Koreksi dimasukkan kembali ke sistem sebagai provenance dan tidak menimpa hasil ekstraksi.")
    y -= 18

    # Jejak data (provenance IRI)
    y = _draw_section_header(c, y, "Jejak data", [("Knowledge Graph", C_KG_BG, C_KG_FG, C_KG_BD)])
    tr_cols = [145, CONTENT_W - 145]
    c.setFillColor(HexColor(C_BLUE_BG))
    c.setStrokeColor(HexColor(C_BORDER))
    c.rect(MARGIN_X, y - 17, CONTENT_W, 17, stroke=1, fill=1)
    c.setFont(FONT_BOLD, 7.2)
    c.setFillColor(HexColor(C_NAVY))
    c.drawString(MARGIN_X + 5, y - 11.5, "Bagian lembar")
    c.drawString(MARGIN_X + tr_cols[0] + 5, y - 11.5, "Asal data")
    y -= 17

    prof_id = header.get("profileId", "-")
    grid_lbl = f"grid.json (sha256:{plan.grid_sha256_short}...)" if plan.grid_sha256_short else "grid tidak tersedia"
    trace_rows = [
        ("Ringkasan, palet benang", f"{prof_id} / fitur S1-S5, C1-C4  prov:wasGeneratedBy  {header.get('methodVersion', '-')}"),
        ("Mangani, urutan bagian", f"{prof_id} / {grid_lbl} · S1-S3"),
        ("Lajur A dan B (lidi)", f"PemakaianLidi  prov:wasDerivedFrom  {grid_lbl}"),
        ("Catatan budaya", f"dtn:{ulos_label}/klaim/*  ({len(bundle.get('claims', []))} klaim layak tampil)"),
        ("Nilai asumsi", f"Konfigurasi bawaan {plan.scale.product_type} · params {config_version}"),
    ]
    for idx, (sec, orig) in enumerate(trace_rows):
        rh = 20.0
        c.setFillColor(HexColor(C_WHITE if idx % 2 == 0 else C_ROW_ALT))
        c.setStrokeColor(HexColor(C_BORDER))
        c.rect(MARGIN_X, y - rh, CONTENT_W, rh, stroke=1, fill=1)
        c.line(MARGIN_X + tr_cols[0], y, MARGIN_X + tr_cols[0], y - rh)
        c.setFont(FONT_BOLD, 7.0)
        c.setFillColor(HexColor(C_NAVY))
        c.drawString(MARGIN_X + 5, y - 13, sec)
        c.setFont(FONT_REG, 6.6)
        c.setFillColor(HexColor(C_TEXT))
        _draw_wrapped(c, orig, MARGIN_X + tr_cols[0] + 5, y - 4, tr_cols[1] - 10, FONT_REG, 6.5, 8.2, C_TEXT, max_lines=2)
        y -= rh

    c.showPage()
    c.save()


# ============================================================================
# Orkestrator publik: buat PDF 11 halaman + trace_iri JSON + simpan ke Oxigraph
# ============================================================================


def _next_ws_version(kg: UloGraphKG, design_id: str, output_dir: Path) -> tuple[int, str | None]:
    kg_v, prev_iri = kg.get_latest_worksheet_info(design_id)
    file_vs: list[int] = []
    if output_dir.exists():
        prefix = f"{design_id}_worksheet_v"
        for p in output_dir.glob(f"{prefix}*.pdf"):
            mid = p.name[len(prefix) : -4]
            if mid.isdigit():
                file_vs.append(int(mid))
    next_v = max(kg_v, max(file_vs) if file_vs else 0) + 1
    return next_v, prev_iri


def _safe_status(val: str | None) -> RecoverabilityStatus | None:
    if not val:
        return None
    try:
        return RecoverabilityStatus(val)
    except ValueError:
        return None


def generate_worksheet_pdf(
    kg: UloGraphKG,
    design_id: str,
    output_dir: Path = Path("data/outputs/worksheets"),
    config_path: Path = Path("configs/params_v1.yaml"),
    scale_override: ProductionScaleParams | None = None,
    yarn_palette_codes: list[str] | None = None,
    commit_to_kg: bool = True,
) -> tuple[WorksheetRecord, Path, Path]:
    """Hasilkan PDF 11 halaman berversi, berkas trace_iri JSON, dan simpan WorksheetDraft ke Oxigraph."""
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config_version = str(cfg.get("config_version", "v1"))
    scale = scale_override or ProductionScaleParams(**cfg["worksheet_defaults"])
    palette_path = Path(cfg.get("domain", {}).get("palette_reference", {}).get("file", "configs/palette_ditenun.json"))

    bundle = kg.fetch_worksheet_bundle(design_id)
    plan = build_weaving_plan(
        bundle,
        scale,
        yarn_palette_codes=yarn_palette_codes,
        palette_path=palette_path,
    )
    header = bundle["header"]

    ws_version, prev_iri = _next_ws_version(kg, design_id, output_dir)
    if ws_version > 1 and not prev_iri:
        # Bila file ada di disk tetapi KG baru/kosong, mulai dari v1 di KG agar SHACL R5 selalu valid
        prev_iri = str(DATA[f"worksheet/WS-{design_id}-v{ws_version - 1}"])

    output_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = output_dir / f"{design_id}_worksheet_v{ws_version}.pdf"
    trace_path = output_dir / f"{design_id}_trace_iri_v{ws_version}.json"

    _render_pdf_11_pages(pdf_path, bundle, plan, ws_version, config_version)

    # Susun 9 WorksheetSectionTrace sesuai kontrak models.py (memetakan 11 halaman PDF)
    feat_iris = [v["feature"] for v in bundle.get("features", {}).values() if v.get("feature")]
    laj_iris = [x["lajur"] for x in bundle.get("lajurs", []) if x.get("lajur")]
    mtf_iris = [x["motif"] for x in bundle.get("motifs", []) if x.get("motif")]
    pal_iris = [x["iri"] for x in bundle.get("palette", []) if x.get("iri")]
    clm_iris = [x["iri"] for x in bundle.get("claims", []) if x.get("iri")]
    grid_iri = header.get("grid")
    art_iri = header.get("artifact")
    prof_iri = str(header["profile"])

    grid_st = _safe_status(plan.grid_status)
    lidi_st = _safe_status(plan.lidi_status)
    col_st = _safe_status(bundle.get("features", {}).get("C1", {}).get("recoverabilityStatus"))

    traces = [
        WorksheetSectionTrace(
            section_number=1, section_title="Hlm. 1 - Ringkasan desain & daftar isi",
            included=True,
            info_sources=[WorksheetInfoSource.HASIL_EKSTRAKSI, WorksheetInfoSource.PARAMETER, WorksheetInfoSource.TEMPLAT_LEMBAR],
            recoverability_status=grid_st,
            source_iris=[prof_iri, str(header["image"])],
        ),
        WorksheetSectionTrace(
            section_number=2, section_title="Hlm. 2 - Persiapan ukuran, alat, dan bahan",
            included=True,
            info_sources=[WorksheetInfoSource.PARAMETER, WorksheetInfoSource.HASIL_EKSTRAKSI],
            recoverability_status=col_st,
            source_iris=pal_iris + feat_iris[:5],
        ),
        WorksheetSectionTrace(
            section_number=3, section_title="Hlm. 3 - Mangani & tata letak kain",
            included=True,
            info_sources=[WorksheetInfoSource.HASIL_EKSTRAKSI, WorksheetInfoSource.PARAMETER],
            recoverability_status=grid_st,
            source_iris=([grid_iri] if grid_iri else []) + laj_iris,
        ),
        WorksheetSectionTrace(
            section_number=4, section_title="Hlm. 4 - Lajur A (grid, lidi, tenun per baris)",
            included=plan.lajur_a is not None,
            info_sources=[WorksheetInfoSource.HASIL_EKSTRAKSI],
            recoverability_status=lidi_st or grid_st,
            source_iris=([grid_iri] if grid_iri else []) + mtf_iris[:4],
            omission_reason=None if plan.lajur_a else f"grid berstatus {plan.grid_status}",
        ),
        WorksheetSectionTrace(
            section_number=5, section_title="Hlm. 5 - Lajur B: penanaman lidi",
            included=plan.lajur_b is not None,
            info_sources=[WorksheetInfoSource.HASIL_EKSTRAKSI],
            recoverability_status=lidi_st or grid_st,
            source_iris=([grid_iri] if grid_iri else []) + ([art_iri] if art_iri else []),
            omission_reason=None if plan.lajur_b else f"grid berstatus {plan.grid_status}",
        ),
        WorksheetSectionTrace(
            section_number=6, section_title="Hlm. 6 - Lajur B: tenun per baris & pengulangan",
            included=plan.lajur_b is not None,
            info_sources=[WorksheetInfoSource.HASIL_EKSTRAKSI, WorksheetInfoSource.KONFIRMASI_PENENUN],
            recoverability_status=lidi_st or grid_st,
            source_iris=([grid_iri] if grid_iri else []),
            omission_reason=None if plan.lajur_b else f"grid berstatus {plan.grid_status}",
        ),
        WorksheetSectionTrace(
            section_number=7, section_title="Hlm. 7 - Urutan menenun seluruh kain & ujung",
            included=True,
            info_sources=[WorksheetInfoSource.HASIL_EKSTRAKSI, WorksheetInfoSource.PARAMETER, WorksheetInfoSource.SUMBER_TEKNIK],
            recoverability_status=grid_st,
            source_iris=laj_iris + ([grid_iri] if grid_iri else []),
        ),
        WorksheetSectionTrace(
            section_number=8, section_title="Hlm. 8-10 - Panduan per bagian kain (U1-U2)",
            included=True,
            info_sources=[WorksheetInfoSource.HASIL_EKSTRAKSI, WorksheetInfoSource.PARAMETER, WorksheetInfoSource.TEMPLAT_LEMBAR],
            recoverability_status=grid_st,
            source_iris=laj_iris + mtf_iris,
        ),
        WorksheetSectionTrace(
            section_number=9, section_title="Hlm. 11 - Catatan budaya, koreksi, & jejak data",
            included=True,
            info_sources=[WorksheetInfoSource.KLAIM_BUDAYA, WorksheetInfoSource.KONFIRMASI_PENENUN],
            recoverability_status=col_st,
            source_iris=clm_iris + pal_iris + [prof_iri],
        ),
    ]

    record = WorksheetRecord(
        worksheet_id=f"WS-{design_id}-v{ws_version}",
        design_id=design_id,
        version=ws_version,
        source_profile_id=str(header["profileId"]),
        source_profile_iri=prof_iri,
        previous_version_iri=prev_iri,
        pdf_path=str(pdf_path),
        section_traces=traces,
    )
    trace_path.write_text(record.model_dump_json(indent=2), encoding="utf-8")

    if commit_to_kg:
        derived_iris = [x for x in ([grid_iri, art_iri] + clm_iris + feat_iris) if x]
        out_ws = kg.ingest_worksheet(record, derived_from_iris=derived_iris)
        if not out_ws.conforms:
            raise RuntimeError(f"WorksheetDraft gagal validasi SHACL:\n{out_ws.report_text}")

    return record, pdf_path, trace_path