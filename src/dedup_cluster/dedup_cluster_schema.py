from __future__ import annotations

from pydantic import BaseModel, Field


class DedupedClaim(BaseModel):
    
    company: str
    dimension: str
    sentiment: str
    statement: str          # representative statement (from the first claim in the group)
    sources: list[dict] = Field(default_factory=list)  # [{quote, source_doc_id, source_url, platform}, ...]
    merged_count: int = 1     # how many original claims were merged into this one


class PainPointCluster(BaseModel):
   
    label: str                              # short theme name, e.g. "Onboarding complexity"
    claim_indices: list[int] = Field(default_factory=list)  # indices into GraphState.deduped_claims
    companies: list[str] = Field(default_factory=list)       # distinct companies this cluster touches
    is_domain_wide: bool = False              # True if it touches most/all companies analyzed
