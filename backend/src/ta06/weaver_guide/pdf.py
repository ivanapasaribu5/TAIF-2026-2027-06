"""ReportLab renderer for the Lembar Panduan Kerja Penenun."""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any

import numpy as np
import reportlab
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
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
from ta06.weaver_guide.analysis import LajurType, Section, WeaverGuide

BLUE = colors.HexColor("#0B30A0")
INK = colors.HexColor("#1F2937")
MUTED = colors.HexColor("#6B7280")
LINE = colors.HexColor("#CBD5E1")
HEAD_BG = colors.HexColor("#E8EEFB")
SOFT_BG = colors.HexColor("#F8FAFC")
OK_BG = colors.HexColor("#ECFDF3")

CHIP = {
    "Otomatis": ("#0B30A0", "#EEF2FF"),
    "Knowledge Graph": ("#7C3AED", "#F5F3FF"),
    "Asumsi": ("#B45309", "#FEF3C7"),
    "Diisi penenun": ("#374151", "#FFFFFF"),
}
STATUS = {
    "exact": ("#166534", "#DCFCE7"),
    "approximate": ("#92400E", "#FEF3C7"),
    "not_recoverable": ("#991B1B", "#FEE2E2"),
}

PAGE_W, PAGE_H = A4
MARGIN = 16 * mm
CONTENT_W = PAGE_W - 2 * MARGIN


# --- fonts ----------------------------------------------------------------------------------

def _register_fonts() -> tuple[str, str, bool]:
    """register a TTF that covers →, ■, □; fall back to bundled Vera (ASCII substitutes)."""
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
                return "GuideSans", "GuideSans-Bold", True
            except Exception:
                continue
    vera = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
    pdfmetrics.registerFont(TTFont("GuideSans", os.path.join(vera, "Vera.ttf")))
    pdfmetrics.registerFont(TTFont("GuideSans-Bold", os.path.join(vera, "VeraBd.ttf")))
    return "GuideSans", "GuideSans-Bold", False


FONT, FONT_B, RICH_GLYPHS = _register_fonts()
ARROW = "→" if RICH_GLYPHS else "->"


def _pil_font(size: int) -> ImageFont.ImageFont:
    for p in ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              os.path.join(os.path.dirname(reportlab.__file__), "fonts", "Vera.ttf")]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


# --- styles & small building blocks -------------------------------------------------------

def _style(name: str, size: float = 9, bold: bool = False, color=INK, leading: float | None = None, **kw) -> ParagraphStyle:
    kw.setdefault("alignment", TA_LEFT)
    return ParagraphStyle(name, fontName=FONT_B if bold else FONT, fontSize=size,
                          leading=leading or size * 1.35, textColor=color, **kw)


S_TITLE = _style("t", 17, True, BLUE)
S_SUB = _style("s", 9, color=MUTED)
S_H2 = _style("h2", 12, True, BLUE)
S_BODY = _style("b", 9)
S_SMALL = _style("sm", 7.5, color=MUTED)
S_CELL = _style("c", 8, leading=10.5)
S_CELL_B = _style("cb", 8, True, BLUE, leading=10.5)
S_HEAD = _style("hd", 8, True, BLUE, leading=10.5)


def chip(label: str) -> str:
    fg, bg = CHIP.get(label, ("#374151", "#F3F4F6"))
    return f'<font name="{FONT_B}" size="7" color="{fg}" backColor="{bg}">&nbsp;{label}&nbsp;</font>'


def status_chip(status: str) -> str:
    fg, bg = STATUS.get(status, ("#374151", "#F3F4F6"))
    return f'<font name="{FONT_B}" size="7.5" color="{fg}" backColor="{bg}">&nbsp;{status}&nbsp;</font>'


def P(text: str, style: ParagraphStyle = S_CELL) -> Paragraph:
    return Paragraph(text, style)


class CheckBox(Flowable):
    def __init__(self, size: float = 3.2 * mm):
        super().__init__()
        self.size = size
        self.width = self.height = size

    def draw(self) -> None:
        self.canv.setStrokeColor(INK)
        self.canv.setLineWidth(0.6)
        self.canv.rect(0, 0, self.size, self.size, stroke=1, fill=0)


class Blank(Flowable):
    """dotted line for the weaver to write on."""

    def __init__(self, width: float = 25 * mm):
        super().__init__()
        self.width, self.height = width, 4 * mm

    def draw(self) -> None:
        self.canv.setStrokeColor(MUTED)
        self.canv.setDash(1.5, 1.5)
        self.canv.line(0, 1, self.width, 1)


class PatternBar(Flowable):
    """one lidi: filled = angkat (disungkit), empty = tinggal."""

    def __init__(self, bits: str, max_width: float):
        super().__init__()
        self.bits = bits
        self.cell = min(2.6 * mm, max_width / max(1, len(bits)))
        self.width = self.cell * len(bits)
        self.height = min(2.6 * mm, max(self.cell, 2.2 * mm))

    def draw(self) -> None:
        c = self.canv
        h = self.height
        c.setLineWidth(0.25)
        if self.cell > 1.2 * mm:
            for i, b in enumerate(self.bits):
                c.setFillColor(INK if b == "1" else colors.white)
                c.setStrokeColor(MUTED)
                c.rect(i * self.cell, 0, self.cell, h, stroke=1, fill=1)
            return
        # narrow cells: draw lifted runs as solid blocks inside one outline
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


