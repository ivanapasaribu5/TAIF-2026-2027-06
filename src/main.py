# Entry point CLI untuk ekstraksi fitur visual kain Ulos Batak
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

from ulos_extractor.grid import draw_chart, repeat_unit
from ulos_extractor.zones import draw_zones
from ulos_extractor.kg import build_graph
from ulos_extractor.lidi import find_manifest, load_manifest
from ulos_extractor.pipeline import extract
from ulos_extractor.preprocess import list_images


def parse_args():
    p = argparse.ArgumentParser(description="TAIF - ekstraksi fitur visual kain ulos batak")
    p.add_argument("input", type=Path, help="file gambar atau folder dataset ulos")
    p.add_argument("-o", "--output", type=Path, default=Path("output"), help="folder hasil (default: output)")
    p.add_argument("-k", "--colors", type=int, default=5, help="jumlah warna dominan (default: 5)")
    p.add_argument("--max-side", type=int, default=1024, help="resize sisi terpanjang (default: 1024)")
    p.add_argument("--no-crop", action="store_true", help="jangan crop latar belakang")
    p.add_argument("--no-rdf", action="store_true", help="lewati pembuatan knowledge graph")
    p.add_argument("--manifest", type=Path, help="manifest.csv ditenun untuk identifikasi lidi (default: dicari otomatis)")
    return p.parse_args()


def main():
    args = parse_args()
    if not args.input.exists():
        sys.exit(f"input tidak ditemukan: {args.input}")
    images = list_images(args.input)
    if not images:
        sys.exit(f"tidak ada gambar di: {args.input}")

    manifest = args.manifest or find_manifest(args.input.resolve())
    lidi_map = load_manifest(manifest) if manifest else {}
    if lidi_map:
        print(f"manifest lidi: {manifest} ({len(lidi_map)} entri)")

    out_json = args.output / "json"
    out_vis = args.output / "zones"
    out_json.mkdir(parents=True, exist_ok=True)
    out_vis.mkdir(parents=True, exist_ok=True)
    out_grid = args.output / "grid"
    out_grid.mkdir(parents=True, exist_ok=True)
    out_lidi = args.output / "lidi"
    out_lidi.mkdir(parents=True, exist_ok=True)

    results, failed = [], []
    for i, path in enumerate(images, 1):
        print(f"[{i}/{len(images)}] {path.name}", end=" ... ", flush=True)
        try:
            res, vis, grid = extract(path, args.max_side, args.colors, not args.no_crop, lidi_map.get(path.stem))
        except Exception as e:
            print(f"gagal ({e})")
            failed.append(str(path))
            continue
        stem = path.stem
        (out_json / f"{stem}.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        ok, buf = cv2.imencode(".png", vis)
        if ok:
            buf.tofile(str(out_vis / f"{stem}_zones.png"))
        np.savetxt(out_grid / f"{stem}_cells.csv", grid["cells"], fmt="%d", delimiter=",")
        charts = {"kristik": grid["cells"], "kristik_unit": repeat_unit(grid["cells"], res["grid"]["repeat_unit_cells"])}
        for suffix, cells in charts.items():
            if cells is None:
                continue
            ok, buf = cv2.imencode(".png", draw_chart(cells, grid["palette"]))
            if ok:
                buf.tofile(str(out_grid / f"{stem}_{suffix}.png"))
        # zona langsung di atas kristik
        chart = draw_chart(grid["cells"], grid["palette"])
        cell = chart.shape[1] // grid["cells"].shape[1]
        cz = {n: {**z, "bbox": [v * cell for v in z["cells_bbox"]]} for n, z in res["zones"].items()}
        ok, buf = cv2.imencode(".png", draw_zones(chart, cz, alpha=0.25))
        if ok:
            buf.tofile(str(out_grid / f"{stem}_kristik_zona.png"))
        ok, buf = cv2.imencode(".png", grid["lidi_vis"])
        if ok:
            buf.tofile(str(out_lidi / f"{stem}_lidi.png"))
        results.append(res)
        top = res["global_features"]["color"]["dominant_colors"][0]
        print(f"ok | grid={res['grid']['grid_cols']}x{res['grid']['grid_rows']} sel | lidi={res['lidi']['n_unique_lidi']} ({res['lidi']['method']}) | zona={len(res['zones'])} | warna utama={top['name']} {top['hex']}")

    (args.output / "summary.json").write_text(json.dumps({
        "total": len(images), "success": len(results), "failed": failed,
    }, indent=2), encoding="utf-8")

    if results and not args.no_rdf:
        g = build_graph(results)
        ttl = args.output / "ulos_features.ttl"
        g.serialize(ttl, format="turtle")
        print(f"knowledge graph: {ttl} ({len(g)} triple)")
    print(f"selesai: {len(results)}/{len(images)} berhasil, hasil di {args.output.resolve()}")


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
