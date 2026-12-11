"""pemetaan hasil ekstraksi ke knowledge graph (rdf) dengan prov-o untuk jejak proses."""
import re

from rdflib import RDF, RDFS, XSD, Graph, Literal, Namespace, URIRef
from rdflib.namespace import PROV

ULOS = Namespace("http://del.ac.id/ditenun/ulos#")
DATA = Namespace("http://del.ac.id/ditenun/data/")

# jenis zona -> kelas induk; nama zona -> kelas spesifik (subclass dari kelas induk)
ZONE_TYPE_CLASS = {
    "badan_tengah": "BadanTengah", "sisi_kiri": "SisiKiri", "sisi_kanan": "SisiKanan",
    "pembatas": "Pembatas", "ujung": "Ujung", "rambu": "Rambu",
}
ZONE_CLASS = {
    "rambu_atas": "RambuAtas", "rambu_bawah": "RambuBawah",
    "ujung_atas": "UjungAtas", "ujung_bawah": "UjungBawah",
    "pembatas_atas": "PembatasAtas", "pembatas_bawah": "PembatasBawah",
    "pembatas_kiri": "PembatasKiri", "pembatas_kanan": "PembatasKanan",
    "sisi_kiri": "SisiKiri", "sisi_kanan": "SisiKanan",
    "badan_tengah": "BadanTengah",
}


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")


def _lit(v):
    if isinstance(v, bool):
        return Literal(v, datatype=XSD.boolean)
    if isinstance(v, int):
        return Literal(v, datatype=XSD.integer)
    if isinstance(v, float):
        return Literal(round(v, 6), datatype=XSD.decimal)
    return Literal(v)


def _add_features(g: Graph, node: URIRef, feats: dict, base: str):
    c, t, s = feats["color"], feats["texture"], feats["shape"]

    for rank, dc in enumerate(c["dominant_colors"], 1):
        n = DATA[f"{base}_color{rank}"]
        g.add((node, ULOS.hasDominantColor, n))
        g.add((n, RDF.type, ULOS.DominantColor))
        g.add((n, ULOS.rank, _lit(rank)))
        g.add((n, ULOS.hexValue, _lit(dc["hex"])))
        g.add((n, ULOS.proportion, _lit(dc["proportion"])))
        g.add((n, ULOS.colorName, _lit(dc["name"])))
        g.add((n, ULOS.colorCategory, ULOS[f"Warna_{dc['name']}"]))
    g.add((node, ULOS.colorfulness, _lit(c["colorfulness"])))

    tf = DATA[f"{base}_texture"]
    g.add((node, ULOS.hasTextureFeature, tf))
    g.add((tf, RDF.type, ULOS.TextureFeature))
    for k in ("contrast", "dissimilarity", "homogeneity", "energy", "correlation", "asm", "entropy"):
        g.add((tf, ULOS[f"glcm_{k}"], _lit(t["glcm"][k])))
    g.add((tf, ULOS.lbpUniformity, _lit(t["lbp"]["lbp_uniformity"])))
    g.add((tf, ULOS.dominantOrientationDeg, _lit(t["gabor"]["dominant_orientation_deg"])))

    sf = DATA[f"{base}_shape"]
    g.add((node, ULOS.hasShapeFeature, sf))
    g.add((sf, RDF.type, ULOS.ShapeFeature))
    ct = s["contours"]
    g.add((sf, ULOS.motifCount, _lit(ct["motif_count"])))
    g.add((sf, ULOS.motifCoverage, _lit(ct["motif_coverage"])))
    if ct["dominant_shape"]:
        g.add((sf, ULOS.dominantShape, ULOS[f"Bentuk_{ct['dominant_shape']}"]))
    for shape, cnt in ct["shape_counts"].items():
        sc = DATA[f"{base}_shape_{shape}"]
        g.add((sf, ULOS.hasShapeCount, sc))
        g.add((sc, ULOS.shapeType, ULOS[f"Bentuk_{shape}"]))
        g.add((sc, ULOS.shapeCount, _lit(cnt)))
    g.add((sf, ULOS.edgeDensity, _lit(s["lines"]["edge_density"])))
    for k, v in s["lines"]["line_orientation_share"].items():
        g.add((sf, ULOS[f"lineShare_{k}"], _lit(v)))
    g.add((sf, ULOS.symmetryLeftRight, _lit(s["symmetry"]["symmetry_left_right"])))
    g.add((sf, ULOS.symmetryTopBottom, _lit(s["symmetry"]["symmetry_top_bottom"])))
    p = s["periodicity"]
    for k in ("repeat_period_x_px", "repeat_period_y_px", "repeat_strength_x", "repeat_strength_y"):
        if p[k] is not None:
            g.add((sf, ULOS[k], _lit(p[k])))


def _add_grid(g: Graph, node: URIRef, grid: dict, base: str):
    gf = DATA[f"{base}_grid"]
    g.add((node, ULOS.hasGridFeature, gf))
    g.add((gf, RDF.type, ULOS.GridFeature))
    for k in ("grid_cols", "grid_rows", "n_colors", "foreground_ratio"):
        g.add((gf, ULOS[k], _lit(grid[k])))
    g.add((gf, ULOS.cellWidthPx, _lit(grid["cell_px"][0])))
    g.add((gf, ULOS.cellHeightPx, _lit(grid["cell_px"][1])))
    ru = grid["repeat_unit_cells"]
    if ru["x"] is not None:
        g.add((gf, ULOS.repeatUnitCols, _lit(ru["x"])))
    if ru["y"] is not None:
        g.add((gf, ULOS.repeatUnitRows, _lit(ru["y"])))
    g.add((gf, ULOS.cellSymmetryLeftRight, _lit(grid["symmetry_cells"]["left_right"])))
    g.add((gf, ULOS.cellSymmetryTopBottom, _lit(grid["symmetry_cells"]["top_bottom"])))
    for c in grid["palette"]:
        n = DATA[f"{base}_grid_color{c['index']}"]
        g.add((gf, ULOS.hasPaletteColor, n))
        g.add((n, ULOS.paletteIndex, _lit(c["index"])))
        g.add((n, ULOS.hexValue, _lit(c["hex"])))
        g.add((n, ULOS.proportion, _lit(c["proportion"])))


