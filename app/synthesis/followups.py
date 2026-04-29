"""Generate suggested follow-up questions for a successfully answered query.

Runs in parallel with the guardrail (in theory) — for now we run it serially
after a successful answer. Adds ~500-1000ms to total latency.
"""
import json
import time
from typing import Optional
from openai import OpenAI
from app.core.config import settings

FOLLOWUP_SYSTEM_PROMPT = """You suggest 3 short, focused follow-up questions a busy doctor might ask after reading the answer below.

Rules:
- Each follow-up must be a complete clinical question, not a fragment.
- Each must be DIFFERENT — drill into different aspects (drug interactions, special populations, duration, monitoring, alternatives, side effects).
- Keep each under 80 characters.
- Make them specific to the original question's clinical context (don't generalize).
- Do NOT repeat what the original answer already covers.

Respond with JSON only:
{"followups": ["question 1", "question 2", "question 3"]}"""


_client: Optional[OpenAI] = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not set.")
        _client = OpenAI(api_key=settings.openai_api_key)
    return _client


def suggest_followups(question: str, answer: str) -> dict:
    """Returns {'followups': [str, ...], 'latency_ms': int}.

    On failure, returns empty list — follow-ups are nice-to-have, not critical.
    """
    started = time.perf_counter()
    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model=settings.llm_model,
            temperature=0.3,  # mild variety so follow-ups don't all sound the same
            max_tokens=250,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": FOLLOWUP_SYSTEM_PROMPT},
                {"role": "user", "content":
                    f"Original question: {question}\n\nAnswer given:\n{answer}"},
            ],
            timeout=10,
        )
        raw = completion.choices[0].message.content or "{}"
        parsed = json.loads(raw)
    except Exception as e:
        print(f"[followups] failed, skipping: {e}")
        return {"followups": [], "latency_ms": 0}

    latency_ms = int((time.perf_counter() - started) * 1000)
    raw_list = parsed.get("followups", [])
    if not isinstance(raw_list, list):
        return {"followups": [], "latency_ms": latency_ms}

    # Sanitize and cap
    cleaned = []
    for item in raw_list[:3]:
        s = str(item).strip()
        if 10 <= len(s) <= 120:
            cleaned.append(s)

    return {"followups": cleaned, "latency_ms": latency_ms}