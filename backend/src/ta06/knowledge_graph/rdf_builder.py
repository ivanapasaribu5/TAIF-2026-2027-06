"""RDFLib graph builder for TA06 three-layer Knowledge Graph with PROV-O."""

from __future__ import annotations

import json
import re
from typing import Any

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef, XSD

from ta06.profiles.schema import FeatureProfile


TA06 = Namespace("http://ta06.ditenun.id/ontology#")
RES = Namespace("http://ta06.ditenun.id/resource/")
PROV = Namespace("http://www.w3.org/ns/prov#")

GRAPH_VISUAL = "http://ta06.ditenun.id/graph/visual-features"
GRAPH_CULTURAL = "http://ta06.ditenun.id/graph/cultural-claims"
GRAPH_LINKING = "http://ta06.ditenun.id/graph/linking"


def _slug(val: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_\-]+", "_", val.strip())
    return s.strip("_") or "unknown"


def _new_graph() -> Graph:
    g = Graph()
    g.bind("ta06", TA06)
    g.bind("res", RES)
    g.bind("prov", PROV)
    g.bind("rdfs", RDFS)
    g.bind("xsd", XSD)
    return g


def build_visual_feature_graphs(profile: FeatureProfile) -> tuple[Graph, Graph]:
    """Build (visual_features_graph, linking_graph) from a FeatureProfile."""
    vg = _new_graph()
    lg = _new_graph()

    design_uri = RES[f"design/{_slug(profile.design_id)}"]
    img_uri = RES[f"image/{_slug(profile.source_id)}"]
    prof_uri = RES[f"profile/{_slug(profile.profile_id)}"]
    act_uri = RES[f"activity/{_slug(profile.provenance.activity_id)}"]
    agent_uri = RES[f"agent/{_slug(profile.provenance.agent_id)}"]
    ulos_uri = RES[f"ulos-type/{_slug(profile.ulos_type)}"]

    # Design & Source Image
    vg.add((design_uri, RDF.type, TA06.Design))
    vg.add((design_uri, RDF.type, PROV.Entity))
    vg.add((design_uri, RDFS.label, Literal(profile.design_id)))
    vg.add((design_uri, TA06.designId, Literal(profile.design_id)))
    vg.add((design_uri, TA06.originFunction, Literal(profile.origin_function)))
    vg.add((design_uri, TA06.datasetGroup, Literal(profile.dataset_group)))
    vg.add((design_uri, TA06.orientation, Literal(profile.orientation)))

    vg.add((img_uri, RDF.type, TA06.SourceImage))
    vg.add((img_uri, RDF.type, PROV.Entity))
    vg.add((img_uri, RDFS.label, Literal(profile.image_metadata.filename)))
    vg.add((img_uri, TA06.filePath, Literal(profile.image_metadata.file_path)))
    vg.add((img_uri, TA06.sha256, Literal(profile.image_hash)))
    vg.add((img_uri, TA06.imageFormat, Literal(profile.image_metadata.format)))
    vg.add((img_uri, TA06.originFunction, Literal(profile.origin_function)))
    vg.add((design_uri, TA06.hasSourceImage, img_uri))

    # Agent & Activity (PROV-O)
    vg.add((agent_uri, RDF.type, TA06.ExtractionAgent))
    vg.add((agent_uri, RDF.type, PROV.Agent))
    vg.add((agent_uri, RDFS.label, Literal(f"TA06 Pipeline v{profile.provenance.pipeline_version}")))
    vg.add((agent_uri, TA06.pipelineVersion, Literal(profile.provenance.pipeline_version)))

    vg.add((act_uri, RDF.type, TA06.ExtractionActivity))
    vg.add((act_uri, RDF.type, PROV.Activity))
    vg.add((act_uri, PROV.used, img_uri))
    vg.add((act_uri, PROV.wasAssociatedWith, agent_uri))
    vg.add((act_uri, PROV.startedAtTime, Literal(profile.provenance.started_at, datatype=XSD.dateTime)))
    vg.add((act_uri, PROV.endedAtTime, Literal(profile.provenance.ended_at, datatype=XSD.dateTime)))
    vg.add((act_uri, TA06.extractionMethod, Literal(profile.extraction_method)))
    vg.add((act_uri, TA06.configVersion, Literal(profile.configuration_version)))
    vg.add((act_uri, TA06.configHash, Literal(profile.provenance.config_hash)))
    vg.add((act_uri, TA06.parametersJson, Literal(json.dumps(profile.provenance.parameters, sort_keys=True))))

    # Feature Profile
    vg.add((prof_uri, RDF.type, TA06.FeatureProfile))
    vg.add((prof_uri, RDF.type, PROV.Entity))
    vg.add((prof_uri, RDFS.label, Literal(profile.profile_id)))
    vg.add((prof_uri, TA06.profileId, Literal(profile.profile_id)))
    vg.add((prof_uri, TA06.forDesign, design_uri))
    vg.add((prof_uri, TA06.version, Literal(profile.version, datatype=XSD.integer)))
    vg.add((prof_uri, TA06.recoverabilityStatus, Literal(profile.recoverability_status)))
    vg.add((prof_uri, TA06.statusReason, Literal(profile.status_reason)))
    vg.add((prof_uri, TA06.configVersion, Literal(profile.configuration_version)))
    vg.add((prof_uri, TA06.extractionMethod, Literal(profile.extraction_method)))
    vg.add((prof_uri, PROV.wasGeneratedBy, act_uri))
    vg.add((prof_uri, PROV.wasDerivedFrom, img_uri))
    vg.add((prof_uri, PROV.wasAttributedTo, agent_uri))
    if profile.provenance.was_revision_of:
        prev_uri = RES[f"profile/{_slug(profile.provenance.was_revision_of)}"]
        vg.add((prof_uri, PROV.wasRevisionOf, prev_uri))

    # Structural Features (S1-S5)
    sf_uris: dict[str, URIRef] = {}
    for code, sf in profile.structural_features.items():
        f_uri = RES[f"feature/{_slug(profile.profile_id)}/{code}"]
        sf_uris[code] = f_uri
        vg.add((f_uri, RDF.type, TA06.StructuralFeature))
        vg.add((f_uri, RDF.type, TA06.VisualFeature))
        vg.add((f_uri, RDFS.label, Literal(f"{code}: {sf.name}")))
        vg.add((f_uri, TA06.featureCode, Literal(code)))
        vg.add((f_uri, TA06.featureValue, Literal(float(sf.value), datatype=XSD.double)))
        vg.add((f_uri, TA06.formula, Literal(sf.formula)))
        vg.add((f_uri, TA06.recoverabilityStatus, Literal(sf.recoverability_status)))
        vg.add((f_uri, TA06.statusReason, Literal(sf.status_reason)))
        vg.add((prof_uri, TA06.hasStructuralFeature, f_uri))
        # Extra queryable metrics for CQ6 & CQ7
        if code == "S4":
            vg.add((f_uri, TA06.connectedComponents, Literal(int(sf.details.get("connected_components", 0)), datatype=XSD.integer)))
            vg.add((f_uri, TA06.smallMotifCount, Literal(int(sf.details.get("small_motif_count", 0)), datatype=XSD.integer)))
            vg.add((f_uri, TA06.shapeDiversity, Literal(float(sf.details.get("shape_diversity_entropy", 0.0)), datatype=XSD.double)))
        if code == "S5":
            vg.add((f_uri, TA06.uniqueRowRatio, Literal(float(sf.details.get("unique_row_ratio", 0.0)), datatype=XSD.double)))
            vg.add((f_uri, TA06.meanAdjacentHamming, Literal(float(sf.details.get("mean_adjacent_hamming", 0.0)), datatype=XSD.double)))

    # Inter-feature analytical relationships (CQ9)
    for rel_idx, (src_c, tgt_c, method_name) in enumerate(
        [
            ("S2h", "S1", "spearman_correlation_density_vs_horizontal_thickness"),
            ("S3", "S2v", "spearman_correlation_vertical_periodicity_vs_vertical_thickness"),
        ],
        start=1,
    ):
        if src_c in sf_uris and tgt_c in sf_uris:
            rel_uri = RES[f"feature-rel/{_slug(profile.profile_id)}/{rel_idx}"]
            vg.add((rel_uri, RDF.type, TA06.FeatureRelationship))
            vg.add((rel_uri, TA06.sourceFeature, sf_uris[src_c]))
            vg.add((rel_uri, TA06.targetFeature, sf_uris[tgt_c]))
            vg.add((rel_uri, TA06.relationMethod, Literal(method_name)))
            vg.add((prof_uri, TA06.hasFeatureRelationship, rel_uri))

    # Color Features (C1-C4)
    for code, cf in profile.color_features.items():
        cf_uri = RES[f"feature/{_slug(profile.profile_id)}/{code}"]
        vg.add((cf_uri, RDF.type, TA06.ColorFeature))
        vg.add((cf_uri, RDF.type, TA06.VisualFeature))
        vg.add((cf_uri, RDFS.label, Literal(f"{code}: {cf.name}")))
        vg.add((cf_uri, TA06.featureCode, Literal(code)))
        vg.add((cf_uri, TA06.featureValueJson, Literal(json.dumps(cf.value, ensure_ascii=False))))
        vg.add((cf_uri, TA06.formula, Literal(cf.formula)))
        vg.add((cf_uri, TA06.recoverabilityStatus, Literal(cf.recoverability_status)))
        vg.add((cf_uri, TA06.statusReason, Literal(cf.status_reason)))
        vg.add((prof_uri, TA06.hasColorFeature, cf_uri))

    # Palette & Digital Candidates (CQ8)
    for p in profile.palette:
        pal_uri = RES[f"palette/{_slug(profile.profile_id)}/c{p.color_index}"]
        vg.add((pal_uri, RDF.type, TA06.PaletteColor))
        vg.add((pal_uri, RDFS.label, Literal(f"{p.color_name or p.name} {p.hex} ({p.role})")))
        vg.add((pal_uri, TA06.hexColor, Literal(p.hex)))
        vg.add((pal_uri, TA06.colorRole, Literal(p.role)))
        vg.add((pal_uri, TA06.areaRatio, Literal(float(p.area_ratio), datatype=XSD.double)))
        vg.add((pal_uri, TA06.deltaE00ToDominant, Literal(float(p.delta_e00_to_dominant), datatype=XSD.double)))
        vg.add((prof_uri, TA06.hasPaletteColor, pal_uri))
        for rank, cand in enumerate(p.digital_candidates, start=1):
            cand_uri = RES[f"palette-cand/{_slug(profile.profile_id)}/c{p.color_index}/{rank}"]
            vg.add((cand_uri, RDF.type, TA06.PaletteCandidate))
            vg.add((cand_uri, RDFS.label, Literal(f"{cand.code} {cand.color_name} {cand.hex} (ΔE00={cand.delta_e00})")))
            vg.add((cand_uri, TA06.candidateCode, Literal(cand.code)))
            vg.add((cand_uri, TA06.candidateHex, Literal(cand.hex)))
            vg.add((cand_uri, TA06.deltaE00, Literal(float(cand.delta_e00), datatype=XSD.double)))
            vg.add((cand_uri, TA06.candidateRank, Literal(rank, datatype=XSD.integer)))
            vg.add((pal_uri, TA06.hasDigitalCandidate, cand_uri))

    # Textile Bands (Lajur) & Motif Groups (CQ4)
    band_uris: dict[str, URIRef] = {}
    for b in profile.textile_bands:
        b_uri = RES[f"band/{_slug(profile.profile_id)}/{_slug(b.band_id)}"]
        band_uris[b.band_id] = b_uri
        vg.add((b_uri, RDF.type, TA06.TextileBand))
        vg.add((b_uri, RDFS.label, Literal(b.band_id)))
        vg.add((b_uri, TA06.bandId, Literal(b.band_id)))
        vg.add((b_uri, TA06.bandOrder, Literal(b.order_index, datatype=XSD.integer)))
        vg.add((b_uri, TA06.rowStart, Literal(b.row_start, datatype=XSD.integer)))
        vg.add((b_uri, TA06.rowEnd, Literal(b.row_end, datatype=XSD.integer)))
        vg.add((b_uri, TA06.meanDensity, Literal(float(b.mean_density), datatype=XSD.double)))
        vg.add((b_uri, TA06.recoverabilityStatus, Literal(b.recoverability_status)))
        vg.add((prof_uri, TA06.hasTextileBand, b_uri))

    seen_groups: set[str] = set()
    for m in profile.motifs:
        grp_uri = RES[f"motif-group/{_slug(profile.profile_id)}/{_slug(m.group_id)}"]
        if m.group_id not in seen_groups:
            seen_groups.add(m.group_id)
            vg.add((grp_uri, RDF.type, TA06.MotifGroup))
            vg.add((grp_uri, RDFS.label, Literal(m.group_id)))
            vg.add((grp_uri, TA06.groupId, Literal(m.group_id)))
            vg.add((prof_uri, TA06.hasMotifGroup, grp_uri))
        if m.band_id and m.band_id in band_uris:
            vg.add((band_uris[m.band_id], TA06.containsMotifGroup, grp_uri))

    # Digital Artifacts
    for art in profile.artifact_references:
        a_uri = RES[f"artifact/{_slug(art.artifact_id)}"]
        vg.add((a_uri, RDF.type, TA06.DigitalArtifact))
        vg.add((a_uri, RDF.type, PROV.Entity))
        vg.add((a_uri, RDFS.label, Literal(art.artifact_type)))
        vg.add((a_uri, TA06.artifactType, Literal(art.artifact_type)))
        vg.add((a_uri, TA06.filePath, Literal(art.file_path)))
        vg.add((a_uri, TA06.sha256, Literal(art.sha256)))
        vg.add((prof_uri, TA06.hasArtifact, a_uri))

    # Linking Layer: Design -> UlosType (metadata-driven, NEVER inferred from pixels)
    lg.add((ulos_uri, RDF.type, TA06.UlosType))
    lg.add((ulos_uri, RDFS.label, Literal(profile.ulos_type)))
    lg.add((design_uri, TA06.hasUlosType, ulos_uri))

    return vg, lg


