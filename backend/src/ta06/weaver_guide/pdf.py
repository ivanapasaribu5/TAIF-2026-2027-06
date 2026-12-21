"""ReportLab renderer for the Lembar Panduan Kerja Penenun.

Written for weavers: plain Indonesian weaving terms, large numbered pattern charts, diagrams of the
basic techniques, and system terms (status, provenance) kept to the appendix for researchers.
"""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any

import numpy as np
import reportlab
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    CondPageBreak,
    Flowable,
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ta06.config import utc_now_iso
from ta06.weaver_guide.analysis import LajurType, MotifUnit, Section, WeaverGuide, motif_groups

BLUE = colors.HexColor("#0B30A0")
INK = colors.HexColor("#1F2937")
MUTED = colors.HexColor("#6B7280")
LINE = colors.HexColor("#CBD5E1")
HEAD_BG = colors.HexColor("#E8EEFB")
SOFT_BG = colors.HexColor("#F8FAFC")
OK_BG = colors.HexColor("#ECFDF3")
WARN_BG = colors.HexColor("#FFFBEB")
WOOD = colors.HexColor("#A16207")

# source labels, in the weaver's words
SRC = {
    "gambar": ("Dari gambar", "#0B30A0", "#EEF2FF"),
    "budaya": ("Catatan budaya", "#7C3AED", "#F5F3FF"),
    "kira": ("Perkiraan, periksa", "#B45309", "#FEF3C7"),
    "isi": ("Isi sendiri", "#374151", "#F3F4F6"),
    "umum": ("Panduan umum", "#0F766E", "#CCFBF1"),
}
STATUS = {
    "exact": ("Pasti", "#166534", "#DCFCE7"),
    "approximate": ("Perkiraan", "#92400E", "#FEF3C7"),
    "not_recoverable": ("Tidak terbaca", "#991B1B", "#FEE2E2"),
}

PAGE_W, PAGE_H = A4
MARGIN = 16 * mm
CONTENT_W = PAGE_W - 2 * MARGIN
CONTENT_H = PAGE_H - 30 * mm
MAX_LIDI_ROWS = 80
MAX_CHART_TILES = 12


# --- fonts ----------------------------------------------------------------------------------

def _register_fonts() -> bool:
    """register a TTF that covers → × –; fall back to bundled Vera."""
    candidates = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    ]
    for reg, bold in candidates:
        if os.path.exists(reg) and os.path.exists(bold):
            try:
                pdfmetrics.registerFont(TTFont("GuideSans", reg))
                pdfmetrics.registerFont(TTFont("GuideSans-Bold", bold))
                return True
            except Exception:
                continue
    vera = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
    pdfmetrics.registerFont(TTFont("GuideSans", os.path.join(vera, "Vera.ttf")))
    pdfmetrics.registerFont(TTFont("GuideSans-Bold", os.path.join(vera, "VeraBd.ttf")))
    return False


RICH_GLYPHS = _register_fonts()
FONT, FONT_B = "GuideSans", "GuideSans-Bold"
ARROW = "→" if RICH_GLYPHS else "->"


def _pil_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    names = ["C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             os.path.join(os.path.dirname(reportlab.__file__), "fonts", "VeraBd.ttf" if bold else "Vera.ttf")]
    for p in names:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


# --- styles & building blocks ---------------------------------------------------------------

def _style(name: str, size: float = 9, bold: bool = False, color=INK, leading: float | None = None, **kw) -> ParagraphStyle:
    kw.setdefault("alignment", TA_LEFT)
    return ParagraphStyle(name, fontName=FONT_B if bold else FONT, fontSize=size,
                          leading=leading or size * 1.35, textColor=color, **kw)


S_TITLE = _style("t", 17, True, BLUE)
S_SUB = _style("s", 9, color=MUTED)
S_H2 = _style("h2", 12, True, BLUE)
S_H3 = _style("h3", 10, True, INK)
S_BODY = _style("b", 9.5, leading=13.5)
S_SMALL = _style("sm", 7.8, color=MUTED)
S_CELL = _style("c", 8.5, leading=11)
S_CELL_B = _style("cb", 8.5, True, BLUE, leading=11)
S_HEAD = _style("hd", 8.5, True, BLUE, leading=11)
S_TINY = _style("tiny", 7.5, leading=8.6, alignment=1)


def chip(key: str) -> str:
    label, fg, bg = SRC[key]
    return f'<font name="{FONT_B}" size="7.5" color="{fg}" backColor="{bg}">&nbsp;{label}&nbsp;</font>'


def status_chip(status: str) -> str:
    label, fg, bg = STATUS.get(status, (status, "#374151", "#F3F4F6"))
    return f'<font name="{FONT_B}" size="8" color="{fg}" backColor="{bg}">&nbsp;{label}&nbsp;</font>'


def P(text: str, style: ParagraphStyle = S_CELL) -> Paragraph:
    return Paragraph(text, style)


def fmt(n: float, dec: int = 0) -> str:
    s = f"{n:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


class CheckBox(Flowable):
    def __init__(self, size: float = 3.4 * mm):
        super().__init__()
        self.size = size
        self.width = self.height = size

    def draw(self) -> None:
        self.canv.setStrokeColor(INK)
        self.canv.setLineWidth(0.7)
        self.canv.rect(0, 0, self.size, self.size, stroke=1, fill=0)


class Blank(Flowable):
    """dotted line to write on."""

    def __init__(self, width: float = 25 * mm):
        super().__init__()
        self.width, self.height = width, 4 * mm

    def draw(self) -> None:
        self.canv.setStrokeColor(MUTED)
        self.canv.setDash(1.5, 1.5)
        self.canv.line(0, 1, self.width, 1)


class HRule(Flowable):
    def __init__(self, width: float = CONTENT_W, thickness: float = 2):
        super().__init__()
        self.width, self.height, self.t = width, thickness + 2, thickness

    def draw(self) -> None:
        self.canv.setStrokeColor(BLUE)
        self.canv.setLineWidth(self.t)
        self.canv.line(0, 1, self.width, 1)


class PatternBar(Flowable):
    """one lidi: black = angkat (disungkit), white = tinggal; red ticks every 10 helai."""

    def __init__(self, bits: str, max_width: float):
        super().__init__()
        self.bits = bits
        self.cell = min(2.6 * mm, max_width / max(1, len(bits)))
        self.width = self.cell * len(bits)
        self.height = 2.6 * mm

    def draw(self) -> None:
        c = self.canv
        h = self.height
        c.setLineWidth(0.25)
        if self.cell > 1.2 * mm:
            for i, b in enumerate(self.bits):
                c.setFillColor(INK if b == "1" else colors.white)
                c.setStrokeColor(MUTED)
                c.rect(i * self.cell, 0, self.cell, h, stroke=1, fill=1)
        else:
            c.setFillColor(INK)
            i, n = 0, len(self.bits)
            while i < n:
                if self.bits[i] == "1":
                    j = i
                    while j < n and self.bits[j] == "1":
                        j += 1
                    c.rect(i * self.cell, 0, max((j - i) * self.cell, 0.3), h, stroke=0, fill=1)
                    i = j
                else:
                    i += 1
            c.setStrokeColor(MUTED)
            c.rect(0, 0, self.width, h, stroke=1, fill=0)
        c.setStrokeColor(colors.HexColor("#DC2626"))
        c.setLineWidth(0.6)
        for k in range(10, len(self.bits), 10):
            c.line(k * self.cell, -0.6 * mm, k * self.cell, 0)


def heading(title: str, *chips: str, status: str | None = None) -> Table:
    right = " ".join(chip(c) for c in chips)
    if status:
        right = (right + "&nbsp;&nbsp;" if right else "") + status_chip(status)
    t = Table([[P(title, S_H2), P(right, _style("r", 8, alignment=TA_RIGHT))]], colWidths=[CONTENT_W * 0.62, CONTENT_W * 0.38])
    t.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, BLUE),
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def heading_small(title: str, chip_key: str | None, width: float) -> Table:
    t = Table([[P(title, S_H2), P(chip(chip_key) if chip_key else "", _style("r2", 8, alignment=TA_RIGHT))]],
              colWidths=[width * 0.7, width * 0.3])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 1.2, BLUE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                           ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    return t


def grid_table(data: list[list[Any]], widths: list[float], header: bool = True) -> Table:
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), HEAD_BG))
    t.setStyle(TableStyle(style))
    return t


def box(flowables: list[Any], bg=SOFT_BG, width: float = CONTENT_W, border=LINE) -> Table:
    t = Table([[flowables]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.5, border),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def swatch(hex_str: str, text: str) -> Table:
    t = Table([["", P(text)]], colWidths=[4 * mm, None])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor(hex_str)),
        ("BOX", (0, 0), (0, 0), 0.4, MUTED),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (0, 0), 0),
        ("LEFTPADDING", (1, 0), (1, 0), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return t


def steps(items: list[str], style: ParagraphStyle = S_BODY) -> list[Paragraph]:
    return [P(f"<b>{i}.</b> {t}", style) for i, t in enumerate(items, start=1)]


def page_title(title: str, subtitle: str) -> list[Any]:
    return [P(title, S_TITLE), P(subtitle, S_SUB), HRule(), Spacer(1, 8)]


def side_by_side(left: list[Any], right: list[Any], left_w: float, gap: float = 6 * mm) -> Table:
    t = Table([[left, right]], colWidths=[left_w, CONTENT_W - left_w])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (0, -1), gap), ("RIGHTPADDING", (1, 0), (1, -1), 0)]))
    return t


# --- images ---------------------------------------------------------------------------------

