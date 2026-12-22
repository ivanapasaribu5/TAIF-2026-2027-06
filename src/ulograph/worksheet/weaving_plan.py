"""Penyusun rencana tenun nyata dari grid.json & bundle KG untuk draf PDF 11 halaman."""

from __future__ import annotations

import colorsys
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ulograph.domain.models import ProductionScaleParams


@dataclass
class YarnItem:
    code: str  # W1, W2, ...
    name: str
    hex_code: str
    usage: str
    warp_threads: int
    warp_length_m: float
    weft_rows: int
    is_digital_fallback: bool = False


@dataclass
class ManganiRow:
    no: int
    part_name: str
    yarn_code: str
    hex_code: str
    width_cm: float
    threads: int


@dataclass
class LidiSpec:
    lidi_id: str
    bits: list[int]  # 1 = angkat/sungkit, 0 = tinggal/dasar, -1 = ragu
    notation: str
    used_in_rows: list[int]
    frequency: int


@dataclass
class RowStep:
    row_num: int
    lidi_id: str
    bits: list[int]


@dataclass
class LajurPlan:
    code: str  # "A" atau "B"
    title: str
    motif_desc: str
    status: str
    unit_cols: int
    unit_rows: int
    repeat_count: int
    repeat_len_cm: float
    base_hex: str
    accent_hex: str
    base_yarn_code: str
    accent_yarn_code: str
    lidis: list[LidiSpec]
    all_lidi_count: int
    row_steps: list[RowStep]
    all_row_count: int
    display_matrix: list[list[int]]  # nilai 0=base, 1=accent, -1=ragu
    is_mirror_fallback: bool = False


@dataclass
class SectionSpec:
    code: str  # U1, P1, A1, P2, B1, P3, C1, ...
    name: str
    kind: str  # "ujung" | "polos" | "lajur_a" | "lajur_b" | "lajur_c"
    technique: str
    weft_desc: str
    lidi_desc: str
    start_cm: float
    end_cm: float
    length_cm: float
    weft_rows: int
    note: str
    prep_steps: list[str]
    work_steps: list[str]
    check_text: str
    color_hex: str
    next_label: str


@dataclass
class WeavingPlan:
    has_grid: bool
    grid_status: str
    lidi_status: str
    grid_rows: int
    grid_cols: int
    grid_path_display: str | None
    grid_sha256_short: str | None
    scale: ProductionScaleParams
    total_warp_threads: int
    total_weft_rows: int
    yarns: list[YarnItem]
    mangani_rows: list[ManganiRow]
    body_unit_cols: int
    body_unit_repeats: int
    lajur_a: LajurPlan | None
    lajur_b: LajurPlan | None
    has_divider_c: bool
    divider_c_hex: str | None
    divider_c_yarn: str | None
    divider_c_rows: int
    divider_c_cm: float
    sections: list[SectionSpec]
    total_lidi_count: int
    motif_lajur_count: int
    notes: list[str] = field(default_factory=list)


def hex_to_color_name_id(hex_code: str) -> str:
    """Konversi kode warna hex ke nama deskriptif Bahasa Indonesia."""
    hx = hex_code.lstrip("#")
    if len(hx) != 6:
        return "Warna digital"
    r, g, b = int(hx[0:2], 16) / 255.0, int(hx[2:4], 16) / 255.0, int(hx[4:6], 16) / 255.0
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    hue = h * 360.0
    if v < 0.16:
        return "Hitam"
    if s < 0.12 and v > 0.88:
        return "Putih"
    if s < 0.15:
        return "Abu-abu gelap" if v < 0.5 else "Abu-abu terang"
    if hue < 18 or hue >= 342:
        if v < 0.45:
            return "Merah tua"
        return "Merah bata" if s < 0.72 else "Merah"
    if hue < 42:
        if v < 0.55:
            return "Cokelat tua"
        return "Krem" if s < 0.4 else "Oranye"
    if hue < 66:
        return "Krem" if s < 0.38 else "Kuning emas"
    if hue < 165:
        return "Hijau tua" if v < 0.5 else "Hijau"
    if hue < 205:
        return "Biru langit" if v > 0.65 else "Biru toska"
    if hue < 258:
        return "Biru tua" if v < 0.55 else "Biru"
    if hue < 295:
        return "Ungu tua" if v < 0.55 else "Ungu"
    return "Magenta" if v > 0.55 else "Merah marun"


