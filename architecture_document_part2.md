# MedQA — Complete Architecture Document (Part 2)
## Retrieval, Synthesis & Guardrails

---

## 7. Text Chunking — Why It Matters More Than You Think

### 7.1 Why chunk at all?

**Problem**: A PubMed abstract is ~250-400 words. Some are longer. Embedding models have a token limit (~512 tokens for BGE). More importantly, **longer texts produce diluted embeddings** — the vector represents an average of all topics in the text, making it less precise for any single topic.

**Solution**: Split articles into smaller, focused chunks of ~350 tokens each.

### 7.2 Sentence-Aware Chunking (Not Naive Splitting)

**Interview Question: "Why not just split every 350 tokens?"**

Naive splitting breaks mid-sentence:
```
Chunk 1: "...Metformin should be initiated at 500mg once or twice daily and titra"
Chunk 2: "ted up to 2000mg daily as tolerated. Sulfonylureas..."
```

This destroys meaning. Our chunker splits on **sentence boundaries**:

```python
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
```

**How it works:**
1. Split text into sentences using regex (period/exclamation/question mark followed by whitespace and a capital letter)
2. Accumulate sentences into a chunk until adding the next sentence would exceed `max_chars`
3. Close the chunk and start a new one with **overlap** from the previous chunk

### 7.3 The Overlap Strategy

```python
chunk_size_tokens: int = 350   # ~1400 characters
chunk_overlap_tokens: int = 50  # ~200 characters
```

**Why overlap?** Without overlap, a concept spanning two chunks gets split and neither chunk contains the full context. With 50-token overlap, the last 1-2 sentences of chunk N appear at the start of chunk N+1.

**Why 350 tokens?** Sweet spot between:
- **Too small** (100 tokens): Not enough context for the embedding model. Too many chunks to search.
- **Too large** (500+ tokens): Diluted embeddings. May exceed the embedding model's effective window.
- **350 tokens**: Fits comfortably in BGE's 512-token window, contains 3-6 sentences — enough for a coherent clinical statement.

**Why 50-token overlap (14%)?** Just enough to preserve cross-boundary context without creating excessive duplication. 10-15% overlap is the industry standard.

### 7.4 Title Prepending

```python
full_text = f"{article.title}\n\n{article.abstract}"
```

**Why prepend the title?** The title contains crucial context that improves embedding quality. "Metformin 500mg dosing" in the abstract means very different things depending on whether the title is "Type 2 Diabetes Management" or "Drug-Induced Lactic Acidosis".

### 7.5 Chunk ID Design

```python
chunk_id = f"{article.source}_{article.source_id}_chunk{i}"
# Example: "pubmed_12345678_chunk0"
```