def _png(img: Image.Image) -> io.BytesIO:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def _lut(g: WeaverGuide) -> np.ndarray:
    lut = np.zeros((max(g.palette) + 1, 3), dtype=np.uint8)
    for idx, p in g.palette.items():
        lut[idx] = p["rgb"]
    return lut


def design_image(g: WeaverGuide, max_w: float, max_h: float) -> RLImage:
    rows, cols = g.grid.shape
    img = Image.fromarray(_lut(g)[g.grid])
    scale = min(max_w / cols, max_h / rows)
    w, h = cols * scale, rows * scale
    img = img.resize((max(1, int(w / mm * 10)), max(1, int(h / mm * 10))), Image.NEAREST)
    return RLImage(_png(img), width=w, height=h)


def layout_figure(g: WeaverGuide, max_w: float, max_h: float) -> RLImage:
    """whole textile from U1 to U2 with section codes on the right."""
    rows, cols = g.grid.shape
    body = Image.fromarray(_lut(g)[g.grid])
    px_per_mm = 9
    label_w = 90
    fringe = 40
    fab_w = int(max_w / mm * px_per_mm) - label_w
    fab_h = int(fab_w * rows / cols)
    max_px_h = int(max_h / mm * px_per_mm) - 2 * fringe
    if fab_h > max_px_h:
        fab_h = max_px_h
        fab_w = max(40, int(fab_h * cols / rows))
    body = body.resize((max(1, fab_w), max(1, fab_h)), Image.NEAREST)
    canvas = Image.new("RGB", (fab_w + label_w, fab_h + 2 * fringe), "white")
    d = ImageDraw.Draw(canvas)
    for y0 in (0, fringe + fab_h):
        d.rectangle([0, y0, fab_w - 1, y0 + fringe - 1], fill=(240, 236, 228))
        for x in range(2, fab_w, 6):
            d.line([(x, y0), (x, y0 + fringe - 1)], fill=(160, 150, 135))
    canvas.paste(body, (0, fringe))
    font = _pil_font(20, bold=True)
    last_y = -100
    for s in g.sections:
        if s.kind == "ujung":
            y = fringe // 2 if s.code == "U1" else fringe + fab_h + fringe // 2
        else:
            top = fringe + int(s.row_start / rows * fab_h)
            d.line([(fab_w, top), (fab_w + 10, top)], fill=(60, 60, 60), width=2)
            y = fringe + int((s.row_start + s.rows / 2) / rows * fab_h)
        if s.kind != "ujung" and y - last_y < 22:
            continue
        d.text((fab_w + 14, y - 11), s.code, fill=(11, 48, 160), font=font)
        last_y = y
    return RLImage(_png(canvas), width=canvas.width / px_per_mm * mm, height=canvas.height / px_per_mm * mm)


def jalur_map(g: WeaverGuide, t: LajurType, s: Section) -> RLImage:
    """a stretch of the lajur across the full width, with every jalur boxed and labelled."""
    cols = g.grid.shape[1]
    rows = min(s.rows, max(40, max(u.unit_rows for u in t.units)), max(40, int(cols * 0.5)))
    part = g.grid[s.row_start:s.row_start + rows]
    px_w = int(CONTENT_W / mm * 6)
    cell = px_w / cols
    body = Image.fromarray(_lut(g)[part]).resize((px_w, max(1, int(rows * cell))), Image.NEAREST)
    top = 46
    img = Image.new("RGB", (px_w, body.height + top + 4), "white")
    img.paste(body, (0, top))
    d = ImageDraw.Draw(img)
    font = _pil_font(15, bold=True)
    for k, u in enumerate(t.units):
        x0, x1 = int(u.col_start * cell), int(u.col_end * cell)
        d.rectangle([x0, top, max(x0 + 1, x1 - 1), top + body.height - 1], outline=(37, 99, 235), width=2)
        ty = 2 if k % 2 == 0 else 22
        d.text((x0, ty), u.code, fill=(11, 48, 160), font=font)
        d.line([(x0 + 2, ty + 18), (x0 + 2, top)], fill=(37, 99, 235), width=1)
    return RLImage(_png(img), width=CONTENT_W, height=img.height * CONTENT_W / img.width)


