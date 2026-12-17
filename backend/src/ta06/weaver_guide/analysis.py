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
    name: str  # A1, A2 ... or J3-1 for a jalur
    bits: str  # "1" = angkat (disungkit), "0" = tinggal
    notation: str
    rows: list[int]  # 1-based rows inside one unit
    lifted: int


@dataclass
class MotifUnit:
    """one repeating motif: the full width of a lajur, or one jalur (helai range) inside it."""

    code: str  # "A" for a full-width lajur, "J1".. for jalur
    col_start: int  # absolute helai index, inclusive
    col_end: int  # exclusive
    unit_rows: int
    unit_cols: int
    repeats: int
    remainder_rows: int
    lidi: list[Lidi]
    row_lidi: list[str]  # lidi name per unit row, "-" = no lift
    unit_grid: list[list[int]]  # color indices, unit_rows x width
    unit_motif: list[list[bool]]
    sungkit_colors: list[int]
    dasar_color: int
    exact: bool  # True when the repeat is exact, False when a few cells differ
    same_as: str | None = None  # identical to an earlier jalur

    @property
    def width(self) -> int:
        return self.col_end - self.col_start

    @property
    def total_lidi(self) -> int:
        return len(self.lidi)


@dataclass
class LajurType:
    letter: str
    title: str
    height: int  # rows of the first occurrence
    mode: str  # "lebar" (one motif across the width) | "jalur" (motif columns along the lungsi)
    units: list[MotifUnit]
    status: str

    @property
    def total_lidi(self) -> int:
        return sum(u.total_lidi for u in self.units if u.same_as is None)

    @property
    def sungkit_colors(self) -> list[int]:
        out: list[int] = []
        for u in self.units:
            for c in u.sungkit_colors:
                if c not in out:
                    out.append(c)
        return out

    @property
    def dasar_color(self) -> int:
        return self.units[0].dasar_color