def heading(title: str, *chips: str, right_status: str | None = None) -> Table:
    right = " ".join(chip(c) for c in chips)
    if right_status:
        right = (right + "&nbsp;&nbsp;" if right else "") + status_chip(right_status)
    t = Table([[P(title, S_H2), P(right, _style("r", 8, alignment=2))]], colWidths=[CONTENT_W * 0.6, CONTENT_W * 0.4])
    t.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, BLUE),
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def grid_table(data: list[list[Any]], widths: list[float], header: bool = True, zebra: bool = False) -> Table:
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
        style += [("BACKGROUND", (0, 0), (-1, 0), HEAD_BG)]
    t.setStyle(TableStyle(style))
    return t


def note_box(flowables: list[Any], bg=SOFT_BG) -> Table:
    t = Table([[flowables]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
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


def fmt(n: float, dec: int = 0) -> str:
    s = f"{n:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


# --- images --------------------------------------------------------------------------------

def _png(img: Image.Image) -> io.BytesIO:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def layout_figure(g: WeaverGuide, max_w: float, max_h: float) -> RLImage:
    """whole textile from U1 to U2 with section labels on the right."""
    rows, cols = g.grid.shape
    lut = np.zeros((max(g.palette) + 1, 3), dtype=np.uint8)
    for idx, p in g.palette.items():
        lut[idx] = p["rgb"]
    body = Image.fromarray(lut[g.grid])
    fringe = max(6, int(rows * g.params.ujung_cm * g.params.kerapatan_pakan / max(1, rows) / 4))
    scale = 3
    target_w = int(max_w / mm * 9)  # ~9 px per mm
    label_w = 70
    fab_w = max(60, target_w - label_w)
    fab_h = int(fab_w * rows / cols)
    max_px_h = int(max_h / mm * 9)
    if fab_h + 2 * fringe * scale > max_px_h:
        fab_h = max_px_h - 2 * fringe * scale
        fab_w = int(fab_h * cols / rows)
    body = body.resize((max(1, fab_w), max(1, fab_h)), Image.NEAREST)
    fr = fringe * scale
    canvas = Image.new("RGB", (fab_w + label_w, fab_h + 2 * fr), "white")
    d = ImageDraw.Draw(canvas)
    for y0 in (0, fr + fab_h):
        d.rectangle([0, y0, fab_w - 1, y0 + fr - 1], fill=(235, 238, 242))
        for x in range(0, fab_w, 5):
            d.line([(x, y0), (x, y0 + fr - 1)], fill=(150, 156, 165))
    canvas.paste(body, (0, fr))
    font = _pil_font(18)
    last_y = -100
    for s in g.sections:
        if s.kind == "ujung":
            y = fr // 2 if s.code == "U1" else fr + fab_h + fr // 2
        else:
            y = fr + int((s.row_start + s.rows / 2) / rows * fab_h)
            d.line([(fab_w, fr + int(s.row_start / rows * fab_h)), (fab_w + 8, fr + int(s.row_start / rows * fab_h))], fill=(80, 80, 80), width=2)
        if y - last_y < 20 and s.kind != "ujung":
            continue
        d.text((fab_w + 12, y - 10), s.code, fill=(30, 41, 59), font=font)
        last_y = y
    w_pt = canvas.width / 9 * mm
    h_pt = canvas.height / 9 * mm
    return RLImage(_png(canvas), width=w_pt, height=h_pt)


def unit_figure(g: WeaverGuide, t: LajurType, max_w: float) -> RLImage | None:
    grid = np.array(t.unit_grid)
    if grid.size == 0:
        return None
    rows, cols = grid.shape
    shown_rows = min(rows, 64)
    cell = int(max(4, min(22, (max_w / mm * 8 - 120) / cols)))
    label_w = 120 if cell >= 10 else 0
    top = 22 if cell >= 10 else 0
    img = Image.new("RGB", (cols * cell + label_w + 1, shown_rows * cell + top + 1), "white")
    d = ImageDraw.Draw(img)
    font = _pil_font(max(10, min(16, cell - 2)))
    for r in range(shown_rows):
        for c in range(cols):
            rgb = g.palette[int(grid[r, c])]["rgb"]
            x0, y0 = c * cell, top + r * cell
            d.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], fill=tuple(rgb))
        if label_w:
            d.text((cols * cell + 6, top + r * cell + (cell - 14) // 2), f"B{r + 1} · {t.row_lidi[r]}", fill=(30, 41, 59), font=font)
    if cell >= 6:
        for r in range(shown_rows + 1):
            d.line([(0, top + r * cell), (cols * cell, top + r * cell)], fill=(120, 120, 120))
        for c in range(cols + 1):
            d.line([(c * cell, top), (c * cell, top + shown_rows * cell)], fill=(120, 120, 120))
    if top:
        for c in range(0, cols, 4):
            d.text((c * cell + 1, 2), str(c + 1), fill=(100, 110, 120), font=_pil_font(12))
    w_pt = min(max_w, img.width / 8 * mm)
    return RLImage(_png(img), width=w_pt, height=img.height * w_pt / img.width)


# --- pages ----------------------------------------------------------------------------------

def _cover(g: WeaverGuide, toc: list[tuple[str, str]], created: str) -> list[Any]:
    prof = g.profile
    meta = prof.image_metadata
    lajur_letters = [s.lajur_letter for s in g.sections if s.kind == "lajur"]
    lidi_txt = ", ".join(f"{t.letter}: {t.total_lidi}" for t in g.lajur_types.values()) or "-"
    summary = [
        [P("ID desain"), P(prof.design_id)],
        [P("Jenis ulos"), P(f"{prof.ulos_type} (dipilih pengguna)")],
        [P("Berkas sumber"), P(f"{meta.filename} · {meta.format} {meta.mode} · {meta.width} × {meta.height} px")],
        [P("Teknik utama"), P("Tenun dasar polos + sungkit dengan lidi" if g.lajur_types else "Tenun dasar polos")],
        [P("Ukuran jadi"), P(f"± {fmt(g.length_cm)} × {fmt(g.width_cm)} cm {chip('Asumsi')}")],
        [P("Grid"), P(f"{g.grid.shape[1]} helai × {g.grid.shape[0]} baris")],
        [P("Jumlah lajur motif"), P(f"{len(lajur_letters)} lajur ({', '.join(lajur_letters) or '-'})")],
        [P("Jumlah lidi"), P(f"{g.total_lidi} lidi (per jenis lajur {lidi_txt})")],
        [P("Status grid"), P(status_chip(g.grid_status))],
        [P("Status lidi"), P(status_chip(g.lidi_status))],
        [P("Kerapatan benang"), P(f"{status_chip('not_recoverable')} diisi penenun (hlm. Persiapan)")],
        [P("Dibuat"), P(f"{created} · {prof.profile_id} v{prof.version}")],
    ]
    left = grid_table(summary, [30 * mm, 55 * mm], header=False)
    left.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), SOFT_BG)]))

    how = [
        P("<b>Label sumber di setiap bagian</b>"),
        P(f"{chip('Otomatis')} dihitung dari gambar desain"),
        P(f"{chip('Knowledge Graph')} diambil dari korpus budaya"),
        P(f"{chip('Asumsi')} nilai bawaan, mohon diperiksa"),
        P(f"{chip('Diisi penenun')} kolom kosong untuk penenun"),
        Spacer(1, 4),
        P("<b>Status hasil</b>"),
        P(f"{status_chip('exact')} pasti sesuai gambar"),
        P(f"{status_chip('approximate')} perkiraan, periksa sebelum menenun"),
        P(f"{status_chip('not_recoverable')} tidak dapat dibaca dari gambar"),
        Spacer(1, 4),
        P("<b>Notasi hitungan</b>"),
        P("\"2 tinggal 3\" = angkat 2 helai lungsi, lewati 3 helai. \"(…) ×4\" = ulangi isi kurung 4 kali."),
        P("Kotak hitam = angkat (disungkit) · kotak putih = tinggal. Hitungan dimulai dari helai pertama di kiri."),
    ]
    right = Table([[how]], colWidths=[CONTENT_W - 90 * mm])
    right.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT_BG), ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                               ("LEFTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 6)]))

    top = Table([[heading_small("Ringkasan desain", "Otomatis", 85 * mm), heading_small("Cara membaca lembar ini", None, CONTENT_W - 90 * mm)],
                 [left, right]], colWidths=[90 * mm, CONTENT_W - 90 * mm])
    top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                             ("RIGHTPADDING", (0, 0), (0, -1), 5 * mm)]))

    toc_rows = [[P("No", S_HEAD), P("Tahap", S_HEAD), P("Selesai", S_HEAD)]]
    for i, (title, _) in enumerate(toc, start=1):
        toc_rows.append([P(str(i)), P(title), CheckBox()])
    toc_t = grid_table(toc_rows, [12 * mm, CONTENT_W - 32 * mm, 20 * mm])
    toc_t.setStyle(TableStyle([("ALIGN", (2, 1), (2, -1), "CENTER")]))

    return [
        Table([[P("LEMBAR PANDUAN KERJA PENENUN", S_TITLE), P(chip("DRAF · PERIKSA PENENUN").replace("&nbsp;DRAF", "&nbsp;DRAF"), _style("dr", 8, alignment=2))]],
              colWidths=[CONTENT_W * 0.7, CONTENT_W * 0.3], style=[("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]),
        P("Draf otomatis dari sistem ekstraksi fitur dan knowledge graph · harus dikonfirmasi penenun", S_SUB),
        HRule(),
        Spacer(1, 6),
        top,
        Spacer(1, 10),
        heading("Daftar isi pekerjaan"),
        Spacer(1, 4),
        toc_t,
    ]


def heading_small(title: str, chip_label: str | None, width: float) -> Table:
    t = Table([[P(title, S_H2), P(chip(chip_label) if chip_label else "", _style("r2", 8, alignment=2))]],
              colWidths=[width * 0.7, width * 0.3])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 1.2, BLUE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                           ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    return t


class HRule(Flowable):
    def __init__(self, width: float = CONTENT_W, thickness: float = 2):
        super().__init__()
        self.width, self.height, self.t = width, thickness + 2, thickness

    def draw(self) -> None:
        self.canv.setStrokeColor(BLUE)
        self.canv.setLineWidth(self.t)
        self.canv.line(0, 1, self.width, 1)


def page_title(title: str, subtitle: str) -> list[Any]:
    return [P(title, S_TITLE), P(subtitle, S_SUB), HRule(), Spacer(1, 8)]


def _persiapan(g: WeaverGuide) -> list[Any]:
    prm = g.params
    sizes = [
        [P("Ukuran", S_HEAD), P("Nilai bawaan", S_HEAD), P("Nilai penenun", S_HEAD), P("Keterangan", S_HEAD)],
        [P("Kerapatan lungsi"), P(f"{fmt(prm.kerapatan_lungsi, 1)} helai/cm"), Blank(), P("Menentukan lebar kain dan jumlah helai")],
        [P("Kerapatan pakan"), P(f"{fmt(prm.kerapatan_pakan, 1)} baris/cm"), Blank(), P("Menentukan panjang setiap bagian")],
        [P("Lebar kain jadi"), P(f"{fmt(g.width_cm, 1)} cm"), Blank(), P(f"{g.grid.shape[1]} helai ÷ kerapatan lungsi")],
        [P("Panjang kain jadi"), P(f"{fmt(g.length_cm, 1)} cm"), Blank(), P(f"{g.grid.shape[0]} baris ÷ kerapatan pakan + 2 ujung")],
        [P("Panjang ujung (sirat/rambu)"), P(f"{fmt(prm.ujung_cm)} cm"), Blank(), P("Tidak ditenun, di kedua ujung")],
        [P("Lebih panjang lungsi untuk ikatan"), P(f"{fmt(prm.lebih_ikatan_cm)} cm"), Blank(), P("Untuk ikatan di alat")],
    ]
    pakan_colors = [y for y in g.yarns if y.weft_rows]
    tools = [
        [P("Alat", S_HEAD), P("Jumlah", S_HEAD), P("Fungsi pada desain ini", S_HEAD), P("Siap", S_HEAD)],
        [P("Alat tenun gedogan (pamunggungan)"), P("1"), P("Tenun dasar polos"), CheckBox()],
        [P("Hasoli (gulungan pakan)"), P(str(len(pakan_colors))),
         P(", ".join(f"{y.code} ({y.name.lower()})" for y in pakan_colors) or "-"), CheckBox()],
        [P("Turak / sisir"), P("1"), P(f"Lebar ± {fmt(g.width_cm, 1)} cm, {fmt(g.grid.shape[1])} lungsi"), CheckBox()],
        [P("Balobas (pemukul pakan)"), P("1"), P("Merapatkan setiap baris"), CheckBox()],
    ]
    if g.lajur_types:
        tools.append([P("Lidi motif"), P(str(g.total_lidi)),
                      P(", ".join(f"{t.total_lidi} untuk lajur {t.letter}" for t in g.lajur_types.values()) + "; panjang ≥ lebar kain"),
                      CheckBox()])

    yarn_rows = [[P(h, S_HEAD) for h in ["Kode", "Warna", "Dipakai untuk", "Lungsi (helai)", "Total benang lungsi", "Baris pakan"]]]
    for y in g.yarns:
        yarn_rows.append([
            P(f"<b>{y.code}</b>"),
            swatch(y.hex, f"{y.name} {y.hex}"),
            P(", ".join(y.uses)),
            P(fmt(y.warp_threads) if y.warp_threads else "—"),
            P(f"± {fmt(y.warp_length_m)} m" if y.warp_threads else "—"),
            P(fmt(y.weft_rows) if y.weft_rows else "—"),
        ])

    out = page_title("1. Persiapan", "Ukuran, kerapatan, alat, dan bahan")
    out += [heading("Ukuran dan kerapatan", "Asumsi", "Diisi penenun"), Spacer(1, 4),
            grid_table(sizes, [48 * mm, 30 * mm, 32 * mm, CONTENT_W - 110 * mm]),
            P("Kerapatan benang tidak dapat dibaca dari gambar desain. Satu kotak grid dianggap satu helai lungsi dan satu "
              "baris pakan. Bila nilai penenun berbeda, unduh ulang lembar ini dengan nilai penenun agar ukuran dan jumlah "
              "baris dihitung ulang.", S_SMALL),
            Spacer(1, 10), heading("Alat", "Otomatis"), Spacer(1, 4),
            grid_table(tools, [55 * mm, 16 * mm, CONTENT_W - 86 * mm, 15 * mm]),
            Spacer(1, 10), heading("Bahan benang (perkiraan)", "Otomatis", "Asumsi"), Spacer(1, 4),
            grid_table(yarn_rows, [13 * mm, 45 * mm, CONTENT_W - 133 * mm, 23 * mm, 27 * mm, 25 * mm]),
            P("Panjang lungsi = jumlah helai × (panjang kain + lebih ikatan). Nama dan kode warna adalah warna digital pada "
              "gambar; padanan benang dipilih penenun.", S_SMALL)]
    return out


def _mangani(g: WeaverGuide) -> list[Any]:
    rows = [[P(h, S_HEAD) for h in ["No", "Bagian", "Warna", "Lebar", "Helai", "Selesai"]]]
    for s in g.stripes:
        y = g.yarn_code.get(s.color_index, "?")
        rows.append([P(str(s.order)), P(s.part), swatch(g.palette[s.color_index]["hex"], y),
                     P(f"{fmt(s.width_cm, 1)} cm"), P(fmt(s.threads)), CheckBox()])
    rows.append([P("<b>Total</b>"), "", "", P(f"<b>{fmt(g.width_cm, 1)} cm</b>"), P(f"<b>{fmt(g.grid.shape[1])}</b>"), ""])
    left_w = 100 * mm
    table = grid_table(rows, [9 * mm, 27 * mm, 18 * mm, 17 * mm, 15 * mm, 14 * mm])
    table.setStyle(TableStyle([("SPAN", (0, -1), (2, -1)), ("BACKGROUND", (0, -1), (-1, -1), HEAD_BG)]))
    left = [heading_small("Susunan lungsi", "Otomatis", left_w - 4 * mm), Spacer(1, 4), table,
            P("Susun dari tepi kiri ke kanan. Warna tiap helai lungsi adalah warna terbanyak pada kolom grid tersebut. "
              f"Status {status_chip(g.grid_status)}.", S_SMALL), Spacer(1, 6),
            note_box([P(f"<b>Pemeriksaan:</b> setelah mangani, hitung ulang helai setiap bagian. Totalnya harus "
                        f"{fmt(g.grid.shape[1])} helai agar motif tidak bergeser.")])]
    fig = layout_figure(g, CONTENT_W - left_w - 4 * mm, 200 * mm)
    right = [fig, P("Gambar 1. Tata letak kain dari ujung ke ujung (U = ujung, P = badan polos, G = garis pakan, "
                    "huruf lain = lajur motif)", S_SMALL)]
    body = Table([[left, right]], colWidths=[left_w, CONTENT_W - left_w])
    body.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("RIGHTPADDING", (0, 0), (0, -1), 4 * mm)]))
    # note_box is full width; shrink it inside the left column
    left[-1]._argW = [left_w - 4 * mm]
    return page_title("2. Mangani (menyusun lungsi)", "Susun lungsi dari tepi kiri ke kanan") + [body]


