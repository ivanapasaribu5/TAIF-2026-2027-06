"""ReportLab Working Pattern Sheet PDF generator matching Lembar_Panduan_Kerja_Penenun.pdf.

100% visual, color, and layout parity with the reference Lembar Panduan Kerja Penenun
template, populated strictly with real computed data from TA06 (FeatureProfile + digital grid),
ModulLidi (C001-C035 palette & UlosCharacteristic), Ulospedia / Oxigraph KG (SPARQL CB4/CQ),
and optional weaver-supplied physical parameters.
"""

from __future__ import annotations

import io
import os
import re
from pathlib import Path
from typing import Any

import numpy as np
import reportlab
from PIL import Image, ImageDraw
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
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

from ta06.adapters.modullidi_adapter import ModulLidiAdapter
from ta06.config import RuntimePaths, utc_now_iso
from ta06.features.color_naming import name_from_lab
from ta06.ingestion.loader import compute_sha256
from ta06.knowledge_graph.competency_queries import COMPETENCY_QUERIES
from ta06.knowledge_graph.oxigraph_store import OxigraphKGStore
from ta06.profiles.schema import FeatureProfile
from ta06.storage.duckdb_store import DuckDBStore
from ta06.weaver_guide.analysis import GuideParams, LajurType, MotifUnit, Section, WeaverGuide, build_guide

# ---------------------------------------------------------------------------
# Exact Palette Matching Lembar_Panduan_Kerja_Penenun.pdf
# ---------------------------------------------------------------------------
BLUE_HEX = "#0B30A0"
INK_HEX = "#1F2937"
MUTED_HEX = "#6B7280"
LINE_HEX = "#CBD5E1"
HEAD_BG_HEX = "#E8EEFB"
SOFT_BG_HEX = "#F8FAFC"
OK_BG_HEX = "#ECFDF3"
OK_BORDER_HEX = "#BBF7D0"
WARN_BG_HEX = "#FEF3C7"
WARN_TEXT_HEX = "#92400E"

BLUE = colors.HexColor(BLUE_HEX)
INK = colors.HexColor(INK_HEX)
MUTED = colors.HexColor(MUTED_HEX)
LINE = colors.HexColor(LINE_HEX)
HEAD_BG = colors.HexColor(HEAD_BG_HEX)
SOFT_BG = colors.HexColor(SOFT_BG_HEX)
OK_BG = colors.HexColor(OK_BG_HEX)
OK_BORDER = colors.HexColor(OK_BORDER_HEX)

PAGE_W, PAGE_H = A4
MARGIN = 15 * mm
CONTENT_W = PAGE_W - 2 * MARGIN

# Source & Status badge styles matching template exactly
PILL_STYLES: dict[str, tuple[str, str, str]] = {
    # label -> (text_hex, bg_hex, border_hex)
    "Otomatis": ("#0B30A0", "#EEF2FF", "#93B4F5"),
    "Otomatis dari teknik": ("#0B30A0", "#EEF2FF", "#93B4F5"),
    "Knowledge Graph": ("#7C3AED", "#F5F3FF", "#C4B5FD"),
    "Asumsi": ("#B45309", "#FEF3C7", "#FCD34D"),
    "Asumsi kerapatan": ("#B45309", "#FEF3C7", "#FCD34D"),
    "Asumsi + diisi penenun": ("#B45309", "#FEF3C7", "#FCD34D"),
    "Dari grid + asumsi kerapatan": ("#B45309", "#FEF3C7", "#FCD34D"),
    "Diisi penenun": ("#374151", "#F3F4F6", "#9CA3AF"),
    "exact": ("#166534", "#DCFCE7", "#86EFAC"),
    "approximate": ("#92400E", "#FEF3C7", "#FCD34D"),
    "not_recoverable": ("#991B1B", "#FEE2E2", "#FCA5A5"),
    "not_applicable": ("#374151", "#F3F4F6", "#CBD5E1"),
    "Bersumber": ("#166534", "#DCFCE7", "#86EFAC"),
    "Terkonfirmasi": ("#166534", "#DCFCE7", "#86EFAC"),
    "Relasi approximate": ("#92400E", "#FEF3C7", "#FCD34D"),
    "DRAF AKTUAL · DATA RIIL": ("#92400E", "#FEF3C7", "#FDE68A"),
}

_FONT_REG = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"


def _register_fonts() -> None:
    global _FONT_REG, _FONT_BOLD
    if _FONT_REG != "Helvetica":
        return
    candidates = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for reg, bold in candidates:
        if os.path.exists(reg) and os.path.exists(bold):
            try:
                pdfmetrics.registerFont(TTFont("LPKP-Sans", reg))
                pdfmetrics.registerFont(TTFont("LPKP-Bold", bold))
                _FONT_REG = "LPKP-Sans"
                _FONT_BOLD = "LPKP-Bold"
                return
            except Exception:
                continue
    vera_dir = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
    v_reg = os.path.join(vera_dir, "Vera.ttf")
    v_bold = os.path.join(vera_dir, "VeraBd.ttf")
    if os.path.exists(v_reg) and os.path.exists(v_bold):
        try:
            pdfmetrics.registerFont(TTFont("LPKP-Sans", v_reg))
            pdfmetrics.registerFont(TTFont("LPKP-Bold", v_bold))
            _FONT_REG = "LPKP-Sans"
            _FONT_BOLD = "LPKP-Bold"
        except Exception:
            pass


def _esc(text: Any) -> str:
    s = str(text if text is not None else "-")
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _inline_pill(label: str) -> str:
    fg, bg, _ = PILL_STYLES.get(label, ("#374151", "#F3F4F6", "#CBD5E1"))
    return f'<font color="{fg}" backColor="{bg}"><b>&nbsp;{_esc(label)}&nbsp;</b></font>'


class _Rule(Flowable):
    def __init__(self, width: float, thickness: float = 1.8, color: colors.Color = BLUE):
        super().__init__()
        self.width = width
        self.height = thickness + 2
        self._thickness = thickness
        self._color = color

    def draw(self):
        self.canv.setStrokeColor(self._color)
        self.canv.setLineWidth(self._thickness)
        self.canv.line(0, 1, self.width, 1)


class _Pill(Flowable):
    """Crisp rounded pill matching the reference template badges."""

    def __init__(self, text: str, font_size: float = 7.2, pad_x: float = 6, pad_y: float = 2.4, radius: float = 6.5):
        super().__init__()
        self._text = text
        self._fs = font_size
        self._px = pad_x
        self._py = pad_y
        self._radius = radius
        fg, bg, bd = PILL_STYLES.get(text, ("#374151", "#F3F4F6", "#CBD5E1"))
        self._fg = colors.HexColor(fg)
        self._bg = colors.HexColor(bg)
        self._bd = colors.HexColor(bd)
        tw = pdfmetrics.stringWidth(text, _FONT_BOLD, font_size)
        self.width = tw + 2 * pad_x
        self.height = font_size + 2 * pad_y + 1

    def draw(self):
        c = self.canv
        c.saveState()
        c.setFillColor(self._bg)
        c.setStrokeColor(self._bd)
        c.setLineWidth(0.6)
        c.roundRect(0, 0, self.width, self.height, self._radius, fill=1, stroke=1)
        c.setFillColor(self._fg)
        c.setFont(_FONT_BOLD, self._fs)
        c.drawString(self._px, self._py + 1.1, self._text)
        c.restoreState()


class _SwatchBox(Flowable):
    def __init__(self, hex_color: str, size: float = 8.5):
        super().__init__()
        self._color = colors.HexColor(hex_color if hex_color.startswith("#") else "#CCCCCC")
        self.width = size
        self.height = size

    def draw(self):
        c = self.canv
        c.saveState()
        c.setFillColor(self._color)
        c.setStrokeColor(colors.HexColor("#94A3B8"))
        c.setLineWidth(0.5)
        c.rect(0, 0, self.width, self.height, fill=1, stroke=1)
        c.restoreState()


class _Checkbox(Flowable):
    def __init__(self, size: float = 7.5):
        super().__init__()
        self.width = size
        self.height = size

    def draw(self):
        c = self.canv
        c.saveState()
        c.setStrokeColor(colors.HexColor("#475569"))
        c.setLineWidth(0.65)
        c.rect(0, 0, self.width, self.height, fill=0, stroke=1)
        c.restoreState()


