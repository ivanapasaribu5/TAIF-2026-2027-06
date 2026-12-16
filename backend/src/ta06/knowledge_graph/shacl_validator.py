"""SHACL validation gate using pySHACL."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pyshacl import validate
from pydantic import BaseModel
from rdflib import Graph

from ta06.config import DEFAULT_ONTOLOGY_DIR


class SHACLValidationResult(BaseModel):
    conforms: bool
    violation_count: int
    report_text: str
    violations: list[dict[str, Any]]


def validate_graph_shacl(
    data_graph: Graph,
    shapes_path: Path | None = None,
    ontology_path: Path | None = None,
) -> SHACLValidationResult:
    """Validate an RDFLib Graph against TA06 SHACL shapes.

    Graphs that fail validation (conforms=False) MUST NOT be persisted to Oxigraph.
    """
    s_path = shapes_path or (DEFAULT_ONTOLOGY_DIR / "ta06_shapes.ttl")
    o_path = ontology_path or (DEFAULT_ONTOLOGY_DIR / "ta06_ontology.ttl")

    shacl_graph = Graph()
    shacl_graph.parse(str(s_path), format="turtle")

    ont_graph = Graph()
    if o_path.exists():
        ont_graph.parse(str(o_path), format="turtle")

    conforms, results_graph, results_text = validate(
        data_graph=data_graph,
        shacl_graph=shacl_graph,
        ont_graph=ont_graph if len(ont_graph) > 0 else None,
        inference="rdfs",
        abort_on_first=False,
        allow_infos=True,
        allow_warnings=True,
    )

    violations: list[dict[str, Any]] = []
    if not conforms:
        q = """
        PREFIX sh: <http://www.w3.org/ns/shacl#>
        SELECT ?focus ?path ?message ?severity WHERE {
            ?r a sh:ValidationResult .
            OPTIONAL { ?r sh:focusNode ?focus . }
            OPTIONAL { ?r sh:resultPath ?path . }
            OPTIONAL { ?r sh:resultMessage ?message . }
            OPTIONAL { ?r sh:resultSeverity ?severity . }
        }
        """
        for row in results_graph.query(q):
            violations.append(
                {
                    "focus_node": str(row.focus) if row.focus else None,
                    "path": str(row.path) if row.path else None,
                    "message": str(row.message) if row.message else "",
                    "severity": str(row.severity) if row.severity else "Violation",
                }
            )

    return SHACLValidationResult(
        conforms=bool(conforms),
        violation_count=len(violations),
        report_text=str(results_text),
        violations=violations,
    )
