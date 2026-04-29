"""POST /retrieve — return top-k chunks for a medical query.

This is a thin wrapper over vectorstore.query(). The heavy lifting
(embedding the query, similarity search) happens in the vectorstore module.
"""
import time
from fastapi import APIRouter, HTTPException
from app.api.schemas import RetrieveRequest, RetrieveResponse, RetrievedChunk
from app.retrieval.vectorstore import query, collection_stats

router = APIRouter(prefix="/api", tags=["retrieval"])


@router.get("/stats")
def stats():
    """Diagnostics: how many chunks are loaded."""
    return collection_stats()


@router.post("/retrieve", response_model=RetrieveResponse)
def retrieve(req: RetrieveRequest):
    """Return the top-k most relevant chunks for the query."""
    # Refuse if the index is empty rather than returning a confusing empty list
    stats = collection_stats()
    if stats["count"] == 0:
        raise HTTPException(
            status_code=503,
            detail="Knowledge base is empty. Run ingestion (Step 2) and load (Step 3).",
        )

    started = time.perf_counter()

    try:
        results = query(req.query, top_k=req.top_k)
    except Exception as e:
        # Embedding failures, index corruption, etc. — surface them clearly
        raise HTTPException(status_code=500, detail=f"Retrieval failed: {e}")

    latency_ms = int((time.perf_counter() - started) * 1000)

    chunks = [RetrievedChunk(**r) for r in results]
    top_score = chunks[0].score if chunks else 0.0

    return RetrieveResponse(
        query=req.query,
        top_score=top_score,
        count=len(chunks),
        chunks=chunks,
        latency_ms=latency_ms,
    )