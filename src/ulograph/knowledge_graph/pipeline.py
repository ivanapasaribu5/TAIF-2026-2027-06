"""Pipeline Knowledge Graph tiga lapisan berbasis RDFLib, PROV-O, pySHACL, dan Oxigraph."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyoxigraph as ox
import pyshacl
from rdflib import BNode, Dataset, Graph, Literal as RDFLiteral, Namespace, RDF, RDFS, URIRef, XSD

from ulograph.domain.models import (
    ClaimStatus,
    CulturalClaim,
    DesignVerification,
    FeatureMeasurement,
    FeatureProfile,
    UlosType,
    WorksheetRecord,
)

ULO = Namespace("https://ditenun.del.ac.id/ulograph/ontology#")
DATA = Namespace("https://ditenun.del.ac.id/ulograph/data/")
PROV = Namespace("http://www.w3.org/ns/prov#")

GRAPH_ONTOLOGY = "https://ditenun.del.ac.id/ulograph/graph/ontology"
GRAPH_VISUAL = "https://ditenun.del.ac.id/ulograph/graph/visual"
GRAPH_CULTURAL = "https://ditenun.del.ac.id/ulograph/graph/cultural"
GRAPH_LINKING = "https://ditenun.del.ac.id/ulograph/graph/linking"

ULOS_NAME_MAP = {
    "harungguan": UlosType.HARUNGGUAN,
    "harurungan": UlosType.HARUNGGUAN,
    "sadum": UlosType.SADUM,
    "puca": UlosType.PUCA,
    "pucca": UlosType.PUCA,
}


@dataclass
class ValidationOutcome:
    conforms: bool
    graph_name: str
    report_text: str
    report_file: Path | None = None
    triples_added: int = 0


def _slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("_")


def _next_versioned_path(directory: Path, stem: str, ext: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    prefix = f"{stem}_v"
    suffix = ext if ext.startswith(".") else f".{ext}"
    versions: list[int] = []
    for p in directory.glob(f"{prefix}*{suffix}"):
        mid = p.name[len(prefix) : -len(suffix)]
        if mid.isdigit():
            versions.append(int(mid))
    next_v = (max(versions) + 1) if versions else 1
    return directory / f"{prefix}{next_v}{suffix}"


def _rdflib_to_ox(term: Any) -> Any:
    if isinstance(term, URIRef):
        return ox.NamedNode(str(term))
    if isinstance(term, BNode):
        return ox.BlankNode(str(term))
    if isinstance(term, RDFLiteral):
        if term.language:
            return ox.Literal(str(term), language=term.language)
        if term.datatype:
            return ox.Literal(str(term), datatype=ox.NamedNode(str(term.datatype)))
        return ox.Literal(str(term))
    raise TypeError(f"Term RDF tidak didukung: {type(term)}")


def _ox_to_rdflib(term: Any) -> Any:
    if isinstance(term, ox.NamedNode):
        return URIRef(term.value)
    if isinstance(term, ox.BlankNode):
        return BNode(term.value)
    if isinstance(term, ox.Literal):
        if term.language:
            return RDFLiteral(term.value, lang=term.language)
        dt_val = term.datatype.value if term.datatype else None
        dt = None if dt_val in (None, str(XSD.string)) else URIRef(dt_val)
        return RDFLiteral(term.value, datatype=dt)
    raise TypeError(f"Term Oxigraph tidak didukung: {type(term)}")


def load_claims_from_corpus(claims_path: Path) -> tuple[list[CulturalClaim], int]:
    """Muat korpus klaim budaya (mendukung format dict hasil ingest maupun list CulturalClaim).

    Mengembalikan (daftar_klaim_valid_ruang_lingkup, jumlah_klaim_luar_lingkup_dilewati).
    """
    raw = json.loads(claims_path.read_text(encoding="utf-8"))
    claims: list[CulturalClaim] = []
    skipped_out_of_scope = 0

    if isinstance(raw, list):
        for item in raw:
            claims.append(CulturalClaim.model_validate(item))
        return claims, 0

    if isinstance(raw, dict):
        # 1. Tiga deskripsi visual seed_characteristics.py dari Modul Lidi
        for idx, char in enumerate(raw.get("modul_lidi_characteristics", []), start=1):
            name = str(char.get("NAME", "")).strip().lower()
            utype = ULOS_NAME_MAP.get(name)
            if utype is None:
                skipped_out_of_scope += 1
                continue
            parts = [
                f"{k.replace('_', ' ')}: {v}"
                for k, v in char.items()
                if k != "NAME" and v and str(v).strip()
            ]
            claims.append(
                CulturalClaim(
                    claim_id=f"CLM-LIDI-SEED-{idx:03d}",
                    ulos_type=utype,
                    category="deskripsi_visual",
                    statement=" | ".join(parts),
                    origin="Ulospedia",
                    status=ClaimStatus.TERCATAT,
                )
            )

        # 2. Klaim hasil ingest Ulospedia (hanya ambil 3 jenis ruang lingkup: Harungguan, Sadum, Puca)
        for item in raw.get("claims", []):
            raw_type = str(item.get("ulos_type", "")).strip().lower()
            utype = ULOS_NAME_MAP.get(raw_type)
            if utype is None:
                skipped_out_of_scope += 1
                continue
            stmt = str(item.get("claim_text") or item.get("statement") or "").strip()
            if not stmt:
                skipped_out_of_scope += 1
                continue
            claims.append(
                CulturalClaim(
                    claim_id=str(item["claim_id"]),
                    ulos_type=utype,
                    category=_slug(str(item.get("topic") or item.get("category") or "umum")).lower(),
                    statement=stmt,
                    origin=str(item.get("origin") or "Ulospedia"),
                    context_ceremony=item.get("context_ceremony"),
                    context_group=item.get("context_group"),
                    context_place=item.get("context_place"),
                    status=ClaimStatus(item.get("status", "Tercatat")),
                    evidences=item.get("evidences") or [],
                    assessments=item.get("assessments") or [],
                )
            )
        return claims, skipped_out_of_scope

    raise ValueError(f"Format berkas klaim tidak dikenali: {claims_path}")


class UloGraphKG:
    """Pengelola penyimpanan lokal Oxigraph dengan gerbang validasi pySHACL."""

    def __init__(
        self,
        store_dir: Path = Path("data/outputs/oxigraph_db"),
        schema_path: Path = Path("knowledge_graph_assets/ontology/schema.ttl"),
        shapes_path: Path = Path("knowledge_graph_assets/validation/shapes.shacl.ttl"),
        reports_dir: Path = Path("data/outputs/shacl_reports"),
    ) -> None:
        self.store_dir = store_dir
        self.schema_path = schema_path
        self.shapes_path = shapes_path
        self.reports_dir = reports_dir
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.store = ox.Store(str(self.store_dir))

        self.ont_graph = Graph().parse(self.schema_path, format="turtle")
        self.shapes_graph = Graph().parse(self.shapes_path, format="turtle")
        self._load_graph_direct(self.ont_graph, GRAPH_ONTOLOGY)

    def _load_graph_direct(self, rdf_graph: Graph, graph_iri: str) -> int:
        ng = ox.NamedNode(graph_iri)
        count = 0
        for s, p, o in rdf_graph:
            self.store.add(ox.Quad(_rdflib_to_ox(s), _rdflib_to_ox(p), _rdflib_to_ox(o), ng))
            count += 1
        return count

    def _export_oxigraph_to_rdflib(self, graph_iris: list[str] | None = None) -> Graph:
        g = Graph()
        g.bind("ulo", ULO)
        g.bind("data", DATA)
        g.bind("prov", PROV)
        if graph_iris is None:
            for q in self.store:
                g.add((_ox_to_rdflib(q.subject), _ox_to_rdflib(q.predicate), _ox_to_rdflib(q.object)))
        else:
            for gi in graph_iris:
                for q in self.store.quads_for_pattern(None, None, None, ox.NamedNode(gi)):
                    g.add((_ox_to_rdflib(q.subject), _ox_to_rdflib(q.predicate), _ox_to_rdflib(q.object)))
        return g

    def _collect_profile_quads_by_node(self, fp_node: ox.NamedNode) -> list[ox.Quad]:
        """Kumpulkan semua quad milik satu FeatureProfile di GRAPH_VISUAL (tanpa menyentuh node bersama)."""
        ng = ox.NamedNode(GRAPH_VISUAL)
        owned_nodes: set[Any] = {fp_node}

        child_preds = (
            ULO.hasFeature,
            ULO.hasLajur,
            ULO.hasMotifGroup,
            ULO.hasMotifArtifact,
            ULO.hasColorSwatch,
            ULO.hasDigitalGrid,
            ULO.hasFeatureRelation,
        )
        for pred in child_preds:
            for q in self.store.quads_for_pattern(fp_node, _rdflib_to_ox(pred), None, ng):
                owned_nodes.add(q.object)
                if pred == ULO.hasColorSwatch:
                    for cq in self.store.quads_for_pattern(
                        q.object, _rdflib_to_ox(ULO.hasNearestCandidate), None, ng
                    ):
                        owned_nodes.add(cq.object)

        # Aktivitas ekstraksi & parameter hanya dihapus bila tidak dipakai FeatureProfile lain
        for q in self.store.quads_for_pattern(fp_node, _rdflib_to_ox(PROV.wasGeneratedBy), None, ng):
            act_node = q.object
            other_users = [
                uq
                for uq in self.store.quads_for_pattern(None, _rdflib_to_ox(PROV.wasGeneratedBy), act_node, ng)
                if uq.subject != fp_node
                and any(
                    True
                    for _ in self.store.quads_for_pattern(
                        uq.subject, _rdflib_to_ox(RDF.type), _rdflib_to_ox(ULO.FeatureProfile), ng
                    )
                )
            ]
            if not other_users:
                owned_nodes.add(act_node)
                for pq in self.store.quads_for_pattern(act_node, _rdflib_to_ox(ULO.usesParameters), None, ng):
                    owned_nodes.add(pq.object)

        quads: list[ox.Quad] = []
        seen: set[ox.Quad] = set()
        for node in owned_nodes:
            for q in self.store.quads_for_pattern(node, None, None, ng):
                if q not in seen:
                    seen.add(q)
                    quads.append(q)
        return quads

    def _collect_profile_quads(self, profile_id: str) -> list[ox.Quad]:
        fp_node = ox.NamedNode(str(DATA[f"profile/{_slug(profile_id)}"]))
        return self._collect_profile_quads_by_node(fp_node)

    def _collect_design_quads(self, design_id: str) -> list[ox.Quad]:
        """Kumpulkan seluruh quad milik satu design_id di GRAPH_VISUAL dan GRAPH_LINKING."""
        ng_vis = ox.NamedNode(GRAPH_VISUAL)
        ng_lnk = ox.NamedNode(GRAPH_LINKING)
        img_node = ox.NamedNode(str(DATA[f"image/{_slug(design_id)}"]))
        rec_node = ox.NamedNode(str(DATA[f"design_record/{_slug(design_id)}"]))

        quads: list[ox.Quad] = []
        seen: set[ox.Quad] = set()

        def _add(q: ox.Quad) -> None:
            if q not in seen:
                seen.add(q)
                quads.append(q)

        # 1. Semua FeatureProfile milik design_id (via prov:wasDerivedFrom img_node atau prefix FP-<did>-)
        fp_nodes: set[Any] = set()
        for q in self.store.quads_for_pattern(None, _rdflib_to_ox(PROV.wasDerivedFrom), img_node, ng_vis):
            if any(
                True
                for _ in self.store.quads_for_pattern(
                    q.subject, _rdflib_to_ox(RDF.type), _rdflib_to_ox(ULO.FeatureProfile), ng_vis
                )
            ):
                fp_nodes.add(q.subject)
        fp_prefix = f"FP-{design_id}-"
        for q in self.store.quads_for_pattern(None, _rdflib_to_ox(ULO.profileId), None, ng_vis):
            if isinstance(q.object, ox.Literal) and q.object.value.startswith(fp_prefix):
                fp_nodes.add(q.subject)

        for fp_node in fp_nodes:
            for q in self._collect_profile_quads_by_node(fp_node):
                _add(q)

        # 2. Semua WorksheetDraft milik design_id atau berasal dari profilnya
        ws_nodes: set[Any] = set()
        for q in self.store.quads_for_pattern(None, _rdflib_to_ox(ULO.designId), ox.Literal(design_id), ng_vis):
            if any(
                True
                for _ in self.store.quads_for_pattern(
                    q.subject, _rdflib_to_ox(RDF.type), _rdflib_to_ox(ULO.WorksheetDraft), ng_vis
                )
            ):
                ws_nodes.add(q.subject)
        for fp_node in fp_nodes:
            for q in self.store.quads_for_pattern(None, _rdflib_to_ox(ULO.derivedFromProfile), fp_node, ng_vis):
                ws_nodes.add(q.subject)
        for ws_node in ws_nodes:
            for q in self.store.quads_for_pattern(ws_node, None, None, ng_vis):
                _add(q)
            for q in self.store.quads_for_pattern(None, None, ws_node, ng_vis):
                _add(q)

        # 3. Node DesignImage itu sendiri
        for q in self.store.quads_for_pattern(img_node, None, None, ng_vis):
            _add(q)
        for q in self.store.quads_for_pattern(None, None, img_node, ng_vis):
            _add(q)

        # 4. Lapisan penghubung (DesignRecord + WeaverCheck milik design_id; node Weaver tetap dipertahankan)
        wc_nodes: set[Any] = set()
        for q in self.store.quads_for_pattern(rec_node, _rdflib_to_ox(ULO.hasWeaverCheck), None, ng_lnk):
            wc_nodes.add(q.object)
        for q in self.store.quads_for_pattern(rec_node, None, None, ng_lnk):
            _add(q)
        for q in self.store.quads_for_pattern(None, None, rec_node, ng_lnk):
            _add(q)
        for wc_node in wc_nodes:
            for q in self.store.quads_for_pattern(wc_node, None, None, ng_lnk):
                _add(q)

        return quads

    def purge_profile(self, profile_id: str) -> int:
        """Hapus seluruh quad lama milik satu profile_id dari GRAPH_VISUAL."""
        quads = self._collect_profile_quads(profile_id)
        for q in quads:
            self.store.remove(q)
        return len(quads)

    def purge_design(self, design_id: str) -> int:
        """Hapus seluruh quad milik satu design_id dari GRAPH_VISUAL & GRAPH_LINKING (untuk timpa/hapus versi)."""
        quads = self._collect_design_quads(design_id)
        for q in quads:
            self.store.remove(q)
        return len(quads)

    def _collect_claims_quads(self, claim_ids: list[str]) -> list[ox.Quad]:
        """Kumpulkan quad lama untuk daftar claim_id di GRAPH_CULTURAL agar pembaruan klaim bebas duplikat."""
        ng = ox.NamedNode(GRAPH_CULTURAL)
        owned_nodes: set[Any] = set()
        old_rec_acts: set[Any] = set()
        for cid in claim_ids:
            c_node = ox.NamedNode(str(DATA[f"claim/{_slug(cid)}"]))
            owned_nodes.add(c_node)
            for pred in (ULO.hasContext, ULO.hasEvidence, ULO.hasAssessment):
                for q in self.store.quads_for_pattern(c_node, _rdflib_to_ox(pred), None, ng):
                    owned_nodes.add(q.object)
            for q in self.store.quads_for_pattern(c_node, _rdflib_to_ox(PROV.wasGeneratedBy), None, ng):
                old_rec_acts.add(q.object)

        # Hapus RecordingActivity lama hanya bila tidak lagi dipakai klaim lain di luar batch ini
        for act in old_rec_acts:
            still_used = any(
                uq.subject not in owned_nodes
                for uq in self.store.quads_for_pattern(None, _rdflib_to_ox(PROV.wasGeneratedBy), act, ng)
            )
            if not still_used:
                owned_nodes.add(act)

        quads: list[ox.Quad] = []
        seen: set[ox.Quad] = set()
        for node in owned_nodes:
            for q in self.store.quads_for_pattern(node, None, None, ng):
                if q not in seen:
                    seen.add(q)
                    quads.append(q)
        return quads

    def validate_and_commit(
        self,
        candidate_graph: Graph,
        target_graph_iri: str,
        label: str,
        context_graphs: list[str] | None = None,
        replace_quads: list[ox.Quad] | None = None,
    ) -> ValidationOutcome:
        """Alur 4 langkah Subbab 2.5.4: staging RDFLib -> konteks Oxigraph -> pySHACL -> commit/reject."""
        staging = Graph()
        staging.bind("ulo", ULO)
        staging.bind("data", DATA)
        staging.bind("prov", PROV)

        excluded = set(replace_quads) if replace_quads else set()
        if context_graphs:
            for gi in context_graphs:
                for q in self.store.quads_for_pattern(None, None, None, ox.NamedNode(gi)):
                    if q in excluded:
                        continue
                    staging.add(
                        (_ox_to_rdflib(q.subject), _ox_to_rdflib(q.predicate), _ox_to_rdflib(q.object))
                    )
        for triple in candidate_graph:
            staging.add(triple)

        conforms, results_graph, results_text = pyshacl.validate(
            data_graph=staging,
            shacl_graph=self.shapes_graph,
            ont_graph=self.ont_graph,
            inference="none",
            abort_on_first=False,
        )

        if conforms:
            if replace_quads:
                for q in replace_quads:
                    self.store.remove(q)
            added = self._load_graph_direct(candidate_graph, target_graph_iri)
            return ValidationOutcome(
                conforms=True,
                graph_name=target_graph_iri,
                report_text=results_text,
                report_file=None,
                triples_added=added,
            )

        # Tidak lolos -> jangan simpan ke Oxigraph, catat laporan kesalahan berversi
        report_txt_path = _next_versioned_path(self.reports_dir, f"shacl_reject_{_slug(label)}", ".txt")
        report_ttl_path = report_txt_path.with_suffix(".ttl")
        report_txt_path.write_text(results_text, encoding="utf-8")
        results_graph.serialize(destination=str(report_ttl_path), format="turtle")
        return ValidationOutcome(
            conforms=False,
            graph_name=target_graph_iri,
            report_text=results_text,
            report_file=report_txt_path,
            triples_added=0,
        )

    def build_feature_profile_graph(self, profile: FeatureProfile) -> tuple[Graph, Graph]:
        """Bangun (visual_graph, linking_graph) dari satu FeatureProfile berversi."""
        vg = Graph()
        lg = Graph()
        for g in (vg, lg):
            g.bind("ulo", ULO)
            g.bind("data", DATA)
            g.bind("prov", PROV)

        dm = profile.design_metadata
        prov = profile.provenance
        pid = profile.profile_id
        did = dm.design_id

        img_uri = DATA[f"image/{_slug(did)}"]
        act_uri = DATA[f"activity/{_slug(prov.activity_id)}"]
        method_uri = DATA[f"method/{_slug(prov.method_version)}"]
        params_uri = DATA[f"params/{_slug(prov.activity_id)}"]
        agent_uri = DATA[f"agent/{_slug(prov.agent_name)}"]
        fp_uri = DATA[f"profile/{_slug(pid)}"]
        ulos_uri = DATA[f"ulos/{_slug(dm.ulos_type.value)}"]
        rec_uri = DATA[f"design_record/{_slug(did)}"]

        # Gambar desain (Entitas sumber)
        vg.add((img_uri, RDF.type, ULO.DesignImage))
        vg.add((img_uri, RDF.type, PROV.Entity))
        vg.add((img_uri, ULO.designId, RDFLiteral(did)))
        vg.add((img_uri, ULO.designName, RDFLiteral(dm.design_name)))
        vg.add((img_uri, ULO.datasetGroup, RDFLiteral(dm.dataset_group)))
        vg.add((img_uri, ULO.hasModuleFunction, RDFLiteral(dm.module_function.value)))
        vg.add((img_uri, ULO.imageFormat, RDFLiteral(dm.image_format)))
        vg.add((img_uri, ULO.widthPx, RDFLiteral(dm.width_px, datatype=XSD.integer)))
        vg.add((img_uri, ULO.heightPx, RDFLiteral(dm.height_px, datatype=XSD.integer)))
        vg.add((img_uri, ULO.hasAlpha, RDFLiteral(dm.has_alpha, datatype=XSD.boolean)))
        vg.add((img_uri, ULO.compressionDetected, RDFLiteral(dm.compression_detected, datatype=XSD.boolean)))
        vg.add((img_uri, ULO.sourceFilePath, RDFLiteral(dm.source_file_path)))
        vg.add((img_uri, ULO.imageSha256, RDFLiteral(dm.source_file_sha256)))

        # Metode, parameter, agen, & aktivitas ekstraksi (PROV-O)
        vg.add((method_uri, RDF.type, ULO.ExtractionMethod))
        vg.add((method_uri, RDF.type, PROV.Plan))
        vg.add((method_uri, ULO.methodVersion, RDFLiteral(prov.method_version)))

        vg.add((params_uri, RDF.type, ULO.ExtractionParameters))
        vg.add((params_uri, RDF.type, PROV.Entity))
        vg.add((params_uri, ULO.configVersion, RDFLiteral(prov.config_version)))
        vg.add((params_uri, ULO.randomSeed, RDFLiteral(prov.random_seed, datatype=XSD.integer)))
        vg.add((params_uri, ULO.parametersJson, RDFLiteral(json.dumps(prov.parameters))))

        vg.add((agent_uri, RDF.type, PROV.Agent))
        vg.add((agent_uri, RDFS.label, RDFLiteral(prov.agent_name)))

        vg.add((act_uri, RDF.type, ULO.ExtractionActivity))
        vg.add((act_uri, RDF.type, PROV.Activity))
        vg.add((act_uri, PROV.used, img_uri))
        vg.add((act_uri, ULO.usesParameters, params_uri))
        vg.add((act_uri, ULO.usesMethod, method_uri))
        vg.add((act_uri, PROV.wasAssociatedWith, agent_uri))
        vg.add((act_uri, PROV.startedAtTime, RDFLiteral(prov.executed_at.isoformat(), datatype=XSD.dateTime)))

        # FeatureProfile (berversi)
        vg.add((fp_uri, RDF.type, ULO.FeatureProfile))
        vg.add((fp_uri, RDF.type, PROV.Entity))
        vg.add((fp_uri, ULO.profileId, RDFLiteral(pid)))
        vg.add((fp_uri, ULO.profileVersion, RDFLiteral(profile.version, datatype=XSD.integer)))
        vg.add((fp_uri, PROV.wasGeneratedBy, act_uri))
        vg.add((fp_uri, PROV.wasDerivedFrom, img_uri))
        if profile.previous_profile_id:
            prev_uri = DATA[f"profile/{_slug(profile.previous_profile_id)}"]
            vg.add((fp_uri, PROV.wasRevisionOf, prev_uri))

        # Fitur S1-S5 & C1-C4
        sf = profile.structural_features
        cf = profile.color_features
        feat_uri_by_code: dict[str, URIRef] = {}
        all_feats: list[tuple[str, FeatureMeasurement]] = [
            ("structural", sf.s1_density),
            ("structural", sf.s2h_horizontal_thickness),
            ("structural", sf.s2v_vertical_thickness),
            ("structural", sf.s3h_horizontal_periodicity),
            ("structural", sf.s3v_vertical_periodicity),
            ("structural", sf.s4_component_count),
            ("structural", sf.s4_small_motif_ratio),
            ("structural", sf.s4_shape_diversity),
            ("structural", sf.s5_unique_row_ratio),
            ("structural", sf.s5_mean_hamming_distance),
            ("color", cf.c1_color_distribution),
            ("color", cf.c2_dominant_color),
            ("color", cf.c3_accent_colors),
            ("color", cf.c4_max_contrast_delta_e00),
            ("color", cf.c4_weighted_mean_contrast_delta_e00),
        ]
        for grp, fm in all_feats:
            f_uri = DATA[f"feature/{_slug(pid)}/{_slug(fm.code)}"]
            feat_uri_by_code[fm.code] = f_uri
            vg.add((fp_uri, ULO.hasFeature, f_uri))
            vg.add((f_uri, RDF.type, ULO.Feature))
            vg.add((f_uri, RDF.type, PROV.Entity))
            vg.add((f_uri, ULO.featureCode, RDFLiteral(fm.code)))
            vg.add((f_uri, ULO.featureGroup, RDFLiteral(grp)))
            vg.add((f_uri, ULO.recoverabilityStatus, RDFLiteral(fm.status.value)))
            vg.add((f_uri, PROV.wasGeneratedBy, act_uri))
            if fm.unit:
                vg.add((f_uri, ULO.featureUnit, RDFLiteral(fm.unit)))
            if fm.status_reason:
                vg.add((f_uri, ULO.statusReason, RDFLiteral(fm.status_reason)))
            if fm.value is not None:
                if isinstance(fm.value, (int, float)):
                    vg.add((f_uri, ULO.featureValue, RDFLiteral(float(fm.value), datatype=XSD.double)))
                else:
                    vg.add((f_uri, ULO.featureValue, RDFLiteral(json.dumps(fm.value, ensure_ascii=False))))

        # Elemen desain: Lajur
        lajur_uri_map: dict[str, URIRef] = {}
        for lj in profile.design_elements.fabric_area_division.lajurs:
            l_uri = DATA[f"lajur/{_slug(pid)}/{_slug(lj.lajur_id)}"]
            lajur_uri_map[lj.lajur_id] = l_uri
            vg.add((fp_uri, ULO.hasLajur, l_uri))
            vg.add((l_uri, RDF.type, ULO.Lajur))
            vg.add((l_uri, RDF.type, ULO.DesignElement))
            vg.add((l_uri, RDF.type, PROV.Entity))
            vg.add((l_uri, PROV.wasGeneratedBy, act_uri))
            vg.add((l_uri, ULO.lajurId, RDFLiteral(lj.lajur_id)))
            vg.add((l_uri, ULO.orderIndex, RDFLiteral(lj.order_index, datatype=XSD.integer)))
            vg.add((l_uri, ULO.rowStart, RDFLiteral(lj.row_start, datatype=XSD.integer)))
            vg.add((l_uri, ULO.rowEnd, RDFLiteral(lj.row_end, datatype=XSD.integer)))
            vg.add((l_uri, ULO.heightRows, RDFLiteral(lj.height_rows, datatype=XSD.integer)))
            vg.add((l_uri, ULO.lajurKind, RDFLiteral(lj.kind.value)))

        # Elemen desain: MotifGroup + Artefak komponen motif
        md = profile.design_elements.motif_detail
        for mt in md.motif_groups:
            m_uri = DATA[f"motif/{_slug(pid)}/{_slug(mt.motif_group_id)}"]
            vg.add((fp_uri, ULO.hasMotifGroup, m_uri))
            vg.add((m_uri, RDF.type, ULO.MotifGroup))
            vg.add((m_uri, RDF.type, ULO.DesignElement))
            vg.add((m_uri, RDF.type, PROV.Entity))
            vg.add((m_uri, PROV.wasGeneratedBy, act_uri))
            vg.add((m_uri, ULO.motifGroupId, RDFLiteral(mt.motif_group_id)))
            if mt.lajur_id in lajur_uri_map:
                vg.add((m_uri, ULO.inLajur, lajur_uri_map[mt.lajur_id]))
            vg.add((m_uri, ULO.occurrenceCount, RDFLiteral(mt.occurrence_count, datatype=XSD.integer)))
            vg.add((m_uri, ULO.relativeSizeInLajur, RDFLiteral(mt.relative_size_in_lajur, datatype=XSD.double)))
            vg.add((m_uri, ULO.geometricShapeDesc, RDFLiteral(mt.geometric_shape_desc)))
            vg.add((m_uri, ULO.orientation, RDFLiteral(mt.orientation)))
            if mt.repeat_unit_cols is not None:
                vg.add((m_uri, ULO.repeatUnitCols, RDFLiteral(mt.repeat_unit_cols, datatype=XSD.integer)))
            vg.add((m_uri, ULO.symmetricHorizontal, RDFLiteral(mt.symmetric_horizontal, datatype=XSD.boolean)))
            vg.add((m_uri, ULO.symmetricVertical, RDFLiteral(mt.symmetric_vertical, datatype=XSD.boolean)))
            vg.add((m_uri, ULO.isMainMotifCandidate, RDFLiteral(mt.is_main_motif_candidate, datatype=XSD.boolean)))

        if md.artifact is not None:
            a_uri = DATA[f"artifact/{_slug(md.artifact.artifact_id)}"]
            vg.add((fp_uri, ULO.hasMotifArtifact, a_uri))
            vg.add((a_uri, RDF.type, ULO.MotifArtifact))
            vg.add((a_uri, RDF.type, PROV.Entity))
            vg.add((a_uri, PROV.wasGeneratedBy, act_uri))
            vg.add((a_uri, ULO.componentsJsonPath, RDFLiteral(md.artifact.components_json_path)))
            vg.add((a_uri, ULO.componentsJsonSha256, RDFLiteral(md.artifact.components_json_sha256)))
            vg.add((a_uri, ULO.atlasPngPath, RDFLiteral(md.artifact.atlas_png_path)))
            vg.add((a_uri, ULO.atlasPngSha256, RDFLiteral(md.artifact.atlas_png_sha256)))

        # Elemen desain: Palet warna & kandidat DiTenun
        for sw in profile.design_elements.palette.colors:
            c_uri = DATA[f"color/{_slug(pid)}/c{sw.color_index}"]
            vg.add((fp_uri, ULO.hasColorSwatch, c_uri))
            vg.add((c_uri, RDF.type, ULO.ColorSwatch))
            vg.add((c_uri, RDF.type, ULO.DesignElement))
            vg.add((c_uri, RDF.type, PROV.Entity))
            vg.add((c_uri, PROV.wasGeneratedBy, act_uri))
            vg.add((c_uri, ULO.hexCode, RDFLiteral(sw.hex_code)))
            vg.add((c_uri, ULO.areaRatio, RDFLiteral(sw.area_ratio, datatype=XSD.double)))
            for role in sw.roles:
                vg.add((c_uri, ULO.colorRole, RDFLiteral(role.value)))
            for lid in sw.lajur_ids:
                if lid in lajur_uri_map:
                    vg.add((c_uri, ULO.appearsInLajur, lajur_uri_map[lid]))
            for rank, cand in enumerate(sw.nearest_candidates, start=1):
                p_uri = DATA[f"palette_cand/{_slug(pid)}/c{sw.color_index}/r{rank}"]
                vg.add((c_uri, ULO.hasNearestCandidate, p_uri))
                vg.add((p_uri, RDF.type, ULO.PaletteCandidate))
                vg.add((p_uri, ULO.paletteCode, RDFLiteral(cand.palette_code)))
                if cand.equivalent_codes:
                    vg.add((p_uri, ULO.equivalentCodes, RDFLiteral(",".join(cand.equivalent_codes))))
                vg.add((p_uri, ULO.deltaE00, RDFLiteral(cand.delta_e00, datatype=XSD.double)))
                vg.add((p_uri, ULO.withinThreshold, RDFLiteral(cand.within_threshold, datatype=XSD.boolean)))

        # Elemen desain: Rujukan grid pola digital (tabel grid tetap di berkas eksternal!)
        dg = profile.design_elements.digital_grid
        if dg.grid_file_path and dg.grid_file_sha256:
            g_uri = DATA[f"grid/{_slug(pid)}"]
            vg.add((fp_uri, ULO.hasDigitalGrid, g_uri))
            vg.add((g_uri, RDF.type, ULO.DigitalGridRef))
            vg.add((g_uri, RDF.type, ULO.DesignElement))
            vg.add((g_uri, RDF.type, PROV.Entity))
            vg.add((g_uri, PROV.wasGeneratedBy, act_uri))
            vg.add((g_uri, ULO.gridFilePath, RDFLiteral(dg.grid_file_path)))
            vg.add((g_uri, ULO.gridFileSha256, RDFLiteral(dg.grid_file_sha256)))
            vg.add((g_uri, ULO.recoverabilityStatus, RDFLiteral(dg.status.value)))
            if dg.cell_width_px is not None:
                vg.add((g_uri, ULO.cellWidthPx, RDFLiteral(dg.cell_width_px, datatype=XSD.integer)))
            if dg.cell_height_px is not None:
                vg.add((g_uri, ULO.cellHeightPx, RDFLiteral(dg.cell_height_px, datatype=XSD.integer)))
            if dg.grid_rows is not None:
                vg.add((g_uri, ULO.gridRows, RDFLiteral(dg.grid_rows, datatype=XSD.integer)))
            if dg.grid_cols is not None:
                vg.add((g_uri, ULO.gridCols, RDFLiteral(dg.grid_cols, datatype=XSD.integer)))
            if dg.simplified_changed_cells is not None:
                vg.add((g_uri, ULO.simplifiedChangedCells, RDFLiteral(dg.simplified_changed_cells, datatype=XSD.integer)))

        # Relasi fitur (turunan / empiris)
        for rel in profile.feature_relations:
            r_uri = DATA[f"feature_relation/{_slug(rel.relation_id)}"]
            vg.add((fp_uri, ULO.hasFeatureRelation, r_uri))
            vg.add((r_uri, RDF.type, ULO.FeatureRelation))
            vg.add((r_uri, RDF.type, PROV.Entity))
            vg.add((r_uri, ULO.relationType, RDFLiteral(rel.relation_type.value)))
            vg.add((r_uri, ULO.relationValue, RDFLiteral(float(rel.value), datatype=XSD.double)))
            vg.add((r_uri, ULO.relationMethod, RDFLiteral(rel.method)))
            vg.add((r_uri, PROV.wasGeneratedBy, act_uri))
            if rel.source_feature in feat_uri_by_code:
                vg.add((r_uri, ULO.sourceFeature, feat_uri_by_code[rel.source_feature]))
            if rel.target_feature in feat_uri_by_code:
                vg.add((r_uri, ULO.targetFeature, feat_uri_by_code[rel.target_feature]))

        # Lapisan penghubung: Catatan desain menghubungkan gambar <-> jenis ulos
        lg.add((rec_uri, RDF.type, ULO.DesignRecord))
        lg.add((rec_uri, RDF.type, PROV.Entity))
        lg.add((rec_uri, ULO.aboutDesignImage, img_uri))
        lg.add((rec_uri, ULO.hasUlosType, ulos_uri))
        lg.add((rec_uri, ULO.isTypeVerified, RDFLiteral(False, datatype=XSD.boolean)))
        return vg, lg

    def ingest_feature_profile(self, profile: FeatureProfile) -> tuple[ValidationOutcome, ValidationOutcome]:
        vg, lg = self.build_feature_profile_graph(profile)

        # Kumpulkan quad lama milik profile_id & DesignImage ini agar re-ingest/timpa bersifat atomik & bebas duplikat
        ng_vis = ox.NamedNode(GRAPH_VISUAL)
        img_node = ox.NamedNode(str(DATA[f"image/{_slug(profile.design_metadata.design_id)}"]))
        replace_visual = self._collect_profile_quads(profile.profile_id)
        seen_vis = set(replace_visual)
        for q in self.store.quads_for_pattern(img_node, None, None, ng_vis):
            if q not in seen_vis:
                seen_vis.add(q)
                replace_visual.append(q)

        out_v = self.validate_and_commit(
            vg,
            GRAPH_VISUAL,
            label=f"profile_{profile.profile_id}",
            context_graphs=[GRAPH_VISUAL],
            replace_quads=replace_visual or None,
        )

        # Pada lapisan penghubung, jaga agar isTypeVerified / aboutDesignImage / hasUlosType tidak ganda
        ng_lnk = ox.NamedNode(GRAPH_LINKING)
        rec_node = ox.NamedNode(str(DATA[f"design_record/{_slug(profile.design_metadata.design_id)}"]))
        existing_verified = list(
            self.store.quads_for_pattern(rec_node, _rdflib_to_ox(ULO.isTypeVerified), None, ng_lnk)
        )
        has_existing_checks = any(
            True for _ in self.store.quads_for_pattern(rec_node, _rdflib_to_ox(ULO.hasWeaverCheck), None, ng_lnk)
        )
        replace_linking: list[ox.Quad] = []
        for pred in (ULO.aboutDesignImage, ULO.hasUlosType):
            replace_linking.extend(self.store.quads_for_pattern(rec_node, _rdflib_to_ox(pred), None, ng_lnk))
        if has_existing_checks and existing_verified:
            # Pertahankan status verifikasi penenun yang sudah ada bila profil tambahan di-ingest
            rec_uri = DATA[f"design_record/{_slug(profile.design_metadata.design_id)}"]
            lg.remove((rec_uri, ULO.isTypeVerified, None))
        else:
            replace_linking.extend(existing_verified)

        out_l = (
            self.validate_and_commit(
                lg,
                GRAPH_LINKING,
                label=f"linking_{profile.design_metadata.design_id}",
                context_graphs=[GRAPH_VISUAL, GRAPH_CULTURAL, GRAPH_LINKING],
                replace_quads=replace_linking or None,
            )
            if out_v.conforms
            else ValidationOutcome(False, GRAPH_LINKING, "Dibatalkan karena visual graph gagal SHACL.")
        )
        return out_v, out_l

    def ingest_verification(self, verification: DesignVerification) -> ValidationOutcome:
        lg = Graph()
        lg.bind("ulo", ULO)
        lg.bind("data", DATA)
        lg.bind("prov", PROV)

        rec_uri = DATA[f"design_record/{_slug(verification.design_id)}"]
        # Hapus nilai isTypeVerified lama di Oxigraph agar konsisten dengan status baru
        for q in list(
            self.store.quads_for_pattern(
                _rdflib_to_ox(rec_uri), _rdflib_to_ox(ULO.isTypeVerified), None, ox.NamedNode(GRAPH_LINKING)
            )
        ):
            self.store.remove(q)

        lg.add((rec_uri, RDF.type, ULO.DesignRecord))
        lg.add((rec_uri, ULO.isTypeVerified, RDFLiteral(verification.is_type_verified, datatype=XSD.boolean)))
        for idx, chk in enumerate(verification.checks, start=1):
            c_uri = DATA[f"weaver_check/{_slug(verification.design_id)}/{idx}"]
            w_uri = DATA[f"weaver/{_slug(chk.weaver_id)}"]
            lg.add((w_uri, RDF.type, ULO.Weaver))
            lg.add((w_uri, RDF.type, PROV.Agent))
            lg.add((w_uri, RDFS.label, RDFLiteral(chk.weaver_id)))
            lg.add((c_uri, RDF.type, ULO.WeaverCheck))
            lg.add((c_uri, RDF.type, PROV.Activity))
            lg.add((c_uri, ULO.checkedBy, w_uri))
            lg.add((c_uri, ULO.typeDecision, RDFLiteral(chk.type_decision.value)))
            lg.add((c_uri, ULO.motifDecision, RDFLiteral(chk.motif_decision.value)))
            lg.add((c_uri, ULO.colorDecision, RDFLiteral(chk.color_decision.value)))
            lg.add((c_uri, PROV.endedAtTime, RDFLiteral(chk.checked_at.isoformat(), datatype=XSD.dateTime)))
            lg.add((rec_uri, ULO.hasWeaverCheck, c_uri))

        return self.validate_and_commit(lg, GRAPH_LINKING, label=f"verify_{verification.design_id}")

    def build_claims_graph(self, claims: list[CulturalClaim]) -> Graph:
        cg = Graph()
        cg.bind("ulo", ULO)
        cg.bind("data", DATA)
        cg.bind("prov", PROV)

        for ut in UlosType:
            u_uri = DATA[f"ulos/{_slug(ut.value)}"]
            cg.add((u_uri, RDF.type, ULO.UlosType))
            cg.add((u_uri, RDFS.label, RDFLiteral(ut.value)))

        rec_act = DATA[f"recording_activity/{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"]
        cg.add((rec_act, RDF.type, ULO.RecordingActivity))
        cg.add((rec_act, RDF.type, PROV.Activity))

        for cl in claims:
            c_uri = DATA[f"claim/{_slug(cl.claim_id)}"]
            u_uri = DATA[f"ulos/{_slug(cl.ulos_type.value)}"]
            cg.add((c_uri, RDF.type, ULO.CulturalClaim))
            cg.add((c_uri, RDF.type, PROV.Entity))
            cg.add((c_uri, ULO.claimId, RDFLiteral(cl.claim_id)))
            cg.add((c_uri, ULO.aboutUlosType, u_uri))
            cg.add((c_uri, ULO.claimCategory, RDFLiteral(cl.category)))
            cg.add((c_uri, ULO.claimStatement, RDFLiteral(cl.statement)))
            cg.add((c_uri, ULO.claimStatus, RDFLiteral(cl.status.value)))
            cg.add((c_uri, PROV.wasGeneratedBy, rec_act))
            if cl.origin:
                cg.add((c_uri, ULO.claimOrigin, RDFLiteral(cl.origin)))
            if cl.context_ceremony or cl.context_group or cl.context_place:
                ctx_uri = DATA[f"context/{_slug(cl.claim_id)}"]
                cg.add((ctx_uri, RDF.type, ULO.CulturalContext))
                if cl.context_ceremony:
                    cg.add((ctx_uri, RDFS.comment, RDFLiteral(cl.context_ceremony)))
                cg.add((c_uri, ULO.hasContext, ctx_uri))

            for e_idx, ev in enumerate(cl.evidences, start=1):
                e_uri = DATA[f"evidence/{_slug(cl.claim_id)}/{e_idx}"]
                d_uri = DATA[f"document/{_slug(ev.document_id)}"]
                cg.add((d_uri, RDF.type, ULO.SourceDocument))
                cg.add((d_uri, RDF.type, PROV.Entity))
                cg.add((d_uri, ULO.citation, RDFLiteral(ev.citation)))
                cg.add((e_uri, RDF.type, ULO.EvidenceQuote))
                cg.add((e_uri, RDF.type, PROV.Entity))
                cg.add((e_uri, ULO.quoteText, RDFLiteral(ev.quote)))
                cg.add((e_uri, ULO.pageNumber, RDFLiteral(ev.page)))
                cg.add((e_uri, ULO.evidenceRelation, RDFLiteral(ev.relation.value)))
                cg.add((e_uri, ULO.fromDocument, d_uri))
                cg.add((c_uri, ULO.hasEvidence, e_uri))

            for asmt in cl.assessments:
                a_uri = DATA[f"assessment/{_slug(asmt.assessment_id)}"]
                cg.add((a_uri, RDF.type, ULO.ClaimAssessment))
                cg.add((a_uri, RDF.type, PROV.Activity))
                cg.add((a_uri, ULO.reviewerName, RDFLiteral(asmt.reviewer_name)))
                cg.add((a_uri, ULO.reviewedAt, RDFLiteral(asmt.reviewed_at.isoformat(), datatype=XSD.dateTime)))
                if asmt.previous_status:
                    cg.add((a_uri, ULO.previousStatus, RDFLiteral(asmt.previous_status.value)))
                cg.add((a_uri, ULO.newStatus, RDFLiteral(asmt.new_status.value)))
                cg.add((a_uri, ULO.decision, RDFLiteral(asmt.decision)))
                cg.add((a_uri, ULO.reason, RDFLiteral(asmt.reason)))
                cg.add((c_uri, ULO.hasAssessment, a_uri))

        return cg

    def ingest_claims(self, claims: list[CulturalClaim], label: str = "claims_batch") -> ValidationOutcome:
        cg = self.build_claims_graph(claims)
        replace_cultural = self._collect_claims_quads([cl.claim_id for cl in claims])
        return self.validate_and_commit(
            cg,
            GRAPH_CULTURAL,
            label=label,
            context_graphs=[GRAPH_CULTURAL],
            replace_quads=replace_cultural or None,
        )

    def ingest_worksheet(self, record: WorksheetRecord, derived_from_iris: list[str] | None = None) -> ValidationOutcome:
        wg = Graph()
        wg.bind("ulo", ULO)
        wg.bind("data", DATA)
        wg.bind("prov", PROV)

        w_uri = DATA[f"worksheet/{_slug(record.worksheet_id)}"]
        fp_uri = URIRef(record.source_profile_iri)
        wg.add((w_uri, RDF.type, ULO.WorksheetDraft))
        wg.add((w_uri, RDF.type, PROV.Entity))
        wg.add((w_uri, ULO.designId, RDFLiteral(record.design_id)))
        wg.add((w_uri, ULO.worksheetVersion, RDFLiteral(record.version, datatype=XSD.integer)))
        wg.add((w_uri, ULO.derivedFromProfile, fp_uri))
        wg.add((w_uri, PROV.wasDerivedFrom, fp_uri))
        wg.add((w_uri, ULO.pdfPath, RDFLiteral(record.pdf_path)))
        wg.add((w_uri, ULO.requiresWeaverReview, RDFLiteral(True, datatype=XSD.boolean)))
        wg.add((w_uri, PROV.generatedAtTime, RDFLiteral(record.generated_at.isoformat(), datatype=XSD.dateTime)))
        if derived_from_iris:
            for iri in derived_from_iris:
                wg.add((w_uri, PROV.wasDerivedFrom, URIRef(iri)))
        if record.previous_version_iri:
            wg.add((w_uri, PROV.wasRevisionOf, URIRef(record.previous_version_iri)))

        w_node = ox.NamedNode(str(w_uri))
        replace_ws = list(self.store.quads_for_pattern(w_node, None, None, ox.NamedNode(GRAPH_VISUAL)))
        return self.validate_and_commit(
            wg,
            GRAPH_VISUAL,
            label=f"worksheet_{record.worksheet_id}",
            context_graphs=[GRAPH_VISUAL],
            replace_quads=replace_ws or None,
        )

    def run_sparql(self, query: str) -> list[dict[str, str | None]]:
        """Jalankan SPARQL SELECT lintas named graph (union default graph)."""
        res = self.store.query(query, use_default_graph_as_union=True)
        vars_ = [v.value for v in res.variables]
        rows: list[dict[str, str | None]] = []
        for sol in res:
            row: dict[str, str | None] = {}
            for name in vars_:
                val = sol[name]
                row[name] = val.value if val is not None else None
            rows.append(row)
        return rows

    def export_rdf(self, export_dir: Path = Path("data/outputs/exports_rdf"), stem: str = "ulograph_knowledge_graph") -> tuple[Path, Path]:
        """Ekspor seluruh KG ke .trig (ber-named graph) dan .ttl (union) berversi."""
        trig_path = _next_versioned_path(export_dir, stem, ".trig")
        ttl_path = trig_path.with_suffix(".ttl")

        ds = Dataset()
        ds.bind("ulo", ULO)
        ds.bind("data", DATA)
        ds.bind("prov", PROV)
        for q in self.store:
            s, p, o = _ox_to_rdflib(q.subject), _ox_to_rdflib(q.predicate), _ox_to_rdflib(q.object)
            if isinstance(q.graph_name, ox.NamedNode):
                ds.graph(URIRef(q.graph_name.value)).add((s, p, o))
            else:
                ds.default_context.add((s, p, o))
        ds.serialize(destination=str(trig_path), format="trig")

        union_g = self._export_oxigraph_to_rdflib()
        union_g.serialize(destination=str(ttl_path), format="turtle")
        return trig_path, ttl_path

    def get_latest_worksheet_info(self, design_id: str) -> tuple[int, str | None]:
        """Mengembalikan (versi_terakhir, iri_versi_terakhir) draf lembar pola kerja untuk design_id."""
        safe_id = design_id.replace("\\", "\\\\").replace('"', '\\"')
        q = f"""
            PREFIX prov: <http://www.w3.org/ns/prov#>
            PREFIX ulo:  <https://ditenun.del.ac.id/ulograph/ontology#>
            SELECT ?ws ?v WHERE {{
                ?ws a ulo:WorksheetDraft ;
                    ulo:designId "{safe_id}" ;
                    ulo:worksheetVersion ?v .
                FILTER NOT EXISTS {{
                    ?newer a ulo:WorksheetDraft ;
                           prov:wasRevisionOf ?ws .
                }}
            }}
            ORDER BY DESC(?v)
            LIMIT 1
        """
        rows = self.run_sparql(q)
        if not rows:
            return 0, None
        return int(rows[0]["v"] or 0), rows[0]["ws"]

    def fetch_worksheet_bundle(
        self,
        design_id: str,
        queries_dir: Path = Path("knowledge_graph_assets/queries/worksheet"),
    ) -> dict[str, Any]:
        """Ambil seluruh data satu desain (versi FeatureProfile terbaru) dari Oxigraph bebas Cartesian product."""
        safe_id = design_id.replace("\\", "\\\\").replace('"', '\\"')

        def run_file(fname: str) -> list[dict[str, str | None]]:
            q = (queries_dir / fname).read_text(encoding="utf-8").replace("__DESIGN_ID__", safe_id)
            return self.run_sparql(q)

        prov_rows = run_file("ws_provenance_grid.rq")
        if not prov_rows:
            raise ValueError(f"Desain '{design_id}' tidak ditemukan di Oxigraph.")
        header = prov_rows[0]

        features: dict[str, dict[str, str | None]] = {}
        for r in run_file("ws_features.rq"):
            if r["featureCode"]:
                features[r["featureCode"]] = r

        lajurs = run_file("ws_lajurs.rq")
        motifs = run_file("ws_motifs.rq")

        # Agregasi swatch palet agar role, lajur, dan kandidat tidak terduplikasi
        swatch_map: dict[str, dict[str, Any]] = {}
        for r in run_file("ws_palette.rq"):
            sw_iri = r["swatch"]
            if not sw_iri:
                continue
            item = swatch_map.setdefault(
                sw_iri,
                {
                    "iri": sw_iri,
                    "hex_code": r["hexCode"],
                    "area_ratio": float(r["areaRatio"]) if r["areaRatio"] else 0.0,
                    "roles": [],
                    "lajur_ids": [],
                    "candidates": [],
                },
            )
            if r["colorRole"] and r["colorRole"] not in item["roles"]:
                item["roles"].append(r["colorRole"])
            if r["lajurId"] and r["lajurId"] not in item["lajur_ids"]:
                item["lajur_ids"].append(r["lajurId"])
            if r["paletteCode"]:
                cand_key = (r["paletteCode"], r["deltaE00"])
                if not any((c["palette_code"], c["delta_e00_raw"]) == cand_key for c in item["candidates"]):
                    item["candidates"].append(
                        {
                            "palette_code": r["paletteCode"],
                            "equivalent_codes": [c for c in (r["equivalentCodes"] or "").split(",") if c],
                            "delta_e00": float(r["deltaE00"]) if r["deltaE00"] else 0.0,
                            "delta_e00_raw": r["deltaE00"],
                            "within_threshold": str(r["withinThreshold"]).lower() == "true",
                        }
                    )
        palette = sorted(swatch_map.values(), key=lambda x: -x["area_ratio"])

        # Agregasi klaim budaya layak tampil (Bersumber / Terkonfirmasi pada desain terverifikasi)
        claim_map: dict[str, dict[str, Any]] = {}
        for r in run_file("ws_claims.rq"):
            cid = r["claimId"]
            if not cid:
                continue
            cl = claim_map.setdefault(
                cid,
                {
                    "iri": r["claim"],
                    "claim_id": cid,
                    "ulos_label": r["ulosLabel"],
                    "status": r["claimStatus"],
                    "category": r["claimCategory"],
                    "statement": r["claimStatement"],
                    "evidences": [],
                    "reviewers": [],
                },
            )
            if r["citation"]:
                ev_key = (r["citation"], r["page"])
                if not any((e["citation"], e["page"]) == ev_key for e in cl["evidences"]):
                    cl["evidences"].append(
                        {
                            "citation": r["citation"],
                            "page": r["page"],
                            "quote": r["quote"],
                            "relation": r["evidenceRelation"],
                        }
                    )
            if r["reviewer"]:
                rv_key = (r["reviewer"], r["reviewedAt"])
                if not any((v["reviewer"], v["reviewed_at"]) == rv_key for v in cl["reviewers"]):
                    cl["reviewers"].append(
                        {
                            "reviewer": r["reviewer"],
                            "reviewed_at": r["reviewedAt"],
                            "decision": r["decision"],
                        }
                    )

        return {
            "header": header,
            "features": features,
            "lajurs": lajurs,
            "motifs": motifs,
            "palette": palette,
            "claims": list(claim_map.values()),
        }
