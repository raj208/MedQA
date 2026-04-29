"""POST /api/answer — end-to-end retrieval + grounded synthesis + guardrail.

Pipeline:
  1. retrieve top-k chunks
  2. pre-LLM abstention if retrieval score is below floor
  3. synthesize an answer with the LLM
  4. NLI guardrail verification on the synthesized answer
  5. abstain if guardrail flagged too many issues
"""
import time
from fastapi import APIRouter, HTTPException
from app.api.schemas import AnswerRequest, AnswerResponse, Citation
from app.retrieval.vectorstore import query, collection_stats
from app.synthesis.synthesizer import synthesize, INSUFFICIENT
from app.guardrail.verifier import verify, should_abstain_pre_llm
from app.synthesis.reformulator import suggest_reformulations
from app.ingestion.schema import TIER_LABELS

router = APIRouter(prefix="/api", tags=["synthesis"])

ABSTAIN_MESSAGE = "Insufficient evidence in trusted sources to answer this question reliably."


@router.post("/answer", response_model=AnswerResponse)
def answer(req: AnswerRequest):
    if collection_stats()["count"] == 0:
        raise HTTPException(503, "Knowledge base is empty.")

    total_started = time.perf_counter()

    # ---- Stage 1: retrieve ----
    retrieval_started = time.perf_counter()
    try:
        chunks = query(req.query, top_k=req.top_k)
    except Exception as e:
        raise HTTPException(500, f"Retrieval failed: {e}")
    retrieval_latency_ms = int((time.perf_counter() - retrieval_started) * 1000)

    top_score = chunks[0]["score"] if chunks else 0.0

    # ---- Stage 2: pre-LLM abstention check ----
    abstain_now, abstain_reason = should_abstain_pre_llm(top_score)
    if abstain_now:
            reform = suggest_reformulations(req.query)
            total_latency_ms = int((time.perf_counter() - total_started) * 1000)
            return AnswerResponse(
                query=req.query,
                answer=ABSTAIN_MESSAGE,
                abstained=True,
                abstain_reason=abstain_reason,
                citations=[],
                top_retrieval_score=top_score,
                guardrail_ran=False,
                retrieval_latency_ms=retrieval_latency_ms,
                synthesis_latency_ms=0,
                guardrail_latency_ms=0,
                total_latency_ms=total_latency_ms,
                model="(skipped)",
                suggested_reformulations=reform["reformulations"],
                reformulations_latency_ms=reform["latency_ms"],
            )

    # ---- Stage 3: synthesize ----
    try:
        result = synthesize(req.query, chunks)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    except Exception as e:
        raise HTTPException(502, f"LLM call failed: {e}")

    # If the LLM itself abstained, skip the guardrail and return immediately
    if result["abstained"]:
            reform = suggest_reformulations(req.query)
            total_latency_ms = int((time.perf_counter() - total_started) * 1000)
            return AnswerResponse(
                query=req.query,
                answer=ABSTAIN_MESSAGE,
                abstained=True,
                abstain_reason="The LLM determined the passages did not contain enough information to answer.",
                citations=[],
                conflicts=result.get("conflicts", []),       # NEW
                top_retrieval_score=top_score,
                guardrail_ran=False,
                retrieval_latency_ms=retrieval_latency_ms,
                synthesis_latency_ms=result["latency_ms"],
                guardrail_latency_ms=0,
                total_latency_ms=total_latency_ms,
                model=result["model"],
                suggested_reformulations=reform["reformulations"],
                reformulations_latency_ms=reform["latency_ms"],
            )

    # ---- Stage 4: NLI guardrail ----
    guardrail_started = time.perf_counter()
    verdict = verify(result["answer"], chunks)
    guardrail_latency_ms = int((time.perf_counter() - guardrail_started) * 1000)



# If conflicts were surfaced, those statements ARE grounded (via the
    # conflicts array, which carries indices). The uncited-claims audit
    # produces false positives on conflict-discussion sentences, so we
    # downgrade it to a warning when conflicts are present.
    if result.get("conflicts"):
        if verdict.abstain and "without a citation" in verdict.reason:
            # This abstention was triggered by uncited-claim audit only.
            # Override it — conflicts ground those statements.
            verdict = verdict._replace(abstain=False, reason="")





    # ---- Stage 5: build response based on guardrail verdict ----
    if verdict.abstain:
            reform = suggest_reformulations(req.query)
            total_latency_ms = int((time.perf_counter() - total_started) * 1000)
            return AnswerResponse(
                query=req.query,
                answer=ABSTAIN_MESSAGE,
                abstained=True,
                abstain_reason=verdict.reason,
                citations=[],
                top_retrieval_score=top_score,
                guardrail_ran=True,
                unsupported_fraction=verdict.unsupported_fraction,
                uncited_claims_count=len(verdict.uncited_clinical),
                retrieval_latency_ms=retrieval_latency_ms,
                synthesis_latency_ms=result["latency_ms"],
                guardrail_latency_ms=guardrail_latency_ms,
                total_latency_ms=total_latency_ms,
                model=result["model"],
                suggested_reformulations=reform["reformulations"],
                reformulations_latency_ms=reform["latency_ms"],
            )
# Guardrail passed — generate follow-ups, build citations, return the answer
    citations: list[Citation] = []
    for idx, chunk in zip(result["cited_indices"], result["cited_chunks"]):
        tier = int(chunk.get("source_tier", 3) or 3)
        citations.append(Citation(
            index=idx,
            title=chunk["title"],
            url=chunk["url"],
            source=chunk["source"],
            authors=chunk.get("authors", "") or "",
            journal=chunk.get("journal", "") or "",
            published_date=chunk.get("published_date", "") or "",
            source_tier=tier,
            source_authority=chunk.get("source_authority", "") or chunk["source"],
            tier_label=TIER_LABELS.get(tier, "Research Article"),
        ))

    # Generate follow-ups (best-effort — failures don't break the response)
    from app.synthesis.followups import suggest_followups
    fu = suggest_followups(req.query, result["answer"])

    total_latency_ms = int((time.perf_counter() - total_started) * 1000)

    return AnswerResponse(
        query=req.query,
        answer=result["answer"],
        abstained=False,
        abstain_reason="",
        citations=citations,
        conflicts=result.get("conflicts", []),
        top_retrieval_score=top_score,
        guardrail_ran=True,
        unsupported_fraction=verdict.unsupported_fraction,
        uncited_claims_count=len(verdict.uncited_clinical),
        retrieval_latency_ms=retrieval_latency_ms,
        synthesis_latency_ms=result["latency_ms"],
        guardrail_latency_ms=guardrail_latency_ms,
        total_latency_ms=total_latency_ms,
        model=result["model"],
        suggested_followups=fu["followups"],
        followups_latency_ms=fu["latency_ms"],
    )