def _lajur_pages(g: WeaverGuide, t: LajurType, number: int) -> list[Any]:
    occ = [s for s in g.sections if s.lajur_letter == t.letter]
    sungkit = ", ".join(g.color_label(c) for c in t.sungkit_colors[:1]) or "-"
    others = [g.color_label(c) for c in t.sungkit_colors[1:]]
    dasar = g.color_label(t.dasar_color)
    rep_txt = f"diulang {t.repeats} kali" + (f" + {t.remainder_rows} baris" if t.remainder_rows else "")
    out = page_title(
        f"{number}. Lajur {t.letter}",
        f"{t.total_lidi} lidi · unit {t.unit_cols} helai × {t.unit_rows} baris · {rep_txt} · muncul {len(occ)} kali "
        f"({', '.join(s.code for s in occ)})",
    )
    fig = unit_figure(g, t, CONTENT_W)
    out += [heading("Grid unit motif", "Otomatis"), Spacer(1, 4)]
    if fig:
        out.append(fig)
    note = "Warna motif = benang disungkit; warna dasar = ditinggal. B = baris pakan, L = lidi, - = pakan dasar saja."
    if len(t.unit_grid[0]) < t.unit_cols:
        c0 = t.view_col_start
        note += f" Gambar menampilkan helai {c0 + 1}–{c0 + len(t.unit_grid[0])} dari {t.unit_cols} helai (bagian dengan motif terbanyak)."
    if t.unit_rows > 64:
        note += f" Gambar menampilkan 64 dari {t.unit_rows} baris pertama."
    out += [P(note, S_SMALL), Spacer(1, 8)]

    bar_w = 62 * mm
    lidi_rows = [[P(h, S_HEAD) for h in ["Lidi", "Pola (hitam = angkat, putih = tinggal)", "Hitungan", "Dipakai di baris", "Frek."]]]
    for li in t.lidi:
        used = ", ".join(map(str, li.rows[:12])) + (" …" if len(li.rows) > 12 else "")
        lidi_rows.append([P(f"<b>{li.name}</b>", S_CELL_B), PatternBar(li.bits, bar_w), P(li.notation), P(used), P(str(len(li.rows)))])
    out += [heading("Penanaman lidi", "Otomatis", right_status=t.status), Spacer(1, 4),
            grid_table(lidi_rows, [12 * mm, bar_w + 6 * mm, CONTENT_W - 126 * mm, 28 * mm, 12 * mm])]
    if t.lidi_truncated:
        out.append(P(f"Hanya {len(t.lidi)} dari {t.total_lidi} lidi yang ditampilkan.", S_SMALL))
    if t.repeats < 2 and t.unit_rows > 100:
        out += [Spacer(1, 4), note_box([P(
            f"<b>Perhatian:</b> motif lajur ini tidak berulang ke arah panjang ({t.unit_rows} baris, {t.total_lidi} pola lidi). "
            "Kemungkinan motif berjalan searah lungsi atau desain memakai teknik selain sungkit lidi. "
            "Penenun sebaiknya membaca grid desain langsung dan menentukan teknik yang sesuai.")],
            bg=colors.HexColor("#FFFBEB"))]
    out.append(P(f"Tanam lidi berurutan (L1 paling bawah) di belakang sisir sebelum lajur dimulai, lalu cabut setelah lajur selesai.", S_SMALL))

    out += [CondPageBreak(60 * mm), Spacer(1, 8), heading(f"Tenun per baris (1 unit = {t.unit_rows} baris)", "Otomatis"), Spacer(1, 4)]
    step = (f"Angkat lidi {{lidi}} {ARROW} masukkan pakan sungkit {sungkit} {ARROW} turunkan lidi {ARROW} "
            f"masukkan 1 pakan dasar {dasar} {ARROW} rapatkan dengan balobas")
    if t.unit_rows <= 40:
        rows = [[P(h, S_HEAD) for h in ["Baris", "Lidi", "Langkah", "Selesai"]]]
        for r, nm in enumerate(t.row_lidi, start=1):
            txt = step.format(lidi=nm) if nm != "-" else f"Tanpa lidi: masukkan pakan dasar {dasar} {ARROW} rapatkan dengan balobas"
            rows.append([P(str(r)), P(f"<b>{nm}</b>", S_CELL_B), P(txt), CheckBox()])
        out.append(grid_table(rows, [14 * mm, 14 * mm, CONTENT_W - 46 * mm, 18 * mm]))
    else:
        out.append(P("Setiap baris: " + step.format(lidi="sesuai tabel"), S_BODY))
        out.append(Spacer(1, 4))
        per = 10
        rows = []
        seq = t.row_lidi
        for i in range(0, len(seq), per):
            chunk = seq[i:i + per]
            rows.append([P(f"<b>{i + 1}–{i + len(chunk)}</b>")] + [P(f"{nm}") for nm in chunk] + [""] * (per - len(chunk)) + [CheckBox()])
        hdr = [P("Baris", S_HEAD)] + [P(f"+{k}", S_HEAD) for k in range(per)] + [P("✓" if RICH_GLYPHS else "OK", S_HEAD)]
        out.append(grid_table([hdr] + rows, [18 * mm] + [(CONTENT_W - 30 * mm) / per] * per + [12 * mm]))
    if others:
        out.append(P(f"Warna sungkit lain di lajur ini: {', '.join(others)}. Ganti hasoli sungkit sesuai warna pada grid.", S_SMALL))
    out.append(P(f"Pakan dasar di antara baris sungkit adalah {chip('Asumsi')}; hapus langkah ini bila penenun tidak memakainya.", S_SMALL))
    if t.repeats > 1:
        counter = [[P("Lajur", S_HEAD)] + [P(str(k), S_HEAD) for k in range(1, min(t.repeats, 12) + 1)]]
        for s in occ:
            counter.append([P(s.code)] + [CheckBox() for _ in range(min(t.repeats, 12))])
        out += [Spacer(1, 8), heading("Penghitung pengulangan", "Diisi penenun"), Spacer(1, 4),
                grid_table(counter, [20 * mm] + [(CONTENT_W - 20 * mm) / min(t.repeats, 12)] * min(t.repeats, 12))]
    return out


