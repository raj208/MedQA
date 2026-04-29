"""Sentence-aware chunking.

Splits article text into chunks of ~chunk_size_tokens with a small overlap
between consecutive chunks. Splits on sentence boundaries so chunks read
naturally and citations make sense.
"""
import re
from app.core.config import settings
from app.ingestion.schema import Article
from app.retrieval.schema import Chunk

# Rough token estimator: 1 token ~= 4 chars (close enough for English text)
CHARS_PER_TOKEN = 4

# Simple sentence splitter. Not perfect for medical text (e.g. "Dr. Smith")
# but good enough for abstracts. Swap for spaCy later if needed.
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def _split_sentences(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    sentences = SENTENCE_RE.split(text)
    return [s.strip() for s in sentences if s.strip()]


def _chunk_text(text: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    """Group sentences into chunks of ~max_tokens, with a small overlap."""
    sentences = _split_sentences(text)
    if not sentences:
        return []

    max_chars = max_tokens * CHARS_PER_TOKEN
    overlap_chars = overlap_tokens * CHARS_PER_TOKEN

    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for sent in sentences:
        sent_len = len(sent)
        # If adding this sentence would overflow, close the current chunk
        if current and current_len + sent_len > max_chars:
            chunks.append(" ".join(current))
            # Start the next chunk with overlap from the end of the previous one
            overlap: list[str] = []
            overlap_len = 0
            for s in reversed(current):
                if overlap_len + len(s) > overlap_chars:
                    break
                overlap.insert(0, s)
                overlap_len += len(s)
            current = overlap
            current_len = overlap_len

        current.append(sent)
        current_len += sent_len

    if current:
        chunks.append(" ".join(current))

    return chunks


def chunk_article(article: Article) -> list[Chunk]:
    """Split an article into Chunk objects, ready for embedding."""
    # Combine title + abstract — title gives valuable context to embeddings
    full_text = f"{article.title}\n\n{article.abstract}"

    pieces = _chunk_text(
        full_text,
        max_tokens=settings.chunk_size_tokens,
        overlap_tokens=settings.chunk_overlap_tokens,
    )

    chunks: list[Chunk] = []
    total = len(pieces)
    for i, piece in enumerate(pieces):
        chunks.append(Chunk(
            chunk_id=f"{article.source}_{article.source_id}_chunk{i}",
            text=piece,
            source=article.source,
            source_id=article.source_id,
            url=article.url,
            title=article.title,
            authors=article.authors,
            journal=article.journal,
            published_date=article.published_date,
            doi=article.doi,
            source_tier=article.source_tier,           # NEW
            source_authority=article.source_authority, # NEW
            chunk_index=i,
            total_chunks=total,
        ))

    return chunks