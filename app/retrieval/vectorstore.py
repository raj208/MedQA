"""ChromaDB wrapper — load chunks, query chunks.

Encapsulates the vector DB so the rest of the app talks to a small,
stable interface. Persists to settings.chroma_dir on disk.
"""
import logging



from typing import Optional
import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer
from app.core.config import settings
from app.retrieval.schema import Chunk

logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)


_model: Optional[SentenceTransformer] = None
_client: Optional[chromadb.api.ClientAPI] = None





def _get_model() -> SentenceTransformer:
    """Lazy-load the embedding model. First call downloads ~500MB."""
    global _model
    if _model is None:
        print(f"Loading embedding model: {settings.embedding_model}")
        _model = SentenceTransformer(settings.embedding_model)
        print(f"  embedding dim: {_model.get_sentence_embedding_dimension()}")
    return _model


def _get_client() -> chromadb.api.ClientAPI:
    """Lazy-create the ChromaDB persistent client."""
    global _client
    if _client is None:
        settings.chroma_dir.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(
            path=str(settings.chroma_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
    return _client


def _get_collection():
    """Get or create the medical articles collection."""
    client = _get_client()
    # cosine is the right metric for sentence-transformer embeddings
    return client.get_or_create_collection(
        name=settings.collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a batch of texts. Returns a list of vectors."""
    model = _get_model()
    # show_progress_bar makes ingestion runs less anxiety-inducing
    vectors = model.encode(
        texts,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    return vectors.tolist()


def upsert_chunks(chunks: list[Chunk]) -> None:
    """Embed chunks and upsert them into the collection."""
    if not chunks:
        return

    collection = _get_collection()
    embeddings = embed_texts([c.text for c in chunks])

    # ChromaDB metadata values must be primitive — flatten lists/Nones
    def _meta(c: Chunk) -> dict:
        return {
            "source": c.source,
            "source_id": c.source_id,
            "url": c.url,
            "title": c.title,
            "authors": ", ".join(c.authors) if c.authors else "",
            "journal": c.journal or "",
            "published_date": c.published_date or "",
            "doi": c.doi or "",
            "source_tier": c.source_tier,            # NEW
            "source_authority": c.source_authority,  # NEW
            "chunk_index": c.chunk_index,
            "total_chunks": c.total_chunks,
        }

    collection.upsert(
        ids=[c.chunk_id for c in chunks],
        documents=[c.text for c in chunks],
        embeddings=embeddings,
        metadatas=[_meta(c) for c in chunks],
    )


def query(text: str, top_k: int = 5) -> list[dict]:
    """Return the top_k chunks most similar to `text`, with tier-aware re-ranking.

    Re-ranking blends semantic similarity with source tier so authoritative
    guidelines outrank lower-tier content at similar relevance.
    """
    collection = _get_collection()
    embedding = embed_texts([text])[0]

    # Over-fetch so re-ranking has material to work with
    fetch_k = max(top_k * 3, 15)

    res = collection.query(
        query_embeddings=[embedding],
        n_results=fetch_k,
        include=["documents", "metadatas", "distances"],
    )

    if not res["ids"] or not res["ids"][0]:
        return []

    # Tier weights — lower tier number = more authoritative
    # These boost the effective similarity. A tier-1 guideline at
    # similarity 0.78 effectively scores 0.78 * 1.15 = 0.897.
    TIER_WEIGHTS = {1: 1.15, 2: 1.08, 3: 1.0, 4: 0.92}

    candidates: list[dict] = []
    for chunk_id, doc, meta, dist in zip(
        res["ids"][0],
        res["documents"][0],
        res["metadatas"][0],
        res["distances"][0],
    ):
        similarity = 1.0 - (dist / 2.0)
        tier = int(meta.get("source_tier", 3) or 3)
        weight = TIER_WEIGHTS.get(tier, 1.0)
        boosted_score = similarity * weight

        candidates.append({
            "chunk_id": chunk_id,
            "text": doc,
            "score": similarity,                    # original similarity, for UI/debug
            "boosted_score": boosted_score,         # tier-weighted, used for ranking
            **meta,
        })

    # Re-rank by boosted_score, then trim to top_k
    candidates.sort(key=lambda c: c["boosted_score"], reverse=True)
    return candidates[:top_k]

    out: list[dict] = []
    if not res["ids"] or not res["ids"][0]:
        return out

    for chunk_id, doc, meta, dist in zip(
        res["ids"][0],
        res["documents"][0],
        res["metadatas"][0],
        res["distances"][0],
    ):
        out.append({
            "chunk_id": chunk_id,
            "text": doc,
            # Cosine distance is in [0, 2]. Convert to similarity in [0, 1].
            "score": 1.0 - (dist / 2.0),
            **meta,
        })
    return out


def collection_stats() -> dict:
    """Diagnostics: how many chunks are in the collection right now."""
    collection = _get_collection()
    return {
        "name": collection.name,
        "count": collection.count(),
    }


def reset_collection() -> None:
    """Wipe the collection. Useful when re-ingesting from scratch."""
    client = _get_client()
    try:
        client.delete_collection(name=settings.collection_name)
    except Exception:
        pass




        