def _section_meta(g: WeaverGuide, s: Section) -> tuple[str, str, str]:
    if s.kind == "ujung":
        return "—", "—", "—"
    if s.kind == "polos":
        return f"Polos {g.yarn_code.get(s.color_index, '?')}", g.color_label(s.color_index), "Tidak ada"
    if s.kind == "garis":
        return f"Pakan {g.yarn_code.get(s.color_index, '?')} polos", g.color_label(s.color_index), "Tidak ada"
    t = g.lajur_types[s.lajur_letter]
    sk = g.color_label(t.sungkit_colors[0]) if t.sungkit_colors else "-"
    return f"Sungkit L1–L{t.total_lidi}", f"{sk} (sungkit) + {g.color_label(t.dasar_color)} (dasar)", f"L1–L{t.total_lidi} (lajur {t.letter})"


def _section_length(g: WeaverGuide, s: Section) -> float:
    return g.params.ujung_cm if s.kind == "ujung" else s.rows / g.params.kerapatan_pakan


def _urutan(g: WeaverGuide) -> list[Any]:
    rows = [[P(h, S_HEAD) for h in ["Kode", "Bagian", "Teknik", "Panjang (cm)", "Baris pakan", "Keterangan", "Selesai"]]]
    for s in g.sections:
        tech, _, _ = _section_meta(g, s)
        note = ""
        if s.kind == "ujung":
            note = "Tidak ditenun; sisa lungsi dipilin"
        elif s.kind == "lajur":
            t = g.lajur_types[s.lajur_letter]
            note = f"unit {t.unit_rows} baris × {s.rows // max(1, t.unit_rows)}"
        rows.append([P(f"<b>{s.code}</b>", S_CELL_B), P(s.title), P(tech), P(fmt(_section_length(g, s), 1)),
                     P("—" if s.kind == "ujung" else fmt(s.rows)), P(note), CheckBox()])
    rows.append([P("<b>Total</b>"), "", "", P(f"<b>{fmt(g.length_cm, 1)}</b>"), P(f"<b>{fmt(g.grid.shape[0])}</b>"), "", ""])
    t = grid_table(rows, [14 * mm, 30 * mm, 32 * mm, 22 * mm, 20 * mm, CONTENT_W - 133 * mm, 15 * mm])
    t.setStyle(TableStyle([("SPAN", (0, -1), (2, -1)), ("BACKGROUND", (0, -1), (-1, -1), HEAD_BG)]))
    out = page_title("Urutan menenun seluruh kain", "Dari ujung awal ke ujung akhir")
    out += [heading("Urutan bagian", "Otomatis", "Asumsi"), Spacer(1, 4), t, Spacer(1, 10),
            heading("Ujung kain", "Asumsi", "Diisi penenun"), Spacer(1, 4),
            note_box([P(f"Sisakan ± {fmt(g.params.ujung_cm)} cm lungsi tanpa tenunan di kedua ujung untuk sirat atau rambu. "
                        "Teknik sirat tidak terbaca dari gambar desain."), Spacer(1, 6),
                      Table([[P("Teknik ujung yang dipakai:"), Blank(90 * mm)]], colWidths=[40 * mm, 95 * mm],
                            style=[("LEFTPADDING", (0, 0), (-1, -1), 0)])])]
    return out