class _LidiPatternStrip(Flowable):
    """Visual ■/□ strip representing one lidi pattern across columns."""

    def __init__(self, bits: str, max_width: float = 48 * mm, height: float = 6.2):
        super().__init__()
        self._bits = bits or ""
        n = min(len(self._bits), 40)
        self._n = max(1, n)
        self._cell = min(4.2, max_width / self._n)
        self.width = self._cell * self._n
        self.height = height

    def draw(self):
        c = self.canv
        c.saveState()
        c.setLineWidth(0.35)
        c.setStrokeColor(colors.HexColor("#94A3B8"))
        y0 = (self.height - self._cell) / 2
        for i in range(self._n):
            b = self._bits[i] if i < len(self._bits) else "0"
            c.setFillColor(INK if b == "1" else colors.white)
            c.rect(i * self._cell, y0, self._cell, self._cell, fill=1, stroke=1)
        c.restoreState()


class _SectionWorkCard(Flowable):
    """Card with thick left blue stripe matching pages 8-10 of Lembar_Panduan_Kerja_Penenun.pdf."""

    def __init__(self, inner_table: Table, width: float):
        super().__init__()
        self._inner = inner_table
        self.width = width
        _, h = inner_table.wrap(width - 4, 1000 * mm)
        self.height = h + 2

    def wrap(self, availWidth, availHeight):
        w = min(self.width, availWidth)
        self.width = w
        _, h = self._inner.wrap(w - 4, availHeight)
        self.height = h + 2
        return w, self.height

    def draw(self):
        c = self.canv
        c.saveState()
        # Outer white rounded card with thin border
        c.setFillColor(colors.white)
        c.setStrokeColor(LINE)
        c.setLineWidth(0.6)
        c.roundRect(0, 0, self.width, self.height, 4, fill=1, stroke=1)
        # Left royal-blue accent bar
        c.setFillColor(BLUE)
        c.roundRect(0, 0, 3.2, self.height, 1.5, fill=1, stroke=0)
        self._inner.drawOn(c, 3.5, 1)
        c.restoreState()


# ---------------------------------------------------------------------------
# Styles & Helper Builders
# ---------------------------------------------------------------------------
def _make_styles() -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle("title", fontName=_FONT_BOLD, fontSize=15.5, leading=19, textColor=BLUE),
        "chapter": ParagraphStyle("chapter", fontName=_FONT_BOLD, fontSize=14, leading=17.5, textColor=BLUE),
        "subtitle": ParagraphStyle("subtitle", fontName=_FONT_REG, fontSize=8.5, leading=11.5, textColor=MUTED),
        "h2": ParagraphStyle("h2", fontName=_FONT_BOLD, fontSize=10.5, leading=13.5, textColor=BLUE),
        "body": ParagraphStyle("body", fontName=_FONT_REG, fontSize=8.2, leading=11.5, textColor=INK),
        "body_b": ParagraphStyle("body_b", fontName=_FONT_BOLD, fontSize=8.2, leading=11.5, textColor=INK),
        "small": ParagraphStyle("small", fontName=_FONT_REG, fontSize=7.4, leading=10.2, textColor=MUTED),
        "small_ink": ParagraphStyle("small_ink", fontName=_FONT_REG, fontSize=7.5, leading=10.5, textColor=INK),
        "th": ParagraphStyle("th", fontName=_FONT_BOLD, fontSize=7.8, leading=10, textColor=BLUE),
        "th_c": ParagraphStyle("th_c", fontName=_FONT_BOLD, fontSize=7.8, leading=10, textColor=BLUE, alignment=TA_CENTER),
        "td": ParagraphStyle("td", fontName=_FONT_REG, fontSize=7.8, leading=10.5, textColor=INK),
        "td_b": ParagraphStyle("td_b", fontName=_FONT_BOLD, fontSize=7.8, leading=10.5, textColor=INK),
        "td_c": ParagraphStyle("td_c", fontName=_FONT_REG, fontSize=7.8, leading=10.5, textColor=INK, alignment=TA_CENTER),
        "td_r": ParagraphStyle("td_r", fontName=_FONT_REG, fontSize=7.8, leading=10.5, textColor=INK, alignment=TA_RIGHT),
        "code_badge": ParagraphStyle("code_badge", fontName=_FONT_BOLD, fontSize=8, leading=10, textColor=colors.white, alignment=TA_CENTER),
        "caption": ParagraphStyle("caption", fontName=_FONT_REG, fontSize=7.4, leading=10, textColor=MUTED, alignment=TA_CENTER),
    }


def _page_header(title: str, subtitle: str, styles: dict[str, ParagraphStyle], is_cover: bool = False) -> list[Flowable]:
    t_style = styles["title"] if is_cover else styles["chapter"]
    badge = _Pill("DRAF AKTUAL · DATA RIIL", font_size=6.8, pad_x=7, pad_y=2.8, radius=3.5)
    left_col = [Paragraph(_esc(title), t_style), Paragraph(_esc(subtitle), styles["subtitle"])]
    hdr = Table([[left_col, badge]], colWidths=[CONTENT_W - badge.width - 4, badge.width + 4])
    hdr.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    return [hdr, _Rule(CONTENT_W, thickness=1.8, color=BLUE), Spacer(1, 5 * mm)]


def _section_heading(title: str, pills: list[str], styles: dict[str, ParagraphStyle], width: float = CONTENT_W) -> list[Flowable]:
    pill_objs = [_Pill(p) for p in pills]
    if pill_objs:
        pw = sum(p.width + 4 for p in pill_objs)
        pill_tbl = Table([pill_objs], colWidths=[p.width + 4 for p in pill_objs])
        pill_tbl.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        row = Table([[Paragraph(_esc(title), styles["h2"]), pill_tbl]], colWidths=[max(40 * mm, width - pw - 2), pw + 2])
        row.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ])
        )
        return [row, _Rule(width, thickness=1.0, color=BLUE), Spacer(1, 2.2 * mm)]
    return [Paragraph(_esc(title), styles["h2"]), _Rule(width, thickness=1.0, color=BLUE), Spacer(1, 2.2 * mm)]


