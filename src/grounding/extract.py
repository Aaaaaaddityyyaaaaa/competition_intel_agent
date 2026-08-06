from __future__ import annotations

import logging
import os
from typing import Optional

from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage
from pydantic import BaseModel

from .schema import SourceDoc

logger = logging.getLogger(__name__)

MODEL_NAME = "llama-3.3-70b-versatile"


MAX_DOCS_PER_COMPANY = 20


COMPANIES_PER_BATCH = 2

SYSTEM_PROMPT = """You extract grounded claims about companies from a set of \
source documents (news articles, review text). Documents may cover MORE \
THAN ONE company - each document is labeled with which company it's about.

For each claim you extract, you MUST provide:
- company: the exact company name this claim is about - this MUST match \
the company label on the document you're quoting from (given to you as \
[doc_id: ... | company: ...]), never a different company even if it's \
mentioned in passing within that document's text
- dimension: one of "feature", "pricing", "ux", "support", "positioning"
- statement: a one-sentence summary of the claim, in your own words
- quote: the EXACT verbatim text from the source document that supports this \
claim - copy it character-for-character, do not paraphrase or summarize it. \
This quote will be checked against the original document text, so it must \
match closely or the claim will be discarded.
- source_doc_id: the id of the document (given to you as [doc_id: ...]) this \
quote came from
- sentiment: "positive", "negative", "neutral", or "mixed"

Rules:
- Only extract claims that have real, specific supporting text. Do not invent \
claims or pad the list - it is fine and expected to return fewer claims if \
the source material is thin (e.g. mostly news announcements with little \
opinion content).
- Each quote must be copied verbatim from its cited document - not reworded.
- The `company` field must match the document's own company label exactly - \
never attribute a claim to a company just because it's named inside another \
company's document.
"""


class ExtractedClaim(BaseModel):
    company: str
    dimension: str
    statement: str
    quote: str
    source_doc_id: str
    sentiment: str


class ExtractionResult(BaseModel):
    claims: list[ExtractedClaim]


def _format_docs_for_prompt(docs: list[SourceDoc]) -> str:
    parts = []
    for doc in docs:
        parts.append(
            f"[doc_id: {doc.id} | company: {doc.company} | platform: {doc.platform}]\n{doc.text}\n"
        )
    return "\n---\n".join(parts)


def _get_client() -> Optional[ChatGroq]:
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        logger.error("GROQ_API_KEY not set - cannot extract claims.")
        return None
    return ChatGroq(model=MODEL_NAME, api_key=api_key, temperature=0)


def _extract_batch(company_names: list[str], docs: list[SourceDoc]) -> list[ExtractedClaim]:
    """One LLM call covering `docs` from potentially several companies.
    Returns [] (never raises) on any failure."""
    if not docs:
        return []

    client = _get_client()
    if client is None:
        return []

    structured_client = client.with_structured_output(ExtractionResult)

    user_prompt = (
        f"Companies: {', '.join(company_names)}\n\n"
        f"Source documents:\n{_format_docs_for_prompt(docs)}\n\n"
        f"Extract grounded claims about these companies from the documents above. "
        f"Remember: each claim's `company` field must match its source document's "
        f"own company label."
    )

    try:
        result = structured_client.invoke([
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=user_prompt),
        ])
        return result.claims
    except Exception as exc:
        logger.error("Claim extraction failed for batch %s: %s", company_names, exc)
        return []


def extract_claims_for_companies(
    companies_docs: dict[str, list[SourceDoc]],
    batch_size: int = COMPANIES_PER_BATCH,
) -> list[ExtractedClaim]:
    """
    Extract claims for multiple companies, batching `batch_size`
    companies per LLM call to reduce total request count. Each
    company's own doc list is still capped at MAX_DOCS_PER_COMPANY
    before batching, so per-company size is bounded the same way it
    was before batching existed.

    Companies with no docs are skipped (logged, not sent to the LLM at
    all) - consistent with this project's graceful-degradation pattern
    for sparse/missing data.

    Returns a flat list of ExtractedClaim across all companies, each
    tagged with its own `company` field - callers should group by that
    field before validating (see grounding/nodes.py).
    """
    all_claims: list[ExtractedClaim] = []

    # Filter out companies with nothing to extract from, capping the rest.
    prepared: list[tuple[str, list[SourceDoc]]] = []
    for company_name, docs in companies_docs.items():
        if not docs:
            logger.info("No source docs for '%s' - skipping extraction", company_name)
            continue
        if len(docs) > MAX_DOCS_PER_COMPANY:
            logger.info(
                "'%s' has %d source docs - using the first %d to stay within "
                "Groq's token-per-minute limit",
                company_name, len(docs), MAX_DOCS_PER_COMPANY,
            )
            docs = docs[:MAX_DOCS_PER_COMPANY]
        prepared.append((company_name, docs))

    for i in range(0, len(prepared), batch_size):
        batch = prepared[i:i + batch_size]
        batch_names = [name for name, _ in batch]
        batch_docs = [doc for _, docs in batch for doc in docs]

        logger.info("Extracting claims for batch: %s (%d docs)", batch_names, len(batch_docs))
        claims = _extract_batch(batch_names, batch_docs)
        all_claims.extend(claims)

    return all_claims