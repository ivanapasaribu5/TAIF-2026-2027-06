"""PROV-O metadata builder for TA06 extraction activities and entities."""

from __future__ import annotations

import uuid

from ta06.config import TA06Config, utc_now_iso
from ta06.profiles.schema import ProvenanceRecord


def build_provenance_record(
    design_id: str,
    profile_id: str,
    source_id: str,
    config: TA06Config,
    started_at: str,
    ended_at: str | None = None,
    previous_profile_id: str | None = None,
) -> ProvenanceRecord:
    return ProvenanceRecord(
        activity_id=f"act-extract-{uuid.uuid4().hex[:12]}",
        entity_id=profile_id,
        source_entity_id=source_id,
        agent_id=f"agent-ta06-pipeline-v{config.pipeline_version}",
        pipeline_version=config.pipeline_version,
        config_version=config.config_version,
        config_hash=config.config_hash(),
        started_at=started_at,
        ended_at=ended_at or utc_now_iso(),
        was_derived_from=source_id,
        was_revision_of=previous_profile_id,
        parameters=config.extraction.model_dump(),
    )