def compress_lidi_rle(bits: list[int]) -> str:
    """Format deret 0/1/-1 menjadi notasi hitungan penenun: mis. '(2 tinggal 2) ×8'."""
    if not bits:
        return "-"
    runs: list[tuple[int, int]] = []
    cur = int(bits[0])
    cnt = 1
    for b in bits[1:]:
        ib = int(b)
        if ib == cur:
            cnt += 1
        else:
            runs.append((cur, cnt))
            cur = ib
            cnt = 1
    runs.append((cur, cnt))

    parts: list[str] = []
    i = 0
    n = len(runs)
    while i < n:
        val, c = runs[i]
        if val == -1:
            parts.append(f"ragu {c}")
            i += 1
        elif val == 0:
            parts.append(f"tinggal {c}")
            i += 1
        else:
            # Cek pola pasangan (1, a) diikuti (0, b) yang berulang
            if i + 1 < n and runs[i + 1][0] == 0:
                a = c
                b = runs[i + 1][1]
                k = 1
                while (
                    i + 2 * k + 1 < n
                    and runs[i + 2 * k] == (1, a)
                    and runs[i + 2 * k + 1] == (0, b)
                ):
                    k += 1
                if k >= 2:
                    parts.append(f"({a} tinggal {b}) ×{k}")
                else:
                    parts.append(f"{a} tinggal {b}")
                i += 2 * k
            else:
                parts.append(f"{c}")
                i += 1
    return ", ".join(parts)


def _format_row_nums(nums: list[int], max_items: int = 6) -> str:
    if len(nums) <= max_items:
        return ", ".join(str(n) for n in nums)
    head = ", ".join(str(n) for n in nums[:max_items])
    return f"{head}, ... (+{len(nums) - max_items})"


def _load_grid_json(grid_path_raw: str | None) -> dict[str, Any] | None:
    if not grid_path_raw:
        return None
    norm = Path(grid_path_raw.replace("\\", "/"))
    if not norm.exists():
        # Fallback cek relatif terhadap cwd
        alt = Path(grid_path_raw)
        if not alt.exists():
            return None
        norm = alt
    return json.loads(norm.read_text(encoding="utf-8"))


def _build_lajur_plan(
    band_code: str,
    lidi_prefix: str,
    title: str,
    sub_matrix: np.ndarray,
    legend: dict[str, str],
    status: str,
    weft_density_per_cm: float,
    repeat_count: int,
    base_hex_override: str | None = None,
    accent_hex_override: str | None = None,
    base_yarn_code: str = "W1",
    accent_yarn_code: str = "W3",
    max_display_lidi: int = 12,
    max_display_rows: int = 16,
    is_mirror_fallback: bool = False,
) -> LajurPlan:
    valid = sub_matrix[sub_matrix >= 0]
    if valid.size == 0:
        base_val = 0
    else:
        vals, counts = np.unique(valid, return_counts=True)
        base_val = int(vals[int(np.argmax(counts))])

    # Konversi ke 0=base, 1=motif/sungkit, -1=ragu
    bin_mat = np.where(sub_matrix == -1, -1, np.where(sub_matrix == base_val, 0, 1)).astype(np.int32)
    n_rows, n_cols = bin_mat.shape

    # Pilih warna tampilan: bila legend berupa "latar"/"motif" (Modul Lidi), gunakan palet tampilan digital jelas
    base_leg = legend.get(str(base_val), "")
    if base_hex_override:
        base_hex = base_hex_override
    elif base_leg.startswith("#"):
        base_hex = base_leg
    else:
        base_hex = "#9E4B45"

    if accent_hex_override:
        accent_hex = accent_hex_override
    else:
        found_acc = None
        for k, v in legend.items():
            if k not in ("-1", str(base_val)) and v.startswith("#"):
                found_acc = v
                break
        accent_hex = found_acc or "#FFF1B8"

    # Deduplikasi baris unik -> lidi
    pattern_to_id: dict[tuple[int, ...], str] = {}
    lidi_rows: dict[str, list[int]] = {}
    lidi_bits: dict[str, list[int]] = {}
    all_steps: list[RowStep] = []

    for r in range(n_rows):
        row_t = tuple(int(x) for x in bin_mat[r].tolist())
        if row_t not in pattern_to_id:
            lid = f"{lidi_prefix}{len(pattern_to_id) + 1}"
            pattern_to_id[row_t] = lid
            lidi_rows[lid] = []
            lidi_bits[lid] = list(row_t)
        lid = pattern_to_id[row_t]
        lidi_rows[lid].append(r + 1)
        all_steps.append(RowStep(row_num=r + 1, lidi_id=lid, bits=list(row_t)))

    all_lidis: list[LidiSpec] = []
    for lid, rows_list in lidi_rows.items():
        bits = lidi_bits[lid]
        all_lidis.append(
            LidiSpec(
                lidi_id=lid,
                bits=bits,
                notation=compress_lidi_rle(bits),
                used_in_rows=rows_list,
                frequency=len(rows_list),
            )
        )

    disp_rows = bin_mat[:max_display_rows, :].tolist()
    repeat_len_cm = round((n_rows * max(1, repeat_count)) / max(0.1, weft_density_per_cm), 1)
    desc = f"Motif geometris {len(all_lidis)} lidi · unit {n_cols} helai × {n_rows} baris"

    return LajurPlan(
        code=band_code,
        title=title,
        motif_desc=desc,
        status=status,
        unit_cols=n_cols,
        unit_rows=n_rows,
        repeat_count=max(1, repeat_count),
        repeat_len_cm=repeat_len_cm,
        base_hex=base_hex,
        accent_hex=accent_hex,
        base_yarn_code=base_yarn_code,
        accent_yarn_code=accent_yarn_code,
        lidis=all_lidis[:max_display_lidi],
        all_lidi_count=len(all_lidis),
        row_steps=all_steps[:max_display_rows],
        all_row_count=len(all_steps),
        display_matrix=disp_rows,
        is_mirror_fallback=is_mirror_fallback,
    )