@dataclass
class Section:
    code: str
    kind: str  # "ujung" | "polos" | "lajur" | "garis"
    title: str
    row_start: int
    row_end: int  # exclusive
    color_index: int | None = None  # pakan color for polos/garis
    lajur_letter: str | None = None
    reverse: bool = False  # mirror of its lajur type: weave the unit rows bottom to top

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
    """'0011' -> 'tinggal 2, 2'; runs '2 tinggal 3' = angkat 2 lewati 3, with (..) xN for repeats.

    a motif repeated across the width is written once: 'tinggal 5, (2 tinggal 3, 1 tinggal 9) ×8, 2'."""
    core = bits.strip("0")
    if len(core) >= 8:
        lead = len(bits) - len(bits.lstrip("0"))
        trail = len(bits) - len(bits.rstrip("0"))
        for q in range(2, len(core) // 2 + 1):
            if core[q:] == core[:-q]:
                unit = core[:q]
                if "0" not in unit:
                    break
                k = len(core) // q
                rest = core[k * q:]
                if rest and rest + "0" * trail == unit:  # the last motif ends at the edge
                    k, rest, trail = k + 1, "", 0
                if k < 2:
                    break
                parts = [f"tinggal {lead}"] if lead else []
                parts.append(f"({_runs(core[:q])}) ×{k}")
                if rest:  # a partial motif; it ends with an angkat run
                    parts.append(_runs(rest) + (f" tinggal {trail}" if trail else ""))
                elif trail:
                    parts.append(f"tinggal {trail}")
                return ", ".join(parts)
    return _runs(bits)


def _runs(bits: str) -> str:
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


def _period(block: np.ndarray, tol: float = 0.03) -> tuple[int, bool]:
    """smallest vertical repeat p of a bool block (rows x cols).

    exact first; otherwise allow differing cells up to `tol` of the motif cells, which absorbs a
    few misread cells without letting sparse motifs collapse to p=1. Returns (p, exact)."""
    n = len(block)
    if n < 2:
        return max(1, n), True
    total = int(block.sum())
    best_tol: int | None = None
    for p in range(1, n // 2 + 1):
        diff = int(np.count_nonzero(block[p:] ^ block[:-p]))
        if diff == 0:
            return p, True
        if best_tol is None and total and diff <= tol * total:
            best_tol = p
    if best_tol is not None:
        return best_tol, False
    return n, True


def _unit_rows(block: np.ndarray, p: int) -> np.ndarray:
    """majority row per phase, so one bad row does not end up in the unit."""
    out = np.empty((p, block.shape[1]), dtype=bool)
    for k in range(p):
        phase = block[k::p]
        out[k] = phase.sum(axis=0) * 2 > len(phase) if len(phase) > 2 else phase[0]
    return out


def _col_period(unit: np.ndarray) -> int:
    w = unit.shape[1]
    for q in range(1, w // 2 + 1):
        if not np.count_nonzero(unit[:, q:] ^ unit[:, :-q]):
            return q
    return w


def _jalur_ranges(block: np.ndarray, gap: int = 2) -> list[tuple[int, int]]:
    """column ranges that carry motif, joining ranges separated by <= gap plain helai."""
    active = block.any(axis=0)
    ranges: list[list[int]] = []
    for c in np.flatnonzero(active):
        c = int(c)
        if ranges and c - ranges[-1][1] <= gap:
            ranges[-1][1] = c + 1
        else:
            ranges.append([c, c + 1])
    return [(a, b) for a, b in ranges]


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
    """per-column ground color (most common color of each helai). Short strips (e.g. Modul Lidi,
    a few rows only) use one global ground, so dense motif columns are not mistaken for warp stripes."""
    rows, cols = grid.shape
    if rows < 50:
        return np.full(cols, _mode(grid))
    return np.array([_mode(grid[:, c]) for c in range(cols)])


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


def _local_motif(part: np.ndarray, warp_motif: np.ndarray) -> np.ndarray:
    """motif cells of one lajur measured against its own ground.

    a band can have its own background color across the warp stripes (e.g. a black band crossing red
    side panels); then only the figures on that background are lifted, not the whole band. Columns
    without a clear local background keep the warp ground."""
    h = part.shape[0]
    if h < 6:
        return warp_motif
    out = warp_motif.copy()
    for c in range(part.shape[1]):
        vals, cnt = np.unique(part[:, c], return_counts=True)
        k = int(np.argmax(cnt))
        if cnt[k] >= 0.6 * h:
            out[:, c] = part[:, c] != vals[k]
    return out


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
    # an image without one exact lattice redraws repeated bands slightly differently
    tol = 0.0 if profile.grid_reference.recoverability_status == "exact" else 0.08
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
            block = _local_motif(grid[start:end], motif[start:end])
            if not block.any():
                # the band is one plain color once measured against its own ground
                counters["garis"] += 1
                sections.append(Section(f"G{counters['garis']}", "garis", "Garis pakan", start, end,
                                        color_index=_mode(grid[start:end])))
                continue
            lt = _lajur_type("?", grid[start:end], block, profile)
            letter, reverse = _match_type(lt, lajur_types, tol)
            if letter is None:
                letter = _letter(len(lajur_types))
                lt.letter, lt.title = letter, f"Lajur {letter}"
                for u in lt.units:
                    _rename_lidi(u, letter if lt.mode == "lebar" else None)
                lajur_types[letter] = lt
            letter_count[letter] = letter_count.get(letter, 0) + 1
            sections.append(
                Section(f"{letter}{letter_count[letter]}", "lajur", f"Lajur {letter}", start, end,
                        lajur_letter=letter, reverse=reverse)
            )
    sections.append(Section("U2", "ujung", "Ujung (sirat/rambu)", rows, rows))
    return sections, lajur_types


LAJUR_LETTERS = [c for c in "ABCDEFHIJKLMNOQRSTVWXYZ"]  # G, P, U are section codes


def _letter(n: int) -> str:
    base = len(LAJUR_LETTERS)
    out = ""
    n += 1
    while n:
        n, r = divmod(n - 1, base)
        out = LAJUR_LETTERS[r] + out
    return out


def _match_type(lt: LajurType, known: dict[str, LajurType], tol: float) -> tuple[str | None, bool]:
    """an existing lajur type with the same unit(s), directly or mirrored top-to-bottom."""
    for letter, other in known.items():
        if other.mode != lt.mode or len(other.units) != len(lt.units):
            continue
        pairs = list(zip(lt.units, other.units))
        if any(a.col_start != b.col_start or np.shape(a.unit_motif) != np.shape(b.unit_motif) for a, b in pairs):
            continue
        shifts = [(0, 0)] if tol == 0 else [(dr, dc) for dr in (0, -1, 1, -2, 2) for dc in (0, -1, 1)]
        for flip in (False, True):
            for dr, dc in shifts:
                diff = total = 0
                for a, b in pairs:
                    ma, mb = np.array(a.unit_motif, dtype=bool), np.array(b.unit_motif, dtype=bool)
                    if flip:
                        ma = ma[::-1]
                    if dr or dc:
                        ma = np.roll(ma, (dr, dc), axis=(0, 1))
                    diff += int(np.count_nonzero(ma ^ mb))
                    total += int(mb.sum())
                if diff <= tol * max(1, total):
                    return letter, flip
    return None, False


def _rename_lidi(u: MotifUnit, prefix: str | None) -> None:
    if prefix is None:
        return
    mapping = {li.name: f"{prefix}{k}" for k, li in enumerate(u.lidi, start=1)}
    for li in u.lidi:
        li.name = mapping[li.name]
    u.row_lidi = [mapping.get(n, n) for n in u.row_lidi]
    u.code = prefix


def _motif_unit(code: str, grid: np.ndarray, block: np.ndarray, col0: int, lidi_prefix: str) -> MotifUnit:
    h, w = block.shape
    p, exact = _period(block)
    if h // p < 2:
        p, exact = h, True
    unit = _unit_rows(block, p) if not exact else block[:p]
    q = _col_period(unit)
    repeats, rem = divmod(h, p)

    names: dict[bytes, str] = {}
    lidi: list[Lidi] = []
    row_lidi: list[str] = []
    for r in range(p):
        if not unit[r].any():
            row_lidi.append("-")
            continue
        key = np.packbits(unit[r]).tobytes()
        if key not in names:
            names[key] = f"{lidi_prefix}{len(names) + 1}"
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
    return MotifUnit(
        code=code,
        col_start=col0,
        col_end=col0 + w,
        unit_rows=p,
        unit_cols=q,
        repeats=repeats,
        remainder_rows=rem,
        lidi=lidi,
        row_lidi=row_lidi,
        unit_grid=grid[:p].tolist(),
        unit_motif=unit.tolist(),
        sungkit_colors=sungkit,
        dasar_color=dasar,
        exact=exact,
    )


def motif_groups(mask: np.ndarray, tol: float = 0.0, gap: int = 3) -> list[tuple[int, int, list[int]]]:
    """figures across one unit: column ranges with motif, identical figures grouped.

    returns [(c0, c1, positions)] where positions are the start helai of every copy."""
    groups: list[tuple[int, int, list[int]]] = []
    for a, b in _jalur_ranges(mask, gap=gap):
        sub = mask[:, a:b]
        for c0, c1, pos in groups:
            if c1 - c0 == b - a:
                ref = mask[:, c0:c1]
                if np.count_nonzero(ref ^ sub) <= tol * max(1, int(ref.sum())):
                    pos.append(a)
                    break
        else:
            groups.append((a, b, [a]))
    return groups


def _refine_ranges(block: np.ndarray, ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """split a non-repeating jalur into tighter sub-jalur when that makes them repeat."""
    out: list[tuple[int, int]] = []
    h = block.shape[0]
    for a, b in ranges:
        p, _ = _period(block[:, a:b])
        if h // p >= 2:
            out.append((a, b))
            continue
        subs = [(a + x, a + y) for x, y in _jalur_ranges(block[:, a:b], gap=0)]
        if len(subs) >= 2 and sum(h // _period(block[:, x:y])[0] >= 2 for x, y in subs) >= 1:
            out.extend(subs)
        else:
            out.append((a, b))
    return out


def _lajur_type(letter: str, grid: np.ndarray, block: np.ndarray, profile: FeatureProfile) -> LajurType:
    h, w = block.shape
    full = _motif_unit(letter, grid, block, 0, letter)
    mode = "lebar"
    units = [full]
    # a lajur whose whole row never repeats but that holds separate motif columns (common in ulos
    # with motifs along the lungsi) is split into jalur, each with its own repeat
    if full.repeats < 2 and h >= 40:
        ranges = _jalur_ranges(block)
        if len(ranges) >= 2:
            cand: list[MotifUnit] = []
            seen: dict[bytes, str] = {}
            for a, b in _refine_ranges(block, ranges):
                code = f"J{len(cand) + 1}"
                u = _motif_unit(code, grid[:, a:b], block[:, a:b], a, f"{code}-")
                sig = np.packbits(np.array(u.unit_motif), axis=1).tobytes() + bytes([u.unit_rows % 256, u.width % 256])
                if sig in seen:
                    u.same_as = seen[sig]
                else:
                    seen[sig] = code
                cand.append(u)
            # only worth it when most motif cells sit in jalur that repeat on their own
            total = int(block.sum())
            repeating = sum(int(block[:, u.col_start:u.col_end].sum()) for u in cand if u.repeats >= 2)
            if total and repeating >= 0.5 * total:
                mode, units = "jalur", cand
    exact_grid = profile.grid_reference.recoverability_status == "exact"
    status = "exact" if exact_grid and all(u.exact for u in units) else "approximate"
    return LajurType(letter=letter, title=f"Lajur {letter}", height=h, mode=mode, units=units, status=status)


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
