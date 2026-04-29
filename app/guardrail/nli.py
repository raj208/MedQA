"""Natural language inference for claim verification.

Given (claim, passage), the NLI model returns probabilities for:
  - entailment:    the passage supports the claim
  - neutral:       the passage neither supports nor contradicts
  - contradiction: the passage contradicts the claim

We treat anything below the entailment threshold as "unsupported".
"""
from typing import Optional
from transformers import pipeline
from app.core.config import settings

_nli_pipeline = None


def _get_pipeline():
    """Lazy-load the NLI pipeline. First call downloads ~440MB."""
    global _nli_pipeline
    if _nli_pipeline is None:
        print(f"Loading NLI model: {settings.nli_model}")
        _nli_pipeline = pipeline(
            "text-classification",
            model=settings.nli_model,
            top_k=None,  # return scores for all 3 labels
        )
        print("  NLI model ready")
    return _nli_pipeline


def entailment_score(premise: str, hypothesis: str) -> float:
    """Return the entailment probability for (premise -> hypothesis).

    premise:    the cited passage text
    hypothesis: the claim made in the answer

    Returns a float in [0, 1]. Higher = more strongly supported.
    """
    nli = _get_pipeline()

    # NLI models expect a specific input format: premise </s></s> hypothesis
    # The HF pipeline handles tokenization; we just pass a dict.
    result = nli({"text": premise, "text_pair": hypothesis})

    # result is a list of dicts like:
    #   [{"label": "ENTAILMENT", "score": 0.92},
    #    {"label": "NEUTRAL",    "score": 0.06},
    #    {"label": "CONTRADICTION", "score": 0.02}]
    for item in result:
        if item["label"].upper() == "ENTAILMENT":
            return float(item["score"])
    return 0.0


def warmup() -> None:
    """Force the model to load at server startup, not on first request."""
    _get_pipeline()
    # Run one inference so the tokenizer + model are fully cached
    entailment_score("The sky is blue.", "The sky has a color.")