def _cards(g: WeaverGuide) -> list[Any]:
    out = page_title("Panduan per bagian kain", f"Kerjakan berurutan dari U1 sampai U2 · centang setiap bagian yang selesai")
    pos = 0.0
    for i, s in enumerate(g.sections):
        length = _section_length(g, s)
        tech, pakan, lidi = _section_meta(g, s)
        nxt = g.sections[i + 1] if i + 1 < len(g.sections) else None
        if s.kind == "ujung":
            prep = ["Sisakan lungsi tanpa tenunan sepanjang ± " + fmt(length) + " cm dari ujung.",
                    "Ikat sementara lungsi per kelompok ± 12 helai agar tidak terurai."]
            steps = ["Jangan masukkan pakan pada bagian ini.",
                     "Setelah kain selesai dan dilepas dari alat, pilin atau buat sirat sesuai kebiasaan penenun."]
            check = f"Panjang sisa lungsi ± {fmt(length)} cm dan ikatan rapi."
        elif s.kind in ("polos", "garis"):
            prep = [f"Siapkan hasoli berisi pakan {pakan}."]
            steps = [f"Tenun polos: buka mulut lungsi, masukkan pakan {pakan}, rapatkan dengan balobas.",
                     "Ganti mulut lungsi, masukkan pakan berikutnya, rapatkan.",
                     f"Ulangi sampai {fmt(s.rows)} baris (± {fmt(length, 1)} cm)."]
            check = f"Ukur panjang bagian ± {fmt(length, 1)} cm; tepi kain lurus dan tidak menyempit."
        else:
            t = g.lajur_types[s.lajur_letter]
            reps = s.rows // max(1, t.unit_rows)
            prep = [f"Tanam lidi L1–L{t.total_lidi} di belakang sisir sesuai pola di halaman Lajur {t.letter} (L1 paling bawah).",
                    f"Siapkan hasoli sungkit dan hasoli pakan dasar: {pakan}."]
            steps = [f"Kerjakan baris 1–{t.unit_rows} sesuai tabel tenun per baris Lajur {t.letter}.",
                     f"Ulangi unit {t.unit_rows} baris sebanyak {reps} kali ({fmt(s.rows)} baris)."]
            check = f"Motif lajur {t.letter} utuh di seluruh lebar; panjang ± {fmt(length, 1)} cm. Cabut lidi setelah selesai."
        span = f"{fmt(pos, 1)}–{fmt(pos + length, 1)} cm dari ujung awal · {fmt(length, 1)} cm" + (
            "" if s.kind == "ujung" else f" · {fmt(s.rows)} baris")
        pos += length
        head = Table([[P(f'<font color="white"><b>&nbsp;{s.code}&nbsp;</b></font>', _style("code", 9, True, colors.white, backColor=BLUE)),
                       P(f"<b>{s.title}</b>&nbsp;&nbsp;<font color='#6B7280' size='8'>{span}</font>", S_BODY), CheckBox()]],
                     colWidths=[12 * mm, CONTENT_W - 30 * mm, 8 * mm])
        head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        info = grid_table([[P("Teknik", S_SMALL), P(tech), P("Pakan", S_SMALL), P(pakan), P("Lidi", S_SMALL), P(lidi)]],
                          [14 * mm, 34 * mm, 13 * mm, 60 * mm, 10 * mm, CONTENT_W - 151 * mm], header=False)
        lists = Table([[[P("<b>Persiapan</b>")] + [P(f"{k}. {x}") for k, x in enumerate(prep, 1)],
                        [P("<b>Langkah</b>")] + [P(f"{k}. {x}") for k, x in enumerate(steps, 1)]]],
                      colWidths=[(CONTENT_W - 16 * mm) / 2] * 2)
        lists.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        nxt_txt = f"{nxt.code} · {nxt.title}" if nxt else "Kain selesai: lepas dari alat, kerjakan ujung U1 dan U2"
        chk = Table([[P(f"<b>Periksa:</b> {check} {ARROW} <b>Lanjut ke:</b> {nxt_txt}")]], colWidths=[CONTENT_W - 16 * mm])
        chk.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), OK_BG), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#BBF7D0"))]))
        card = Table([[[head, Spacer(1, 3), info, Spacer(1, 4), lists, Spacer(1, 3), chk]]], colWidths=[CONTENT_W])
        card.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("LINEBEFORE", (0, 0), (0, -1), 3, BLUE),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                                  ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        out += [KeepTogether(card), Spacer(1, 6)]
    return out


