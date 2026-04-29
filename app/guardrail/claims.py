"""Split the LLM answer into (claim, cited_indices) pairs.

A 'claim' is one sentence that contains at least one [N] citation.
Sentences without any citation marker are flagged separately as
'uncited' — they're either trivial transitions or potential hallucinations.
"""
import re
from typing import NamedTuple

# Reuse the citation regex from the synthesizer
CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")

# Sentence splitter — same approach as the chunker.
# Splits on . ! ? followed by whitespace and a capital letter.
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


class Claim(NamedTuple):
    text: str                     # the sentence with citation markers stripped
    cited_indices: list[int]      # 1-based passage numbers cited


def split_sentences(answer: str) -> list[str]:
    """Split the answer into sentences. Robust to trailing whitespace."""
    text = answer.strip()
    if not text:
        return []
    sentences = SENTENCE_RE.split(text)
    return [s.strip() for s in sentences if s.strip()]


def extract_claims(answer: str) -> tuple[list[Claim], list[str]]:
    """Return (claims, uncited_sentences).

    claims:            sentences with at least one [N] citation
    uncited_sentences: sentences with no citation (potential hallucination
                       OR harmless transition like "However:")
    """
    claims: list[Claim] = []
    uncited: list[str] = []

    for sentence in split_sentences(answer):
        # Find all citations in this sentence
        indices: list[int] = []
        for match in CITATION_RE.finditer(sentence):
            for piece in match.group(1).split(","):
                piece = piece.strip()
                if piece.isdigit():
                    indices.append(int(piece))

        # Strip the citation markers from the sentence text — we don't want
        # the NLI model trying to interpret "[1, 2]" as a claim.
        cleaned = CITATION_RE.sub("", sentence).strip()
        # Collapse the double spaces left behind
        cleaned = re.sub(r"\s+", " ", cleaned)

        if indices:
            claims.append(Claim(text=cleaned, cited_indices=sorted(set(indices))))
        else:
            # A sentence without citations is suspicious — but only if it
            # actually contains a clinical claim. We'll let the verifier
            # flag these without auto-rejecting.
            uncited.append(cleaned)

    return claims, uncited


def is_likely_clinical_claim(sentence: str) -> bool:
    """Crude filter: does this uncited sentence actually assert clinical content?

    Returns False for short transitions, hedges, and structural sentences
    that are harmless even without citations.
    """
    lowered = sentence.lower().strip()

    # Too short to be a real claim
    if len(lowered.split()) < 6:
        return False

    # Common harmless openers / transitions
    harmless_starts = (
        "however", "in summary", "in conclusion",
        "the passages", "based on the passages",
        "additionally", "furthermore",
    )
    if any(lowered.startswith(s) for s in harmless_starts):
        return False

    return True