"""Canonical schema for a fetched medical article.

Now includes source tiering for prioritization in retrieval and synthesis.

Tier 1 = Clinical guidelines (WHO, NICE, ICMR, IMA, AHA, etc.)
Tier 2 = Systematic reviews / meta-analyses (Cochrane, etc.)
Tier 3 = Research articles (peer-reviewed RCTs, observational studies)
Tier 4 = Other peer-reviewed content (case reports, editorials)
"""
from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, Field

SourceTier = Literal[1, 2, 3, 4]

# Display label for each tier — shown to the user as a citation badge
TIER_LABELS = {
    1: "Clinical Guideline",
    2: "Systematic Review",
    3: "Research Article",
    4: "Other",
}


class Article(BaseModel):
    source_id: str
    source: str                  # "pubmed" | "europepmc" | "who" | "nice" | "icmr" | "ima" | "bmj" | "cochrane"
    url: str

    title: str
    abstract: str
    authors: list[str] = Field(default_factory=list)

    published_date: Optional[str] = None
    journal: Optional[str] = None
    doi: Optional[str] = None
    keywords: list[str] = Field(default_factory=list)

    # NEW: source tiering
    source_tier: SourceTier = 3                  # default to research-tier
    source_authority: str = ""                   # "WHO" | "NICE" | "ICMR" | "PubMed" | etc.

    fetched_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())