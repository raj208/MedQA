"""Generate alternative phrasings of a query when the system abstains.

Used only on the abstention path — when we couldn't answer, we offer
the doctor 2-3 reformulated queries that may retrieve better content.

The reformulations are biased toward clinical terminology because that's
what PubMed-indexed literature uses (e.g. "hyperemesis gravidarum"
retrieves better than "vomiting in pregnancy").
"""
import json
import time
from typing import Optional
from openai import OpenAI
from app.core.config import settings

REFORMULATOR_SYSTEM_PROMPT = """You suggest 2-3 alternative phrasings of a clinical question that may retrieve better evidence from medical literature.

The original question failed to find adequate evidence. Reformulations should:
- Use precise clinical/medical terminology (e.g. "hyperemesis gravidarum" instead of "morning sickness")
- Be complete clinical questions, not fragments
- Cover DIFFERENT angles (e.g. "diagnosis of X" vs "treatment of X" vs "first-line therapy for X")
- Be concise (under 100 characters each)
- NOT add clinical details the user didn't mention (don't assume severity, age, comorbidities)

Respond with JSON only:
{"reformulations": ["alt phrasing 1", "alt phrasing 2", "alt phrasing 3"]}

If you genuinely cannot improve the phrasing, return an empty array."""


_client: Optional[OpenAI] = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not set.")
        _client = OpenAI(api_key=settings.openai_api_key)
    return _client


def suggest_reformulations(query: str) -> dict:
    """Returns {'reformulations': [str, ...], 'latency_ms': int}.

    On any failure, returns empty list — reformulations are nice-to-have.
    """
    started = time.perf_counter()
    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model=settings.llm_model,
            temperature=0.3,
            max_tokens=200,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": REFORMULATOR_SYSTEM_PROMPT},
                {"role": "user", "content": f"Original question: {query}"},
            ],
            timeout=10,
        )
        raw = completion.choices[0].message.content or "{}"
        parsed = json.loads(raw)
    except Exception as e:
        print(f"[reformulator] failed, skipping: {e}")
        return {"reformulations": [], "latency_ms": 0}

    latency_ms = int((time.perf_counter() - started) * 1000)
    raw_list = parsed.get("reformulations", [])
    if not isinstance(raw_list, list):
        return {"reformulations": [], "latency_ms": latency_ms}

    cleaned = []
    for item in raw_list[:3]:
        s = str(item).strip()
        if 10 <= len(s) <= 150:
            cleaned.append(s)

    return {"reformulations": cleaned, "latency_ms": latency_ms}