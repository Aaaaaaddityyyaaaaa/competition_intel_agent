from __future__ import annotations

import logging

from src.state import GraphState
from .dedupe_claims import dedupe_claims
from .cluster import cluster_pain_points

logger = logging.getLogger(__name__)


def dedupe_claims_node(state: GraphState) -> dict:
    deduped = dedupe_claims(state.claims)
    merged_count = sum(1 for d in deduped if d.merged_count > 1)
    logger.info(
        "Deduped %d claims into %d unique claims (%d had duplicates merged)",
        len(state.claims), len(deduped), merged_count,
    )
    return {"deduped_claims": deduped}


def cluster_pain_points_node(state: GraphState) -> dict:
    total_companies = 1 + len([c for c in state.competitors if not c.is_duplicate])
    clusters = cluster_pain_points(state.deduped_claims, total_companies)

    domain_wide = [c for c in clusters if c.is_domain_wide]
    logger.info(
        "Clustered pain points into %d themes (%d domain-wide)",
        len(clusters), len(domain_wide),
    )
    return {"pain_point_clusters": clusters}
