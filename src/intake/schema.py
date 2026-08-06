
from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class TargetCompany(BaseModel):
    name: str
    description: str  
    domain: Optional[str] = None          
    domain_verified: bool = False          


class Competitor(BaseModel):
    name: str                              
    description: Optional[str] = None      
    domain: Optional[str] = None           
    domain_verified: bool = False           
    is_duplicate: bool = False
    duplicate_of: Optional[str] = None
    needs_manual_review: bool = False
    review_reason: Optional[str] = None