**Why this format?**
- **Deterministic**: Same article always produces the same chunk IDs → safe for upsert (re-ingesting doesn't create duplicates)
- **Debuggable**: You can trace any chunk back to its source article
- **Unique**: source + source_id + chunk_index is guaranteed unique

---

## 8. Vector Store Operations — Deep Dive

### 8.1 Embedding Pipeline

```python
vectors = model.encode(
    texts,
    show_progress_bar=True,
    convert_to_numpy=True,
    normalize_embeddings=True,  # ← critical
)
```

**Why `normalize_embeddings=True`?** Normalization ensures all vectors have unit length (magnitude = 1). For normalized vectors:
- Cosine similarity = dot product (cheaper to compute)
- Scores fall in [-1, 1] range (practically [0, 1] for text)
- Eliminates the effect of text length on similarity scores

### 8.2 ChromaDB Distance → Similarity Conversion

ChromaDB returns **cosine distance** (0 = identical, 2 = opposite). We convert to **similarity**:

```python
similarity = 1.0 - (dist / 2.0)
```

**Why divide by 2?** Cosine distance range is [0, 2]. Dividing by 2 normalizes to [0, 1]. Subtracting from 1 flips it so higher = more similar.

### 8.3 Tier-Aware Re-Ranking (The Key Innovation)

**Interview Question: "Why not just return the top-k by cosine similarity?"**

Pure semantic similarity has a problem: a random PubMed study about hypertension might score higher than a WHO guideline because it happens to use similar vocabulary to the query. But the WHO guideline is far more authoritative.

**Our solution — tier-weighted re-ranking:**

```python
TIER_WEIGHTS = {1: 1.15, 2: 1.08, 3: 1.0, 4: 0.92}
boosted_score = similarity * weight
```

- A Tier-1 guideline at similarity 0.78 → boosted to 0.897 (0.78 × 1.15)
- A Tier-3 article at similarity 0.82 → stays at 0.82 (0.82 × 1.0)
- **Result**: The guideline now ranks higher, which is medically correct

**Why these specific weights?**
- **1.15 for Tier 1**: Strong enough to promote guidelines over similar-scoring articles, but not so strong that an irrelevant guideline outranks a highly relevant article. A guideline with similarity 0.65 would need to compete against articles at 0.75 — it would score 0.748, still below. So relevance still dominates.
- **1.08 for Tier 2**: Modest boost — systematic reviews are good but shouldn't dominate if a more relevant study exists.
- **0.92 for Tier 4**: Mild penalty — case reports are useful context but shouldn't be primary evidence.

**Over-fetching strategy:**
```python
fetch_k = max(top_k * 3, 15)
```
We retrieve 3× more candidates than needed, then re-rank and trim. This gives the re-ranking algorithm enough material to work with.

### 8.4 Metadata Flattening

```python
# ChromaDB metadata values must be primitive — flatten lists/Nones
"authors": ", ".join(c.authors) if c.authors else "",
"journal": c.journal or "",
```

**Why?** ChromaDB only supports primitive metadata types (string, int, float, bool). Lists and None values cause errors. We join author lists into comma-separated strings and convert None to empty strings.

---

## 9. The Answer Pipeline — The Heart of the System

### 9.1 Five-Stage Pipeline Architecture

```
Query → Clarify → Retrieve → Synthesize → Verify → Respond
         │            │            │           │
    [optional]    [chunks]    [answer+      [pass/
                              conflicts]    abstain]
```

Each stage is independent and can fail independently. The pipeline is designed so that **failures degrade gracefully** rather than crash.

### 9.2 Stage 0: Query Clarification (`/api/clarify`)

**Interview Question: "Why clarify before retrieving?"**

Some queries are **ambiguous in a way that changes the answer entirely**:
- "treatment for fever" → Pediatric? Adult? Elderly? The drug and dose differ completely.
- "antibiotic for infection" → UTI? Pneumonia? Cellulitis? Different antibiotics entirely.

But most queries DON'T need clarification:
- "first-line treatment for type 2 diabetes" → Specific enough. Guidelines are general.
- "diagnostic criteria for sepsis" → No clinical variable would change the answer.

**Implementation philosophy: "Default to NOT clarifying"**

```python
# On any failure → fall through to retrieval. Better to answer than to nag.
return {"needs_clarification": False, "latency_ms": 0}
```

The clarifier errs on the side of **not asking**. If the LLM fails, times out, or produces invalid JSON, we skip clarification and proceed to answer. This is a deliberate UX decision — a nagging system that asks "did you mean..." on every query would be unusable for busy doctors.

**The clarification prompt** is carefully designed with positive AND negative examples:
- ✅ "treatment for fever" → NEEDS clarification (age changes everything)
- ❌ "first-line management of type 2 diabetes" → Does NOT need clarification (already specific enough)

### 9.3 Stage 1: Retrieval

```python
chunks = query(req.query, top_k=req.top_k)  # default top_k=6
```

**Why 6 chunks?** Trade-off between:
- **Too few** (2-3): Not enough evidence for a well-supported answer
- **Too many** (10+): Noise drowns out signal, LLM gets confused, costs more tokens
- **6**: Enough for 2-3 high-quality sources + some supporting evidence

### 9.4 Stage 2: Pre-LLM Abstention

```python
abstain_score_floor: float = 0.55
```

**Interview Question: "Why check BEFORE calling the LLM?"**

If the best chunk has a similarity score of 0.40, the knowledge base simply doesn't contain relevant information. Sending irrelevant chunks to GPT-4 is:
1. **Wasteful** — costs money and adds latency
2. **Dangerous** — GPT-4 might hallucinate an answer from irrelevant context

**Why 0.55?** Empirically calibrated:
- Scores > 0.70: Very relevant (direct match)
- Scores 0.55-0.70: Somewhat relevant (might contain useful info)
- Scores < 0.55: Likely irrelevant (query is outside our knowledge base)

When we abstain, we still try to help by offering **reformulated queries** that might retrieve better results.

### 9.5 Stage 3: LLM Synthesis with Conflict Detection

This is the most complex stage. Let me break down the prompt engineering:

#### The System Prompt (V2) — Line by Line

```
"You are a clinical evidence assistant helping a busy doctor."
```
**Role framing** — Tells the LLM its identity and audience. "Busy doctor" signals concise, clinical language.

```
"Each passage is tagged with a TIER..."
```
**Tier awareness** — The LLM knows to prioritize Tier-1 guidelines over Tier-3 articles.

```
"ABSOLUTE RULES (violating any is a critical failure):"
```
**Strong constraint language** — "critical failure" is deliberate. LLMs are more likely to follow rules when consequences are stated.

**Rule 1 (Grounding):** "Use ONLY information from the numbered passages."
- This is the core RAG constraint. Without it, GPT-4 would blend its training data (which might be outdated or wrong) with the provided passages.

**Rule 2 (Citations):** "Every clinical claim must be followed by a citation like [1] or [2, 3]."
- Enables downstream NLI verification. If a claim isn't cited, we can't verify it.

**Rule 3 (Tier Priority):** "When passages disagree, the higher-tier source's recommendation goes in the main answer."
- This is how we implement evidence-based medicine programmatically. A WHO guideline should override a single case report.

**Rule 4 (Conflict Detection):** "A conflict exists when two or more passages give meaningfully different recommendations..."
- The prompt explicitly defines what IS and ISN'T a conflict, to avoid false positives.

**Rule 5 (Abstention):** "ABSTAIN when passages don't contain enough relevant information."
- The LLM itself is a guardrail. Even if retrieval passes the score floor, the LLM might recognize the passages are off-topic.

**Rule 6 (Conciseness):** "Be concise. 4-8 sentences."
- Doctors scan, they don't read essays. This matches clinical communication patterns.

#### The User Prompt — Passage Formatting

```python
header = f"[{i}] TIER {tier} | Source: {authority} | Title: {c['title']}"
```

**Why include tier in the passage header?** The LLM needs this metadata to apply Rule 3 (tier priority). If two passages disagree, the LLM can see "this is TIER 1 (WHO)" vs. "this is TIER 3 (PubMed article)" and prioritize correctly.

#### Structured JSON Output

```python
response_format={"type": "json_object"}
```

**Why JSON mode?** We need to extract three things from the LLM response:
1. The answer text (with inline citations)
2. The list of cited passage indices
3. Any detected conflicts

Free-text parsing would be fragile. JSON mode guarantees a parseable structure.

#### Citation Extraction — Trust But Verify

```python
# Trust the LLM's self-report, but cross-check with regex
regex_indices = _extract_cited_indices(answer)  # from answer text
self_reported = parsed.get("cited_indices", [])  # from JSON field

# Use regex result as source of truth
cited_indices = sorted(regex_indices) if regex_indices else sorted(self_reported_set)
```

**Why prefer regex over self-reported?** The LLM sometimes says `"cited_indices": [1, 2, 3]` but the answer text only contains `[1]` and `[3]`. The regex result is **verifiable** — it's what the answer text actually says. The self-reported list is a fallback for edge cases.

#### Conflict Normalization — Defensive Parsing

```python
def _normalize_conflicts(raw, num_chunks):
    # LLM occasionally returns malformed conflict objects
    if not isinstance(item, dict): continue
    if len(positions_raw) < 2: continue  # A "conflict" with only one side isn't a conflict
    # Validate indices are in range [1, num_chunks]
```

**Why so much validation?** LLMs are unreliable with structured output. They might:
- Return a conflict with only one position (not a real conflict)
- Reference passage [10] when we only provided 6 passages
- Return a 500-character topic string (should be under 80 chars)
- Return positions as strings instead of dicts

We silently drop malformed entries rather than crashing. This is the "robustness principle": be strict in what you produce, liberal in what you accept.

---

## 10. The Guardrail System — Triple-Layer Safety

### 10.1 Why THREE guardrails?

**Interview Question: "Isn't the LLM abstention enough?"**

No. Each guardrail catches different failure modes:

| Guardrail | What it catches | When it triggers |
|---|---|---|
| **Pre-LLM (retrieval score)** | Query is outside knowledge base | BEFORE calling GPT-4 (saves money + time) |
| **LLM self-abstention** | Passages are retrieved but irrelevant | DURING synthesis (GPT-4 says INSUFFICIENT_EVIDENCE) |
| **NLI verification** | LLM hallucinated or distorted source material | AFTER synthesis (independent model checks each claim) |

### 10.2 Guardrail Layer 1: Pre-LLM Retrieval Score Check

```python
if top_score < settings.abstain_score_floor:  # 0.55
    return True, "Top retrieval score below floor..."
```

**Cost**: Zero (just a float comparison)
**Latency**: ~0ms
**What it catches**: Queries completely outside our knowledge base (e.g., "treatment for rare tropical disease X" when we only ingested common conditions)

### 10.3 Guardrail Layer 2: LLM Self-Abstention

The LLM can output `INSUFFICIENT_EVIDENCE` instead of an answer. This catches cases where:
- Passages were retrieved (high similarity) but don't actually answer the question
- The question requires information not present in any passage

### 10.4 Guardrail Layer 3: NLI Verification (Post-LLM)

This is the most sophisticated guardrail. It runs AFTER the LLM produces an answer.

#### Step 1: Claim Extraction

```python
claims, uncited = extract_claims(answer)
```

The answer is split into sentences. Each sentence with `[N]` citations becomes a "claim" to verify. Sentences without citations are flagged as "uncited" — potentially hallucinated content.

**Citation stripping:**
```python
cleaned = CITATION_RE.sub("", sentence).strip()
# "Metformin is first-line [1, 2]." → "Metformin is first-line."
```
We strip `[N]` markers before NLI because the NLI model would try to interpret them as part of the claim.

#### Step 2: Per-Claim NLI Verification

For each claim, we check: **"Does the cited passage actually support this statement?"**

```python
for idx in claim.cited_indices:
    premise = chunks[idx - 1]["text"]       # the source passage
    score = entailment_score(premise, claim.text)  # NLI check
```

**The NLI model returns three probabilities:**
- **Entailment** (passage supports claim): We want this to be HIGH (≥ 0.5)
- **Neutral** (passage is unrelated to claim): This means the LLM cited an irrelevant passage
- **Contradiction** (passage contradicts claim): This means the LLM distorted the source

**Why check against ALL cited sources?**
```python
# If cited [1, 2], it's enough that ONE supports it
best = max(entailment_score(chunk1, claim), entailment_score(chunk2, claim))
```
A claim citing `[1, 2]` is valid if EITHER source supports it. This is more lenient (and correct) — the LLM might cite two sources for context, but the claim is primarily from one.

#### Step 3: Uncited Claim Audit

```python
uncited_clinical = [s for s in uncited if is_likely_clinical_claim(s)]
```

Sentences without citations are suspicious — but not all are problems:
- "However, there are important considerations." → Harmless transition, no citation needed
- "Metformin reduces HbA1c by 1-1.5%." → Clinical claim WITHOUT a citation → DANGEROUS

The `is_likely_clinical_claim()` filter catches the difference:
- Sentences with < 6 words → too short to be a real claim
- Sentences starting with "However", "In summary", "Additionally" → structural transitions

#### Step 4: Abstention Decision

```python
# Trigger 1: Too many cited claims failed NLI
if unsupported_fraction > 0.4:  # 40% threshold
    abstain = True

# Trigger 2: Uncited clinical statements found
elif uncited_clinical:
    abstain = True
```

**Why 40% threshold?** (Not 0%, not 100%):
- **0% would be too strict** — NLI models aren't perfect. A legitimate claim might score 0.48 (just below 0.5) due to paraphrasing. Rejecting every answer with one borderline claim would make the system unusable.
- **100% would be too lenient** — If all claims are unsupported, the answer is garbage.
- **40%** means: "If more than 2 out of 5 claims can't be verified, the answer is unreliable."

#### Conflict Override Logic

```python
if result.get("conflicts"):
    if verdict.abstain and "without a citation" in verdict.reason:
        verdict = verdict._replace(abstain=False, reason="")
```

**Why override?** When the LLM discusses conflicts between sources, it produces sentences like "However, Source [2] recommends a different approach." The uncited-claim audit flags these as uncited clinical statements (false positive). When conflicts are present, we know these sentences are grounded by the conflict discussion — so we override the abstention.
