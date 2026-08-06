from __future__ import annotations

from rapidfuzz import fuzz

from src.grounding.schema import Claim
from .dedup_cluster_schema import DedupedClaim

# Claims with statement-similarity above this score (0-100) are
# considered the same underlying claim and merged.
DEDUPE_SIMILARITY_THRESHOLD = 80


def dedupe_claims(claims: list[Claim]) -> list[DedupedClaim]:
    """
    Groups claims by (company, dimension), then within each group merges
    claims whose statements are near-duplicates. Order-preserving: the
    first claim encountered in each duplicate group becomes the
    representative statement/quote.
    """
    # Group by (company, dimension) first - claims about different
    # dimensions or different companies are never merged, even if the
    # wording happens to be similar.
    groups: dict[tuple[str, str], list[Claim]] = {}
    for claim in claims:
        key = (claim.company, claim.dimension)
        groups.setdefault(key, []).append(claim)

    deduped: list[DedupedClaim] = []

    for (company, dimension), group_claims in groups.items():
        used = [False] * len(group_claims)

        for i, claim in enumerate(group_claims):
            if used[i]:
                continue
            used[i] = True

            sources = [{
                "quote": claim.quote,
                "source_doc_id": claim.source_doc_id,
                "source_url": claim.source_url,
                "platform": claim.platform,
            }]
            merged_count = 1

            for j in range(i + 1, len(group_claims)):
                if used[j]:
                    continue
                other = group_claims[j]
                # Never merge across differing sentiment, even if wording
                # is similar - conflicting opinions (e.g. some praise
                # pricing, others criticize it) must be preserved
                # separately with attribution, per the assignment's
                # required behavior, not collapsed into one blended claim.
                if other.sentiment != claim.sentiment:
                    continue
                similarity = fuzz.token_set_ratio(claim.statement, other.statement)
                if similarity >= DEDUPE_SIMILARITY_THRESHOLD:
                    used[j] = True
                    sources.append({
                        "quote": other.quote,
                        "source_doc_id": other.source_doc_id,
                        "source_url": other.source_url,
                        "platform": other.platform,
                    })
                    merged_count += 1

            deduped.append(DedupedClaim(
                company=company,
                dimension=dimension,
                sentiment=claim.sentiment,
                statement=claim.statement,
                sources=sources,
                merged_count=merged_count,
            ))

    return deduped
