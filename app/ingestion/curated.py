"""Curated guidelines adapter.

Reads hand-curated authoritative content from data/curated_guidelines.json
and emits Article objects with proper tiering (typically Tier 1 — guidelines).

This is deliberately a stand-in for real PDF ingestion of WHO/NICE/ICMR PDFs.
For production, replace this with a proper PDF pipeline that parses official
guideline documents. The schema and downstream code don't change.
"""
import json
from pathlib import Path
from app.core.config import settings
from app.ingestion.schema import Article


def fetch_curated() -> list[Article]:
    """Read curated guideline entries and return as Article objects."""
    curated_path = settings.project_root / "data" / "curated_guidelines.json"
    if not curated_path.exists():
        print(f"[curated] file not found: {curated_path}")
        return []

    raw = json.loads(curated_path.read_text())
    if not isinstance(raw, list):
        print(f"[curated] expected a list, got {type(raw).__name__}")
        return []

    articles: list[Article] = []
    for entry in raw:
        try:
            articles.append(Article(**entry))
        except Exception as e:
            # Skip malformed entries but keep going
            print(f"[curated] skip entry {entry.get('source_id', '?')}: {e}")
            continue

    return articles