def _catatan(g: WeaverGuide, claims: list[dict[str, Any]]) -> list[Any]:
    out = page_title("Catatan budaya dan koreksi", "Hanya klaim berstatus Bersumber atau Terkonfirmasi")
    rows = [[P(h, S_HEAD) for h in ["Klaim", "Status", "Sumber"]]]
    for c in claims[:12]:
        src = c.get("source_title") or "-"
        if c.get("page_or_line"):
            src += f", {c['page_or_line']}"
        st = c.get("status", "")
        fg, bg = ("#166534", "#DCFCE7") if st == "Terkonfirmasi" else ("#065F46", "#D1FAE5")
        rows.append([P(c.get("statement", "")), P(f'<font color="{fg}" backColor="{bg}">&nbsp;{st}&nbsp;</font>'), P(src)])
    if len(rows) == 1:
        rows.append([P(f"Belum ada klaim berstatus Bersumber atau Terkonfirmasi untuk ulos {g.profile.ulos_type} di korpus budaya."), P("-"), P("-")])
    out += [heading("Catatan budaya", "Knowledge Graph"), Spacer(1, 4),
            grid_table(rows, [CONTENT_W - 75 * mm, 25 * mm, 50 * mm]), Spacer(1, 10)]

    corr = [[P(h, S_HEAD) for h in ["Halaman / bagian", "Koreksi", "Nama / tanggal"]]] + [["", "", ""] for _ in range(4)]
    ct = grid_table(corr, [32 * mm, CONTENT_W - 77 * mm, 45 * mm])
    ct.setStyle(TableStyle([("ROWHEIGHT", (0, 1), (-1, -1), 14 * mm)]))
    for r in range(1, 5):
        ct._argH[r] = 14 * mm
    out += [heading("Koreksi penenun", "Diisi penenun"), Spacer(1, 4), ct,
            P("Koreksi dimasukkan kembali ke sistem sebagai provenance dan tidak menimpa hasil ekstraksi.", S_SMALL), Spacer(1, 10)]

    prof = g.profile
    trace = [[P(h, S_HEAD) for h in ["Bagian lembar", "Asal data"]],
             [P("Ringkasan, palet benang"), P(f"{prof.profile_id} · fitur C1–C4 · {prof.extraction_method}")],
             [P("Mangani, urutan bagian"), P(f"grid digital {Path(prof.grid_reference.artifact_path).name} · {prof.grid_reference.detection_method}")],
             [P("Lajur dan lidi"), P("pola baris unik per lajur dari grid digital (warna dasar lungsi = putih, motif = hitam)")],
             [P("Catatan budaya"), P(f"korpus klaim budaya · ulos {prof.ulos_type}")],
             [P("Nilai asumsi"), P(f"kerapatan lungsi {fmt(g.params.kerapatan_lungsi, 1)} helai/cm, pakan {fmt(g.params.kerapatan_pakan, 1)} baris/cm, "
                                   f"ujung {fmt(g.params.ujung_cm)} cm, lebih ikatan {fmt(g.params.lebih_ikatan_cm)} cm")]]
    out += [heading("Jejak data"), Spacer(1, 4), grid_table(trace, [45 * mm, CONTENT_W - 45 * mm])]
    return out


