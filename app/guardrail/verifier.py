"""End-to-end guardrail for synthesized answers.

Inputs:  the LLM answer + the chunks it had access to + the top retrieval score
Outputs: a verdict {pass | abstain} plus per-claim diagnostics.

Three checks, applied in order:
  1. Pre-LLM: is the top retrieval score above the floor? (called separately)
  2. Per-claim NLI: does each cited claim actually follow from its chunk?
  3. Uncited-claim audit: are there clinical sentences with no citation?

If too many claims fail, we abstain rather than return a partially-broken answer.
"""
from typing import NamedTuple
from app.core.config import settings
from app.guardrail.claims import extract_claims, is_likely_clinical_claim
from app.guardrail.nli import entailment_score


class ClaimVerdict(NamedTuple):
    text: str
    cited_indices: list[int]
    best_entailment: float    # max entailment across all cited chunks
    supported: bool


class GuardrailResult(NamedTuple):
    abstain: bool
    reason: str                          # human-readable explanation
    claim_verdicts: list[ClaimVerdict]   # per-claim diagnostics
    uncited_clinical: list[str]          # uncited sentences that look like claims
    unsupported_fraction: float          # fraction of cited claims that failed NLI


def should_abstain_pre_llm(top_score: float) -> tuple[bool, str]:
    """Cheap pre-LLM check: if retrieval is hopeless, abstain immediately."""
    if top_score < settings.abstain_score_floor:
        return True, (
            f"Top retrieval score ({top_score:.3f}) is below the abstention "
            f"floor ({settings.abstain_score_floor}). The knowledge base does "
            f"not contain relevant evidence."
        )
    return False, ""


def verify(answer: str, chunks: list[dict]) -> GuardrailResult:
    """Verify each cited claim in the answer against its source chunk."""
    claims, uncited = extract_claims(answer)

    # Audit uncited sentences for likely clinical content
    uncited_clinical = [s for s in uncited if is_likely_clinical_claim(s)]

    # Verify each cited claim
    verdicts: list[ClaimVerdict] = []
    for claim in claims:
        # Check the claim against EACH of its cited chunks — take the max.
        # Rationale: if the LLM cited [1, 2] for one claim, it's enough that
        # one of them supports it. We're checking "does this claim follow from
        # at least one cited source?" not "does it follow from every one?".
        best = 0.0
        for idx in claim.cited_indices:
            if 1 <= idx <= len(chunks):
                premise = chunks[idx - 1]["text"]
                score = entailment_score(premise, claim.text)
                if score > best:
                    best = score

        supported = best >= settings.nli_entailment_threshold
        verdicts.append(ClaimVerdict(
            text=claim.text,
            cited_indices=claim.cited_indices,
            best_entailment=best,
            supported=supported,
        ))

    # Compute unsupported fraction (only over cited claims)
    if verdicts:
        unsupported = sum(1 for v in verdicts if not v.supported)
        unsupported_fraction = unsupported / len(verdicts)
    else:
        unsupported_fraction = 0.0

    # Decide: abstain or pass?
    abstain = False
    reason = ""

    # Trigger 1: too many cited claims failed NLI
    if verdicts and unsupported_fraction > settings.max_unsupported_fraction:
        abstain = True
        reason = (
            f"{int(unsupported_fraction * 100)}% of cited claims could not be "
            f"verified against their sources (threshold: "
            f"{int(settings.max_unsupported_fraction * 100)}%)."
        )

    # Trigger 2: there are uncited clinical sentences (likely hallucinations)
    elif uncited_clinical:
        abstain = True
        reason = (
            f"Answer contains {len(uncited_clinical)} clinical statement(s) "
            f"without a citation, which suggests unsupported content."
        )

    return GuardrailResult(
        abstain=abstain,
        reason=reason,
        claim_verdicts=verdicts,
        uncited_clinical=uncited_clinical,
        unsupported_fraction=unsupported_fraction,
    )