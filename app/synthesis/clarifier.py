"""Decide whether a query needs clarification before retrieval.

Single LLM call, JSON output. Returns either:
  {"needs_clarification": false}
or:
  {"needs_clarification": true,
   "question": "...",
   "options": ["...", "...", "..."]}

Triggers ONLY when a critical clinical detail is missing AND the missing detail
would meaningfully change the answer. Most queries pass through unmodified.
"""
import json
import time
from typing import Optional
from openai import OpenAI
from app.core.config import settings

CLARIFIER_SYSTEM_PROMPT = """You decide whether a doctor's clinical question has enough specificity to answer well, or whether a single clarifying question would meaningfully improve the answer.

Default: assume the question is specific enough. Only ask for clarification when a missing detail would CHANGE the recommended treatment.

Examples that DO need clarification:
- "treatment for fever" → age band changes everything (paediatric vs adult vs elderly)
- "antibiotic for infection" → site of infection changes the drug entirely

Examples that DO NOT need clarification:
- "best treatment for cough and cold in a young male adult in India" → already specific
- "first-line management of type 2 diabetes" → specific enough, guidelines are general
- "diagnostic criteria for sepsis" → no clinical variable would change the answer

Respond with JSON only. No prose. Schema:
{
  "needs_clarification": boolean,
  "question": string (only if needs_clarification is true; max 60 chars),
  "options": array of 2-4 strings (only if needs_clarification is true; each max 30 chars)
}

Options must be MUTUALLY EXCLUSIVE and COVER THE COMMON CASES. Add an "Other / not sure" option only if the common cases don't cover everything."""


_client: Optional[OpenAI] = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not set.")
        _client = OpenAI(api_key=settings.openai_api_key)
    return _client


def needs_clarification(query: str) -> dict:
    """Returns a dict with the same shape as the LLM's JSON output.

    On any failure (timeout, parse error), returns needs_clarification=False
    so the request still proceeds to retrieval.
    """
    started = time.perf_counter()
    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model=settings.llm_model,
            temperature=0.0,
            max_tokens=200,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": CLARIFIER_SYSTEM_PROMPT},
                {"role": "user", "content": f"Doctor's question: {query}"},
            ],
            timeout=10,
        )
        raw = completion.choices[0].message.content or "{}"
        parsed = json.loads(raw)
    except Exception as e:
        # Any error → fall through to retrieval. Better to answer than to nag.
        print(f"[clarifier] failed, skipping: {e}")
        return {"needs_clarification": False, "latency_ms": 0}

    latency_ms = int((time.perf_counter() - started) * 1000)

    # Defensive validation — the model occasionally hallucinates the schema
    if not isinstance(parsed.get("needs_clarification"), bool):
        return {"needs_clarification": False, "latency_ms": latency_ms}

    if parsed["needs_clarification"]:
        question = parsed.get("question", "").strip()
        options = parsed.get("options", [])
        if not question or not isinstance(options, list) or len(options) < 2:
            return {"needs_clarification": False, "latency_ms": latency_ms}
        # Cap options length defensively
        options = [str(o).strip() for o in options[:4] if str(o).strip()]
        if len(options) < 2:
            return {"needs_clarification": False, "latency_ms": latency_ms}
        return {
            "needs_clarification": True,
            "question": question,
            "options": options,
            "latency_ms": latency_ms,
        }

    return {"needs_clarification": False, "latency_ms": latency_ms}