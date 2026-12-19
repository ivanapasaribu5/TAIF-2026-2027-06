"""Persistent Oxigraph RDF quad store with SHACL gate and Cytoscape.js export."""

from __future__ import annotations

import io
import threading
from pathlib import Path
from typing import Any

import pyoxigraph as ox
from rdflib import Graph

from ta06.config import RuntimePaths
from ta06.knowledge_graph.rdf_builder import (
    GRAPH_CULTURAL,
    GRAPH_LINKING,
    GRAPH_VISUAL,
    build_cultural_claim_graphs,
    build_pattern_sheet_graph,
    build_visual_feature_graphs,
)
from ta06.knowledge_graph.shacl_validator import SHACLValidationResult, validate_graph_shacl
from ta06.profiles.schema import FeatureProfile


class OxigraphKGStore:
    """Manages the three-layer TA06 Knowledge Graph in persistent pyoxigraph."""

    def __init__(self, store_dir: Path | None = None) -> None:
        paths = RuntimePaths()
        paths.ensure_dirs()
        self.store_dir = Path(store_dir or paths.oxigraph_dir)
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._store = ox.Store(str(self.store_dir))
        self._stats_cache: dict[str, Any] | None = None

    def _load_rdflib_into_named_graph(self, rdf_graph: Graph, graph_iri: str) -> int:
        nt_bytes = rdf_graph.serialize(format="nt").encode("utf-8")
        named = ox.NamedNode(graph_iri)
        with self._lock:
            self._store.load(
                input=nt_bytes,
                format=ox.RdfFormat.N_TRIPLES,
                to_graph=named,
            )
            self._stats_cache = None
        return len(rdf_graph)

    def ingest_feature_profile(self, profile: FeatureProfile) -> tuple[SHACLValidationResult, int]:
        """Validate Feature Profile RDF with SHACL; store in Oxigraph ONLY if valid."""
        vg, lg = build_visual_feature_graphs(profile)
        combined = vg + lg
        validation = validate_graph_shacl(combined)
        if not validation.conforms:
            return validation, 0
        c1 = self._load_rdflib_into_named_graph(vg, GRAPH_VISUAL)
        c2 = self._load_rdflib_into_named_graph(lg, GRAPH_LINKING)
        return validation, c1 + c2

    def ingest_cultural_claim(self, claim: dict[str, Any]) -> tuple[SHACLValidationResult, int]:
        """Validate Cultural Claim RDF with SHACL; store in Oxigraph ONLY if valid."""
        cg, lg = build_cultural_claim_graphs(claim)
        combined = cg + lg
        validation = validate_graph_shacl(combined)
        if not validation.conforms:
            return validation, 0
        c1 = self._load_rdflib_into_named_graph(cg, GRAPH_CULTURAL)
        c2 = self._load_rdflib_into_named_graph(lg, GRAPH_LINKING)
        return validation, c1 + c2

    def ingest_pattern_sheet(self, sheet: dict[str, Any], previous_sheet_id: str | None = None) -> int:
        vg = build_pattern_sheet_graph(sheet, previous_sheet_id)
        return self._load_rdflib_into_named_graph(vg, GRAPH_VISUAL)

    def query_sparql(self, sparql: str) -> dict[str, Any]:
        """Execute a SPARQL SELECT/ASK query against Oxigraph and return rows."""
        with self._lock:
            res = self._store.query(sparql)
            if isinstance(res, bool):
                return {"type": "ask", "result": res, "variables": [], "rows": []}
            if isinstance(res, ox.QuerySolutions):
                variables = [v.value for v in res.variables]
                rows: list[dict[str, str | None]] = []
                for sol in res:
                    row_dict: dict[str, str | None] = {}
                    for var in variables:
                        term = sol[var]
                        if term is None:
                            row_dict[var] = None
                        elif isinstance(term, ox.Literal):
                            row_dict[var] = term.value
                        elif isinstance(term, ox.NamedNode):
                            row_dict[var] = term.value
                        else:
                            row_dict[var] = str(term)
                    rows.append(row_dict)
                return {"type": "select", "variables": variables, "rows": rows, "count": len(rows)}
            return {"type": "graph", "variables": [], "rows": [], "count": 0}

    def stats(self) -> dict[str, Any]:
        """Return actual quad counts per named graph layer (cached until next ingest)."""
        with self._lock:
            if self._stats_cache is not None:
                return self._stats_cache
            counts: dict[str, int] = {}
            total = len(self._store)
            for layer_name, iri in [
                ("visual_features", GRAPH_VISUAL),
                ("cultural_claims", GRAPH_CULTURAL),
                ("linking", GRAPH_LINKING),
            ]:
                q = f"SELECT (COUNT(*) AS ?c) WHERE {{ GRAPH <{iri}> {{ ?s ?p ?o }} }}"
                res = self._store.query(q)
                c = 0
                for sol in res:
                    if sol["c"] is not None:
                        c = int(sol["c"].value)
                counts[layer_name] = c
            self._stats_cache = {
                "total_quads": total,
                "layers": counts,
                "store_path": str(self.store_dir),
            }
            return self._stats_cache

    def export_rdf(self, fmt: str = "nquads") -> str:
        """Export actual Oxigraph store as N-Quads or TriG."""
        rdf_fmt = ox.RdfFormat.TRIG if fmt.lower() == "trig" else ox.RdfFormat.N_QUADS
        buf = io.BytesIO()
        with self._lock:
            self._store.dump(buf, format=rdf_fmt)
        return buf.getvalue().decode("utf-8")

    def to_cytoscape_elements(
        self,
        layer_filter: str | None = None,
        entity_type_filter: str | None = None,
        limit: int = 250,
    ) -> dict[str, Any]:
        """Serialize real Oxigraph quads into Cytoscape.js nodes & edges.

        When layer_filter is None/'all', balances sampling across all three
        named graphs (linking, cultural, visual) so every layer and cross-layer
        connections are always represented.
        """
        layer_map = {
            GRAPH_VISUAL: "visual",
            GRAPH_CULTURAL: "cultural",
            GRAPH_LINKING: "linking",
        }
        is_all_layers = layer_filter not in {"visual", "cultural", "linking"}

        def _canonical_layer(uri: str, graph_layer: str) -> str:
            if not is_all_layers:
                return graph_layer
            if "/ulos-type/" in uri:
                return "linking"
            if "/claim/" in uri or "/source/" in uri or "/claim-event/" in uri:
                return "cultural"
            if (
                "/design/" in uri
                or "/profile/" in uri
                or "/image/" in uri
                or "/feature/" in uri
                or "/feature-rel/" in uri
                or "/palette/" in uri
                or "/palette-cand/" in uri
                or "/band/" in uri
                or "/motif-group/" in uri
                or "/pattern-sheet/" in uri
                or "/artifact/" in uri
                or "/activity/" in uri
                or "/agent/" in uri
            ):
                return "visual"
            return graph_layer

        nodes: dict[str, dict[str, Any]] = {}
        edges: list[dict[str, Any]] = []
        seen_edges: set[tuple[str, str, str]] = set()
        edge_idx = 0

        def _ensure_node(uri: str, g_iri: str, graph_layer: str) -> dict[str, Any]:
            resolved_layer = _canonical_layer(uri, graph_layer)
            if uri not in nodes:
                nodes[uri] = {
                    "id": uri,
                    "label": uri.split("/")[-1],
                    "type": "Resource",
                    "layer": resolved_layer,
                    "named_graph": g_iri,
                    "properties": {},
                }
            else:
                # Preserve canonical layer when combining named graphs
                if is_all_layers:
                    nodes[uri]["layer"] = resolved_layer
            return nodes[uri]

        def _consume_quads(
            g_iri: str,
            graph_layer: str,
            max_new_nodes: int,
            max_new_edges: int,
            preferred_subjects: set[str] | None = None,
        ) -> None:
            nonlocal edge_idx
            named = ox.NamedNode(g_iri)
            added_nodes = 0
            added_edges = 0

            # First pass: collect quads; prioritize those attached to already-selected subjects
            quads = list(self._store.quads_for_pattern(None, None, None, named))
            if preferred_subjects:
                quads.sort(
                    key=lambda q: (
                        0
                        if (
                            (q.subject.value if hasattr(q.subject, "value") else str(q.subject)) in preferred_subjects
                            or (isinstance(q.object, ox.NamedNode) and q.object.value in preferred_subjects)
                        )
                        else 1
                    )
                )

            # Apply literals & rdf:type to existing nodes first so labels/types are always complete
            for quad in quads:
                s = quad.subject.value if hasattr(quad.subject, "value") else str(quad.subject)
                p = quad.predicate.value
                p_short = p.split("#")[-1].split("/")[-1]
                if s in nodes:
                    if isinstance(quad.object, ox.Literal):
                        nodes[s]["properties"][p_short] = quad.object.value
                        if p_short == "label":
                            nodes[s]["label"] = quad.object.value
                    elif isinstance(quad.object, ox.NamedNode) and (p.endswith("#type") or p.endswith("/type")):
                        t_short = quad.object.value.split("#")[-1].split("/")[-1]
                        if nodes[s]["type"] == "Resource" or not t_short.startswith("Entity"):
                            nodes[s]["type"] = t_short

            # Second pass: add new nodes and edges within this layer's budget
            for quad in quads:
                s = quad.subject.value if hasattr(quad.subject, "value") else str(quad.subject)
                p = quad.predicate.value
                p_short = p.split("#")[-1].split("/")[-1]

                s_is_new = s not in nodes
                if s_is_new and added_nodes >= max_new_nodes:
                    continue

                node_s = _ensure_node(s, g_iri, graph_layer)
                if s_is_new:
                    added_nodes += 1

                if isinstance(quad.object, ox.Literal):
                    node_s["properties"][p_short] = quad.object.value
                    if p_short == "label":
                        node_s["label"] = quad.object.value
                elif isinstance(quad.object, ox.NamedNode):
                    o = quad.object.value
                    if p.endswith("#type") or p.endswith("/type"):
                        t_short = o.split("#")[-1].split("/")[-1]
                        if node_s["type"] == "Resource" or not t_short.startswith("Entity"):
                            node_s["type"] = t_short
                    else:
                        if added_edges >= max_new_edges:
                            continue
                        o_is_new = o not in nodes
                        if o_is_new and added_nodes >= max_new_nodes:
                            continue
                        _ensure_node(o, g_iri, graph_layer)
                        if o_is_new:
                            added_nodes += 1
                        edge_key = (s, p_short, o)
                        if edge_key not in seen_edges:
                            seen_edges.add(edge_key)
                            edge_idx += 1
                            added_edges += 1
                            edges.append(
                                {
                                    "id": f"e-{edge_idx}",
                                    "source": s,
                                    "target": o,
                                    "label": p_short,
                                    "predicate": p,
                                    "layer": graph_layer,
                                }
                            )

                if added_nodes >= max_new_nodes and added_edges >= max_new_edges:
                    break

            # Final enrichment pass: ensure all nodes added from this graph have their labels, types, and literals
            for quad in quads:
                s = quad.subject.value if hasattr(quad.subject, "value") else str(quad.subject)
                if s not in nodes:
                    continue
                p = quad.predicate.value
                p_short = p.split("#")[-1].split("/")[-1]
                if isinstance(quad.object, ox.Literal):
                    nodes[s]["properties"][p_short] = quad.object.value
                    if p_short == "label":
                        nodes[s]["label"] = quad.object.value
                elif isinstance(quad.object, ox.NamedNode) and (p.endswith("#type") or p.endswith("/type")):
                    t_short = quad.object.value.split("#")[-1].split("/")[-1]
                    if nodes[s]["type"] == "Resource" or not t_short.startswith("Entity"):
                        nodes[s]["type"] = t_short

        with self._lock:
            if not is_all_layers:
                g_iri = next(k for k, v in layer_map.items() if v == layer_filter)
                _consume_quads(g_iri, str(layer_filter), max_new_nodes=limit, max_new_edges=limit * 2)
            else:
                # Balanced 3-layer sampling: Linking bridge first, then Cultural, then Visual
                linking_budget = max(18, limit // 3)
                cultural_budget = max(24, limit // 3)
                visual_budget = max(28, limit - linking_budget - cultural_budget)

                _consume_quads(GRAPH_LINKING, "linking", max_new_nodes=linking_budget, max_new_edges=linking_budget * 2)
                seed_nodes = set(nodes.keys())
                _consume_quads(
                    GRAPH_CULTURAL,
                    "cultural",
                    max_new_nodes=cultural_budget,
                    max_new_edges=cultural_budget * 2,
                    preferred_subjects=seed_nodes,
                )
                seed_nodes = set(nodes.keys())
                _consume_quads(
                    GRAPH_VISUAL,
                    "visual",
                    max_new_nodes=visual_budget,
                    max_new_edges=visual_budget * 2,
                    preferred_subjects=seed_nodes,
                )

        if entity_type_filter:
            keep = {nid for nid, n in nodes.items() if n["type"].lower() == entity_type_filter.lower()}
            nodes = {nid: n for nid, n in nodes.items() if nid in keep}
            edges = [e for e in edges if e["source"] in keep and e["target"] in keep]

        layer_counts = {"visual": 0, "cultural": 0, "linking": 0}
        for n in nodes.values():
            lyr = n.get("layer", "visual")
            layer_counts[lyr] = layer_counts.get(lyr, 0) + 1

        return {
            "nodes": [{"data": n} for n in nodes.values()],
            "edges": [{"data": e} for e in edges],
            "node_count": len(nodes),
            "edge_count": len(edges),
            "layer_counts": layer_counts,
        }
