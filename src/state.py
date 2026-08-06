from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field

from src.intake.schema import TargetCompany, Competitor
from src.grounding.schema import Claim, RejectedClaim
from src.dedup_cluster.dedup_cluster_schema import DedupedClaim, PainPointCluster


class GraphState(BaseModel):
    
    target_company_name: str
    target_company_description: str
    competitor_names: list[str]

    target_company: Optional[TargetCompany] = None
    competitors: list[Competitor] = Field(default_factory=list)

    errors: list[str] = Field(default_factory=list)

   
    news_data_path: str = "data/google_news.json"
    trustpilot_data_path: str = "data/trustpilot_reviews.json"

    claims: list[Claim] = Field(default_factory=list)
    rejected_claims: list[RejectedClaim] = Field(default_factory=list)

   
    deduped_claims: list[DedupedClaim] = Field(default_factory=list)
    pain_point_clusters: list[PainPointCluster] = Field(default_factory=list)

    
    output_dir: str = "output"
    report_path: Optional[str] = None
    evidence_path: Optional[str] = None