def build_cultural_claim_graphs(claim: dict[str, Any]) -> tuple[Graph, Graph]:
    """Build (cultural_claims_graph, linking_graph) from a claim record."""
    cg = _new_graph()
    lg = _new_graph()

    claim_uri = RES[f"claim/{_slug(claim['claim_id'])}"]
    src_uri = RES[f"source/{_slug(claim['source_id'])}"]
    ulos_uri = RES[f"ulos-type/{_slug(claim['ulos_type'])}"]

    # Source
    cg.add((src_uri, RDF.type, TA06.CulturalSource))
    cg.add((src_uri, RDF.type, PROV.Entity))
    cg.add((src_uri, RDFS.label, Literal(claim.get("source_title") or claim["source_id"])))
    cg.add((src_uri, TA06.sourceTitle, Literal(claim.get("source_title") or "")))
    cg.add((src_uri, TA06.sourceType, Literal(claim.get("source_type") or "")))
    cg.add((src_uri, TA06.sourceLocator, Literal(claim.get("source_locator") or "")))

    # Ulos Type
    cg.add((ulos_uri, RDF.type, TA06.UlosType))
    cg.add((ulos_uri, RDFS.label, Literal(claim["ulos_type"])))

    # Claim
    cg.add((claim_uri, RDF.type, TA06.CulturalClaim))
    cg.add((claim_uri, RDF.type, PROV.Entity))
    cg.add((claim_uri, RDFS.label, Literal(f"{claim['ulos_type']} ({claim['category']})")))
    cg.add((claim_uri, TA06.claimId, Literal(claim["claim_id"])))
    cg.add((claim_uri, TA06.category, Literal(claim["category"])))
    cg.add((claim_uri, TA06.statement, Literal(claim["statement"])))
    cg.add((claim_uri, TA06.claimStatus, Literal(claim["status"])))
    cg.add((claim_uri, TA06.hasSource, src_uri))
    cg.add((claim_uri, TA06.aboutUlosType, ulos_uri))
    cg.add((claim_uri, TA06.quote, Literal(claim.get("quote") or "")))
    cg.add((claim_uri, TA06.context, Literal(claim.get("context") or "")))
    if claim.get("page_or_line"):
        cg.add((claim_uri, TA06.pageOrLine, Literal(str(claim["page_or_line"]))))
    if claim.get("relation_type"):
        cg.add((claim_uri, TA06.relationType, Literal(claim["relation_type"])))

    # History events
    for h in claim.get("history", []):
        ev_uri = RES[f"claim-event/{_slug(h['history_id'])}"]
        cg.add((ev_uri, RDF.type, TA06.ClaimStatusEvent))
        cg.add((ev_uri, RDF.type, PROV.Activity))
        cg.add((ev_uri, TA06.forClaim, claim_uri))
        cg.add((ev_uri, TA06.newStatus, Literal(h["new_status"])))
        if h.get("previous_status"):
            cg.add((ev_uri, TA06.previousStatus, Literal(h["previous_status"])))
        cg.add((ev_uri, TA06.reviewer, Literal(h["reviewer"])))
        cg.add((ev_uri, TA06.evidenceNote, Literal(h["evidence_note"])))
        cg.add((ev_uri, PROV.endedAtTime, Literal(h["changed_at"], datatype=XSD.dateTime)))

    # Linking layer: eligibility for Pattern Sheet (only Bersumber or Terkonfirmasi)
    eligible = claim["status"] in {"Bersumber", "Terkonfirmasi"}
    lg.add((claim_uri, TA06.aboutUlosType, ulos_uri))
    lg.add((claim_uri, TA06.eligibleForPatternSheet, Literal(eligible, datatype=XSD.boolean)))
    return cg, lg