def _make_plain_section(
    code: str,
    length_cm: float,
    weft_rows: int,
    base_yarn: YarnItem,
    next_label: str,
) -> SectionSpec:
    return SectionSpec(
        code=code,
        name="Badan polos",
        kind="polos",
        technique=f"Polos {base_yarn.code}",
        weft_desc=f"{base_yarn.code} {base_yarn.name.lower()}",
        lidi_desc="Tidak ada",
        start_cm=0.0,
        end_cm=0.0,
        length_cm=round(length_cm, 1),
        weft_rows=weft_rows,
        note="",
        prep_steps=[f"1. Siapkan hasoli berisi pakan {base_yarn.code} ({base_yarn.name.lower()})."],
        work_steps=[
            f"1. Tenun polos: buka mulut lungsi dengan gun/hapit, masukkan pakan {base_yarn.code}, rapatkan dengan balobas.",
            f"2. Ganti mulut lungsi, masukkan pakan {base_yarn.code} berikutnya, rapatkan.",
            f"3. Ulangi sampai {weft_rows} baris (±{length_cm:.1f} cm).",
        ],
        check_text=f"Ukur panjang bagian ±{length_cm:.1f} cm; tepi kain lurus dan tidak menyempit.",
        color_hex=base_yarn.hex_code,
        next_label=next_label,
    )


def _make_motif_section(
    code: str,
    name: str,
    kind: str,
    lp: LajurPlan,
    base_yarn: YarnItem,
    accent_yarn: YarnItem,
    length_cm: float,
    weft_rows: int,
    next_label: str,
) -> SectionSpec:
    lidi_range = (
        lp.lidis[0].lidi_id
        if lp.all_lidi_count == 1
        else f"{lp.lidis[0].lidi_id}-{lp.lidis[-1].lidi_id}"
        if lp.lidis
        else "-"
    )
    return SectionSpec(
        code=code,
        name=name,
        kind=kind,
        technique=f"Sungkit {lidi_range}",
        weft_desc=f"{accent_yarn.code} {accent_yarn.name.lower()} (sungkit) + {base_yarn.code} (dasar)",
        lidi_desc=lidi_range,
        start_cm=0.0,
        end_cm=0.0,
        length_cm=round(length_cm, 1),
        weft_rows=weft_rows,
        note=f"{lp.repeat_count}× unit {lp.unit_rows} baris",
        prep_steps=[
            f"1. Tanam lidi {lidi_range} di belakang sisir sesuai pola di halaman {name} (lidi pertama di bawah).",
            f"2. Siapkan hasoli {accent_yarn.code} untuk sungkit dan hasoli {base_yarn.code} untuk pakan dasar.",
            f"3. Tenun 2 baris polos {base_yarn.code} sebagai garis awal.",
        ],
        work_steps=[
            f"1. Kerjakan baris 1-{lp.unit_rows} sesuai tabel tenun per baris {name}.",
            f"2. Ulangi unit {lp.unit_rows} baris sebanyak {lp.repeat_count} kali ({weft_rows} baris).",
            f"3. Tenun 2 baris polos {base_yarn.code} sebagai garis akhir.",
        ],
        check_text=f"Motif rata di seluruh lebar; panjang ±{length_cm:.1f} cm. Cabut lidi {lidi_range} setelah selesai.",
        color_hex=lp.accent_hex,
        next_label=next_label,
    )


