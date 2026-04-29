"""Schema for a single chunk stored in the vector database."""
from pydantic import BaseModel, Field
from typing import Optional


class Chunk(BaseModel):
    chunk_id: str
    text: str

    source: str
    source_id: str
    url: str
    title: str
    authors: list[str] = Field(default_factory=list)
    journal: Optional[str] = None
    published_date: Optional[str] = None
    doi: Optional[str] = None

    # NEW: tier metadata
    source_tier: int = 3
    source_authority: str = ""

    chunk_index: int
    total_chunks: int