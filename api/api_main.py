from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

load_dotenv()

from src.graph import run_pipeline

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Competitive Intelligence Agent API")

# Permissive CORS for local Streamlit dev - tighten if deploying beyond localhost.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AnalyzeRequest(BaseModel):
    target_name: str = Field(..., max_length=150)
    target_description: str = Field(..., max_length=1000)
    competitor_names: list[str] = Field(..., min_length=3, max_length=5)
    news_data_path: str = "data/google_news.json"
    trustpilot_data_path: str = "data/trustpilot_reviews.json"
    output_dir: str = "output"


class CompetitorOut(BaseModel):
    name: str
    domain: Optional[str] = None
    domain_verified: bool = False
    description: Optional[str] = None
    is_duplicate: bool = False
    needs_manual_review: bool = False
    review_reason: Optional[str] = None


class ClaimOut(BaseModel):
    company: str
    dimension: str
    sentiment: str
    statement: str
    merged_source_count: int


class PainPointOut(BaseModel):
    label: str
    companies: list[str]
    is_domain_wide: bool


class AnalyzeResponse(BaseModel):
    target_company_name: str
    target_domain: Optional[str] = None
    target_domain_verified: bool = False
    competitors: list[CompetitorOut]
    claims: list[ClaimOut]
    pain_point_clusters: list[PainPointOut]
    rejected_claim_count: int
    errors: list[str]
    report_path: Optional[str] = None
    evidence_path: Optional[str] = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze", response_model=AnalyzeResponse)
def analyze(request: AnalyzeRequest):
    if len(set(n.strip().lower() for n in request.competitor_names)) != len(request.competitor_names):
        raise HTTPException(status_code=400, detail="Competitor names must be distinct")

    logger.info("Starting analysis for '%s' vs %s", request.target_name, request.competitor_names)

    try:
        state = run_pipeline(
            target_name=request.target_name,
            target_description=request.target_description,
            competitor_names=request.competitor_names,
            news_data_path=request.news_data_path,
            trustpilot_data_path=request.trustpilot_data_path,
            output_dir=request.output_dir,
        )
    except Exception as exc:
        logger.exception("Pipeline run failed")
        raise HTTPException(status_code=500, detail=f"Pipeline failed: {exc}")

    return AnalyzeResponse(
        target_company_name=state.target_company_name,
        target_domain=state.target_company.domain if state.target_company else None,
        target_domain_verified=state.target_company.domain_verified if state.target_company else False,
        competitors=[
            CompetitorOut(
                name=c.name, domain=c.domain, domain_verified=c.domain_verified,
                description=c.description, is_duplicate=c.is_duplicate,
                needs_manual_review=c.needs_manual_review, review_reason=c.review_reason,
            )
            for c in state.competitors
        ],
        claims=[
            ClaimOut(
                company=c.company, dimension=c.dimension, sentiment=c.sentiment,
                statement=c.statement, merged_source_count=c.merged_count,
            )
            for c in state.deduped_claims
        ],
        pain_point_clusters=[
            PainPointOut(label=p.label, companies=p.companies, is_domain_wide=p.is_domain_wide)
            for p in state.pain_point_clusters
        ],
        rejected_claim_count=len(state.rejected_claims),
        errors=state.errors,
        report_path=state.report_path,
        evidence_path=state.evidence_path,
    )


@app.get("/report/{filename}")
def get_report_file(filename: str):
   
    allowed = {"competitive_brief.md", "evidence.json"}
    if filename not in allowed:
        raise HTTPException(status_code=404, detail="Unknown report file")

    
    path = Path("output") / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Report not generated yet")

    return FileResponse(path)