def _resolve_ditenun_palette_codes(
    codes: list[str],
    palette_path: Path,
) -> list[YarnItem]:
    """Resolusi kode warna DiTenun (C001-C035) dari configs/palette_ditenun.json ke YarnItem nyata."""
    if not codes or not palette_path.exists():
        return []
    raw = json.loads(palette_path.read_text(encoding="utf-8"))
    by_code = {str(c["code"]).upper(): c for c in raw.get("colors", [])}
    role_hints = [
        "Lungsi badan, pakan dasar (kode DiTenun)",
        "Lungsi tepi kiri dan kanan (kode DiTenun)",
        "Garis tepi, pakan sungkit motif (kode DiTenun)",
        "Lajur pembatas / aksen tambahan (kode DiTenun)",
    ]
    resolved: list[YarnItem] = []
    for idx, code in enumerate(codes[:6], start=1):
        entry = by_code.get(str(code).strip().upper())
        if not entry:
            continue
        hx = str(entry["hex"])
        hint = role_hints[idx - 1] if idx - 1 < len(role_hints) else "Benang aksen (kode DiTenun)"
        resolved.append(
            YarnItem(
                code=f"W{idx}",
                name=f"{hex_to_color_name_id(hx)} ({entry['code']})",
                hex_code=hx,
                usage=hint,
                warp_threads=0,
                warp_length_m=0.0,
                weft_rows=0,
                is_digital_fallback=False,
            )
        )
    return resolved


