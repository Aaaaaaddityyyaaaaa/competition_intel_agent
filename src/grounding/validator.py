
from __future__ import annotations

import logging

from rapidfuzz import fuzz

from .schema import SourceDoc, Claim, RejectedClaim
from .extract import ExtractedClaim

logger = logging.getLogger(__name__)


FUZZY_MATCH_THRESHOLD = 85

VALID_DIMENSIONS = {"feature", "pricing", "ux", "support", "positioning"}
VALID_SENTIMENTS = {"positive", "negative", "neutral", "mixed"}


def _quote_is_grounded(quote: str, source_text: str) -> bool:
    quote_clean = quote.strip()
    if not quote_clean:
        return False
    if quote_clean in source_text:
        return True
    
    score = fuzz.partial_ratio(quote_clean, source_text)
    return score >= FUZZY_MATCH_THRESHOLD


def validate_claims(
    company_name: str,
    extracted: list[ExtractedClaim],
    docs_by_id: dict[str, SourceDoc],
) -> tuple[list[Claim], list[RejectedClaim]]:
    """
    Verify each extracted claim against its cited source doc.
    Returns (accepted_claims, rejected_claims) - rejected ones are kept
    (not discarded silently) so the pipeline's grounding methodology is
    auditable, per the assignment's "how are claims grounded" README
    question.
    """
    accepted: list[Claim] = []
    rejected: list[RejectedClaim] = []

    for ec in extracted:
        dimension = ec.dimension.lower().strip()
        sentiment = ec.sentiment.lower().strip()

       
        if ec.company.strip().lower() != company_name.strip().lower():
            claim = Claim(
                company=ec.company, dimension=dimension, statement=ec.statement,
                quote=ec.quote, source_doc_id=ec.source_doc_id, source_url="",
                platform="unknown", sentiment=sentiment if sentiment in VALID_SENTIMENTS else "neutral",
            )
            rejected.append(RejectedClaim(
                claim=claim,
                reason=(
                    f"claim attributed to '{ec.company}' but was being validated "
                    f"against '{company_name}''s source docs - likely cross-company "
                    f"mixup during batched extraction"
                ),
            ))
            continue

        if dimension not in VALID_DIMENSIONS:
            logger.warning("Rejecting claim with invalid dimension '%s'", ec.dimension)
            continue
        if sentiment not in VALID_SENTIMENTS:
            sentiment = "neutral"  # tolerate minor LLM drift here, not worth rejecting over

        doc = docs_by_id.get(ec.source_doc_id)
        if doc is None:
            claim = Claim(
                company=company_name, dimension=dimension, statement=ec.statement,
                quote=ec.quote, source_doc_id=ec.source_doc_id, source_url="",
                platform="unknown", sentiment=sentiment,
            )
            rejected.append(RejectedClaim(
                claim=claim,
                reason=f"source_doc_id '{ec.source_doc_id}' does not exist in this company's docs",
            ))
            continue

        claim = Claim(
            company=company_name,
            dimension=dimension,
            statement=ec.statement,
            quote=ec.quote,
            source_doc_id=doc.id,
            source_url=doc.url,
            platform=doc.platform,
            sentiment=sentiment,
        )

        if _quote_is_grounded(ec.quote, doc.text):
            accepted.append(claim)
        else:
            rejected.append(RejectedClaim(
                claim=claim,
                reason=f"quote not found in source doc '{doc.id}' (below {FUZZY_MATCH_THRESHOLD}% match)",
            ))

    if rejected:
        logger.info(
            "%s: %d/%d claims rejected as ungrounded",
            company_name, len(rejected), len(extracted),
        )

    return accepted, rejected