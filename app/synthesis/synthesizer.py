"""LLM synthesizer with conflict detection.

Single LLM call produces structured JSON: answer + cited_indices + conflicts.
The conflict detection happens *inside* the synthesis pass — same forward
pass over the passages, no extra latency.
"""
import json
import re
import time
from typing import Optional
from openai import OpenAI
from app.core.config import settings
from app.synthesis.prompts import SYSTEM_PROMPT_V2, build_user_prompt_v2

INSUFFICIENT = "INSUFFICIENT_EVIDENCE"
CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")

_client: Optional[OpenAI] = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        if not settings.openai_api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set. Add it to .env and restart the server."
            )
        _client = OpenAI(api_key=settings.openai_api_key)
    return _client


def _extract_cited_indices(answer: str) -> set[int]:
    """Extract [N] citation numbers from the answer text."""
    cited: set[int] = set()
    for match in CITATION_RE.finditer(answer):
        for piece in match.group(1).split(","):
            piece = piece.strip()
            if piece.isdigit():
                cited.add(int(piece))
    return cited


def _normalize_conflicts(raw, num_chunks: int) -> list[dict]:
    """Defensive normalization of the conflicts array.

    The LLM occasionally returns malformed conflict objects. We accept
    only well-formed entries and silently drop the rest.
    """
    if not isinstance(raw, list):
        return []

    cleaned: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue

        topic = str(item.get("topic", "")).strip()
        if not topic or len(topic) > 200:
            continue

        positions_raw = item.get("positions", [])
        if not isinstance(positions_raw, list) or len(positions_raw) < 2:
            # A "conflict" with only one side isn't a conflict
            continue

        positions: list[dict] = []
        for p in positions_raw:
            if not isinstance(p, dict):
                continue
            indices = p.get("indices", [])
            if not isinstance(indices, list):
                continue
            valid_indices = [
                int(i) for i in indices
                if isinstance(i, int) and 1 <= i <= num_chunks
            ]
            stance = str(p.get("stance", "")).strip()
            if valid_indices and stance:
                positions.append({"indices": valid_indices, "stance": stance})

        if len(positions) < 2:
            continue

        resolution = str(item.get("resolution", "")).strip()

        cleaned.append({
            "topic": topic,
            "positions": positions,
            "resolution": resolution,
        })

    return cleaned


def synthesize(question: str, chunks: list[dict]) -> dict:
    """Synthesize an answer with conflict detection.

    Returns:
        answer:           str — the synthesized text or INSUFFICIENT_EVIDENCE
        abstained:        bool
        cited_indices:    list[int] — passage numbers cited (1-based)
        cited_chunks:     list[dict]
        conflicts:        list[dict] — detected source disagreements
        latency_ms:       int
        model:            str
    """
    if not chunks:
        return {
            "answer": INSUFFICIENT,
            "abstained": True,
            "cited_indices": [],
            "cited_chunks": [],
            "conflicts": [],
            "latency_ms": 0,
            "model": settings.llm_model,
        }

    client = _get_client()
    user_prompt = build_user_prompt_v2(question, chunks)

    started = time.perf_counter()
    completion = client.chat.completions.create(
        model=settings.llm_model,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens + 200,  # extra headroom for conflicts JSON
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT_V2},
            {"role": "user", "content": user_prompt},
        ],
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    raw = completion.choices[0].message.content or "{}"

    # Parse the JSON. Be defensive — the LLM occasionally produces invalid JSON.
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        # Fall back to abstention rather than crashing the request
        print(f"[synthesizer] JSON parse failed: {e}; raw was: {raw[:200]}")
        return {
            "answer": INSUFFICIENT,
            "abstained": True,
            "cited_indices": [],
            "cited_chunks": [],
            "conflicts": [],
            "latency_ms": latency_ms,
            "model": settings.llm_model,
        }

    answer = str(parsed.get("answer", "")).strip()
    abstained = answer.upper().strip() == INSUFFICIENT or INSUFFICIENT in answer

    # Cited indices: trust the LLM's self-report, but cross-check with regex.
    # If they disagree, prefer the regex result — it's grounded in the answer text.
    regex_indices = _extract_cited_indices(answer) if not abstained else set()
    self_reported = parsed.get("cited_indices", [])
    if isinstance(self_reported, list):
        self_reported_set = {
            i for i in self_reported
            if isinstance(i, int) and 1 <= i <= len(chunks)
        }
    else:
        self_reported_set = set()

    # Use regex result as the source of truth (it's verifiable against the answer)
    cited_indices = sorted(regex_indices) if regex_indices else sorted(self_reported_set)

    # Map indices to actual chunk dicts
    cited_chunks = [chunks[i - 1] for i in cited_indices if 1 <= i <= len(chunks)]

    # Conflicts — only meaningful if we didn't abstain (well, abstention via tier-1
    # contradiction still surfaces conflicts, so we keep them either way)
    conflicts = _normalize_conflicts(parsed.get("conflicts", []), len(chunks))

    return {
        "answer": answer if not abstained else INSUFFICIENT,
        "abstained": abstained,
        "cited_indices": cited_indices,
        "cited_chunks": cited_chunks,
        "conflicts": conflicts,
        "latency_ms": latency_ms,
        "model": settings.llm_model,
    }