def build_weaving_plan(
    bundle: dict[str, Any],
    scale: ProductionScaleParams,
    yarn_palette_codes: list[str] | None = None,
    palette_path: Path = Path("configs/palette_ditenun.json"),
) -> WeavingPlan:
    """Bangun objek WeavingPlan deterministik dari bundle Oxigraph + grid.json + parameter ukuran."""
    header = bundle["header"]
    palette = bundle.get("palette", [])
    lajurs_kg = bundle.get("lajurs", [])
    grid_data = _load_grid_json(header.get("gridFilePath"))

    total_warp = max(1, int(round(scale.fabric_width_cm * scale.warp_density_per_cm)))
    total_weft = max(1, int(round(scale.fabric_length_cm * scale.weft_density_per_cm)))
    fringe_cm = min(scale.end_fringe_cm, scale.fabric_length_cm * 0.2)
    woven_cm = max(1.0, scale.fabric_length_cm - 2.0 * fringe_cm)
    notes: list[str] = []

    grid_status = header.get("gridStatus") or (
        bundle.get("features", {}).get("S1", {}).get("recoverabilityStatus") or "not_applicable"
    )
    lidi_status = bundle.get("features", {}).get("S3v", {}).get("recoverabilityStatus") or "not_applicable"
    grid_sha_short = (header.get("gridFileSha256") or "")[:12] or None

    # 1. Susun daftar benang W1..Wn dari palet nyata atau fallback tampilan digital Modul Lidi
    yarns: list[YarnItem] = []
    if palette:
        for idx, sw in enumerate(palette[:6], start=1):
            hx = sw["hex_code"]
            roles = ", ".join(sw.get("roles", [])) or "motif"
            yarns.append(
                YarnItem(
                    code=f"W{idx}",
                    name=hex_to_color_name_id(hx),
                    hex_code=hx,
                    usage=f"Peran: {roles} ({sw['area_ratio']*100:.1f}%)",
                    warp_threads=0,
                    warp_length_m=0.0,
                    weft_rows=0,
                )
            )
    else:
        resolved_yarns = _resolve_ditenun_palette_codes(yarn_palette_codes or [], palette_path)
        if resolved_yarns:
            codes_str = ", ".join(str(c).upper() for c in (yarn_palette_codes or []))
            notes.append(
                f"Desain berasal dari Modul Lidi (fitur warna C1-C4 berstatus not_applicable). "
                f"Palet benang W1-W{len(resolved_yarns)} menggunakan kode warna resmi DiTenun ({codes_str}) dari {palette_path.as_posix()}."
            )
            yarns = resolved_yarns
        else:
            notes.append(
                "Desain berasal dari Modul Lidi (fitur warna C1-C4 berstatus not_applicable). "
                "Kode W1-W3 adalah warna visualisasi digital sementara; padanan benang dipilih penenun."
            )
            yarns = [
                YarnItem("W1", "Merah bata (digital)", "#9E4B45", "Lungsi badan, pakan dasar (visualisasi)", 0, 0.0, 0, True),
                YarnItem("W2", "Abu-abu gelap (digital)", "#475569", "Lungsi tepi kiri dan kanan (asumsi)", 0, 0.0, 0, True),
                YarnItem("W3", "Krem (digital)", "#FFF1B8", "Garis tepi, pakan sungkit motif (visualisasi)", 0, 0.0, 0, True),
            ]

    base_yarn = yarns[0]
    edge_yarn = yarns[1] if len(yarns) >= 2 else yarns[0]
    accent_yarn = yarns[2] if len(yarns) >= 3 else (yarns[1] if len(yarns) >= 2 else yarns[0])
    div_yarn = yarns[3] if len(yarns) >= 4 else None

    # 2. Ekstraksi Lajur A, Lajur B, dan pembatas C dari grid.json (jika tersedia)
    lajur_a: LajurPlan | None = None
    lajur_b: LajurPlan | None = None
    has_divider_c = False
    divider_c_hex = div_yarn.hex_code if div_yarn else None
    divider_c_yarn_code = div_yarn.code if div_yarn else None
    divider_c_rows = 0
    divider_c_cm = 0.0
    grid_rows = 0
    grid_cols = 0

    if grid_data is not None:
        mat = np.array(grid_data["matrix"], dtype=np.int32)
        legend = {str(k): str(v) for k, v in grid_data.get("legend", {}).items()}
        grid_rows, grid_cols = int(mat.shape[0]), int(mat.shape[1])

        # Kelompokkan lajur non-pembatas dari KG; bila kosong, gunakan seluruh matriks
        body_bands = []
        for lj in lajurs_kg:
            rs, re = int(lj["rowStart"]), int(lj["rowEnd"])
            rs = max(0, min(rs, grid_rows - 1))
            re = max(rs, min(re, grid_rows - 1))
            if lj.get("lajurKind") == "pembatas":
                has_divider_c = True
                sub_c = mat[rs : re + 1, :]
                vals_c = sub_c[sub_c >= 0]
                if vals_c.size > 0:
                    vc, cc = np.unique(vals_c, return_counts=True)
                    leg_c = legend.get(str(int(vc[int(np.argmax(cc))])), "")
                    if leg_c.startswith("#"):
                        divider_c_hex = leg_c
                divider_c_rows = max(divider_c_rows, int(re - rs + 1))
            else:
                body_bands.append((lj["lajurId"], rs, re))

        if not body_bands:
            body_bands = [("LAJ-01", 0, grid_rows - 1)]

        # Hitung ulangan representatif untuk mengisi porsi motif sekitar 30-45% dari panjang tenunan
        band_a_id, ra0, ra1 = body_bands[0]
        sub_a = mat[ra0 : ra1 + 1, :]
        h_a = max(1, sub_a.shape[0])
        rep_a = max(1, min(15, int(round((woven_cm * 0.06 * scale.weft_density_per_cm) / h_a))))
        lajur_a = _build_lajur_plan(
            band_code="A",
            lidi_prefix="A",
            title="Lajur A",
            sub_matrix=sub_a,
            legend=legend,
            status=lidi_status if lidi_status != "not_applicable" else grid_status,
            weft_density_per_cm=scale.weft_density_per_cm,
            repeat_count=rep_a,
            base_hex_override=base_yarn.hex_code if base_yarn.is_digital_fallback else None,
            accent_hex_override=accent_yarn.hex_code if accent_yarn.is_digital_fallback else None,
            base_yarn_code=base_yarn.code,
            accent_yarn_code=accent_yarn.code,
        )

        if len(body_bands) >= 2:
            band_b_id, rb0, rb1 = body_bands[1]
            sub_b = mat[rb0 : rb1 + 1, :]
            h_b = max(1, sub_b.shape[0])
            rep_b = max(1, min(10, int(round((woven_cm * 0.10 * scale.weft_density_per_cm) / h_b))))
            lajur_b = _build_lajur_plan(
                band_code="B",
                lidi_prefix="L",
                title="Lajur B",
                sub_matrix=sub_b,
                legend=legend,
                status=lidi_status if lidi_status != "not_applicable" else grid_status,
                weft_density_per_cm=scale.weft_density_per_cm,
                repeat_count=rep_b,
                base_hex_override=base_yarn.hex_code if base_yarn.is_digital_fallback else None,
                accent_hex_override=accent_yarn.hex_code if accent_yarn.is_digital_fallback else None,
                base_yarn_code=base_yarn.code,
                accent_yarn_code=accent_yarn.code,
            )
        else:
            # Desain hanya memiliki 1 kelompok lajur — tidak mengarang motif baru
            lajur_b = _build_lajur_plan(
                band_code="B",
                lidi_prefix="L",
                title="Lajur A (lanjutan / simetri)",
                sub_matrix=sub_a,
                legend=legend,
                status=lidi_status if lidi_status != "not_applicable" else grid_status,
                weft_density_per_cm=scale.weft_density_per_cm,
                repeat_count=rep_a,
                base_hex_override=base_yarn.hex_code if base_yarn.is_digital_fallback else None,
                accent_hex_override=accent_yarn.hex_code if accent_yarn.is_digital_fallback else None,
                base_yarn_code=base_yarn.code,
                accent_yarn_code=accent_yarn.code,
                is_mirror_fallback=True,
            )
            notes.append(
                "Hanya 1 kelompok lajur motif terdeteksi pada gambar. Halaman 5-6 menampilkan pengulangan dari unit motif yang sama."
            )
        motif_lajur_count = len(body_bands) + (1 if has_divider_c else 0)
    else:
        motif_lajur_count = len(lajurs_kg)
        notes.append(
            f"Grid pola digital berstatus '{grid_status}'. Halaman penanaman lidi dan tenun per baris tidak direkonstruksi otomatis."
        )

    # 3. Mangani (susunan lungsi tepi kiri - garis - badan - garis - tepi kanan)
    unit_cols = lajur_a.unit_cols if lajur_a else 1
    edge_cm = round(scale.fabric_width_cm * (10.0 / 95.0), 1)
    line_cm = round(scale.fabric_width_cm * (1.5 / 95.0), 1)
    edge_threads = int(round(edge_cm * scale.warp_density_per_cm))
    line_threads = int(round(line_cm * scale.warp_density_per_cm))
    raw_body_threads = max(unit_cols, total_warp - 2 * edge_threads - 2 * line_threads)
    body_repeats = max(1, raw_body_threads // max(1, unit_cols))
    body_threads = body_repeats * unit_cols
    remainder = total_warp - (body_threads + 2 * edge_threads + 2 * line_threads)
    # Sesuaikan tepi kiri/kanan agar total lungsi tepat sama
    edge_left = edge_threads + (remainder // 2)
    edge_right = total_warp - body_threads - 2 * line_threads - edge_left

    mangani_rows = [
        ManganiRow(1, "Tepi kiri", edge_yarn.code, edge_yarn.hex_code, round(edge_left / scale.warp_density_per_cm, 1), edge_left),
        ManganiRow(2, "Garis tepi", accent_yarn.code, accent_yarn.hex_code, round(line_threads / scale.warp_density_per_cm, 1), line_threads),
        ManganiRow(3, "Badan", base_yarn.code, base_yarn.hex_code, round(body_threads / scale.warp_density_per_cm, 1), body_threads),
        ManganiRow(4, "Garis tepi", accent_yarn.code, accent_yarn.hex_code, round(line_threads / scale.warp_density_per_cm, 1), line_threads),
        ManganiRow(5, "Tepi kanan", edge_yarn.code, edge_yarn.hex_code, round(edge_right / scale.warp_density_per_cm, 1), edge_right),
    ]

    # 4. Urutan menenun seluruh kain (U1 -> ... -> U2), selalu berjumlah tepat scale.fabric_length_cm
    seq_draft: list[SectionSpec] = []
    if lajur_a and lajur_b:
        a_rows = lajur_a.unit_rows * lajur_a.repeat_count
        b_rows = lajur_b.unit_rows * lajur_b.repeat_count
        a_cm = a_rows / scale.weft_density_per_cm
        b_cm = b_rows / scale.weft_density_per_cm

        c_cm_used = round(max(2.0, divider_c_rows / scale.weft_density_per_cm), 1) if has_divider_c else 0.0
        if not has_divider_c and len(yarns) >= 4:
            # Tidak mengarang C jika tidak ada pembatas, cukup catat 0
            c_cm_used = 0.0
        c_rows_used = int(round(c_cm_used * scale.weft_density_per_cm))
        divider_c_rows = c_rows_used
        divider_c_cm = c_cm_used

        motif_sum_cm = 2.0 * a_cm + 2.0 * b_cm + c_cm_used
        # Bila panjang motif melebihi kain jadi, turunkan jumlah ulangan proporsional
        if motif_sum_cm >= woven_cm * 0.85:
            ratio = (woven_cm * 0.65) / max(0.1, motif_sum_cm)
            lajur_a.repeat_count = max(1, int(lajur_a.repeat_count * ratio))
            lajur_b.repeat_count = max(1, int(lajur_b.repeat_count * ratio))
            a_rows = lajur_a.unit_rows * lajur_a.repeat_count
            b_rows = lajur_b.unit_rows * lajur_b.repeat_count
            a_cm = a_rows / scale.weft_density_per_cm
            b_cm = b_rows / scale.weft_density_per_cm
            lajur_a.repeat_len_cm = round(a_cm, 1)
            lajur_b.repeat_len_cm = round(b_cm, 1)
            motif_sum_cm = 2.0 * a_cm + 2.0 * b_cm + c_cm_used

        plain_total_cm = max(6.0, woven_cm - motif_sum_cm)
        if has_divider_c:
            # P1..P6 = bobot [3, 2, 2, 2, 2, 3] = 14 (identik ritme Template)
            weights = [3, 2, 2, 2, 2, 3]
            p_cms = [round(plain_total_cm * w / 14.0, 1) for w in weights]
            p_cms[-1] = round(plain_total_cm - sum(p_cms[:-1]), 1)
            p_rows = [int(round(cm * scale.weft_density_per_cm)) for cm in p_cms]
            seq_tuples = [
                ("U1", "ujung", fringe_cm, 0),
                ("P1", "polos", p_cms[0], p_rows[0]),
                ("A1", "lajur_a", round(a_cm, 1), a_rows),
                ("P2", "polos", p_cms[1], p_rows[1]),
                ("B1", "lajur_b", round(b_cm, 1), b_rows),
                ("P3", "polos", p_cms[2], p_rows[2]),
                ("C1", "lajur_c", c_cm_used, c_rows_used),
                ("P4", "polos", p_cms[3], p_rows[3]),
                ("B2", "lajur_b", round(b_cm, 1), b_rows),
                ("P5", "polos", p_cms[4], p_rows[4]),
                ("A2", "lajur_a", round(a_cm, 1), a_rows),
                ("P6", "polos", p_cms[5], p_rows[5]),
                ("U2", "ujung", fringe_cm, 0),
            ]
        else:
            # Tanpa pembatas C -> 11 bagian (atau 9 jika lajur_b hanya cermin)
            weights = [3, 2, 2, 2, 3]
            p_cms = [round(plain_total_cm * w / 12.0, 1) for w in weights]
            p_cms[-1] = round(plain_total_cm - sum(p_cms[:-1]), 1)
            p_rows = [int(round(cm * scale.weft_density_per_cm)) for cm in p_cms]
            seq_tuples = [
                ("U1", "ujung", fringe_cm, 0),
                ("P1", "polos", p_cms[0], p_rows[0]),
                ("A1", "lajur_a", round(a_cm, 1), a_rows),
                ("P2", "polos", p_cms[1], p_rows[1]),
                ("B1", "lajur_b", round(b_cm, 1), b_rows),
                ("P3", "polos", p_cms[2], p_rows[2]),
                ("B2", "lajur_b", round(b_cm, 1), b_rows),
                ("P4", "polos", p_cms[3], p_rows[3]),
                ("A2", "lajur_a", round(a_cm, 1), a_rows),
                ("P5", "polos", p_cms[4], p_rows[4]),
                ("U2", "ujung", fringe_cm, 0),
            ]
    else:
        # Tidak ada grid (Modul Pewarnaan) -> susun berdasarkan proporsi lajur warna
        if palette:
            mid_cm = round(woven_cm * 0.15, 1)
            side_cm = round((woven_cm - mid_cm) / 2.0, 1)
            seq_tuples = [
                ("U1", "ujung", fringe_cm, 0),
                ("P1", "polos", side_cm, int(round(side_cm * scale.weft_density_per_cm))),
                ("C1", "lajur_c", mid_cm, int(round(mid_cm * scale.weft_density_per_cm))),
                ("P2", "polos", round(woven_cm - side_cm - mid_cm, 1), int(round((woven_cm - side_cm - mid_cm) * scale.weft_density_per_cm))),
                ("U2", "ujung", fringe_cm, 0),
            ]
        else:
            seq_tuples = [
                ("U1", "ujung", fringe_cm, 0),
                ("P1", "polos", woven_cm, int(round(woven_cm * scale.weft_density_per_cm))),
                ("U2", "ujung", fringe_cm, 0),
            ]

    for idx, (sc_code, sc_kind, sc_len, sc_rows) in enumerate(seq_tuples):
        nxt = "Kain selesai: lepas dari alat, kerjakan ujung U1 dan U2"
        if idx + 1 < len(seq_tuples):
            nk = seq_tuples[idx + 1][1]
            nlabel = {
                "ujung": "Ujung (sirat/rambu)",
                "polos": "Badan polos",
                "lajur_a": "Lajur A",
                "lajur_b": "Lajur B" if not (lajur_b and lajur_b.is_mirror_fallback) else "Lajur A (ulangan)",
                "lajur_c": "Lajur C",
            }[nk]
            nxt = f"{seq_tuples[idx + 1][0]} {nlabel}"

        if sc_kind == "ujung":
            seq_draft.append(
                SectionSpec(
                    code=sc_code,
                    name="Ujung (sirat/rambu)",
                    kind="ujung",
                    technique="-",
                    weft_desc="-",
                    lidi_desc="Tidak ada",
                    start_cm=0.0,
                    end_cm=0.0,
                    length_cm=round(sc_len, 1),
                    weft_rows=0,
                    note="Tidak ditenun; sisa lungsi dipilin",
                    prep_steps=[
                        f"1. Sisakan lungsi tanpa tenunan sepanjang ±{sc_len:.1f} cm dari ujung.",
                        "2. Ikat sementara lungsi per kelompok ±12 helai agar tidak terurai.",
                    ],
                    work_steps=[
                        "1. Jangan masukkan pakan pada bagian ini.",
                        "2. Setelah kain selesai dan dilepas dari alat, pilin atau buat sirat sesuai kebiasaan penenun.",
                    ],
                    check_text=f"Panjang sisa lungsi ±{sc_len:.1f} cm dan ikatan rapi.",
                    color_hex="#CBD5E1",
                    next_label=nxt,
                )
            )
        elif sc_kind == "polos":
            seq_draft.append(_make_plain_section(sc_code, sc_len, sc_rows, base_yarn, nxt))
        elif sc_kind == "lajur_a" and lajur_a:
            seq_draft.append(_make_motif_section(sc_code, "Lajur A", "lajur_a", lajur_a, base_yarn, accent_yarn, sc_len, sc_rows, nxt))
        elif sc_kind == "lajur_b" and lajur_b:
            b_title = "Lajur B" if not lajur_b.is_mirror_fallback else "Lajur A (ulangan)"
            seq_draft.append(_make_motif_section(sc_code, b_title, "lajur_b", lajur_b, base_yarn, accent_yarn, sc_len, sc_rows, nxt))
        elif sc_kind == "lajur_c":
            cy = div_yarn or accent_yarn
            seq_draft.append(
                SectionSpec(
                    code=sc_code,
                    name="Lajur C",
                    kind="lajur_c",
                    technique=f"Pakan {cy.code} polos",
                    weft_desc=f"{cy.code} {cy.name.lower()}",
                    lidi_desc="Tidak ada",
                    start_cm=0.0,
                    end_cm=0.0,
                    length_cm=round(sc_len, 1),
                    weft_rows=sc_rows,
                    note="Pembatas polos tanpa lidi",
                    prep_steps=[f"1. Siapkan hasoli berisi pakan {cy.code} ({cy.name.lower()})."],
                    work_steps=[
                        f"1. Tenun polos dengan pakan {cy.code} sebanyak {sc_rows} baris (±{sc_len:.1f} cm).",
                        f"2. Sambung pakan {cy.code} di tengah lebar kain bila benang habis, bukan di tepi.",
                    ],
                    check_text=f"Garis pembatas rata dan lebar ±{sc_len:.1f} cm di bagian tengah kain.",
                    color_hex=divider_c_hex or cy.hex_code,
                    next_label=nxt,
                )
            )

    # Isi start_cm / end_cm kumulatif
    cursor = 0.0
    for sc in seq_draft:
        sc.start_cm = round(cursor, 1)
        cursor += sc.length_cm
        sc.end_cm = round(cursor, 1)

    # 5. Hitung estimasi kebutuhan lungsi (helai & meter) dan baris pakan per kode benang
    warp_len_per_thread_m = (scale.fabric_length_cm + scale.tie_allowance_cm) / 100.0
    warp_by_code: dict[str, int] = {}
    for mr in mangani_rows:
        warp_by_code[mr.yarn_code] = warp_by_code.get(mr.yarn_code, 0) + mr.threads

    weft_by_code: dict[str, int] = {}
    for sc in seq_draft:
        if sc.kind == "polos":
            weft_by_code[base_yarn.code] = weft_by_code.get(base_yarn.code, 0) + sc.weft_rows
        elif sc.kind in ("lajur_a", "lajur_b"):
            weft_by_code[accent_yarn.code] = weft_by_code.get(accent_yarn.code, 0) + sc.weft_rows
            if scale.plain_weft_between_sungkit:
                weft_by_code[base_yarn.code] = weft_by_code.get(base_yarn.code, 0) + sc.weft_rows
        elif sc.kind == "lajur_c":
            target_c = (div_yarn or accent_yarn).code
            weft_by_code[target_c] = weft_by_code.get(target_c, 0) + sc.weft_rows

    for y in yarns:
        wt = warp_by_code.get(y.code, 0)
        y.warp_threads = wt
        y.warp_length_m = round(wt * warp_len_per_thread_m, 0)
        y.weft_rows = weft_by_code.get(y.code, 0)

    total_lidi = (lajur_a.all_lidi_count if lajur_a else 0) + (
        0 if (not lajur_b or lajur_b.is_mirror_fallback) else lajur_b.all_lidi_count
    )

    return WeavingPlan(
        has_grid=(grid_data is not None),
        grid_status=grid_status,
        lidi_status=lidi_status,
        grid_rows=grid_rows,
        grid_cols=grid_cols,
        grid_path_display=header.get("gridFilePath"),
        grid_sha256_short=grid_sha_short,
        scale=scale,
        total_warp_threads=total_warp,
        total_weft_rows=total_weft,
        yarns=yarns,
        mangani_rows=mangani_rows,
        body_unit_cols=unit_cols,
        body_unit_repeats=body_repeats,
        lajur_a=lajur_a,
        lajur_b=lajur_b,
        has_divider_c=has_divider_c,
        divider_c_hex=divider_c_hex,
        divider_c_yarn=divider_c_yarn_code,
        divider_c_rows=divider_c_rows,
        divider_c_cm=divider_c_cm,
        sections=seq_draft,
        total_lidi_count=total_lidi,
        motif_lajur_count=motif_lajur_count,
        notes=notes,
    )