def build_pattern_sheet_graph(sheet: dict[str, Any], previous_sheet_id: str | None = None) -> Graph:
    """Build Visual Layer RDF for a generated Pattern Sheet version (supports CQ5)."""
    vg = _new_graph()
    ps_uri = RES[f"pattern-sheet/{_slug(sheet['sheet_id'])}"]
    design_uri = RES[f"design/{_slug(sheet['design_id'])}"]
    prof_uri = RES[f"profile/{_slug(sheet['profile_id'])}"]

    vg.add((ps_uri, RDF.type, TA06.PatternSheet))
    vg.add((ps_uri, RDF.type, PROV.Entity))
    vg.add((ps_uri, RDFS.label, Literal(f"Pattern Sheet {sheet['design_id']} v{sheet['version']}")))
    vg.add((ps_uri, TA06.sheetId, Literal(sheet["sheet_id"])))
    vg.add((ps_uri, TA06.forDesign, design_uri))
    vg.add((ps_uri, PROV.wasDerivedFrom, prof_uri))
    vg.add((ps_uri, TA06.version, Literal(int(sheet["version"]), datatype=XSD.integer)))
    vg.add((ps_uri, TA06.filePath, Literal(sheet["pdf_path"])))
    vg.add((ps_uri, TA06.sha256, Literal(sheet["sha256"])))
    vg.add((ps_uri, PROV.generatedAtTime, Literal(sheet["created_at"], datatype=XSD.dateTime)))
    if previous_sheet_id:
        prev_uri = RES[f"pattern-sheet/{_slug(previous_sheet_id)}"]
        vg.add((ps_uri, PROV.wasRevisionOf, prev_uri))
    return vg