# --- document -------------------------------------------------------------------------------

def render_pdf(g: WeaverGuide, claims: list[dict[str, Any]], out_path: Path) -> Path:
    created = utc_now_iso()[:10]
    toc: list[tuple[str, str]] = [("Persiapan ukuran, alat, dan bahan", "persiapan"), ("Mangani: menyusun lungsi", "mangani")]
    for t in g.lajur_types.values():
        toc.append((f"Lajur {t.letter}: tanam {t.total_lidi} lidi dan tenun per baris", t.letter))
    toc += [("Urutan menenun seluruh kain", "urutan"), ("Panduan per bagian kain U1 " + ARROW + " U2", "cards"),
            ("Catatan budaya, koreksi penenun, jejak data", "catatan")]

    story: list[Any] = []
    story += _cover(g, toc, created)
    story += [PageBreak()] + _persiapan(g)
    story += [PageBreak()] + _mangani(g)
    for n, t in enumerate(g.lajur_types.values(), start=3):
        story += [PageBreak()] + _lajur_pages(g, t, n)
    story += [PageBreak()] + _urutan(g)
    story += [PageBreak()] + _cards(g)
    story += [PageBreak()] + _catatan(g, claims)

    def on_page(canv, doc) -> None:
        canv.saveState()
        canv.setFont(FONT, 7)
        canv.setFillColor(MUTED)
        canv.drawString(MARGIN, 9 * mm, f"Lembar Panduan Kerja Penenun · {g.profile.design_id} · draf otomatis, harus dikonfirmasi penenun")
        canv.drawRightString(PAGE_W - MARGIN, 9 * mm, f"hlm. {doc.page}")
        canv.restoreState()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=14 * mm, bottomMargin=16 * mm,
                            title=f"Lembar Panduan Kerja Penenun {g.profile.design_id}", author="TA06")
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return out_path
