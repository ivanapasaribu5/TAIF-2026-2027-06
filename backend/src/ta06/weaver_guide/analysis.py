"""Derive a weaver's work guide (lungsi, lajur, lidi, bahan) from an extracted digital grid.

Conventions (all flagged as asumsi in the PDF):
- rows = baris pakan, columns = helai lungsi; a clearly landscape design with many rows is transposed so the
  textile length runs top-to-bottom (Modul Lidi strips, which have only a few rows, keep their rows as pakan)
- 1 grid cell = 1 helai lungsi x 1 baris pakan, so physical size = cells / kerapatan
- the ground color of each warp thread (column) is its most common color; any other color in that
  column is motif (benang disungkit, lifted with a lidi)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ta06.features.color_names import color_name_id
from ta06.profiles.schema import FeatureProfile

MAX_LIDI_LISTED = 60
UNIT_VIEW_COLS = 64


@dataclass
class GuideParams:
    kerapatan_lungsi: float = 12.0  # helai per cm
    kerapatan_pakan: float = 10.0  # baris per cm
    lebih_ikatan_cm: float = 30.0  # extra warp length for tying
    ujung_cm: float = 6.0  # unwoven fringe (sirat/rambu) at each end


@dataclass
class Yarn:
    code: str  # W1, W2, ...
    color_index: int
    name: str
    hex: str
    rgb: tuple[int, int, int]
    warp_threads: int = 0
    warp_length_m: float = 0.0
    weft_rows: int = 0
    uses: list[str] = field(default_factory=list)


@dataclass
class WarpStripe:
    order: int
    part: str
    color_index: int
    threads: int
    width_cm: float


@dataclass
class Lidi:
    name: str  # L1, L2, ...
    bits: str  # "1" = angkat (disungkit), "0" = tinggal
    notation: str
    rows: list[int]  # 1-based rows inside one unit
    lifted: int


@dataclass
class LajurType:
    letter: str
    title: str
    unit_rows: int
    unit_cols: int
    repeats: int
    remainder_rows: int
    lidi: list[Lidi]
    row_lidi: list[str]  # lidi name per unit row
    unit_grid: list[list[int]]  # color indices of one unit (rows x min(cols, unit display))
    unit_motif: list[list[bool]]
    sungkit_colors: list[int]
    dasar_color: int
    status: str
    lidi_truncated: bool = False
    view_col_start: int = 0
    total_lidi: int = 0


@dataclass
class Section:
    code: str
    kind: str  # "ujung" | "polos" | "lajur" | "garis"
    title: str
    row_start: int
    row_end: int  # exclusive
    color_index: int | None = None  # pakan color for polos/garis
    lajur_letter: str | None = None

    @property
    def rows(self) -> int:
        return self.row_end - self.row_start


@dataclass
class WeaverGuide:
    profile: FeatureProfile
    params: GuideParams
    grid: np.ndarray  # rows x cols color indices, length along rows
    palette: dict[int, dict[str, Any]]
    transposed: bool
    warp_ground: np.ndarray
    motif: np.ndarray
    stripes: list[WarpStripe]
    sections: list[Section]
    lajur_types: dict[str, LajurType]
    yarns: list[Yarn]
    yarn_code: dict[int, str]
    width_cm: float
    length_cm: float
    grid_status: str
    lidi_status: str

    @property
    def total_lidi(self) -> int:
        return sum(t.total_lidi for t in self.lajur_types.values())

    def color_label(self, idx: int | None) -> str:
        if idx is None:
            return "-"
        return f"{self.yarn_code.get(idx, '?')} {self.palette[idx]['name'].lower()}"


# --- helpers -------------------------------------------------------------------------------


def lidi_notation(bits: str) -> str:
    """'0011' -> 'tinggal 2, 2'; runs '2 tinggal 3' = angkat 2 lewati 3, with (..) xN for repeats."""
    tokens: list[str] = []
    i, n = 0, len(bits)
    if n and bits[0] == "0":
        j = i
        while j < n and bits[j] == "0":
            j += 1
        tokens.append(f"tinggal {j - i}")
        i = j
    while i < n:
        j = i
        while j < n and bits[j] == "1":
            j += 1
        up = j - i
        k = j
        while k < n and bits[k] == "0":
            k += 1
        down = k - j
        tokens.append(f"{up} tinggal {down}" if down else f"{up}")
        i = k
    return ", ".join(_compress(tokens))


def _compress(tokens: list[str]) -> list[str]:
    """collapse repeated token groups (length 1-3) into '(a, b) ×N'."""
    out: list[str] = []
    i = 0
    while i < len(tokens):
        best = (1, 1)  # (group length, repeats)
        for g in (1, 2, 3):
            grp = tokens[i:i + g]
            if len(grp) < g:
                break
            r = 1
            while tokens[i + r * g:i + (r + 1) * g] == grp:
                r += 1
            if r >= 2 and r * g > best[0] * best[1]:
                best = (g, r)
        g, r = best
        if r >= 2:
            out.append(f"({', '.join(tokens[i:i + g])}) ×{r}")
            i += g * r
        else:
            out.append(tokens[i])
            i += 1
    return out


def _smallest_period(rows: np.ndarray) -> int:
    """smallest p such that rows[i] == rows[i % p] for every i (rows: n x m bool/int)."""
    n = len(rows)
    for p in range(1, n + 1):
        if all(np.array_equal(rows[i], rows[i % p]) for i in range(p, n)):
            return p
    return n


def _mode(values: np.ndarray) -> int:
    vals, counts = np.unique(values, return_counts=True)
    return int(vals[int(np.argmax(counts))])


def _load_grid(profile: FeatureProfile) -> tuple[np.ndarray, dict[int, dict[str, Any]]]:
    art = Path(profile.grid_reference.artifact_path)
    if not art.exists():
        raise ValueError("Artefak grid digital tidak ditemukan. Ekstrak ulang gambar desain.")
    data = json.loads(art.read_text(encoding="utf-8"))
    grid = np.array(data["color_index_grid"], dtype=int)
    palette: dict[int, dict[str, Any]] = {}
    for p in data.get("palette", []):
        rgb = tuple(int(v) for v in p["rgb"])
        palette[int(p["color_index"])] = {
            "hex": p["hex"],
            "rgb": rgb,
            "name": p.get("name") or color_name_id(rgb),
        }
    for idx in np.unique(grid):
        palette.setdefault(int(idx), {"hex": "#CCCCCC", "rgb": (204, 204, 204), "name": "Tidak diketahui"})
    return grid, palette


# --- main analysis ------------------------------------------------------------------------


def build_guide(profile: FeatureProfile, params: GuideParams | None = None) -> WeaverGuide:
    prm = params or GuideParams()
    grid, palette = _load_grid(profile)
    transposed = grid.shape[1] > 1.5 * grid.shape[0] and grid.shape[0] > 50
    if transposed:
        grid = grid.T
    rows, cols = grid.shape

    warp_ground = _warp_ground(grid)
    motif = grid != warp_ground[None, :]

    stripes = _warp_stripes(warp_ground, prm)
    sections, lajur_types = _sections(grid, motif, warp_ground, profile, prm)

    width_cm = cols / prm.kerapatan_lungsi
    woven_cm = rows / prm.kerapatan_pakan
    length_cm = woven_cm + 2 * prm.ujung_cm

    yarns, yarn_code = _yarns(grid, motif, warp_ground, sections, lajur_types, palette, length_cm, prm)

    grid_status = profile.grid_reference.recoverability_status
    lidi_status = "exact" if grid_status == "exact" else ("not_recoverable" if grid_status == "not_recoverable" else "approximate")
    if any(t.status != "exact" for t in lajur_types.values()) and lidi_status == "exact":
        lidi_status = "approximate"

    return WeaverGuide(
        profile=profile,
        params=prm,
        grid=grid,
        palette=palette,
        transposed=transposed,
        warp_ground=warp_ground,
        motif=motif,
        stripes=stripes,
        sections=sections,
        lajur_types=lajur_types,
        yarns=yarns,
        yarn_code=yarn_code,
        width_cm=width_cm,
        length_cm=length_cm,
        grid_status=grid_status,
        lidi_status=lidi_status,
    )


def _warp_ground(grid: np.ndarray) -> np.ndarray:
    """per-column ground color; short strips (e.g. Modul Lidi) or columns without a clear majority
    fall back to the global ground, so dense motif columns are not mistaken for warp stripes."""
    rows, cols = grid.shape
    global_ground = _mode(grid)
    if rows < 50:
        return np.full(cols, global_ground)
    out = np.empty(cols, dtype=int)
    for c in range(cols):
        vals, cnt = np.unique(grid[:, c], return_counts=True)
        k = int(np.argmax(cnt))
        out[c] = int(vals[k]) if cnt[k] >= 0.6 * rows else global_ground
    return out


def _warp_stripes(warp_ground: np.ndarray, prm: GuideParams) -> list[WarpStripe]:
    runs: list[list[int]] = []  # [color, count]
    for c in warp_ground:
        if runs and runs[-1][0] == int(c):
            runs[-1][1] += 1
        else:
            runs.append([int(c), 1])
    # absorb 1-thread specks (jpeg noise) into the previous stripe
    merged: list[list[int]] = []
    for color, n in runs:
        if merged and n == 1 and len(runs) > 3:
            merged[-1][1] += 1
        elif merged and merged[-1][0] == color:
            merged[-1][1] += n
        else:
            merged.append([color, n])
    widest = int(np.argmax([n for _, n in merged])) if merged else 0
    out: list[WarpStripe] = []
    for i, (color, n) in enumerate(merged):
        if i == widest:
            part = "Badan"
        elif i == 0:
            part = "Tepi kiri"
        elif i == len(merged) - 1:
            part = "Tepi kanan"
        else:
            part = "Garis lungsi"
        out.append(WarpStripe(i + 1, part, color, n, n / prm.kerapatan_lungsi))
    return out


def _row_kinds(grid: np.ndarray, motif: np.ndarray) -> list[str]:
    rows, cols = grid.shape
    min_cells = max(1, int(cols * 0.005))
    kinds = []
    for r in range(rows):
        m = motif[r]
        n = int(m.sum())
        if n < min_cells:
            kinds.append("polos")
            continue
        # a weft stripe: one non-ground color across (almost) the whole width
        if n >= 0.8 * cols:
            vals, cnt = np.unique(grid[r][m], return_counts=True)
            if cnt.max() >= 0.9 * n:
                kinds.append("garis")
                continue
        kinds.append("motif")
    return kinds


def _sections(
    grid: np.ndarray,
    motif: np.ndarray,
    warp_ground: np.ndarray,
    profile: FeatureProfile,
    prm: GuideParams,
) -> tuple[list[Section], dict[str, LajurType]]:
    rows = grid.shape[0]
    kinds = _row_kinds(grid, motif)

    # group rows; short plain gaps (<= 2 rows) inside a motif band belong to that band
    spans: list[list[Any]] = []  # [kind, start, end, color]
    for r, k in enumerate(kinds):
        color = _mode(grid[r]) if k != "motif" else None
        if k == "garis":
            color = _mode(grid[r][motif[r]])
        if spans and spans[-1][0] == k and (k == "motif" or spans[-1][3] == color):
            spans[-1][2] = r + 1
        else:
            spans.append([k, r, r + 1, color])
    merged: list[list[Any]] = []
    for sp in spans:
        if (
            merged
            and sp[0] == "motif"
            and len(merged) >= 2
            and merged[-1][0] == "polos"
            and merged[-2][0] == "motif"
            and merged[-1][2] - merged[-1][1] <= 2
        ):
            gap = merged.pop()
            merged[-1][2] = sp[2]
            del gap
        else:
            merged.append(sp)

    sections: list[Section] = [Section("U1", "ujung", "Ujung (sirat/rambu)", 0, 0)]
    lajur_types: dict[str, LajurType] = {}
    signature_letter: dict[bytes, str] = {}
    counters = {"polos": 0, "garis": 0}
    letter_count: dict[str, int] = {}
    for kind, start, end, color in merged:
        if kind == "polos":
            counters["polos"] += 1
            sections.append(Section(f"P{counters['polos']}", "polos", "Badan polos", start, end, color_index=color))
        elif kind == "garis":
            counters["garis"] += 1
            sections.append(Section(f"G{counters['garis']}", "garis", "Garis pakan", start, end, color_index=color))
        else:
            block = motif[start:end]
            sig = np.packbits(block, axis=1).tobytes() + block.shape[0].to_bytes(4, "little")
            letter = signature_letter.get(sig)
            if letter is None:
                letter = chr(ord("A") + len(signature_letter)) if len(signature_letter) < 26 else f"Z{len(signature_letter)}"
                signature_letter[sig] = letter
                lajur_types[letter] = _lajur_type(letter, grid[start:end], block, profile)
            letter_count[letter] = letter_count.get(letter, 0) + 1
            sections.append(
                Section(f"{letter}{letter_count[letter]}", "lajur", f"Lajur {letter}", start, end, lajur_letter=letter)
            )
    sections.append(Section("U2", "ujung", "Ujung (sirat/rambu)", rows, rows))
    return sections, lajur_types


def _lajur_type(letter: str, grid: np.ndarray, block: np.ndarray, profile: FeatureProfile) -> LajurType:
    h, w = block.shape
    p = _smallest_period(block)
    if h // p < 2:
        p = h
    q = _smallest_period(block.T)
    if w // q < 2:
        q = w
    unit = block[:p]
    repeats, rem = divmod(h, p)

    names: dict[bytes, str] = {}
    lidi: list[Lidi] = []
    row_lidi: list[str] = []
    for r in range(p):
        if not unit[r].any():
            row_lidi.append("-")  # plain weft row, no lidi needed
            continue
        key = np.packbits(unit[r]).tobytes()
        if key not in names:
            names[key] = f"L{len(names) + 1}"
            bits = "".join("1" if v else "0" for v in unit[r])
            lidi.append(Lidi(names[key], bits, lidi_notation(bits), [], int(unit[r].sum())))
        row_lidi.append(names[key])
    by_name = {li.name: li for li in lidi}
    for r, nm in enumerate(row_lidi, start=1):
        if nm in by_name:
            by_name[nm].rows.append(r)

    m_vals = grid[block]
    sungkit: list[int] = []
    if m_vals.size:
        vals, cnt = np.unique(m_vals, return_counts=True)
        sungkit = [int(v) for v in vals[np.argsort(-cnt)][:3]]
    dasar = _mode(grid[~block]) if (~block).any() else _mode(grid)

    # show the window of one horizontal unit that holds the most motif cells
    span = min(q, UNIT_VIEW_COLS)
    dens = unit[:, :q].sum(axis=0)
    win = np.convolve(dens, np.ones(span, dtype=int), mode="valid")
    c0 = int(np.argmax(win)) if win.size else 0
    status = "exact" if profile.grid_reference.recoverability_status == "exact" else "approximate"
    return LajurType(
        letter=letter,
        title=f"Lajur {letter}",
        unit_rows=p,
        unit_cols=q,
        repeats=repeats,
        remainder_rows=rem,
        lidi=lidi[:MAX_LIDI_LISTED],
        row_lidi=row_lidi,
        unit_grid=grid[:p, c0:c0 + span].tolist(),
        unit_motif=unit[:, c0:c0 + span].tolist(),
        view_col_start=c0,
        sungkit_colors=sungkit,
        dasar_color=dasar,
        status=status,
        lidi_truncated=len(lidi) > MAX_LIDI_LISTED,
        total_lidi=len(lidi),
    )


def _yarns(
    grid: np.ndarray,
    motif: np.ndarray,
    warp_ground: np.ndarray,
    sections: list[Section],
    lajur_types: dict[str, LajurType],
    palette: dict[int, dict[str, Any]],
    length_cm: float,
    prm: GuideParams,
) -> tuple[list[Yarn], dict[int, str]]:
    warp: dict[int, int] = {}
    for c in warp_ground:
        warp[int(c)] = warp.get(int(c), 0) + 1
    weft: dict[int, int] = {}
    uses: dict[int, set[str]] = {}

    def add(idx: int | None, n: int, use: str) -> None:
        if idx is None:
            return
        weft[idx] = weft.get(idx, 0) + n
        uses.setdefault(idx, set()).add(use)

    for idx in warp:
        uses.setdefault(idx, set()).add("lungsi")
    for s in sections:
        if s.kind == "polos":
            add(s.color_index, s.rows, "pakan dasar")
        elif s.kind == "garis":
            add(s.color_index, s.rows, "pakan garis")
        elif s.kind == "lajur" and s.lajur_letter:
            t = lajur_types[s.lajur_letter]
            add(t.dasar_color, s.rows, "pakan dasar")
            for i, c in enumerate(t.sungkit_colors):
                # sungkit rows are counted for the main motif color; other colors are listed as extra
                add(c, s.rows if i == 0 else 0, f"sungkit lajur {t.letter}")

    used = set(warp) | set(weft)
    order = sorted(used, key=lambda i: -(warp.get(i, 0) * 10 + weft.get(i, 0)))
    yarn_code = {idx: f"W{n + 1}" for n, idx in enumerate(order)}
    yarns = []
    for idx in order:
        pal = palette[idx]
        threads = warp.get(idx, 0)
        yarns.append(
            Yarn(
                code=yarn_code[idx],
                color_index=idx,
                name=pal["name"],
                hex=pal["hex"],
                rgb=pal["rgb"],
                warp_threads=threads,
                warp_length_m=threads * (length_cm + prm.lebih_ikatan_cm) / 100.0,
                weft_rows=weft.get(idx, 0),
                uses=sorted(uses.get(idx, set())),
            )
        )
    return yarns, yarn_code
