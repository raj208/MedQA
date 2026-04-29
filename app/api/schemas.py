"""Request/response schemas for the API layer.

These are separate from the internal Chunk/Article schemas because the
API surface should evolve independently of the internal representation.
"""
from pydantic import BaseModel, Field
from typing import Optional


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=500,
                       description="The medical question or search query.")
    top_k: int = Field(default=5, ge=1, le=20,
                       description="How many chunks to return.")


class RetrievedChunk(BaseModel):
    chunk_id: str
    text: str
    score: float = Field(..., description="Cosine similarity in [0, 1]. Higher = more relevant.")

    # Provenance — everything needed to build a citation
    source: str
    source_id: str
    url: str
    title: str
    authors: str = ""        # comma-separated string (ChromaDB metadata limitation)
    journal: str = ""
    published_date: str = ""
    doi: str = ""

    chunk_index: int
    total_chunks: int


class RetrieveResponse(BaseModel):
    query: str
    top_score: float = Field(..., description="Score of the top chunk. Used by the abstention guardrail later.")
    count: int
    chunks: list[RetrievedChunk]
    # Latency in milliseconds — useful for the 1-2 minute SLA later
    latency_ms: int




class AnswerRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=500)
    top_k: int = Field(default=6, ge=1, le=10,
                       description="How many chunks to feed to the LLM.")


class Citation(BaseModel):
    """A source displayed to the doctor under the answer."""
    index: int           # the [N] number used in the answer
    title: str
    url: str
    source: str
    authors: str = ""
    journal: str = ""
    published_date: str = ""

    # NEW: tier metadata
    source_tier: int = 3
    source_authority: str = ""
    tier_label: str = "Research Article"


class ConflictPosition(BaseModel):
    """One side of a source disagreement."""
    indices: list[int]               # which passages (1-based) hold this position
    stance: str                      # what they say


class Conflict(BaseModel):
    """A detected disagreement between two or more passages."""
    topic: str                       # short description of the disagreement
    positions: list[ConflictPosition]
    resolution: str                  # how the system resolved it (or "abstained")


class AnswerResponse(BaseModel):
    query: str
    answer: str
    abstained: bool = Field(..., description="True when evidence was insufficient.")
    abstain_reason: str = ""
    citations: list[Citation]
    conflicts: list[Conflict] = []
    top_retrieval_score: float

    # New: guardrail diagnostics
    guardrail_ran: bool = False
    unsupported_fraction: float = 0.0
    uncited_claims_count: int = 0

    retrieval_latency_ms: int
    synthesis_latency_ms: int
    guardrail_latency_ms: int = 0
    total_latency_ms: int
    model: str
    suggested_followups: list[str] = []
    followups_latency_ms: int = 0
    suggested_reformulations: list[str] = []
    reformulations_latency_ms: int = 0


class ClarifyRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=500)


class ClarifyResponse(BaseModel):
    query: str
    needs_clarification: bool
    question: str = ""
    options: list[str] = []
    latency_ms: int