def chart_flowables(
    g: WeaverGuide,
    grid: np.ndarray,
    motif: np.ndarray,
    row_labels: list[str] | None,
    col_offset: int,
    caption: str,
) -> list[Any]:
    """large numbered pattern chart, split into page-sized tiles.

    cell = yarn color; a dot marks a lifted (disungkit) cell so it also reads in black-and-white
    print; thick lines every 10 helai / 10 baris make counting easy. Narrow charts are laid out as
    several row blocks side by side."""
    rows, cols = grid.shape
    label_mm = 14 if row_labels else 3
    num_mm = 9
    max_cell = 5.0 if rows <= 40 else 3.6
    avail_w = CONTENT_W - (label_mm + num_mm) * mm - 2 * mm
    cell_mm = max(2.2, min(max_cell, avail_w / mm / max(1, cols)))
    tile_cols = max(1, int(avail_w / mm // cell_mm))
    tile_rows = max(1, int((CONTENT_H - 55 * mm) / mm // cell_mm))
    lut = _lut(g)
    px = 9  # pixels per mm
    cpx = max(10, int(round(cell_mm * px)))
    left, top, right = int(num_mm * px), int(7 * px), int(label_mm * px)
    num_font = _pil_font(15)
    lab_font = _pil_font(15, bold=True)

    def render(r0: int, r1: int, c0: int, c1: int) -> Image.Image:
        h, w = r1 - r0, c1 - c0
        img = Image.new("RGB", (left + w * cpx + right + 2, top + h * cpx + 2), "white")
        d = ImageDraw.Draw(img)
        for r in range(h):
            for c in range(w):
                rgb = tuple(int(v) for v in lut[int(grid[r0 + r, c0 + c])])
                x, y = left + c * cpx, top + r * cpx
                d.rectangle([x, y, x + cpx - 1, y + cpx - 1], fill=rgb)
                if motif[r0 + r, c0 + c]:
                    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
                    dot = (0, 0, 0) if lum > 140 else (255, 255, 255)
                    rr = max(2, cpx // 5)
                    cx, cy = x + cpx // 2, y + cpx // 2
                    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=dot)
        for r in range(h + 1):
            thick = (r0 + r) % 10 == 0
            d.line([(left, top + r * cpx), (left + w * cpx, top + r * cpx)],
                   fill=(20, 20, 20) if thick else (150, 150, 150), width=3 if thick else 1)
        for c in range(w + 1):
            thick = (c0 + c) % 10 == 0
            d.line([(left + c * cpx, top), (left + c * cpx, top + h * cpx)],
                   fill=(20, 20, 20) if thick else (150, 150, 150), width=3 if thick else 1)
        step_c = 1 if cpx >= 40 else 5
        for c in range(w):
            k = c0 + c + 1
            if k == 1 or k % step_c == 0 or c == 0:
                d.text((left + c * cpx + 2, top - int(5 * px)), str(col_offset + k), fill=(70, 80, 95), font=num_font)
        step_r = 1 if cpx >= 22 else 5
        for r in range(h):
            k = r0 + r + 1
            if k == 1 or k % step_r == 0 or r == 0:
                d.text((6, top + r * cpx + (cpx - 16) // 2), str(k), fill=(70, 80, 95), font=num_font)
            if row_labels and cpx >= 18:
                d.text((left + w * cpx + 8, top + r * cpx + (cpx - 16) // 2), row_labels[r0 + r], fill=(11, 48, 160), font=lab_font)
        return img

    out: list[Any] = []
    if cols <= tile_cols:
        # narrow: put several row blocks side by side on one page
        strip_w = (left + cols * cpx + right + 2) / px * mm + 3 * mm
        per_page = max(1, int(CONTENT_W // strip_w))
        blocks = [(r0, min(rows, r0 + tile_rows)) for r0 in range(0, rows, tile_rows)]
        pages = [blocks[i:i + per_page] for i in range(0, len(blocks), per_page)]
        for n, page in enumerate(pages[:MAX_CHART_TILES], start=1):
            imgs = [render(r0, r1, 0, cols) for r0, r1 in page]
            cells = [RLImage(_png(im), width=im.width / px * mm, height=im.height / px * mm) for im in imgs]
            t = Table([cells], colWidths=[strip_w] * len(cells), hAlign="LEFT")
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
            tag = f" Baris {page[0][0] + 1}–{page[-1][1]} dari {rows}." if len(blocks) > 1 else ""
            out.append(KeepTogether([t, P(caption + tag, S_SMALL), Spacer(1, 6)]))
        if len(pages) > MAX_CHART_TILES:
            out.append(P(f"Grafik dipotong: baris {pages[MAX_CHART_TILES][0][0] + 1}–{rows} tidak dicetak; "
                         "lanjutkan dengan tabel lidi.", S_SMALL))
        return out

    tiles = [(r0, c0) for r0 in range(0, rows, tile_rows) for c0 in range(0, cols, tile_cols)]
    for n, (r0, c0) in enumerate(tiles[:MAX_CHART_TILES], start=1):
        r1, c1 = min(rows, r0 + tile_rows), min(cols, c0 + tile_cols)
        img = render(r0, r1, c0, c1)
        tag = f" Bagian {n}/{len(tiles)}: baris {r0 + 1}–{r1}, helai {col_offset + c0 + 1}–{col_offset + c1}." if len(tiles) > 1 else ""
        out.append(KeepTogether([RLImage(_png(img), width=img.width / px * mm, height=img.height / px * mm),
                                 P(caption + tag, S_SMALL), Spacer(1, 6)]))
    if len(tiles) > MAX_CHART_TILES:
        out.append(P(f"Grafik terlalu besar: {len(tiles) - MAX_CHART_TILES} bagian lain tidak dicetak. "
                     "Lanjutkan dengan tabel lidi di bawah.", S_SMALL))
    return out


def chart_window(motif: np.ndarray) -> tuple[int, int, int]:
    """columns worth charting for a full-width lajur: from the first to the last motif column,
    cut to one horizontal repeat when the motif repeats across the width. Returns (c0, c1, repeats)."""
    cols_on = np.flatnonzero(motif.any(axis=0))
    if not len(cols_on):
        return 0, motif.shape[1], 1
    a, b = int(cols_on[0]), int(cols_on[-1]) + 1
    core = motif[:, a:b]
    w = b - a
    for q in range(2, w // 2 + 1):
        if not np.count_nonzero(core[:, q:] ^ core[:, :-q]):
            k = -(-w // q)
            return a, a + q, k
    return a, b, 1


# --- diagrams of basic techniques -------------------------------------------------------------

class MulutDiagram(Flowable):
    """side view of the shed: upper and lower warp layers, weft passing through."""

    def __init__(self, width: float = 80 * mm, height: float = 34 * mm):
        super().__init__()
        self.width, self.height = width, height

    def draw(self) -> None:
        c = self.canv
        w, h = self.width, self.height
        mid = h / 2
        x_cloth, x_reed = 12 * mm, w - 12 * mm
        apex = x_cloth + 20 * mm
        c.setLineWidth(1.4)
        c.setStrokeColor(colors.HexColor("#7F1D1D"))
        c.line(x_cloth, mid, apex, mid + 9 * mm)
        c.line(apex, mid + 9 * mm, x_reed, mid + 3 * mm)
        c.setStrokeColor(colors.HexColor("#1E3A8A"))
        c.line(x_cloth, mid, apex, mid - 9 * mm)
        c.line(apex, mid - 9 * mm, x_reed, mid - 3 * mm)
        c.setFillColor(colors.HexColor("#D6D3D1"))
        c.rect(0, mid - 3 * mm, x_cloth, 6 * mm, stroke=0, fill=1)
        c.setFillColor(WOOD)
        c.rect(x_reed, mid - 7 * mm, 2 * mm, 14 * mm, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#DC2626"))
        c.circle(apex, mid, 1.8 * mm, stroke=0, fill=1)
        c.setFillColor(INK)
        c.setFont(FONT, 7)
        c.drawString(0.5 * mm, mid - 7 * mm, "kain jadi")
        c.drawString(x_reed - 2 * mm, mid + 9 * mm, "sisir")
        c.drawString(apex + 3 * mm, mid - 1 * mm, "pakan masuk")
        c.drawString(apex + 4 * mm, mid + 9 * mm, "lungsi atas")
        c.drawString(apex + 4 * mm, mid - 11 * mm, "lungsi bawah")
        c.setFont(FONT_B, 7.5)
        c.drawString(apex - 12 * mm, h - 2.5 * mm, "mulut lungsi (celah)")


class ManganiDiagram(Flowable):
    """warping: thread wound around posts with a crossing (silangan) near the last posts."""

    def __init__(self, width: float = 80 * mm, height: float = 34 * mm):
        super().__init__()
        self.width, self.height = width, height

    def draw(self) -> None:
        c = self.canv
        w, h = self.width, self.height
        mid = h / 2 + 2 * mm
        posts = [6 * mm, w - 24 * mm, w - 10 * mm]
        c.setLineWidth(0.9)
        for k, col in enumerate(["#7F1D1D", "#1E3A8A"]):
            c.setStrokeColor(colors.HexColor(col))
            d = (0.8 if k else -0.8) * mm
            c.line(posts[0], mid + 2.5 * mm + d, posts[1], mid + 2.5 * mm + d)
            c.line(posts[0], mid - 2.5 * mm + d, posts[1], mid - 2.5 * mm + d)
            c.line(posts[1], mid + 2.5 * mm + d, posts[2], mid - 2.5 * mm + d)
            c.line(posts[1], mid - 2.5 * mm + d, posts[2], mid + 2.5 * mm + d)
        c.setFillColor(WOOD)
        for x in posts:
            c.circle(x, mid, 2 * mm, stroke=0, fill=1)
        c.setFillColor(INK)
        c.setFont(FONT, 7)
        c.drawString(0.5 * mm, mid - 7 * mm, "pancang awal")
        c.drawCentredString((posts[1] + posts[2]) / 2, mid + 6 * mm, "silangan")
        c.setStrokeColor(MUTED)
        c.setLineWidth(0.5)
        c.line(posts[0], 4 * mm, posts[2], 4 * mm)
        c.drawCentredString((posts[0] + posts[2]) / 2, 0.8 * mm, "jarak = panjang kain + ujung + lebih ikatan")


class LidiDiagram(Flowable):
    """front view: a lidi passes under the lifted helai and over the others."""

    def __init__(self, bits: str = "110001110000011", width: float = 90 * mm, height: float = 36 * mm):
        super().__init__()
        self.bits = bits
        self.width, self.height = width, height

    def draw(self) -> None:
        c = self.canv
        n = len(self.bits)
        gap = (self.width - 10 * mm) / n
        x0 = 5 * mm
        y_lidi = self.height / 2 - 2 * mm
        c.setFillColor(WOOD)
        c.roundRect(1 * mm, y_lidi - 1.1 * mm, self.width - 2 * mm, 2.2 * mm, 1 * mm, stroke=0, fill=1)
        c.setFont(FONT, 6.5)
        for i, b in enumerate(self.bits):
            x = x0 + i * gap + gap / 2
            c.setLineWidth(1.6)
            if b == "1":  # lifted: the lidi runs behind (under) this helai
                c.setStrokeColor(colors.HexColor("#111827"))
                c.line(x, 6 * mm, x, self.height - 8 * mm)
            else:  # left down: the lidi covers this helai
                c.setStrokeColor(colors.HexColor("#9CA3AF"))
                c.line(x, 6 * mm, x, y_lidi - 1.2 * mm)
                c.line(x, y_lidi + 1.2 * mm, x, self.height - 8 * mm)
            c.setFillColor(INK)
            c.drawCentredString(x, 2.5 * mm, str(i + 1))
        c.setFont(FONT_B, 6.8)
        i = 0
        while i < n:
            j = i
            while j < n and self.bits[j] == self.bits[i]:
                j += 1
            xa, xb = x0 + i * gap + 1, x0 + j * gap - 1
            c.setStrokeColor(MUTED)
            c.setLineWidth(0.5)
            c.line(xa, self.height - 6.5 * mm, xb, self.height - 6.5 * mm)
            c.setFillColor(INK if self.bits[i] == "1" else MUTED)
            c.drawCentredString((xa + xb) / 2, self.height - 5 * mm, f"angkat {j - i}" if self.bits[i] == "1" else f"tinggal {j - i}")
            i = j


# --- pages ----------------------------------------------------------------------------------

def _cover(g: WeaverGuide, toc: list[str]) -> list[Any]:
    prof = g.profile
    warp_colors = len({s.color_index for s in g.stripes})
    lajur = list(g.lajur_types.values())
    status_note = {
        "exact": "Pola dibaca tepat dari gambar.",
        "approximate": "Pola dibaca dengan perkiraan. Cocokkan grafik dengan gambar desain sebelum menenun.",
        "not_recoverable": "Pola tidak dapat dibaca dari gambar. Lembar ini hanya gambaran kasar.",
    }.get(g.lidi_status, "")
    right_w = CONTENT_W - 62 * mm
    summary = [
        [P("Desain"), P(f"<b>{prof.design_id}</b>")],
        [P("Jenis ulos"), P(prof.ulos_type)],
        [P("Ukuran kain jadi"), P(f"± {fmt(g.length_cm)} × {fmt(g.width_cm)} cm {chip('kira')}")],
        [P("Benang lungsi"), P(f"{fmt(g.grid.shape[1])} helai, {warp_colors} warna")],
        [P("Panjang tenunan"), P(f"{fmt(g.grid.shape[0])} baris pakan")],
        [P("Bagian bermotif"), P(f"{len(lajur)} jenis lajur ({', '.join(t.letter for t in lajur) or '-'}), {g.total_lidi} pola lidi")],
        [P("Teknik"), P("Tenun polos + sungkit dengan lidi" if lajur else "Tenun polos")],
        [P("Ketepatan pola"), P(f"{status_chip(g.lidi_status)} {status_note}")],
    ]
    st = grid_table(summary, [30 * mm, right_w - 30 * mm], header=False)
    st.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), SOFT_BG)]))
    how = box(steps([
        "Isi kerapatan benang di halaman <b>Persiapan</b> sesuai alat Anda. Bila berbeda dari nilai bawaan, "
        "unduh ulang lembar ini dengan nilai Anda agar ukuran dan jumlah baris dihitung ulang.",
        "Baca <b>Istilah</b> dan <b>Cara kerja dasar</b> bila belum terbiasa membaca grafik pola.",
        "Kerjakan bab demi bab sesuai urutan. Centang kotak setiap langkah yang selesai.",
        "Bila ada yang tidak cocok dengan kebiasaan atau alat Anda, tulis di halaman <b>Koreksi penenun</b>.",
    ], S_CELL), width=right_w)
    right = [P("Ringkasan", S_H2), Spacer(1, 3), st, Spacer(1, 8), P("Cara memakai lembar ini", S_H2), Spacer(1, 3), how]
    left = [design_image(g, 56 * mm, 140 * mm), P("Gambar desain", S_SMALL)]

    toc_rows = [[P("No", S_HEAD), P("Bab", S_HEAD), P("Selesai", S_HEAD)]]
    for i, title in enumerate(toc, start=1):
        toc_rows.append([P(str(i)), P(title), CheckBox()])
    toc_t = grid_table(toc_rows, [12 * mm, CONTENT_W - 32 * mm, 20 * mm])
    toc_t.setStyle(TableStyle([("ALIGN", (2, 1), (2, -1), "CENTER")]))
    return [
        P("LEMBAR PANDUAN KERJA PENENUN", S_TITLE),
        P("Disusun otomatis dari gambar desain. Periksa bersama penenun berpengalaman sebelum mulai.", S_SUB),
        HRule(), Spacer(1, 8),
        side_by_side(left, right, 62 * mm),
        Spacer(1, 10),
        heading("Daftar isi"), Spacer(1, 4), toc_t,
    ]


GLOSSARY = [
    ("Lungsi", "Benang yang dipasang memanjang di alat sebelum menenun. Satu benang = satu helai."),
    ("Pakan", "Benang yang dimasukkan melintang dari tepi ke tepi. Satu lintasan = satu baris."),
    ("Mangani", "Menyusun benang lungsi sesuai urutan warna dan jumlah helai."),
    ("Mulut lungsi", "Celah antara lungsi atas dan lungsi bawah, tempat pakan dimasukkan."),
    ("Lidi", "Bilah tipis yang diselipkan di bawah helai tertentu untuk mengangkatnya membentuk motif."),
    ("Sungkit", "Memasukkan pakan hias di bawah helai yang diangkat lidi sehingga motif muncul."),
    ("Hasoli", "Gulungan benang pakan. Satu hasoli untuk satu warna."),
    ("Balobas", "Bilah pemukul untuk merapatkan setiap baris pakan."),
    ("Sisir (turak)", "Penjaga jarak antarhelai lungsi agar lebar kain tetap."),
    ("Lajur", "Bagian kain melintang yang bermotif. Lajur berhuruf sama dikerjakan dengan cara sama."),
    ("Jalur", "Bagian motif memanjang searah lungsi di dalam lajur. Tiap jalur punya ulangan sendiri."),
    ("Unit motif", "Potongan motif terkecil yang diulang-ulang."),
    ("Grafik pola", "Gambar kotak: satu kotak = satu helai lungsi × satu baris pakan."),
]


def _istilah() -> list[Any]:
    out = page_title("Istilah dan cara membaca", "Baca halaman ini sebelum mulai")
    rows = [[P("Istilah", S_HEAD), P("Arti", S_HEAD)]] + [[P(f"<b>{a}</b>"), P(b)] for a, b in GLOSSARY]
    out += [heading("Istilah"), Spacer(1, 4), grid_table(rows, [32 * mm, CONTENT_W - 32 * mm]), Spacer(1, 10)]

    ex = "110001110000011"
    left = [
        P("Hitungan dibaca dari helai pertama di kiri:", S_BODY),
        P("<b>\"2 tinggal 3\"</b> = angkat 2 helai, lalu lewati 3 helai.", S_BODY),
        P("<b>\"tinggal 5\"</b> di awal = lewati 5 helai dulu.", S_BODY),
        P("<b>\"(2 tinggal 2) ×8\"</b> = ulangi isi kurung 8 kali.", S_BODY),
        Spacer(1, 4),
        P("Contoh: <b>2 tinggal 3, 3 tinggal 5, 2</b>", S_BODY),
        Spacer(1, 2),
        PatternBar(ex, 60 * mm),
        Spacer(1, 3),
        P("Kotak hitam = diangkat, kotak putih = ditinggal. Tanda merah setiap 10 helai.", S_SMALL),
    ]
    out += [heading("Hitungan lidi"), Spacer(1, 4),
            side_by_side(left, [LidiDiagram(ex, CONTENT_W - 84 * mm, 34 * mm), P("Lidi lewat di bawah helai yang diangkat (hitam).", S_SMALL)], 84 * mm),
            Spacer(1, 10)]

    legend = [
        [P("<b>Kotak berwarna</b>"), P("Warna benang yang tampak di kain.")],
        [P("<b>Kotak bertitik</b>"), P("Helai yang <b>diangkat</b> (disungkit) pada baris itu. Titik tetap terbaca bila lembar dicetak hitam-putih.")],
        [P("<b>Garis tebal</b>"), P("Setiap 10 helai dan setiap 10 baris, untuk memudahkan menghitung.")],
        [P("<b>Angka atas / kiri</b>"), P("Nomor helai lungsi / nomor baris. Baris 1 adalah baris pertama yang ditenun.")],
        [P("<b>Tulisan kanan</b>"), P("Nama lidi untuk baris itu.")],
    ]
    labels = [[P(chip(k)), P(d)] for k, d in [
        ("gambar", "dihitung dari gambar desain"),
        ("kira", "nilai bawaan atau hasil perkiraan; mohon diperiksa"),
        ("isi", "kolom kosong untuk Anda isi"),
        ("umum", "cara kerja umum; sesuaikan dengan kebiasaan setempat"),
        ("budaya", "keterangan dari catatan budaya yang bersumber"),
    ]]
    lw = 100 * mm
    out += [heading("Cara membaca grafik pola dan label"), Spacer(1, 4),
            side_by_side([grid_table(legend, [30 * mm, lw - 36 * mm], header=False)],
                         [grid_table(labels, [32 * mm, CONTENT_W - lw - 32 * mm], header=False)], lw)]
    return out


def _persiapan(g: WeaverGuide) -> list[Any]:
    prm = g.params
    sizes = [
        [P(h, S_HEAD) for h in ["Ukuran", "Nilai bawaan", "Nilai Anda", "Keterangan"]],
        [P("Kerapatan lungsi"), P(f"{fmt(prm.kerapatan_lungsi, 1)} helai per cm"), Blank(), P("Hitung helai lungsi dalam 1 cm di sisir Anda")],
        [P("Kerapatan pakan"), P(f"{fmt(prm.kerapatan_pakan, 1)} baris per cm"), Blank(), P("Hitung baris pakan dalam 1 cm hasil tenunan Anda")],
        [P("Lebar kain jadi"), P(f"± {fmt(g.width_cm, 1)} cm"), Blank(), P(f"{fmt(g.grid.shape[1])} helai ÷ kerapatan lungsi")],
        [P("Panjang kain jadi"), P(f"± {fmt(g.length_cm, 1)} cm"), Blank(), P(f"{fmt(g.grid.shape[0])} baris ÷ kerapatan pakan, ditambah kedua ujung")],
        [P("Ujung tanpa tenunan"), P(f"{fmt(prm.ujung_cm)} cm"), Blank(), P("Di setiap ujung, untuk sirat atau rambu")],
        [P("Lebih lungsi untuk ikatan"), P(f"{fmt(prm.lebih_ikatan_cm)} cm"), Blank(), P("Untuk ikatan di alat")],
    ]
    pakan = [y for y in g.yarns if y.weft_rows or any("sungkit" in u for u in y.uses)]
    tools = [
        [P(h, S_HEAD) for h in ["Alat", "Jumlah", "Kegunaan pada desain ini", "Siap"]],
        [P("Alat tenun gedogan"), P("1"), P("Tenun dasar"), CheckBox()],
        [P("Hasoli (gulungan pakan)"), P(str(len(pakan))), P(", ".join(f"{y.code} {y.name.lower()}" for y in pakan) or "-"), CheckBox()],
        [P("Sisir (turak)"), P("1"), P(f"Lebar ± {fmt(g.width_cm, 1)} cm untuk {fmt(g.grid.shape[1])} helai"), CheckBox()],
        [P("Balobas"), P("1"), P("Merapatkan setiap baris"), CheckBox()],
    ]
    if g.lajur_types:
        tools.append([P("Lidi motif"), P(str(g.total_lidi)),
                      P(", ".join(f"{t.total_lidi} untuk lajur {t.letter}" for t in g.lajur_types.values())
                        + ". Panjang lidi sedikit lebih dari lebar kain (atau selebar jalur)."), CheckBox()])
        tools.append([P("Jarum atau lidi sungkit kecil"), P("1–2"), P("Mengangkat helai pada jalur sempit dan memperbaiki kesalahan"), CheckBox()])
    tools.append([P("Pita ukur dan benang penanda"), P("1"), P("Mengukur panjang bagian dan menandai baris atau helai awal jalur"), CheckBox()])

    yarn_rows = [[P(h, S_HEAD) for h in ["Kode", "Warna", "Dipakai untuk", "Lungsi (helai)", "Total benang lungsi", "Baris pakan"]]]
    for y in g.yarns:
        yarn_rows.append([
            P(f"<b>{y.code}</b>"), swatch(y.hex, f"{y.name} {y.hex}"), P(", ".join(y.uses)),
            P(fmt(y.warp_threads) if y.warp_threads else "—"),
            P(f"± {fmt(y.warp_length_m)} m" if y.warp_threads else "—"),
            P(fmt(y.weft_rows) if y.weft_rows else "—"),
        ])
    return page_title("1. Persiapan", "Ukuran, alat, dan bahan") + [
        heading("Ukuran dan kerapatan", "kira", "isi"), Spacer(1, 4),
        grid_table(sizes, [42 * mm, 34 * mm, 30 * mm, CONTENT_W - 106 * mm]),
        P("Kerapatan benang tidak dapat diketahui dari gambar. Lembar ini menganggap satu kotak grafik = satu helai lungsi "
          "dan satu baris pakan.", S_SMALL),
        Spacer(1, 10), heading("Alat", "gambar"), Spacer(1, 4),
        grid_table(tools, [48 * mm, 16 * mm, CONTENT_W - 79 * mm, 15 * mm]),
        Spacer(1, 10), heading("Bahan benang", "gambar", "kira"), Spacer(1, 4),
        grid_table(yarn_rows, [13 * mm, 36 * mm, CONTENT_W - 132 * mm, 24 * mm, 33 * mm, 26 * mm]),
        P("Total benang lungsi = jumlah helai × (panjang kain + lebih ikatan). Siapkan lebih ± 10% untuk benang putus. "
          "Warna adalah warna pada gambar; pilih benang yang paling mendekati.", S_SMALL)]


def _cara_kerja() -> list[Any]:
    out = page_title("2. Cara kerja dasar", "Panduan umum. Sesuaikan dengan kebiasaan dan alat setempat")
    fig_w = 78 * mm
    blocks = [
        ("2.1 Mangani (menyusun lungsi)", ManganiDiagram(fig_w, 34 * mm), [
            "Tancapkan pancang sejarak panjang lungsi (lihat Persiapan).",
            "Ikat ujung benang warna pertama di pancang awal, lalu lilitkan bolak-balik antarpancang.",
            "Di dekat pancang akhir, silangkan benang agar urutan helai terjaga. Inilah silangan.",
            "Hitung helai sesuai tabel di bab 3. Ganti warna hanya di pancang awal.",
            "Ikat silangan dengan benang lain sebelum lungsi dilepas dari pancang.",
        ]),
        ("2.2 Memasang lungsi di alat", None, [
            "Pindahkan lungsi ke alat. Masukkan helai ke sisir sesuai urutan silangan, satu per satu.",
            "Pasang gun (benang pengangkat) pada helai berselang agar mulut lungsi bisa dibuka dan ditutup.",
            "Kencangkan lungsi dengan merata. Lungsi yang kendur membuat motif miring.",
            "Tenun 4–6 baris polos sebagai awalan agar helai tersusun rapi.",
        ]),
        ("2.3 Tenun polos", MulutDiagram(fig_w, 32 * mm), [
            "Buka mulut lungsi (angkat gun atau tegakkan kayu pemisah).",
            "Masukkan hasoli dari tepi ke tepi. Sisakan sedikit lengkung agar tepi tidak menyempit.",
            "Rapatkan dengan balobas, lalu tukar mulut lungsi.",
            "Ulangi. Ukur panjang tenunan secara berkala.",
        ]),
        ("2.4 Menanam lidi motif", LidiDiagram("110001110000011", fig_w, 34 * mm), [
            "Baca hitungan lidi di tabel lajur. Mulai dari helai pertama di kiri (atau helai pertama jalur).",
            "Selipkan lidi lewat di <b>bawah</b> helai yang diangkat dan di <b>atas</b> helai yang ditinggal.",
            "Setiap 10 helai, cocokkan dengan grafik pola (garis tebal) agar hitungan tidak bergeser.",
            "Geser lidi ke belakang sisir. Lidi berikutnya ditanam di belakang lidi sebelumnya; lidi pertama paling dekat ke sisir.",
            "Untuk jalur sempit, lidi pendek atau jarum sungkit boleh dipakai langsung per baris.",
        ]),
        ("2.5 Menyungkit satu baris", None, [
            "Ambil lidi untuk baris itu, bawa ke depan sisir, lalu tegakkan agar helai yang diangkat terbuka.",
            "Masukkan pakan motif melalui celah yang terbuka.",
            "Rebahkan dan kembalikan lidi ke belakang sisir.",
            "Masukkan satu pakan dasar dengan tenun polos, lalu rapatkan dengan balobas.",
            "Centang baris di tabel tenun per baris.",
        ]),
        ("2.6 Menyambung benang dan menjaga tepi", None, [
            "Sambung pakan dengan menumpuk 2–3 cm benang lama dan baru di tengah lebar kain, jangan di tepi.",
            "Helai lungsi yang putus diikat dengan benang baru sewarna dan dikencangkan seperti helai lain.",
            "Ukur lebar kain setiap ± 10 cm. Bila menyempit, kendurkan tarikan pakan.",
        ]),
    ]
    for title, fig, items in blocks:
        body = [P(title, S_H3), Spacer(1, 3)] + steps(items)
        if fig is not None:
            out += [KeepTogether([side_by_side(body, [Spacer(1, 8), fig], CONTENT_W - fig_w - 4 * mm)]), Spacer(1, 8)]
        else:
            out += [KeepTogether(body), Spacer(1, 8)]

    trouble = [
        [P(h, S_HEAD) for h in ["Masalah", "Kemungkinan penyebab", "Cara memperbaiki"]],
        [P("Motif bergeser atau terpotong"), P("Hitungan helai saat menanam lidi salah"), P("Cabut lidi, hitung ulang per 10 helai dengan grafik, tanam ulang")],
        [P("Motif tidak simetris"), P("Urutan lidi tertukar"), P("Periksa kolom Lidi pada tabel tenun per baris; susun ulang lidi")],
        [P("Tepi kain menyempit"), P("Pakan ditarik terlalu kencang"), P("Sisakan lengkung pakan sebelum dirapatkan")],
        [P("Kain bergelombang"), P("Tegangan lungsi tidak rata"), P("Kendurkan lalu kencangkan ulang lungsi secara merata")],
        [P("Panjang bagian tidak sesuai"), P("Kerapatan pakan berbeda dari nilai bawaan"), P("Hitung baris per cm kain Anda, unduh ulang lembar dengan nilai itu")],
        [P("Warna motif kurang tampak"), P("Pakan motif terlalu tipis"), P("Pakai benang motif lebih tebal atau rangkap dua")],
    ]
    out += [CondPageBreak(60 * mm), heading("2.7 Kesalahan umum", "umum"), Spacer(1, 4),
            grid_table(trouble, [40 * mm, 55 * mm, CONTENT_W - 95 * mm])]
    return out


def _mangani(g: WeaverGuide) -> list[Any]:
    rows = [[P(h, S_HEAD) for h in ["No", "Bagian", "Warna", "Helai", "Lebar", "Helai ke", "Selesai"]]]
    pos = 0
    for s in g.stripes:
        y = g.yarn_code.get(s.color_index, "?")
        rows.append([P(str(s.order)), P(s.part), swatch(g.palette[s.color_index]["hex"], f"{y} {g.palette[s.color_index]['name'].lower()} {g.palette[s.color_index]['hex']}"),
                     P(f"<b>{fmt(s.threads)}</b>"), P(f"{fmt(s.width_cm, 1)} cm"), P(f"{pos + 1}–{pos + s.threads}"), CheckBox()])
        pos += s.threads
    rows.append([P("<b>Total</b>"), "", "", P(f"<b>{fmt(g.grid.shape[1])}</b>"), P(f"<b>{fmt(g.width_cm, 1)} cm</b>"), "", ""])
    table = grid_table(rows, [10 * mm, 32 * mm, 48 * mm, 20 * mm, 22 * mm, 26 * mm, CONTENT_W - 158 * mm])
    table.setStyle(TableStyle([("SPAN", (0, -1), (2, -1)), ("BACKGROUND", (0, -1), (-1, -1), HEAD_BG)]))
    left_w = 104 * mm
    inner = left_w - 6 * mm
    seq = f" {ARROW} ".join(f"{g.yarn_code.get(s.color_index, '?')}×{s.threads}" for s in g.stripes)
    left = [box([P(f"<b>Jumlah:</b> {fmt(g.grid.shape[1])} helai dalam {len(g.stripes)} bagian warna, "
                   f"lebar ± {fmt(g.width_cm, 1)} cm.", S_CELL)], width=inner), Spacer(1, 6),
            box([P(f"<b>Urutan singkat dari kiri:</b> {seq}", S_CELL)], width=inner), Spacer(1, 6),
            box([P(f"<b>Periksa:</b> hitung ulang helai setiap bagian. Totalnya harus {fmt(g.grid.shape[1])} helai "
                   "agar motif tidak bergeser.", S_CELL)], bg=OK_BG, width=inner),
            Spacer(1, 4), P("Warna setiap helai adalah warna yang paling banyak tampak di sepanjang helai itu.", S_SMALL)]
    right = [layout_figure(g, CONTENT_W - left_w, 115 * mm),
             P("Tata letak kain. U = ujung, P = badan polos, G = garis pakan, huruf lain = lajur motif.", S_SMALL)]
    return page_title("3. Mangani untuk desain ini", "Susun lungsi dari tepi kiri ke kanan") + [
        side_by_side(left, right, left_w), Spacer(1, 10),
        heading("Susunan lungsi dari kiri", "gambar"), Spacer(1, 4), table]


def _lidi_table(u: MotifUnit, bar_w: float = 58 * mm) -> list[Any]:
    rows = [[P(h, S_HEAD) for h in ["Lidi", "Pola", "Hitungan (dari helai pertama)", "Di baris", "Kali"]]]
    for li in u.lidi[:MAX_LIDI_ROWS]:
        used = ", ".join(map(str, li.rows[:10])) + (" …" if len(li.rows) > 10 else "")
        rows.append([P(f"<b>{li.name}</b>", S_CELL_B), PatternBar(li.bits, bar_w), P(li.notation), P(used), P(str(len(li.rows)))])
    out: list[Any] = [grid_table(rows, [15 * mm, bar_w + 6 * mm, CONTENT_W - 57 * mm - bar_w, 26 * mm, 10 * mm])]
    if len(u.lidi) > MAX_LIDI_ROWS:
        out.append(P(f"Tabel menampilkan {MAX_LIDI_ROWS} dari {len(u.lidi)} lidi; sisanya baca langsung dari grafik.", S_SMALL))
    return out


def _row_lidi_grid(row_lidi: list[str], per: int = 10) -> list[Any]:
    hdr = [P("Baris", S_HEAD)] + [P(f"+{k}", S_HEAD) for k in range(per)] + [P("Selesai", S_HEAD)]
    rows = []
    for i in range(0, len(row_lidi), per):
        chunk = row_lidi[i:i + per]
        rows.append([P(f"<b>{i + 1}–{i + len(chunk)}</b>")] + [P(nm) for nm in chunk] + [""] * (per - len(chunk)) + [CheckBox()])
    return [grid_table([hdr] + rows, [20 * mm] + [(CONTENT_W - 36 * mm) / per] * per + [16 * mm]),
            P("Cara membaca: baris 11–20 kolom +3 = baris 14.", S_SMALL)]


def _counter(occ: list[Section], repeats: int) -> list[Any]:
    n = min(repeats, 15)
    counter = [[P("Lajur", S_HEAD)] + [P(str(k), S_HEAD) for k in range(1, n + 1)]]
    for s in occ:
        counter.append([P(s.code)] + [CheckBox() for _ in range(n)])
    out: list[Any] = [Spacer(1, 8), heading("Penghitung ulangan", "isi"), Spacer(1, 4),
                      grid_table(counter, [20 * mm] + [(CONTENT_W - 20 * mm) / n] * n)]
    if repeats > n:
        out.append(P(f"Ulangan ke-{n + 1} sampai {repeats}: tandai di kertas atau dengan benang penanda.", S_SMALL))
    return out


def _lajur_lebar(g: WeaverGuide, t: LajurType, number: int, occ: list[Section]) -> list[Any]:
    u = t.units[0]
    sk = g.color_label(u.sungkit_colors[0]) if u.sungkit_colors else "-"
    others = [g.color_label(c) for c in u.sungkit_colors[1:]]
    dasar = g.color_label(u.dasar_color)
    rep = (f"ulangi {u.repeats} kali" + (f" + {u.remainder_rows} baris" if u.remainder_rows else "")) if u.repeats > 1 else "tidak berulang"
    out = page_title(f"{number}. Lajur {t.letter}",
                     f"{u.total_lidi} lidi · unit {u.unit_rows} baris · {rep} · dikerjakan di {', '.join(s.code for s in occ)}")
    mirrored = [s.code for s in occ if s.reverse]
    if mirrored:
        out += [box([P(f"<b>Cerminan:</b> {', '.join(mirrored)} memakai lidi yang sama, tetapi baris dikerjakan terbalik "
                       f"(dari baris {u.unit_rows} ke baris 1).", S_CELL)], bg=WARN_BG), Spacer(1, 6)]
    out += [box([P(f"<b>Ringkas:</b> tanam {u.total_lidi} lidi, lalu tenun {u.unit_rows} baris sesuai tabel"
                   + (f" dan ulangi {u.repeats} kali" if u.repeats > 1 else "")
                   + f". Pakan motif {sk}, pakan dasar {dasar}.", S_CELL)]), Spacer(1, 8)]
    if u.repeats < 2 and u.unit_rows > 60:
        out += [box([P(f"<b>Perhatian:</b> motif lajur ini tidak berulang ({u.unit_rows} baris berbeda). "
                       "Ikuti grafik baris demi baris dan periksa hitungan lebih sering.", S_CELL)], bg=WARN_BG), Spacer(1, 6)]
    ugrid = np.array(u.unit_grid)
    umotif = np.array(u.unit_motif, dtype=bool)
    out += [heading("Grafik pola satu unit", "gambar", status=t.status), Spacer(1, 4)]
    cap = f"Lajur {t.letter}: kotak bertitik = helai diangkat. Kanan = lidi untuk baris itu (- = tanpa lidi)."
    c0, c1, k = chart_window(umotif)
    tol = 0.0 if t.status == "exact" else 0.08
    groups = motif_groups(umotif[:, c0:c1] if k > 1 else umotif, tol)
    copies = sum(len(pos) for _, _, pos in groups)
    if k == 1 and len(groups) >= 1 and copies >= 2 * len(groups) and sum(b - a for a, b, _ in groups) < 0.6 * (c1 - c0):
        # several separate figures across the width: chart each distinct figure once, list its positions
        pos_rows = [[P(h, S_HEAD) for h in ["Figur", "Lebar", "Mulai di helai ke"]]]
        for n, (a, b, pos) in enumerate(groups, start=1):
            pos_rows.append([P(f"<b>F{n}</b>", S_CELL_B), P(f"{b - a} helai"), P(", ".join(str(x + 1) for x in pos))])
        out += [box([P("Lajur ini berisi beberapa figur terpisah. Setiap figur digambar sekali; tabel menunjukkan di helai "
                       "mana saja figur itu dimulai. Helai di antara figur tidak diangkat.", S_CELL)]), Spacer(1, 4),
                grid_table(pos_rows, [16 * mm, 22 * mm, CONTENT_W - 38 * mm]), Spacer(1, 6)]
        for n, (a, b, pos) in enumerate(groups, start=1):
            out += [P(f"<b>Figur F{n}</b> · helai {a + 1}–{b} (salinan pertama)", S_H3), Spacer(1, 2)]
            out += chart_flowables(g, ugrid[:, a:b], umotif[:, a:b], u.row_lidi, u.col_start + a, cap)
    else:
        note = []
        if c0 > 0 or c1 < umotif.shape[1]:
            note.append(f"Grafik menampilkan helai {c0 + 1}–{c1}.")
        if k > 1:
            note.append(f"Pola ini berulang ke kanan ± {k} kali sampai motif terakhir; hitungan lengkapnya ada di tabel lidi.")
        if c0 > 0:
            note.append(f"Helai 1–{c0} dan helai setelah motif terakhir tidak diangkat.")
        if note:
            out += [box([P(" ".join(note), S_CELL)]), Spacer(1, 4)]
        out += chart_flowables(g, ugrid[:, c0:c1], umotif[:, c0:c1], u.row_lidi, u.col_start + c0, cap)
    out += [CondPageBreak(50 * mm), Spacer(1, 6), heading("Penanaman lidi", "gambar"), Spacer(1, 4)]
    out += _lidi_table(u)
    out.append(P("Tanam lidi berurutan mulai dari lidi pertama (paling dekat ke sisir) sebelum lajur dimulai. "
                 "Cabut semua lidi setelah lajur selesai.", S_SMALL))

    out += [CondPageBreak(60 * mm), Spacer(1, 8), heading(f"Tenun per baris (1 unit = {u.unit_rows} baris)", "gambar"), Spacer(1, 4)]
    step = (f"Angkat lidi {{lidi}} {ARROW} masukkan pakan motif {sk} {ARROW} kembalikan lidi {ARROW} "
            f"1 pakan dasar {dasar} {ARROW} rapatkan")
    if u.unit_rows <= 24:
        rows = [[P(h, S_HEAD) for h in ["Baris", "Lidi", "Langkah", "Selesai"]]]
        for r, nm in enumerate(u.row_lidi, start=1):
            txt = step.format(lidi=f"<b>{nm}</b>") if nm != "-" else f"Tanpa lidi: 1 pakan dasar {dasar} {ARROW} rapatkan"
            rows.append([P(str(r)), P(f"<b>{nm}</b>", S_CELL_B), P(txt), CheckBox()])
        out.append(grid_table(rows, [14 * mm, 16 * mm, CONTENT_W - 48 * mm, 18 * mm]))
    else:
        out += [P("Setiap baris: " + step.format(lidi="(lihat tabel)"), S_BODY), Spacer(1, 4)]
        out += _row_lidi_grid(u.row_lidi)
    if others:
        out.append(P(f"Warna motif lain di lajur ini: {', '.join(others)}. Ganti hasoli motif sesuai warna di grafik.", S_SMALL))
    out.append(P(f"Satu pakan dasar di antara baris sungkit adalah {chip('kira')}. Lewati langkah ini bila Anda tidak memakainya.", S_SMALL))
    if u.repeats > 1:
        out += _counter(occ, u.repeats)
    return out


def _lajur_jalur(g: WeaverGuide, t: LajurType, number: int, occ: list[Section]) -> list[Any]:
    out = page_title(f"{number}. Lajur {t.letter}: motif berjalur",
                     f"{len(t.units)} jalur motif searah lungsi · {t.total_lidi} pola lidi · dikerjakan di {', '.join(s.code for s in occ)}")
    dasar = g.color_label(t.dasar_color)
    out += [box([
        P("<b>Cara kerja lajur ini:</b> motif berupa jalur-jalur memanjang searah lungsi. Setiap jalur punya unit motif "
          "dan ulangan sendiri, jadi dalam satu baris pakan Anda menyungkit beberapa jalur.", S_CELL),
        Spacer(1, 3),
        *steps([
            f"Tenun satu baris pakan dasar {dasar} seperti biasa.",
            "Dari kiri ke kanan, pada setiap jalur angkat helai sesuai pola jalur itu untuk baris tersebut (lihat <b>Peta baris</b>).",
            "Masukkan pakan motif di bawah helai yang terangkat (sungkit), jalur demi jalur.",
            "Rapatkan dengan balobas, lalu lanjut ke baris berikutnya.",
        ], S_CELL),
        P("Tandai helai awal setiap jalur dengan benang penanda agar hitungan tidak bergeser. "
          "Jalur yang sama persis dengan jalur lain cukup dibaca sekali.", S_SMALL),
    ]), Spacer(1, 8)]
    out += [heading("Peta jalur", "gambar", status=t.status), Spacer(1, 4), jalur_map(g, t, occ[0]),
            P("Kotak biru = jalur motif, kode di atasnya. Bagian di luar kotak ditenun polos.", S_SMALL), Spacer(1, 8)]

    rows = [[P(h, S_HEAD) for h in ["Jalur", "Helai ke", "Lebar", "Unit", "Ulangan", "Pola", "Warna motif", "Catatan"]]]
    for u in t.units:
        rep = (f"{u.repeats}×" + (f" + {u.remainder_rows}" if u.remainder_rows else "")) if u.repeats > 1 else "tidak berulang"
        note = f"sama dengan {u.same_as}" if u.same_as else ("perkiraan" if not u.exact else "")
        rows.append([P(f"<b>{u.code}</b>", S_CELL_B), P(f"{u.col_start + 1}–{u.col_end}"), P(f"{u.width} helai"),
                     P(f"{u.unit_rows} baris"), P(rep), P(str(u.total_lidi)),
                     P(g.color_label(u.sungkit_colors[0]) if u.sungkit_colors else "-"), P(note)])
    out += [CondPageBreak(40 * mm), heading("Daftar jalur", "gambar"), Spacer(1, 4),
            grid_table(rows, [14 * mm, 20 * mm, 18 * mm, 17 * mm, 24 * mm, 12 * mm, 34 * mm, CONTENT_W - 139 * mm])]

    for u in t.units:
        if u.same_as:
            continue
        rep = f"ulangi {u.repeats} kali" if u.repeats > 1 else "tidak berulang"
        block: list[Any] = [CondPageBreak(130 * mm), Spacer(1, 10),
                            heading(f"Jalur {u.code} · helai {u.col_start + 1}–{u.col_end}", "gambar"),
                            P(f"Unit {u.unit_rows} baris × {u.width} helai, {rep}. Hitungan lidi dimulai dari helai pertama jalur "
                              f"(helai ke-{u.col_start + 1} kain).", S_SMALL), Spacer(1, 4)]
        same = [v.code for v in t.units if v.same_as == u.code]
        if same:
            block.append(P(f"Pola yang sama dipakai juga di jalur {', '.join(same)}.", S_SMALL))
        block += chart_flowables(g, np.array(u.unit_grid), np.array(u.unit_motif, dtype=bool), u.row_lidi, u.col_start,
                                 f"Jalur {u.code}: kotak bertitik = helai diangkat; kanan = pola lidi per baris.")
        block += _lidi_table(u, bar_w=min(58 * mm, max(10 * mm, u.width * 2.6 * mm)))
        out += block

    out += [PageBreak(), heading("Peta baris: pola tiap jalur per baris", "gambar"), Spacer(1, 4)]
    out += _peta_baris(t, occ[0])
    reps = [u.repeats for u in t.units if u.repeats > 1]
    if reps:
        out += _counter(occ, min(reps))
    return out


def _peta_baris(t: LajurType, s: Section, per_table: int = 10) -> list[Any]:
    units = t.units
    cycle = max(u.unit_rows for u in units)
    n_rows = min(s.rows, cycle, 120)
    out: list[Any] = [P(
        "Isi sel = nomor pola lidi jalur itu (- = jalur ditenun polos pada baris ini). Angka kecil di bawah kode jalur = "
        "panjang unit; setelah unit selesai, jalur itu kembali ke pola 1.", S_SMALL), Spacer(1, 4)]
    for k in range(0, len(units), per_table):
        group = units[k:k + per_table]
        hdr = [P("Baris", S_HEAD)] + [P(f"{u.code}<br/><font size='6.5'>{u.unit_rows} baris</font>", S_HEAD) for u in group] + [P("Selesai", S_HEAD)]
        rows = [hdr]
        for r in range(n_rows):
            cells = []
            for u in group:
                nm = u.row_lidi[r % u.unit_rows]
                cells.append(P(nm.split("-")[-1] if nm != "-" else "·", S_TINY))
            rows.append([P(f"<b>{r + 1}</b>", S_TINY)] + cells + [CheckBox(2.6 * mm)])
        w = (CONTENT_W - 32 * mm) / len(group)
        tb = grid_table(rows, [16 * mm] + [w] * len(group) + [16 * mm])
        tb.setStyle(TableStyle([("TOPPADDING", (0, 1), (-1, -1), 0.6), ("BOTTOMPADDING", (0, 1), (-1, -1), 0.6),
                                ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
        out += [tb, Spacer(1, 6)]
    if s.rows > n_rows:
        out.append(P(f"Tabel menampilkan baris 1–{n_rows}. Lanjutkan setiap jalur menurut panjang unitnya sampai "
                     f"{fmt(s.rows)} baris.", S_SMALL))
    return out


def _section_meta(g: WeaverGuide, s: Section) -> tuple[str, str, str]:
    if s.kind == "ujung":
        return "—", "—", "—"
    if s.kind == "polos":
        return "Tenun polos", g.color_label(s.color_index), "Tidak ada"
    if s.kind == "garis":
        return "Tenun polos (garis warna)", g.color_label(s.color_index), "Tidak ada"
    t = g.lajur_types[s.lajur_letter]
    sk = g.color_label(t.sungkit_colors[0]) if t.sungkit_colors else "-"
    tech = "Sungkit per jalur" if t.mode == "jalur" else f"Sungkit {t.total_lidi} lidi"
    return tech, f"{sk} (motif) + {g.color_label(t.dasar_color)} (dasar)", f"{t.total_lidi} pola (lajur {t.letter})"


def _section_length(g: WeaverGuide, s: Section) -> float:
    return g.params.ujung_cm if s.kind == "ujung" else s.rows / g.params.kerapatan_pakan


def _urutan(g: WeaverGuide) -> list[Any]:
    rows = [[P(h, S_HEAD) for h in ["Kode", "Bagian", "Teknik", "Panjang", "Baris", "Keterangan", "Selesai"]]]
    for s in g.sections:
        tech, _, _ = _section_meta(g, s)
        note = "Tidak ditenun" if s.kind == "ujung" else (f"Lihat bab lajur {s.lajur_letter}" if s.kind == "lajur" else "")
        if s.reverse:
            note = f"Cerminan lajur {s.lajur_letter}: baris dibaca dari bawah ke atas"
        rows.append([P(f"<b>{s.code}</b>", S_CELL_B), P(s.title), P(tech), P(f"{fmt(_section_length(g, s), 1)} cm"),
                     P("—" if s.kind == "ujung" else fmt(s.rows)), P(note), CheckBox()])
    rows.append([P("<b>Total</b>"), "", "", P(f"<b>{fmt(g.length_cm, 1)} cm</b>"), P(f"<b>{fmt(g.grid.shape[0])}</b>"), "", ""])
    t = grid_table(rows, [14 * mm, 28 * mm, 38 * mm, 20 * mm, 16 * mm, CONTENT_W - 131 * mm, 15 * mm])
    t.setStyle(TableStyle([("SPAN", (0, -1), (2, -1)), ("BACKGROUND", (0, -1), (-1, -1), HEAD_BG)]))
    return page_title("Urutan menenun seluruh kain", "Dari ujung awal ke ujung akhir") + [
        heading("Urutan bagian", "gambar", "kira"), Spacer(1, 4), t,
        P("Panjang dalam cm dihitung dari kerapatan pakan. Yang pasti adalah jumlah barisnya.", S_SMALL), Spacer(1, 10),
        heading("Ujung kain", "kira", "isi"), Spacer(1, 4),
        box([P(f"Sisakan ± {fmt(g.params.ujung_cm)} cm lungsi tanpa tenunan di kedua ujung untuk sirat atau rambu. "
               "Teknik sirat tidak terlihat pada gambar desain."), Spacer(1, 6),
             Table([[P("Teknik ujung yang dipakai:"), Blank(90 * mm)]], colWidths=[42 * mm, 95 * mm],
                   style=[("LEFTPADDING", (0, 0), (-1, -1), 0)])])]


def _cards(g: WeaverGuide) -> list[Any]:
    out = page_title("Panduan per bagian kain", "Kerjakan berurutan dari U1 sampai U2 dan centang setiap bagian yang selesai")
    pos = 0.0
    for i, s in enumerate(g.sections):
        length = _section_length(g, s)
        tech, pakan, lidi = _section_meta(g, s)
        nxt = g.sections[i + 1] if i + 1 < len(g.sections) else None
        if s.kind == "ujung":
            prep = [f"Sisakan lungsi tanpa tenunan sepanjang ± {fmt(length)} cm.",
                    "Ikat sementara lungsi per kelompok ± 12 helai agar tidak terurai."]
            work = ["Jangan masukkan pakan pada bagian ini.",
                    "Setelah kain dilepas dari alat, pilin atau buat sirat sesuai kebiasaan setempat."]
            check = f"Sisa lungsi ± {fmt(length)} cm dan ikatan rapi."
        elif s.kind in ("polos", "garis"):
            prep = [f"Siapkan hasoli pakan {pakan}."]
            work = [f"Tenun polos dengan pakan {pakan}.", f"Ulangi sampai {fmt(s.rows)} baris (± {fmt(length, 1)} cm)."]
            check = f"Panjang ± {fmt(length, 1)} cm; tepi lurus dan tidak menyempit."
        else:
            t = g.lajur_types[s.lajur_letter]
            if t.mode == "jalur":
                prep = [f"Buka bab Lajur {t.letter}: peta jalur, grafik tiap jalur, dan peta baris.",
                        f"Siapkan hasoli motif dan hasoli dasar: {pakan}.",
                        "Tandai helai awal setiap jalur dengan benang penanda."]
                work = ["Kerjakan per baris: pakan dasar, lalu sungkit setiap jalur sesuai peta baris.",
                        f"Lanjutkan sampai {fmt(s.rows)} baris."]
            else:
                u = t.units[0]
                reps = s.rows // max(1, u.unit_rows)
                prep = [f"Tanam {t.total_lidi} lidi sesuai tabel Lajur {t.letter} (lidi pertama paling dekat ke sisir).",
                        f"Siapkan hasoli motif dan hasoli dasar: {pakan}."]
                work = [f"Kerjakan baris 1–{u.unit_rows} sesuai tabel tenun per baris Lajur {t.letter}."
                        if not s.reverse else
                        f"Bagian ini cerminan Lajur {t.letter}: kerjakan tabel tenun per baris <b>dari baris terakhir "
                        f"ke baris 1</b> ({u.unit_rows} {ARROW} 1)."]
                if reps > 1:
                    work.append(f"Ulangi unit {u.unit_rows} baris sebanyak {reps} kali ({fmt(s.rows)} baris). Centang penghitung ulangan.")
            check = f"Motif lajur {t.letter} utuh dan lurus; panjang ± {fmt(length, 1)} cm. Cabut lidi setelah selesai."
        span = f"{fmt(pos, 1)}–{fmt(pos + length, 1)} cm dari ujung awal · {fmt(length, 1)} cm" + (
            "" if s.kind == "ujung" else f" · {fmt(s.rows)} baris")
        pos += length
        if s.kind in ("polos", "garis"):
            line = Table([[P(f"<b>&nbsp;{s.code}&nbsp;</b>", _style("code2", 9, True, colors.white, backColor=MUTED)),
                           P(f"<b>{s.title}</b> · tenun polos pakan {pakan}, <b>{fmt(s.rows)} baris</b> "
                             f"<font color='#6B7280' size='7.5'>({span})</font>", S_CELL), CheckBox()]],
                         colWidths=[13 * mm, CONTENT_W - 31 * mm, 8 * mm])
            line.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                                      ("LEFTPADDING", (0, 0), (-1, -1), 4), ("BACKGROUND", (0, 0), (-1, -1), SOFT_BG)]))
            out += [line, Spacer(1, 4)]
            continue
        head = Table([[P(f"<b>&nbsp;{s.code}&nbsp;</b>", _style("code", 10, True, colors.white, backColor=BLUE)),
                       P(f"<b>{s.title}</b>&nbsp;&nbsp;<font color='#6B7280' size='8'>{span}</font>", S_BODY), CheckBox()]],
                     colWidths=[13 * mm, CONTENT_W - 31 * mm, 8 * mm])
        head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        info = grid_table([[P("Teknik", S_SMALL), P(tech), P("Pakan", S_SMALL), P(pakan), P("Lidi", S_SMALL), P(lidi)]],
                          [13 * mm, 36 * mm, 12 * mm, 60 * mm, 10 * mm, CONTENT_W - 147 * mm], header=False)
        lists = Table([[[P("<b>Persiapan</b>", S_CELL)] + steps(prep, S_CELL),
                        [P("<b>Langkah</b>", S_CELL)] + steps(work, S_CELL)]],
                      colWidths=[(CONTENT_W - 16 * mm) / 2] * 2)
        lists.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        nxt_txt = f"{nxt.code} · {nxt.title}" if nxt else "Kain selesai: lepas dari alat, kerjakan ujung U1 dan U2"
        chk = Table([[P(f"<b>Periksa:</b> {check} {ARROW} <b>Lanjut ke:</b> {nxt_txt}", S_CELL)]], colWidths=[CONTENT_W - 16 * mm])
        chk.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), OK_BG), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#BBF7D0"))]))
        card = Table([[[head, Spacer(1, 3), info, Spacer(1, 4), lists, Spacer(1, 3), chk]]], colWidths=[CONTENT_W])
        card.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("LINEBEFORE", (0, 0), (0, -1), 3, BLUE),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                                  ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        out += [KeepTogether(card), Spacer(1, 6)]
    return out


def _catatan(g: WeaverGuide, claims: list[dict[str, Any]]) -> list[Any]:
    out = page_title("Catatan budaya dan koreksi", "Catatan budaya hanya yang sudah bersumber")
    rows = [[P(h, S_HEAD) for h in ["Catatan", "Sumber"]]]
    for c in claims[:12]:
        src = c.get("source_title") or "-"
        if c.get("page_or_line"):
            src += f", {c['page_or_line']}"
        rows.append([P(c.get("statement", "")), P(src)])
    if len(rows) == 1:
        rows.append([P(f"Belum ada catatan budaya yang bersumber untuk ulos {g.profile.ulos_type}."), P("-")])
    out += [heading("Catatan budaya", "budaya"), Spacer(1, 4), grid_table(rows, [CONTENT_W - 55 * mm, 55 * mm]), Spacer(1, 10)]

    corr = [[P(h, S_HEAD) for h in ["Halaman / bagian", "Koreksi", "Nama / tanggal"]]] + [["", "", ""] for _ in range(6)]
    ct = Table(corr, colWidths=[34 * mm, CONTENT_W - 79 * mm, 45 * mm], rowHeights=[None] + [13 * mm] * 6)
    ct.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, LINE), ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG)]))
    out += [heading("Koreksi penenun", "isi"), Spacer(1, 4), ct,
            P("Koreksi dari penenun dimasukkan kembali ke sistem sebagai catatan tambahan, tanpa menimpa hasil pembacaan gambar.", S_SMALL)]
    return out


def _lampiran(g: WeaverGuide) -> list[Any]:
    prof = g.profile
    gr = prof.grid_reference
    trace = [[P(h, S_HEAD) for h in ["Bagian lembar", "Asal data"]],
             [P("Ringkasan, warna benang"), P(f"{prof.profile_id} · fitur C1–C4 · {prof.extraction_method}")],
             [P("Mangani, urutan bagian"), P(f"grid digital {Path(gr.artifact_path).name} · {gr.detection_method} · {gr.cols} × {gr.rows} sel")],
             [P("Lajur, jalur, lidi"), P("pola baris unik per unit dari grid digital; warna dasar = warna terbanyak per helai lungsi")],
             [P("Catatan budaya"), P(f"klaim berstatus Bersumber/Terkonfirmasi · ulos {prof.ulos_type}")],
             [P("Nilai perkiraan"), P(f"kerapatan lungsi {fmt(g.params.kerapatan_lungsi, 1)} helai/cm, pakan {fmt(g.params.kerapatan_pakan, 1)} "
                                      f"baris/cm, ujung {fmt(g.params.ujung_cm)} cm, lebih ikatan {fmt(g.params.lebih_ikatan_cm)} cm")],
             [P("Status teknis"), P(f"grid: {gr.recoverability_status} · lidi: {g.lidi_status} · kerapatan: not_recoverable · {gr.status_reason}")],
             [P("Orientasi"), P("grid diputar 90° agar panjang kain dari atas ke bawah" if g.transposed else "sesuai gambar asli")]]
    return page_title("Lampiran untuk peneliti", "Jejak data dan status teknis") + [
        grid_table(trace, [42 * mm, CONTENT_W - 42 * mm]), Spacer(1, 6),
        P("Pasti = exact, Perkiraan = approximate, Tidak terbaca = not_recoverable.", S_SMALL)]


# --- document -------------------------------------------------------------------------------

def render_pdf(g: WeaverGuide, claims: list[dict[str, Any]], out_path: Path) -> Path:
    created = utc_now_iso()[:10]
    occ = {t.letter: [s for s in g.sections if s.lajur_letter == t.letter] for t in g.lajur_types.values()}
    toc = ["Istilah dan cara membaca", "Persiapan: ukuran, alat, dan bahan", "Cara kerja dasar", "Mangani untuk desain ini"]
    for t in g.lajur_types.values():
        toc.append(f"Lajur {t.letter}: " + (f"{len(t.units)} jalur motif" if t.mode == "jalur" else f"tanam {t.total_lidi} lidi dan tenun per baris"))
    toc += [f"Urutan menenun dan panduan per bagian U1 {ARROW} U2", "Catatan budaya dan koreksi penenun"]

    story: list[Any] = []
    story += _cover(g, toc)
    story += [PageBreak()] + _istilah()
    story += [PageBreak()] + _persiapan(g)
    story += [PageBreak()] + _cara_kerja()
    story += [PageBreak()] + _mangani(g)
    for n, t in enumerate(g.lajur_types.values(), start=4):
        body = _lajur_jalur(g, t, n, occ[t.letter]) if t.mode == "jalur" else _lajur_lebar(g, t, n, occ[t.letter])
        story += [CondPageBreak(CONTENT_H * 0.55)] + body
    story += [PageBreak()] + _urutan(g)
    story += [PageBreak()] + _cards(g)
    story += [PageBreak()] + _catatan(g, claims)
    story += [PageBreak()] + _lampiran(g)

    def on_page(canv, doc) -> None:
        canv.saveState()
        canv.setFont(FONT, 7)
        canv.setFillColor(MUTED)
        canv.drawString(MARGIN, 9 * mm, f"Lembar Panduan Kerja Penenun · {g.profile.design_id} · dibuat {created}")
        canv.drawRightString(PAGE_W - MARGIN, 9 * mm, f"hlm. {doc.page}")
        canv.restoreState()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=14 * mm, bottomMargin=16 * mm,
                            title=f"Lembar Panduan Kerja Penenun {g.profile.design_id}", author="TA06")
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return out_path