def _styled_table(
    rows: list[list[Any]],
    col_widths: list[float],
    has_total_row: bool = False,
    center_cols: list[int] | None = None,
) -> Table:
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    cmds: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
        ("GRID", (0, 0), (-1, -1), 0.45, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if has_total_row and len(rows) > 1:
        cmds.append(("BACKGROUND", (0, -1), (-1, -1), HEAD_BG))
    for ci in center_cols or []:
        cmds.append(("ALIGN", (ci, 0), (ci, -1), "CENTER"))
    t.setStyle(TableStyle(cmds))
    return t


# ---------------------------------------------------------------------------
# Diagram Renderers (Real Grid -> High-Res PNG)
# ---------------------------------------------------------------------------
def _render_fabric_layout_diagram(guide: WeaverGuide) -> bytes | None:
    """Render Gambar 1: Tata letak kain dari ujung ke ujung (U1 -> U2) from actual grid."""
    grid = guide.grid
    if grid.size == 0:
        return None
    rows, cols = grid.shape
    rgb_map = {y.color_index: y.rgb for y in guide.yarns}
    default_rgb = (168, 90, 82)

    img_h = 520
    margin_right = 46
    margin_tb = 14
    fabric_h = img_h - 2 * margin_tb
    # keep the design's own proportions so the motif is not stretched
    fabric_w = int(round((fabric_h - 24) * cols / max(1, rows)))
    fabric_w = max(60, min(fabric_w, 420))
    img_w = fabric_w + margin_right + 8

    canvas = Image.new("RGB", (img_w, img_h), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    # Render grid scaled into fabric area
    small = np.zeros((rows, cols, 3), dtype=np.uint8)
    for ci, rgb in rgb_map.items():
        small[grid == ci] = rgb
    mask_unset = np.all(small == 0, axis=2) & (~np.isin(grid, [ci for ci, rgb in rgb_map.items() if rgb == (0, 0, 0)]))
    small[mask_unset] = default_rgb

    # shrinking a large pixel grid with nearest drops thin motif lines; box-average keeps them visible
    shrink = rows > (fabric_h - 24) or cols > fabric_w
    fabric_img = Image.fromarray(small, mode="RGB").resize(
        (fabric_w, fabric_h - 24), Image.Resampling.BOX if shrink else Image.Resampling.NEAREST
    )
    # Top & bottom fringe (U1, U2)
    fringe_h = 12
    x0 = 4
    y_top = margin_tb
    for sx in range(x0, x0 + fabric_w, 4):
        draw.line([(sx, y_top), (sx, y_top + fringe_h)], fill=(180, 190, 204), width=1)
        draw.line([(sx, y_top + fringe_h + fabric_h - 24), (sx, y_top + fabric_h)], fill=(180, 190, 204), width=1)
    canvas.paste(fabric_img, (x0, y_top + fringe_h))
    draw.rectangle([x0, y_top + fringe_h, x0 + fabric_w - 1, y_top + fabric_h - fringe_h - 1], outline=(148, 163, 184), width=1)

    # Labels U1, A1, B1, ..., U2 on right side
    lbl_x = x0 + fabric_w + 8
    total_rows = max(1, rows)
    draw.text((lbl_x, y_top), "U1", fill=(11, 48, 160))
    last_y = y_top + 10
    for sec in guide.sections:
        if sec.kind == "ujung" or sec.kind == "polos":
            continue
        mid_r = (sec.row_start + sec.row_end) / 2.0
        sy = int(y_top + fringe_h + (mid_r / total_rows) * (fabric_h - 24)) - 5
        if sy - last_y >= 12:
            draw.text((lbl_x, sy), sec.code, fill=(31, 41, 55))
            last_y = sy
    draw.text((lbl_x, y_top + fabric_h - 10), "U2", fill=(11, 48, 160))

    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()


def _render_motif_unit_grid(unit: MotifUnit, guide: WeaverGuide) -> bytes | None:
    """Render colored grid unit motif with column numbers (1, 5, 9...) & row labels (B1 · L1)."""
    ug = unit.unit_grid
    if not ug or not ug[0]:
        return None
    u_rows = min(len(ug), 28)
    u_cols = min(len(ug[0]), 48)
    rgb_map = {y.color_index: y.rgb for y in guide.yarns}

    cell = max(8, min(14, 420 // max(1, u_cols)))
    top_pad = 16
    right_pad = 58
    left_pad = 8
    bottom_pad = 6
    w = left_pad + u_cols * cell + right_pad
    h = top_pad + u_rows * cell + bottom_pad

    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Column numbers every 4 cols (1, 5, 9, ...)
    for c in range(0, u_cols, 4):
        draw.text((left_pad + c * cell + 1, 2), str(c + 1), fill=(107, 114, 128))

    for r in range(u_rows):
        for c in range(u_cols):
            ci = ug[r][c]
            rgb = rgb_map.get(ci, (168, 90, 82))
            x1 = left_pad + c * cell
            y1 = top_pad + r * cell
            draw.rectangle([x1, y1, x1 + cell - 1, y1 + cell - 1], fill=rgb, outline=(203, 213, 225), width=1)
        lidi_lbl = unit.row_lidi[r] if r < len(unit.row_lidi) else "-"
        draw.text((left_pad + u_cols * cell + 6, top_pad + r * cell + max(0, (cell - 10) // 2)), f"B{r + 1} · {lidi_lbl}", fill=(71, 85, 105))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _parse_float(val: Any, default: float) -> float:
    if val is None:
        return default
    m = re.search(r"(\d+(?:[.,]\d+)?)", str(val))
    if not m:
        return default
    try:
        v = float(m.group(1).replace(",", "."))
        return v if v > 0 else default
    except ValueError:
        return default


def _build_guide_params(physical_params: dict[str, Any] | None) -> GuideParams:
    p = GuideParams()
    if not physical_params:
        return p
    if physical_params.get("kerapatan_pakan_per_cm"):
        p.kerapatan_pakan = _parse_float(physical_params["kerapatan_pakan_per_cm"], p.kerapatan_pakan)
    if physical_params.get("kerapatan_lungsi"):
        p.kerapatan_lungsi = _parse_float(physical_params["kerapatan_lungsi"], p.kerapatan_lungsi)
    return p


def _format_num_id(val: float, decimals: int = 0) -> str:
    if decimals == 0:
        return f"{int(round(val)):,}".replace(",", ".")
    return f"{val:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


# ---------------------------------------------------------------------------
# Main Public Entry Point
# ---------------------------------------------------------------------------
def generate_pattern_sheet_pdf(
    design_id: str,
    store: DuckDBStore,
    kg: OxigraphKGStore,
    paths: RuntimePaths | None = None,
    physical_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a Lembar Panduan Kerja Penenun PDF 100% matching the reference template."""
    _register_fonts()
    rt = paths or RuntimePaths()
    rt.ensure_dirs()

    profile = store.get_latest_profile_for_design(design_id)
    if profile is None:
        raise ValueError(f"Design '{design_id}' belum memiliki Feature Profile yang terekstraksi.")

    # Query Knowledge Graph via SPARQL for full E6 traceability
    traceability: dict[str, Any] = {}
    cq1 = kg.query_sparql(COMPETENCY_QUERIES["CQ1"]["sparql"])
    cq4 = kg.query_sparql(COMPETENCY_QUERIES["CQ4"]["sparql"])
    cq8 = kg.query_sparql(COMPETENCY_QUERIES["CQ8"]["sparql"])
    cb4 = kg.query_sparql(COMPETENCY_QUERIES["CB4"]["sparql"])

    cq1_rows = [r for r in cq1.get("rows", []) if r.get("designId") == design_id]
    cq4_rows = [r for r in cq4.get("rows", []) if r.get("designId") == design_id]
    cq8_rows = [r for r in cq8.get("rows", []) if r.get("designId") == design_id]
    cb4_rows = [
        r
        for r in cb4.get("rows", [])
        if (r.get("ulosType") or "").lower() == profile.ulos_type.lower()
        or (r.get("ulosType") or "").lower().startswith("umum")
    ]
    traceability["design_id"] = design_id
    traceability["profile_id"] = profile.profile_id
    traceability["kg_queries_used"] = ["CQ1", "CQ4", "CQ8", "CB4"]
    traceability["CQ1_features"] = {"query": "CQ1", "row_count": len(cq1_rows)}
    traceability["CQ4_bands"] = {"query": "CQ4", "row_count": len(cq4_rows)}
    traceability["CQ8_palette"] = {"query": "CQ8", "row_count": len(cq8_rows)}
    traceability["CB4_cultural_claims"] = {"query": "CB4", "row_count": len(cb4_rows)}

    # Build real weaver guide analysis from actual digital grid
    params = _build_guide_params(physical_params)
    guide = build_guide(profile, params=params)

    # Enrich yarn names with accurate CIELAB names + ModulLidi C001-C035 candidates
    pal_by_idx = {p.color_index: p for p in profile.palette}
    for y in guide.yarns:
        pgrp = pal_by_idx.get(y.color_index)
        if pgrp:
            y.name = pgrp.color_name or name_from_lab(pgrp.lab)

    # Load ModulLidi UlosCharacteristic for cultural/color comparison on Page 11
    ml_adapter = ModulLidiAdapter(rt.modullidi_dir)
    ml_char = next((c for c in ml_adapter.load_characteristics() if c.name.lower() == profile.ulos_type.lower()), None)

    existing_sheets = store.list_pattern_sheets(design_id)
    next_version = (existing_sheets[0]["version"] + 1) if existing_sheets else 1
    prev_sheet_id = existing_sheets[0]["sheet_id"] if existing_sheets else None

    pdf_filename = f"pattern_sheet_{design_id}_v{next_version}.pdf"
    pdf_path = rt.pdfs_dir / pdf_filename

    styles = _make_styles()
    story: list[Flowable] = []
    sections_meta: list[dict[str, Any]] = []

    lajur_list: list[LajurType] = list(guide.lajur_types.values()) if isinstance(guide.lajur_types, dict) else list(guide.lajur_types)
    lajur_seq_str = ", ".join(s.lajur_letter for s in guide.sections if s.lajur_letter) or "-"
    lidi_status = profile.recoverability_status if profile.recoverability_status == "not_recoverable" else "approximate"
    created_date = utc_now_iso()[:10].split("-")
    created_id = f"{created_date[2]}-{created_date[1]}-{created_date[0]}" if len(created_date) == 3 else utc_now_iso()[:10]
    yarn_by_idx = {y.color_index: y for y in guide.yarns}

    # Dynamic page number estimation for Daftar Isi Pekerjaan
    num_lajur_pages = max(1, len(lajur_list))
    pg_urutan = 4 + num_lajur_pages
    pg_bagian_start = pg_urutan + 1
    bagian_pages_count = max(1, (len(guide.sections) + 3) // 4)
    pg_bagian_end = pg_bagian_start + bagian_pages_count - 1
    pg_budaya = pg_bagian_end + 1

    # =========================================================================
    # PAGE 1: RINGKASAN DESAIN, CARA MEMBACA, & DAFTAR ISI PEKERJAAN
    # =========================================================================
    story.extend(
        _page_header(
            "LEMBAR PANDUAN KERJA PENENUN",
            "Draf otomatis dari sistem ekstraksi fitur dan knowledge graph · harus dikonfirmasi penenun",
            styles,
            is_cover=True,
        )
    )

    left_w = CONTENT_W * 0.505
    right_w = CONTENT_W - left_w - 5 * mm

    summary_rows = [
        [Paragraph("ID desain", styles["td"]), Paragraph(_esc(profile.design_id), styles["td_b"])],
        [Paragraph("Jenis ulos", styles["td"]), Paragraph(f"{_esc(profile.ulos_type)} (metadata desain)", styles["td"])],
        [
            Paragraph("Berkas sumber", styles["td"]),
            Paragraph(
                f"{_esc(profile.image_metadata.filename)} · {_esc(profile.image_metadata.format)} · "
                f"{profile.image_metadata.width} × {profile.image_metadata.height} px",
                styles["td"],
            ),
        ],
        [
            Paragraph("Teknik utama", styles["td"]),
            Paragraph(
                "Tenun dasar polos + sungkit (mamutik) dengan lidi"
                if guide.total_lidi > 0
                else "Tenun dasar polos (tanpa lidi motif terdeteksi)",
                styles["td"],
            ),
        ],
        [
            Paragraph("Ukuran jadi", styles["td"]),
            Paragraph(
                f"{_esc(physical_params['ukuran_kain_cm'])}"
                if physical_params and physical_params.get("ukuran_kain_cm")
                else f"± {round(guide.length_cm)} × {round(guide.width_cm)} cm {_inline_pill('Asumsi')}",
                styles["td"],
            ),
        ],
        [
            Paragraph("Jumlah lajur motif", styles["td"]),
            Paragraph(f"{len(lajur_list)} tipe lajur ({_esc(lajur_seq_str)})", styles["td"]),
        ],
        [
            Paragraph("Jumlah lidi", styles["td"]),
            Paragraph(
                f"{guide.total_lidi} lidi unik ({profile.grid_reference.rows} baris grid × {profile.grid_reference.cols} kolom)",
                styles["td"],
            ),
        ],
        [Paragraph("Status grid", styles["td"]), Paragraph(_inline_pill(profile.recoverability_status), styles["td"])],
        [Paragraph("Status lidi", styles["td"]), Paragraph(_inline_pill(lidi_status), styles["td"])],
        [
            Paragraph("Kerapatan benang", styles["td"]),
            Paragraph(
                f"{params.kerapatan_lungsi:g} helai/cm × {params.kerapatan_pakan:g} baris/cm"
                if physical_params and (physical_params.get("kerapatan_pakan_per_cm") or physical_params.get("kerapatan_lungsi"))
                else f"{_inline_pill('not_recoverable')} diisi penenun (hlm. 2)",
                styles["td"],
            ),
        ],
        [
            Paragraph("Dibuat", styles["td"]),
            Paragraph(f"{created_id} · Feature Profile v{profile.version} · Lembar v{next_version}", styles["td"]),
        ],
    ]
    t_sum = Table(summary_rows, colWidths=[left_w * 0.37, left_w * 0.63])
    t_sum.setStyle(
        TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.45, LINE),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    left_block: list[Flowable] = _section_heading("Ringkasan desain", ["Otomatis"], styles, width=left_w) + [t_sum]

    # Right column: 3 info cards matching template exactly
    def _info_card(title: str, lines: list[str]) -> Table:
        body_html = f"<b>{_esc(title)}</b><br/>" + "<br/>".join(lines)
        ct = Table([[Paragraph(body_html, styles["small_ink"])]], colWidths=[right_w])
        ct.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), SOFT_BG),
                ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ])
        )
        return ct

    card_src = _info_card(
        "Label sumber di setiap bagian",
        [
            f"{_inline_pill('Otomatis')} dihitung dari gambar desain",
            f"{_inline_pill('Knowledge Graph')} diambil dari korpus budaya",
            f"{_inline_pill('Asumsi')} nilai bawaan, mohon diperiksa",
            f"{_inline_pill('Diisi penenun')} kolom kosong untuk penenun",
        ],
    )
    card_status = _info_card(
        "Status hasil",
        [
            f"{_inline_pill('exact')} pasti sesuai gambar",
            f"{_inline_pill('approximate')} perkiraan, periksa sebelum menenun",
            f"{_inline_pill('not_recoverable')} tidak dapat dibaca dari gambar",
        ],
    )
    card_notasi = _info_card(
        "Notasi hitungan",
        [
            '"2 tinggal 3" = angkat 2 helai lungsi, lewati 3 helai.',
            '"(…) ×4" = ulangi isi kurung 4 kali.',
            "■ = angkat (disungkit) · □ = tinggal.",
            "Hitungan dimulai dari helai pertama bagian badan, kiri ke kanan.",
        ],
    )
    right_block: list[Flowable] = (
        _section_heading("Cara membaca lembar ini", [], styles, width=right_w)
        + [card_src, Spacer(1, 3 * mm), card_status, Spacer(1, 3 * mm), card_notasi]
    )

    two_col = Table([[left_block, Spacer(5 * mm, 1), right_block]], colWidths=[left_w, 5 * mm, right_w])
    two_col.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    story.append(two_col)
    story.append(Spacer(1, 6 * mm))

    # Daftar isi pekerjaan
    story.extend(_section_heading("Daftar isi pekerjaan", [], styles))
    toc_rows: list[list[Any]] = [
        [Paragraph("No", styles["th_c"]), Paragraph("Tahap", styles["th"]), Paragraph("Halaman", styles["th_c"]), Paragraph("Selesai", styles["th_c"])],
        [Paragraph("1", styles["td_c"]), Paragraph("Persiapan ukuran, alat, dan bahan", styles["td"]), Paragraph("2", styles["td_c"]), _Checkbox()],
        [Paragraph("2", styles["td_c"]), Paragraph("Mangani: menyusun lungsi", styles["td"]), Paragraph("3", styles["td_c"]), _Checkbox()],
    ]
    step_no = 3
    if lajur_list:
        for idx_l, lt in enumerate(lajur_list):
            toc_rows.append([
                Paragraph(str(step_no), styles["td_c"]),
                Paragraph(f"Lajur {lt.letter}: tanam lidi ({lt.total_lidi} lidi) dan tenun per baris", styles["td"]),
                Paragraph(str(4 + idx_l), styles["td_c"]),
                _Checkbox(),
            ])
            step_no += 1
    else:
        toc_rows.append([
            Paragraph(str(step_no), styles["td_c"]),
            Paragraph("Lajur motif & penanaman lidi", styles["td"]),
            Paragraph("4", styles["td_c"]),
            _Checkbox(),
        ])
        step_no += 1

    toc_rows.extend([
        [Paragraph(str(step_no), styles["td_c"]), Paragraph("Urutan menenun seluruh kain dan ujung kain", styles["td"]), Paragraph(str(pg_urutan), styles["td_c"]), _Checkbox()],
        [Paragraph(str(step_no + 1), styles["td_c"]), Paragraph("Panduan per bagian kain U1 → U2", styles["td"]), Paragraph(f"{pg_bagian_start}–{pg_bagian_end}" if pg_bagian_end > pg_bagian_start else str(pg_bagian_start), styles["td_c"]), _Checkbox()],
        [Paragraph(str(step_no + 2), styles["td_c"]), Paragraph("Catatan budaya, koreksi penenun, jejak data", styles["td"]), Paragraph(str(pg_budaya), styles["td_c"]), _Checkbox()],
    ])
    story.append(_styled_table(toc_rows, [12 * mm, CONTENT_W - 50 * mm, 20 * mm, 18 * mm], center_cols=[0, 2, 3]))
    sections_meta.append({"section": 1, "title": "Identitas Desain", "source": "KG:CQ1"})
    sections_meta.append({"section": 2, "title": "Ringkasan Desain & Gambar", "source": "KG:CQ1 + ModulLidi"})

    # =========================================================================
    # PAGE 2: 1. PERSIAPAN (UKURAN & KERAPATAN, ALAT, BAHAN BENANG)
    # =========================================================================
    story.append(PageBreak())
    story.extend(_page_header("1. Persiapan", "Ukuran, kerapatan, alat, dan bahan", styles))

    story.extend(_section_heading("Ukuran dan kerapatan", ["Asumsi + diisi penenun"], styles))
    p_ukuran = (physical_params or {}).get("ukuran_kain_cm") or ""
    p_lungsi = (physical_params or {}).get("jumlah_benang_lungsi") or ""
    p_pakan = (physical_params or {}).get("kerapatan_pakan_per_cm") or ""
    p_lapis = (physical_params or {}).get("lapis_benang") or ""
    p_waktu = (physical_params or {}).get("estimasi_waktu_tenun") or ""
    dash = "---------------------"
    uk_rows = [
        [Paragraph("Ukuran", styles["th"]), Paragraph("Nilai bawaan", styles["th_c"]), Paragraph("Nilai penenun", styles["th_c"]), Paragraph("Keterangan", styles["th"])],
        [Paragraph("Panjang kain jadi", styles["td"]), Paragraph(f"± {round(guide.length_cm)} cm", styles["td_c"]), Paragraph(_esc(p_ukuran) if p_ukuran else dash, styles["td_c"]), Paragraph("Dihitung dari baris grid & kerapatan pakan", styles["td"])],
        [Paragraph("Lebar kain jadi", styles["td"]), Paragraph(f"± {round(guide.width_cm)} cm", styles["td_c"]), Paragraph(dash, styles["td_c"]), Paragraph("Dihitung dari kolom grid & kerapatan lungsi", styles["td"])],
        [Paragraph("Kerapatan lungsi", styles["td"]), Paragraph(f"{params.kerapatan_lungsi:g} helai/cm", styles["td_c"]), Paragraph(_esc(p_lungsi) if p_lungsi else dash, styles["td_c"]), Paragraph("Menentukan jumlah helai pada bagian Mangani", styles["td"])],
        [Paragraph("Kerapatan pakan", styles["td"]), Paragraph(f"{params.kerapatan_pakan:g} baris/cm", styles["td_c"]), Paragraph(_esc(p_pakan) if p_pakan else dash, styles["td_c"]), Paragraph("Menentukan jumlah baris pada Urutan Menenun", styles["td"])],
        [Paragraph("Lebih panjang lungsi untuk ikatan", styles["td"]), Paragraph(f"{params.lebih_ikatan_cm:g} cm", styles["td_c"]), Paragraph(_esc(p_lapis) if p_lapis else dash, styles["td_c"]), Paragraph("Untuk ikatan di alat tenun dan rambu" + (f" · Waktu: {p_waktu}" if p_waktu else ""), styles["td"])],
    ]
    story.append(_styled_table(uk_rows, [48 * mm, 28 * mm, 34 * mm, CONTENT_W - 110 * mm], center_cols=[1, 2]))
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            f"Kerapatan benang fisik tidak dapat dibaca dari gambar desain ({_inline_pill('not_recoverable')}). "
            "Bila nilai penenun berbeda, jumlah helai dan baris disesuaikan dengan kerapatan aktual di alat tenun.",
            styles["small"],
        )
    )
    story.append(Spacer(1, 5 * mm))
    sections_meta.append({"section": 5, "title": "Skala dan Jumlah Benang", "source": "PhysicalParams_Or_NotAvailable"})

    # Alat
    story.extend(_section_heading("Alat", ["Otomatis dari teknik"], styles))
    weft_yarns = [y for y in guide.yarns if y.weft_rows > 0]
    hasoli_count = max(1, len(weft_yarns))
    hasoli_desc = ", ".join(f"{y.code} ({y.name})" for y in weft_yarns[:4]) or "Pakan dasar"
    lidi_desc = (
        ", ".join(f"Lajur {lt.letter} ({lt.total_lidi} lidi)" for lt in lajur_list) + "; panjang ≥ lebar kain"
        if lajur_list
        else "Tidak diperlukan lidi motif pada desain polos"
    )
    alat_rows = [
        [Paragraph("Alat", styles["th"]), Paragraph("Jumlah", styles["th_c"]), Paragraph("Fungsi pada desain ini", styles["th"]), Paragraph("Siap", styles["th_c"])],
        [Paragraph("Alat tenun gedogan (pamunggungan)", styles["td"]), Paragraph("1", styles["td_c"]), Paragraph("Tenun dasar polos & sungkit", styles["td"]), _Checkbox()],
        [Paragraph("Hasoli (gulungan pakan)", styles["td"]), Paragraph(str(hasoli_count), styles["td_c"]), Paragraph(f"Pakan: {_esc(hasoli_desc)}", styles["td"]), _Checkbox()],
        [Paragraph("Turak / sisir", styles["td"]), Paragraph("1", styles["td_c"]), Paragraph(f"Lebar ±{round(guide.width_cm)} cm, {_format_num_id(guide.grid.shape[1])} lungsi", styles["td"]), _Checkbox()],
        [Paragraph("Balobas (pemukul pakan)", styles["td"]), Paragraph("1", styles["td_c"]), Paragraph("Merapatkan setiap baris pakan", styles["td"]), _Checkbox()],
        [Paragraph("Lidi motif", styles["td"]), Paragraph(str(guide.total_lidi), styles["td_c"]), Paragraph(_esc(lidi_desc), styles["td"]), _Checkbox()],
    ]
    story.append(_styled_table(alat_rows, [52 * mm, 16 * mm, CONTENT_W - 84 * mm, 16 * mm], center_cols=[1, 3]))
    story.append(Spacer(1, 5 * mm))

    # Bahan benang (perkiraan) — Real CIELAB colors + ModulLidi C001-C035
    story.extend(_section_heading("Bahan benang (perkiraan)", ["Dari grid + asumsi kerapatan"], styles))
    benang_rows: list[list[Any]] = [
        [
            Paragraph("Kode", styles["th_c"]),
            Paragraph("Warna & Padanan ModulLidi", styles["th"]),
            Paragraph("Dipakai untuk", styles["th"]),
            Paragraph("Lungsi", styles["th_c"]),
            Paragraph("Panjang", styles["th_c"]),
            Paragraph("Pakan", styles["th_c"]),
        ]
    ]
    for y in guide.yarns[:8]:
        pgrp = pal_by_idx.get(y.color_index)
        cand_str = ""
        if pgrp and pgrp.digital_candidates:
            top_c = pgrp.digital_candidates[0]
            cand_str = f" · ≈{top_c.code}"
        sw_tbl = Table(
            [[_SwatchBox(y.hex), Paragraph(f"{_esc(y.name)} {_esc(y.hex)}{_esc(cand_str)}", styles["td"])]],
            colWidths=[11, 50 * mm],
        )
        sw_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 1), ("RIGHTPADDING", (0, 0), (-1, -1), 1), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        uses_txt = ", ".join(y.uses) if y.uses else ("Warna dominan" if y.color_index == 0 else "Warna motif/aksen")
        benang_rows.append([
            Paragraph(y.code, styles["td_b"]),
            sw_tbl,
            Paragraph(_esc(uses_txt), styles["td"]),
            Paragraph(_format_num_id(y.warp_threads) if y.warp_threads > 0 else "—", styles["td_c"]),
            Paragraph(f"± {_format_num_id(y.warp_length_m)} m" if y.warp_length_m > 0 else "—", styles["td_c"]),
            Paragraph(_format_num_id(y.weft_rows) if y.weft_rows > 0 else "—", styles["td_c"]),
        ])
    story.append(_styled_table(benang_rows, [12 * mm, 55 * mm, CONTENT_W - 121 * mm, 16 * mm, 21 * mm, 17 * mm], center_cols=[0, 3, 4, 5]))
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            "Panjang lungsi = jumlah helai × (panjang kain + lebih ikatan). Kode warna adalah warna digital aktual pada gambar; "
            "kode C001–C035 adalah kandidat padanan terdekat ModulLidi (bukan verifikasi benang fisik) dan tetap dipilih penenun.",
            styles["small"],
        )
    )
    sections_meta.append({"section": 3, "title": "Palet Warna", "source": "KG:CQ8 + CIELAB/CIEDE2000"})
    sections_meta.append({"section": 7, "title": "Panduan Warna Benang", "source": "ModulLidi:C001-C035"})

    # =========================================================================
    # PAGE 3: 2. MANGANI (MENYUSUN LUNGSI) + DIAGRAM TATA LETAK KAIN
    # =========================================================================
    story.append(PageBreak())
    story.extend(_page_header("2. Mangani (menyusun lungsi)", "Susun lungsi dari tepi kiri ke kanan", styles))

    m_left_w = CONTENT_W * 0.54
    m_right_w = CONTENT_W - m_left_w - 6 * mm
    stripe_rows: list[list[Any]] = [
        [
            Paragraph("No", styles["th_c"]),
            Paragraph("Bagian", styles["th"]),
            Paragraph("Warna", styles["th_c"]),
            Paragraph("Lebar", styles["th_c"]),
            Paragraph("Helai", styles["th_c"]),
            Paragraph("Selesai", styles["th_c"]),
        ]
    ]
    total_threads = 0
    total_w_cm = 0.0
    for st in guide.stripes[:16]:
        y = yarn_by_idx.get(st.color_index)
        sw = Table(
            [[_SwatchBox(y.hex if y else "#CCCCCC", size=7.5), Paragraph(y.code if y else "-", styles["td"])]],
            colWidths=[10, 12 * mm],
        )
        sw.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 1), ("RIGHTPADDING", (0, 0), (-1, -1), 1), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        stripe_rows.append([
            Paragraph(str(st.order), styles["td_c"]),
            Paragraph(_esc(st.part), styles["td"]),
            sw,
            Paragraph(f"{_format_num_id(st.width_cm, 1)} cm", styles["td_c"]),
            Paragraph(_format_num_id(st.threads), styles["td_c"]),
            _Checkbox(),
        ])
        total_threads += st.threads
        total_w_cm += st.width_cm
    stripe_rows.append([
        Paragraph("Total", styles["td_b"]),
        Paragraph("", styles["td"]),
        Paragraph("", styles["td"]),
        Paragraph(f"{_format_num_id(total_w_cm, 1)} cm", styles["td_b"]),
        Paragraph(_format_num_id(total_threads), styles["td_b"]),
        Paragraph("", styles["td"]),
    ])
    t_mangani = _styled_table(
        stripe_rows,
        [13 * mm, m_left_w - 72 * mm, 16 * mm, 15 * mm, 13 * mm, 15 * mm],
        has_total_row=True,
        center_cols=[0, 2, 3, 4, 5],
    )
    check_box = Table(
        [[Paragraph("<b>Pemeriksaan:</b> setelah mangani, hitung ulang helai bagian badan agar selaras dengan lebar unit motif dan tidak terpotong di tepi.", styles["body"])]],
        colWidths=[m_left_w],
    )
    check_box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT_BG), ("BOX", (0, 0), (-1, -1), 0.5, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))

    m_left: list[Flowable] = (
        _section_heading("Susunan lungsi", ["Otomatis"], styles, width=m_left_w)
        + [
            t_mangani,
            Spacer(1, 2.5 * mm),
            Paragraph(
                f"Lebar dihitung dari proporsi lajur pada grid ({profile.grid_reference.cols} kolom) dan kerapatan lungsi di hlm. 2. Status {_inline_pill(lidi_status)}.",
                styles["small"],
            ),
            Spacer(1, 3.5 * mm),
            check_box,
        ]
    )

    m_right: list[Flowable] = []
    diag_bytes = _render_fabric_layout_diagram(guide)
    if diag_bytes:
        rl_diag = RLImage(io.BytesIO(diag_bytes))
        scale = min((m_right_w - 2 * mm) / rl_diag.imageWidth, 160 * mm / rl_diag.imageHeight)
        rl_diag.drawWidth = rl_diag.imageWidth * scale
        rl_diag.drawHeight = rl_diag.imageHeight * scale
        m_right.append(rl_diag)
        m_right.append(Spacer(1, 2 * mm))
        m_right.append(Paragraph("Gambar 1. Tata letak kain dari ujung ke ujung<br/>(U = ujung, A/B/C = lajur motif)", styles["caption"]))

    m_grid = Table([[m_left, Spacer(6 * mm, 1), m_right]], colWidths=[m_left_w, 6 * mm, m_right_w])
    m_grid.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    story.append(m_grid)
    sections_meta.append({"section": 4, "title": "Grid dan Urutan", "source": f"Artifact:{profile.grid_reference.artifact_path}"})

    # =========================================================================
    # PAGES 4+: LAJUR MOTIF (GRID UNIT, PENANAMAN LIDI, TENUN PER BARIS)
    # =========================================================================
    chapter_no = 3
    if lajur_list:
        for lt in lajur_list:
            story.append(PageBreak())
            u0 = next((u for u in lt.units if u.same_as is None), lt.units[0])
            sub = f"{lt.title} · {lt.total_lidi} lidi · unit {u0.width} helai × {u0.unit_rows} baris · diulang {u0.repeats} kali"
            story.extend(_page_header(f"{chapter_no}. Lajur {lt.letter}", sub, styles))
            chapter_no += 1

            # Grid unit motif diagram
            story.extend(_section_heading("Grid unit motif", ["Otomatis"], styles))
            unit_bytes = _render_motif_unit_grid(u0, guide)
            if unit_bytes:
                rl_u = RLImage(io.BytesIO(unit_bytes))
                sc = min(CONTENT_W / rl_u.imageWidth, 62 * mm / rl_u.imageHeight, 1.0)
                rl_u.drawWidth = rl_u.imageWidth * sc
                rl_u.drawHeight = rl_u.imageHeight * sc
                wrap_img = Table([[rl_u]], colWidths=[CONTENT_W])
                wrap_img.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
                story.append(wrap_img)
                story.append(Paragraph("B = baris pakan · L/A = nomor lidi yang diangkat pada baris tersebut.", styles["caption"]))
                story.append(Spacer(1, 3 * mm))

            # Penanaman lidi table
            story.extend(_section_heading("Penanaman lidi", ["Otomatis", lt.status], styles))
            lidi_rows: list[list[Any]] = [
                [
                    Paragraph("Lidi", styles["th_c"]),
                    Paragraph("Pola (■ angkat, □ tinggal)", styles["th"]),
                    Paragraph("Hitungan", styles["th"]),
                    Paragraph("Dipakai di baris", styles["th_c"]),
                    Paragraph("Frek.", styles["th_c"]),
                ]
            ]
            for ld in u0.lidi[:16]:
                row_str = ", ".join(str(r) for r in ld.rows[:6]) + ("…" if len(ld.rows) > 6 else "")
                lidi_rows.append([
                    Paragraph(_esc(ld.name), styles["td_b"]),
                    _LidiPatternStrip(ld.bits, max_width=46 * mm),
                    Paragraph(_esc(ld.notation), styles["td"]),
                    Paragraph(row_str, styles["td_c"]),
                    Paragraph(str(len(ld.rows)), styles["td_c"]),
                ])
            if len(lidi_rows) == 1:
                lidi_rows.append([Paragraph("-", styles["td_c"]), Paragraph("Tidak ada pola lidi terdeteksi", styles["small"]), Paragraph("-", styles["td"]), Paragraph("-", styles["td_c"]), Paragraph("0", styles["td_c"])])
            story.append(_styled_table(lidi_rows, [14 * mm, 50 * mm, CONTENT_W - 102 * mm, 24 * mm, 14 * mm], center_cols=[0, 3, 4]))
            story.append(Spacer(1, 4 * mm))

            # Tenun per baris (1 unit)
            story.extend(_section_heading("Tenun per baris (1 unit)", ["Otomatis"], styles))
            dasar_y = yarn_by_idx.get(u0.dasar_color)
            sungkit_y = yarn_by_idx.get(u0.sungkit_colors[0]) if u0.sungkit_colors else None
            dasar_lbl = f"{dasar_y.code}" if dasar_y else "W1"
            sungkit_lbl = f"{sungkit_y.code}" if sungkit_y else "W2"

            tenun_rows: list[list[Any]] = [
                [Paragraph("Baris", styles["th_c"]), Paragraph("Lidi", styles["th_c"]), Paragraph("Langkah", styles["th"]), Paragraph("Selesai", styles["th_c"])]
            ]
            for r_idx, ld_name in enumerate(u0.row_lidi[:16], start=1):
                if ld_name == "-":
                    step_txt = f"Tenun polos: masukkan 1 pakan dasar {dasar_lbl} → rapatkan dengan balobas"
                else:
                    step_txt = f"Angkat lidi {ld_name} → masukkan pakan sungkit {sungkit_lbl} → turunkan lidi → masukkan 1 pakan dasar {dasar_lbl} → rapatkan dengan balobas"
                tenun_rows.append([
                    Paragraph(str(r_idx), styles["td_c"]),
                    Paragraph(_esc(ld_name), styles["td_b"]),
                    Paragraph(_esc(step_txt), styles["td"]),
                    _Checkbox(),
                ])
            story.append(_styled_table(tenun_rows, [14 * mm, 16 * mm, CONTENT_W - 46 * mm, 16 * mm], center_cols=[0, 1, 3]))
            if len(u0.row_lidi) > 16:
                story.append(Spacer(1, 1.5 * mm))
                story.append(Paragraph(f"Menampilkan 16 dari {len(u0.row_lidi)} baris unit. Ulangi pola sesuai urutan lidi pada grid.", styles["small"]))

            # Penghitung pengulangan
            rep_cols = min(max(1, u0.repeats), 10)
            story.append(Spacer(1, 3.5 * mm))
            story.extend(_section_heading("Penghitung pengulangan", ["Diisi penenun"], styles))
            rep_hdr = [Paragraph("Lajur", styles["th"])] + [Paragraph(str(i), styles["th_c"]) for i in range(1, rep_cols + 1)]
            occ_codes = [s.code for s in guide.sections if s.lajur_letter == lt.letter] or [f"{lt.letter}1"]
            rep_rows: list[list[Any]] = [rep_hdr]
            for oc in occ_codes[:4]:
                rep_rows.append([Paragraph(oc, styles["td_b"])] + [_Checkbox() for _ in range(rep_cols)])
            cw = (CONTENT_W - 22 * mm) / rep_cols
            story.append(_styled_table(rep_rows, [22 * mm] + [cw] * rep_cols, center_cols=list(range(1, rep_cols + 1))))
    else:
        story.append(PageBreak())
        story.extend(_page_header(f"{chapter_no}. Lajur Motif & Penanaman Lidi", "Ringkasan lajur hasil ekstraksi", styles))
        chapter_no += 1
        story.append(
            Paragraph(
                f"Status keterpulihan grid desain ini adalah {_inline_pill(profile.recoverability_status)}. "
                "Tidak ditemukan pengulangan unit lidi otomatis yang cukup jelas; penenun dapat merujuk citra asli dan tabel lajur tekstil.",
                styles["body"],
            )
        )
    sections_meta.append({"section": 6, "title": "Instruksi Pengerjaan", "source": "KG:CQ4"})

    # =========================================================================
    # URUTAN MENENUN SELURUH KAIN
    # =========================================================================
    story.append(PageBreak())
    story.extend(_page_header(f"{chapter_no}. Urutan menenun seluruh kain", "Dari ujung awal ke ujung akhir", styles))
    sec_urutan_no = chapter_no
    chapter_no += 1

    story.extend(_section_heading("Urutan bagian", ["Otomatis", "Asumsi kerapatan"], styles))
    ur_rows: list[list[Any]] = [
        [
            Paragraph("Kode", styles["th_c"]),
            Paragraph("Bagian", styles["th"]),
            Paragraph("Teknik", styles["th"]),
            Paragraph("Panjang (cm)", styles["th_c"]),
            Paragraph("Baris pakan", styles["th_c"]),
            Paragraph("Keterangan", styles["th"]),
            Paragraph("Selesai", styles["th_c"]),
        ]
    ]
    total_len_cm = 0.0
    for sec in guide.sections[:24]:
        if sec.kind == "ujung":
            len_cm = params.ujung_cm
            teknik = "—"
            baris_str = "—"
            ket = "Tidak ditenun; sisa lungsi dipilin"
        elif sec.kind == "lajur":
            len_cm = round(sec.rows / params.kerapatan_pakan, 1)
            lt_match = next((lt for lt in lajur_list if lt.letter == sec.lajur_letter), None)
            teknik = f"Sungkit {lt_match.total_lidi} lidi" if lt_match else "Sungkit"
            baris_str = _format_num_id(sec.rows)
            ket = "Pola dibalik (simetris)" if sec.reverse else "Sesuai tabel lajur"
        else:
            len_cm = round(sec.rows / params.kerapatan_pakan, 1)
            y = yarn_by_idx.get(sec.color_index) if sec.color_index is not None else None
            teknik = f"Polos {y.code}" if y else "Polos"
            baris_str = _format_num_id(sec.rows)
            ket = "Tanpa lidi"
        total_len_cm += len_cm
        ur_rows.append([
            Paragraph(sec.code, styles["td_b"]),
            Paragraph(_esc(sec.title), styles["td"]),
            Paragraph(_esc(teknik), styles["td"]),
            Paragraph(_format_num_id(len_cm, 1), styles["td_c"]),
            Paragraph(baris_str, styles["td_c"]),
            Paragraph(_esc(ket), styles["td"]),
            _Checkbox(),
        ])
    ur_rows.append([
        Paragraph("Total", styles["td_b"]),
        Paragraph("", styles["td"]),
        Paragraph("", styles["td"]),
        Paragraph(f"{_format_num_id(total_len_cm, 1)}", styles["td_b"]),
        Paragraph(_format_num_id(guide.grid.shape[0]), styles["td_b"]),
        Paragraph("", styles["td"]),
        Paragraph("", styles["td"]),
    ])
    story.append(_styled_table(ur_rows, [14 * mm, 30 * mm, 28 * mm, 20 * mm, 20 * mm, CONTENT_W - 126 * mm, 14 * mm], has_total_row=True, center_cols=[0, 3, 4, 6]))
    story.append(Spacer(1, 5 * mm))

    story.extend(_section_heading("Ujung kain", ["Asumsi", "Diisi penenun"], styles))
    uj_box = Table(
        [[Paragraph(f"Sisakan ± {params.ujung_cm:g} cm lungsi tanpa tenunan di kedua ujung untuk sirat atau rambu. Teknik sirat tidak terbaca dari gambar desain.<br/><br/><b>Teknik ujung yang dipakai:</b> ________________________________________________", styles["body"])]],
        colWidths=[CONTENT_W],
    )
    uj_box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    story.append(uj_box)

    # =========================================================================
    # PANDUAN PER BAGIAN KAIN (U1 -> U2) WORK CARDS
    # =========================================================================
    story.append(PageBreak())
    story.extend(_page_header(f"{sec_urutan_no}b. Panduan per bagian kain", "Kerjakan berurutan dari U1 sampai U2 · centang setiap bagian yang selesai", styles))
    story.append(
        Paragraph(
            "Lungsi mangani dan lidi ditanam per lajur. Bagian P (badan polos) berada di antara lajur motif. "
            "Panjang dihitung dari kerapatan pakan pada halaman Persiapan; bila nilai penenun berbeda, jumlah baris disesuaikan.",
            styles["small"],
        )
    )
    story.append(Spacer(1, 3 * mm))

    cum_cm = 0.0
    display_sections = guide.sections[:16]
    for s_idx, sec in enumerate(display_sections):
        sec_len = params.ujung_cm if sec.kind == "ujung" else round(sec.rows / params.kerapatan_pakan, 1)
        start_cm = cum_cm
        end_cm = cum_cm + sec_len
        cum_cm = end_cm
        next_sec = display_sections[s_idx + 1] if s_idx + 1 < len(display_sections) else None
        next_txt = f"{next_sec.code} · {next_sec.title}" if next_sec else "Kain selesai: lepas dari alat, kerjakan ujung U1 dan U2"

        if sec.kind == "ujung":
            teknik_s, pakan_s, lidi_s = "—", "—", "—"
            prep_txt = f"1. Sisakan lungsi tanpa tenunan sepanjang {params.ujung_cm:g} cm dari ujung.<br/>2. Ikat sementara lungsi per kelompok ±12 helai agar tidak terurai."
            step_txt = "1. Jangan masukkan pakan pada bagian ini.<br/>2. Setelah kain selesai dan dilepas dari alat, pilin atau buat sirat sesuai kebiasaan penenun."
            chk_txt = f"Panjang sisa lungsi ±{params.ujung_cm:g} cm dan ikatan rapi."
            baris_hdr = "—"
        elif sec.kind == "lajur":
            lt_m = next((lt for lt in lajur_list if lt.letter == sec.lajur_letter), None)
            teknik_s = f"Sungkit Lajur {sec.lajur_letter}"
            sung_y = yarn_by_idx.get(lt_m.sungkit_colors[0]) if lt_m and lt_m.sungkit_colors else None
            das_y = yarn_by_idx.get(lt_m.dasar_color) if lt_m else (guide.yarns[0] if guide.yarns else None)
            pakan_s = f"{sung_y.code} {sung_y.name} {sung_y.hex} (sungkit) + {f'{das_y.code} {das_y.name} {das_y.hex}' if das_y else 'W1'} (dasar)" if sung_y else (f"{das_y.code} {das_y.name} {das_y.hex}" if das_y else "W1")
            lidi_s = f"{lt_m.total_lidi} lidi" if lt_m else "Sesuai pola"
            prep_txt = f"1. Tanam lidi Lajur {sec.lajur_letter} di belakang sisir sesuai tabel Penanaman Lidi.<br/>2. Siapkan hasoli benang sungkit dan pakan dasar.<br/>3. Tenun 2 baris polos sebagai garis awal."
            step_txt = f"1. Kerjakan baris sesuai tabel Tenun per Baris Lajur {sec.lajur_letter} ({sec.rows} baris total).<br/>2. Centang kotak pengulangan setiap unit selesai.<br/>3. Tenun 2 baris polos sebagai garis akhir."
            chk_txt = f"Motif Lajur {sec.lajur_letter} rata dan lurus; panjang ±{_format_num_id(sec_len, 1)} cm. Cabut lidi setelah selesai."
            baris_hdr = f"{_format_num_id(sec.rows)} baris"
        else:
            y = yarn_by_idx.get(sec.color_index) if sec.color_index is not None else (guide.yarns[0] if guide.yarns else None)
            teknik_s = f"Polos {y.code}" if y else "Polos"
            pakan_s = f"{y.code} {y.name} {y.hex}" if y else "W1"
            lidi_s = "Tidak ada"
            prep_txt = f"1. Siapkan hasoli berisi pakan {pakan_s}."
            step_txt = f"1. Tenun polos: buka mulut lungsi, masukkan pakan {y.code if y else 'W1'}, rapatkan dengan balobas.<br/>2. Ulangi bergantian sampai {_format_num_id(sec.rows)} baris (±{_format_num_id(sec_len, 1)} cm)."
            chk_txt = f"Ukur panjang bagian ±{_format_num_id(sec_len, 1)} cm; tepi kain lurus dan tidak menyempit."
            baris_hdr = f"{_format_num_id(sec.rows)} baris"

        inner_w = CONTENT_W - 14
        code_pill = Table([[Paragraph(_esc(sec.code), styles["code_badge"])]], colWidths=[11 * mm])
        code_pill.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BLUE), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))

        top_row = Table(
            [[
                code_pill,
                Paragraph(
                    f"<b>{_esc(sec.title)}</b>  <font color='{MUTED_HEX}'>{_format_num_id(start_cm, 0)}–{_format_num_id(end_cm, 0)} cm dari ujung awal · {_format_num_id(sec_len, 1)} cm · {baris_hdr}</font>",
                    styles["body"],
                ),
                _Checkbox(),
            ]],
            colWidths=[13 * mm, inner_w - 23 * mm, 10 * mm],
        )
        top_row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (2, 0), (2, 0), "RIGHT"), ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))

        meta_strip = Table(
            [[
                Paragraph("Teknik", styles["small"]), Paragraph(_esc(teknik_s), styles["small_ink"]),
                Paragraph("Pakan", styles["small"]), Paragraph(_esc(pakan_s), styles["small_ink"]),
                Paragraph("Lidi", styles["small"]), Paragraph(_esc(lidi_s), styles["small_ink"]),
            ]],
            colWidths=[13 * mm, 32 * mm, 12 * mm, inner_w - 93 * mm, 10 * mm, 26 * mm],
        )
        meta_strip.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.35, LINE), ("BACKGROUND", (0, 0), (0, 0), SOFT_BG), ("BACKGROUND", (2, 0), (2, 0), SOFT_BG), ("BACKGROUND", (4, 0), (4, 0), SOFT_BG), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]))

        body_cols = Table(
            [[
                Paragraph(f"<b>Persiapan</b><br/>{prep_txt}", styles["small_ink"]),
                Paragraph(f"<b>Langkah</b><br/>{step_txt}", styles["small_ink"]),
            ]],
            colWidths=[inner_w * 0.48, inner_w * 0.52],
        )
        body_cols.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))

        chk_bar = Table(
            [[Paragraph(f"<b>Periksa:</b> {_esc(chk_txt)}  →  <b>Lanjut ke:</b> {_esc(next_txt)}", styles["small_ink"])]],
            colWidths=[inner_w],
        )
        chk_bar.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), OK_BG), ("BOX", (0, 0), (-1, -1), 0.45, OK_BORDER), ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]))

        card_inner = Table([[top_row], [meta_strip], [body_cols], [chk_bar]], colWidths=[inner_w + 8])
        card_inner.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        story.append(KeepTogether([_SectionWorkCard(card_inner, CONTENT_W), Spacer(1, 3.2 * mm)]))

    # =========================================================================
    # FINAL PAGE: CATATAN BUDAYA, KOREKSI PENENUN, & JEJAK DATA
    # =========================================================================
    story.append(PageBreak())
    story.extend(_page_header(f"{chapter_no}. Catatan budaya dan koreksi", "Hanya klaim berstatus Bersumber atau Terkonfirmasi", styles))

    story.extend(_section_heading("Catatan budaya", ["Knowledge Graph"], styles))
    claim_ids_used: list[str] = []
    cult_rows: list[list[Any]] = [
        [Paragraph("Klaim", styles["th"]), Paragraph("Status", styles["th_c"]), Paragraph("Sumber", styles["th"])]
    ]
    for r in cb4_rows[:6]:
        cid = r.get("claimId") or ""
        claim_ids_used.append(cid)
        st_lbl = r.get("status") or "Bersumber"
        src_lbl = f"{r.get('sourceTitle') or 'Ulospedia'} ({cid})" if cid else (r.get("sourceTitle") or "Ulospedia")
        cult_rows.append([
            Paragraph(_esc(r.get("statement") or "-"), styles["td"]),
            _Pill(st_lbl if st_lbl in PILL_STYLES else "Bersumber", font_size=6.8),
            Paragraph(_esc(src_lbl), styles["td"]),
        ])
    if ml_char and guide.yarns:
        dom_y = guide.yarns[0]
        dom_p = pal_by_idx.get(dom_y.color_index)
        de_str = f"ΔE00 = {dom_p.digital_candidates[0].delta_e00:.1f}" if dom_p and dom_p.digital_candidates else "CIELAB"
        cult_rows.append([
            Paragraph(
                f"Warna dominan desain ({dom_y.code}: {_esc(dom_y.name)}) dibandingkan terhadap karakter referensi {_esc(ml_char.name)}: {_esc(ml_char.warna_dominasi)}.",
                styles["td"],
            ),
            _Pill("Relasi approximate", font_size=6.8),
            Paragraph(f"C1 ↔ ModulLidi characteristic, {de_str}", styles["td"]),
        ])
    if len(cult_rows) == 1:
        cult_rows.append([
            Paragraph(
                f"Belum terdapat klaim budaya berstatus Bersumber atau Terkonfirmasi di Oxigraph untuk jenis ulos '{_esc(profile.ulos_type)}'. Sistem tidak menyimpulkan makna budaya dari fitur visual.",
                styles["td"],
            ),
            _Pill("not_applicable", font_size=6.8),
            Paragraph("Oxigraph SPARQL CB4", styles["td"]),
        ])
    story.append(_styled_table(cult_rows, [CONTENT_W - 76 * mm, 28 * mm, 48 * mm], center_cols=[1]))
    story.append(Spacer(1, 5 * mm))
    sections_meta.append({"section": 8, "title": "Keterangan Budaya", "source": "KG:CB4"})

    # Koreksi penenun (writable blank table)
    story.extend(_section_heading("Koreksi penenun", ["Diisi penenun"], styles))
    kor_rows: list[list[Any]] = [
        [Paragraph("Halaman / bagian", styles["th"]), Paragraph("Koreksi", styles["th"]), Paragraph("Nama / tanggal", styles["th"])],
    ]
    for _ in range(4):
        kor_rows.append([Paragraph(" ", styles["td"]), Paragraph(" ", styles["td"]), Paragraph(" ", styles["td"])])
    t_kor = Table(kor_rows, colWidths=[32 * mm, CONTENT_W - 76 * mm, 44 * mm], rowHeights=[None, 11 * mm, 11 * mm, 11 * mm, 11 * mm])
    t_kor.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), HEAD_BG), ("GRID", (0, 0), (-1, -1), 0.45, LINE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story.append(t_kor)
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph("Koreksi dimasukkan kembali ke sistem sebagai provenance dan tidak menimpa hasil ekstraksi.", styles["small"]))
    story.append(Spacer(1, 5 * mm))

    # Jejak data (PROV-O + SPARQL Traceability)
    prov = profile.provenance
    story.extend(_section_heading("Jejak data", [], styles))
    jejak_rows = [
        [Paragraph("Bagian lembar", styles["th"]), Paragraph("Asal data", styles["th"])],
        [Paragraph("Ringkasan, palet benang", styles["td"]), Paragraph(f"dtn:{_esc(profile.design_id)}/fitur/C1–C4 · prov:wasGeneratedBy {_esc(prov.activity_id)} · CQ8 ({len(cq8_rows)})", styles["td"])],
        [Paragraph("Mangani, urutan bagian", styles["td"]), Paragraph(f"dtn:{_esc(profile.design_id)}/grid ({_esc(Path(profile.grid_reference.artifact_path).name)}) · S1–S5 · CQ1 ({len(cq1_rows)})", styles["td"])],
        [Paragraph("Lajur motif & lidi", styles["td"]), Paragraph(f"dtn:{_esc(profile.design_id)}/PemakaianLidi · prov:wasDerivedFrom grid · CQ4 ({len(cq4_rows)})", styles["td"])],
        [Paragraph("Catatan budaya", styles["td"]), Paragraph(f"dtn:{_esc(profile.ulos_type)}/klaim/* · Oxigraph SPARQL CB4 ({len(cb4_rows)} klaim)", styles["td"])],
        [Paragraph("Nilai asumsi & konfigurasi", styles["td"]), Paragraph(f"Konfigurasi v{_esc(profile.configuration_version)} (hash {_esc(prov.config_hash)}) · Agen {_esc(prov.agent_id)}", styles["td"])],
    ]
    story.append(_styled_table(jejak_rows, [46 * mm, CONTENT_W - 46 * mm]))
    sections_meta.append({"section": 9, "title": "Validasi dan Catatan", "source": f"PROV-O:{prov.activity_id}"})

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Lembar Panduan Kerja Penenun — {design_id}",
    )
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
