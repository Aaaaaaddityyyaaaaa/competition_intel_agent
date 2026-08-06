from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel


class SourceDoc(BaseModel):
    
    id: str                 
    company: str             
    platform: Literal["news", "trustpilot"]
    text: str                 
    url: str                   
    title: Optional[str] = None


class Claim(BaseModel):
    """A single extracted, grounded claim about one company."""
    company: str
    dimension: Literal["feature", "pricing", "ux", "support", "positioning"]
    statement: str            
    quote: str                 
    source_doc_id: str
    source_url: str
    platform: str
    sentiment: Literal["positive", "negative", "neutral", "mixed"]


class RejectedClaim(BaseModel):
    """A claim the LLM proposed that failed grounding verification - kept
    for transparency/debugging, not included in the final evidence.json."""
    claim: Claim
    reason: str
