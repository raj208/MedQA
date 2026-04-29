"""POST /api/clarify — decide whether a query needs clarification.

Frontend calls this BEFORE /api/answer. If needs_clarification=False, the
frontend goes straight to /api/answer. If True, the frontend shows the
question and tappable options, then submits the merged query to /api/answer.
"""
from fastapi import APIRouter
from app.api.schemas import ClarifyRequest, ClarifyResponse
from app.synthesis.clarifier import needs_clarification

router = APIRouter(prefix="/api", tags=["clarification"])


@router.post("/clarify", response_model=ClarifyResponse)
def clarify(req: ClarifyRequest):
    result = needs_clarification(req.query)
    return ClarifyResponse(
        query=req.query,
        needs_clarification=result["needs_clarification"],
        question=result.get("question", ""),
        options=result.get("options", []),
        latency_ms=result.get("latency_ms", 0),
    )