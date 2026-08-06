from __future__ import annotations

import logging
import os
from typing import Optional

from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage
from pydantic import BaseModel

from .dedup_cluster_schema import DedupedClaim, PainPointCluster

logger = logging.getLogger(__name__)

MODEL_NAME = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """You group similar complaints/pain points into themes.

You will be given a numbered list of complaints (negative or mixed \
claims about various companies). Group complaints that describe the \
same underlying problem, even if worded differently, into clusters.

For each cluster, provide:
- label: a short (3-6 word) theme name, e.g. "Lack of offline support"
- claim_indices: the list of complaint numbers (integers, matching the \
numbers given to you) that belong to this cluster

Rules:
- Every complaint should end up in exactly one cluster.
- A cluster can have just one complaint if it doesn't match any other.
- Do not invent complaints - only group the ones given to you.
- Clusters should reflect genuinely similar underlying problems, not \
superficial keyword overlap.
"""


class ProposedCluster(BaseModel):
    label: str
    claim_indices: list[int]


class ClusteringResult(BaseModel):
    clusters: list[ProposedCluster]


def _get_client() -> Optional[ChatGroq]:
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        logger.error("GROQ_API_KEY not set - cannot cluster pain points.")
        return None
    return ChatGroq(model=MODEL_NAME, api_key=api_key, temperature=0)


def cluster_pain_points(
    deduped_claims: list[DedupedClaim],
    total_companies_analyzed: int,
) -> list[PainPointCluster]:
    """
    Cluster the negative/mixed claims in `deduped_claims` into pain-point
    themes. Returns [] (never raises) on failure or if there's nothing
    to cluster - caller treats this as "no pain-point analysis available"
    rather than crashing, per the assignment's graceful-degradation
    requirement for sparse data.
    """
    pain_point_indices = [
        i for i, c in enumerate(deduped_claims) if c.sentiment in ("negative", "mixed")
    ]
    if not pain_point_indices:
        logger.info("No negative/mixed claims to cluster")
        return []

    client = _get_client()
    if client is None:
        return []

    structured_client = client.with_structured_output(ClusteringResult)

    complaint_lines = "\n".join(
        f"{i}. [{deduped_claims[i].company}] {deduped_claims[i].statement}"
        for i in pain_point_indices
    )
    user_prompt = f"Complaints to group:\n{complaint_lines}"

    try:
        result = structured_client.invoke([
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=user_prompt),
        ])
    except Exception as exc:
        logger.error("Pain point clustering failed: %s", exc)
        return []

    clusters: list[PainPointCluster] = []
    for proposed in result.clusters:
        valid_indices = [i for i in proposed.claim_indices if 0 <= i < len(deduped_claims)]
        if not valid_indices:
            continue
        companies = sorted({deduped_claims[i].company for i in valid_indices})
        # Domain-wide heuristic: touches more than half the companies analyzed.
        is_domain_wide = total_companies_analyzed > 0 and len(companies) > total_companies_analyzed / 2

        clusters.append(PainPointCluster(
            label=proposed.label,
            claim_indices=valid_indices,
            companies=companies,
            is_domain_wide=is_domain_wide,
        ))

    return clusters