def _add_lidi(g: Graph, node: URIRef, lidi: dict, base: str):
    lf = DATA[f"{base}_lidi"]
    g.add((node, ULOS.hasLidiFeature, lf))
    g.add((lf, RDF.type, ULOS.LidiFeature))
    g.add((lf, ULOS.lidiMethod, _lit(lidi["method"])))
    g.add((lf, ULOS.rowCount, _lit(lidi["n_rows"])))
    g.add((lf, ULOS.uniqueLidiCount, _lit(lidi["n_unique_lidi"])))
    g.add((lf, ULOS.isMirrored, _lit(lidi["mirror"])))
    if len(lidi["sequence"]) <= 64:
        g.add((lf, ULOS.lidiSequence, _lit(",".join(map(str, lidi["sequence"])))))
    for k, prop in (("confidence", "matchConfidence"), ("match_rate", "matchRate"), ("algorithm", "generatorAlgorithm"),
                    ("verified_render", "verifiedByRender"), ("exact_match", "matchesGeneratorLidi")):
        if lidi.get(k) is not None:
            g.add((lf, ULOS[prop], _lit(lidi[k])))


def _schema(g: Graph):
    g.add((ULOS.UlosImage, RDF.type, RDFS.Class))
    g.add((ULOS.UlosImage, RDFS.subClassOf, PROV.Entity))
    g.add((ULOS.Zone, RDF.type, RDFS.Class))
    from .zones import ZONE_TYPES, zone_type
    for t, cls in ZONE_TYPE_CLASS.items():
        g.add((ULOS[cls], RDFS.subClassOf, ULOS.Zone))
        g.add((ULOS[cls], RDFS.label, Literal(ZONE_TYPES[t][0])))
    for name, cls in ZONE_CLASS.items():
        parent = ZONE_TYPE_CLASS[zone_type(name)]
        if cls != parent:
            g.add((ULOS[cls], RDFS.subClassOf, ULOS[parent]))
    for cls in ("DominantColor", "TextureFeature", "ShapeFeature", "GridFeature", "LidiFeature"):
        g.add((ULOS[cls], RDF.type, RDFS.Class))
    g.add((ULOS.FeatureExtraction, RDFS.subClassOf, PROV.Activity))


def build_graph(results: list[dict]) -> Graph:
    g = Graph()
    g.bind("ulos", ULOS)
    g.bind("data", DATA)
    g.bind("prov", PROV)
    _schema(g)

    agent = DATA["agent_ulos_extractor"]
    g.add((agent, RDF.type, PROV.SoftwareAgent))
    g.add((agent, RDFS.label, Literal("TAIF-2026-2027-06 ulos_extractor")))

    for r in results:
        base = _slug(r["image"]["file"].rsplit(".", 1)[0])
        img = DATA[f"img_{base}"]
        src = DATA[f"file_{base}"]
        act = DATA[f"extraction_{base}"]

        g.add((src, RDF.type, PROV.Entity))
        g.add((src, ULOS.filePath, _lit(r["image"]["path"])))
        g.add((act, RDF.type, ULOS.FeatureExtraction))
        g.add((act, PROV.used, src))
        g.add((act, PROV.wasAssociatedWith, agent))
        g.add((act, PROV.startedAtTime, Literal(r["provenance"]["started_at"], datatype=XSD.dateTime)))
        g.add((act, PROV.endedAtTime, Literal(r["provenance"]["ended_at"], datatype=XSD.dateTime)))

        g.add((img, RDF.type, ULOS.UlosImage))
        g.add((img, ULOS.fileName, _lit(r["image"]["file"])))
        g.add((img, ULOS.width, _lit(r["image"]["processed_size"][0])))
        g.add((img, ULOS.height, _lit(r["image"]["processed_size"][1])))
        g.add((img, PROV.wasGeneratedBy, act))
        g.add((img, PROV.wasDerivedFrom, src))
        _add_features(g, img, r["global_features"], f"{base}_global")
        _add_grid(g, img, r["grid"], base)
        _add_lidi(g, img, r["lidi"], base)

        for zname, z in r["zones"].items():
            zn = DATA[f"{base}_{zname}"]
            g.add((img, ULOS.hasZone, zn))
            g.add((zn, RDF.type, ULOS[ZONE_CLASS[zname]]))
            g.add((zn, ULOS.areaRatio, _lit(z["area_ratio"])))
            g.add((zn, ULOS.detectionMethod, _lit(z["method"])))
            g.add((zn, RDFS.label, _lit(z["label"])))
            x, y, w, h = z["bbox"]
            for k, v in zip(("bboxX", "bboxY", "bboxWidth", "bboxHeight"), (x, y, w, h)):
                g.add((zn, ULOS[k], _lit(v)))
            g.add((zn, PROV.wasGeneratedBy, act))
            _add_features(g, zn, z["features"], f"{base}_{zname}")
    return g
