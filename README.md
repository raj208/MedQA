# MedQA — Evidence-Based Clinical Q&A

> Ask a clinical question. Get an answer grounded in real medical literature, with citations, source-quality badges, and explicit conflict detection — or an honest *"I don't know."*

<p align="center">
  <img src="docs/screenshots/01-hero.png" alt="MedQA main interface — dark theme with caduceus icon and query input" width="900"/>
</p>

---

## The problem

Doctors in time-pressed settings need to answer clinical questions in one to two minutes. Today they have two real options: scroll through a PubMed abstract list (dozens of papers, no synthesis), or ask a general-purpose chatbot (synthesis, but no guarantee of grounding — hallucinations get delivered with the same confidence as facts). Neither is acceptable in a setting where wrong answers harm patients.

**MedQA bridges that gap.** It synthesizes answers from peer-reviewed sources only, always shows its citations, distinguishes guideline-grade evidence from primary research, and refuses to answer when its sources don't support a claim.

---

## What it does

| | |
|---|---|
| **Grounded synthesis** | Answers are written from retrieved evidence only. Uncited clinical claims trigger abstention. |
| **Source tiering** | Every citation is tagged Tier 1 (clinical guidelines), Tier 2 (systematic reviews), Tier 3 (research papers), or Tier 4 (other) — and tier influences ranking. |
| **Conflict detection** | When sources disagree (e.g. HRT recommendations: WHO conservative vs. NICE permissive), the UI surfaces the disagreement with both positions cited. |
| **Honest abstention** | Three independent layers — retrieval score floor, LLM self-abstention, and an NLI guardrail — can each route a query to "insufficient evidence." Saying nothing beats saying something wrong. |
| **Recovery patterns** | When the system can't answer, it suggests reformulations. When it does, it suggests follow-up questions. |

### A grounded answer with tier badges

<p align="center">
  <img src="docs/screenshots/02-answer-with-citations.png" alt="Answer screen showing inline citation markers, tier badges (Tier 1 navy, Tier 2 blue, Tier 3 gray), and a source-diversity summary" width="900"/>
</p>

Every clinical sentence is followed by a citation marker like `[3]`. The citation list at the bottom shows the source title, authors, year, and a tier badge. The summary line above the citations tells the doctor at a glance what kind of evidence backed this answer ("3 guidelines · 2 systematic reviews · 4 research papers").

### Conflict detection in action

<p align="center">
  <img src="docs/screenshots/03-conflict-callout.png" alt="Expandable amber conflict callout showing WHO and NICE positions on HRT, with citations for each side" width="900"/>
</p>

When the LLM detects that retrieved sources stake out incompatible positions, it emits a structured `conflicts` object. The UI renders this as a collapsible amber callout above the main answer. Each conflicting position is cited, so the doctor can drill into either side.

### Honest abstention

<p align="center">
  <img src="docs/screenshots/04-abstention.png" alt="Abstention banner explaining insufficient evidence, with three reformulator suggestion buttons" width="900"/>
</p>

When the system can't answer with confidence, it says so plainly — and offers three reformulated queries that might find better evidence. The reformulator is itself an LLM call that takes the original query plus the abstention reason and proposes alternatives.

---

## Architecture

<p align="center">
  <img src="docs/screenshots/05-architecture.png" alt="Full pipeline architecture diagram showing offline ingestion (PubMed, Europe PMC, curated guidelines flowing through dedup, chunking, and embedding into ChromaDB) and runtime query (doctor query through vector search, LLM synthesis, and NLI guardrail to UI), with three abstention paths" width="900"/>
</p>

MedQA has **two pipelines that meet at the vector store.**

**The offline ingestion pipeline** runs on a schedule. Three sources — PubMed (NCBI E-utilities), Europe PMC (open-access papers), and a curated set of WHO / NICE / ICMR / Cochrane guidelines — flow into a canonical `Article` schema, get deduplicated, chunked into ~350-token sentence-aware windows with 50-token overlap, embedded by BGE-small-en-v1.5 (384-dim, L2-normalized), and written into a persistent ChromaDB index using cosine similarity. None of this work happens while a doctor is waiting.

**The runtime query pipeline** runs per-question. The doctor's free-text query is embedded with the same model, queried against ChromaDB with tier-weighted re-ranking, sent to gpt-4o-mini (temperature 0) with a strict grounded prompt that emits structured JSON (answer, cited indices, conflicts), passed through the NLI guardrail for per-claim verification, then rendered to the UI with citations, tier badges, and conflict callouts. Three different layers can route the query to abstention if the evidence isn't strong enough.

ChromaDB is the bridge. Offline writes; runtime reads. The vector space is the contract between them — which is why swapping the embedding model is a one-way door requiring full re-ingestion.

---

## How it works

When a query lands at `/api/answer`, here's what happens in roughly the order it happens.

The query first hits an **embedder warm in memory** (BGE-small loaded at app startup via FastAPI's `lifespan` hook so we don't pay model load latency per request). The resulting 384-dim vector is queried against ChromaDB for the top *K* chunks. We then **re-rank by tier** — multiplying each chunk's similarity score by a tier weight (1.15 for Tier 1 guidelines, 1.08 for Tier 2 systematic reviews, 1.0 for Tier 3 research, 0.92 for Tier 4 other). This pulls authoritative sources up without erasing relevance — a Tier 3 chunk that's a strong topical match still beats a Tier 1 chunk that's only loosely related.

The top retrieved chunks are formatted into a **grounded prompt** (system_prompt_v2). The prompt instructs the model to cite every clinical claim with `[N]` markers matching the chunk indices, return `INSUFFICIENT_EVIDENCE` if no answer is supportable, and emit a structured JSON object: `{answer, cited_indices, conflicts}`. The `conflicts` array is non-empty when sources disagree — each conflict has a topic, the indices on each side, the stance each side takes, and a short resolution note. We use `cited_indices` parsed via regex from the rendered answer text rather than the LLM's self-reported list (the model gets this wrong often enough that we don't trust it as the source of truth).

The output then flows through the **NLI guardrail** (DeBERTa-v3-base-mnli-fever-anli). For each claim in the answer, we run an entailment check against the cited chunks — if the per-claim entailment confidence is below 0.5, the claim is flagged unsupported. We then run an **uncited-claim audit** — sweeping the answer for clinical sentences that have no citation marker at all. If more than 40% of cited claims fail entailment, or any uncited clinical sentence is found, the system overrides the LLM's answer and returns the abstention sentinel instead. (One subtle interaction: when the `conflicts` array is non-empty, the uncited-claims auditor is suppressed — meta-statements about disagreement are grounded in the structured `conflicts` object itself, not in any single cited chunk.)

Finally, the response is rendered. Citation markers in the answer become tappable badges that scroll to the citation list. Each citation shows source, authors, year, and a tier badge color-coded by tier. The conflict callout, if present, sits above the answer in collapsed state. If the system abstained, the response carries a reformulator payload — three LLM-generated alternative queries displayed as amber buttons.

---

## Tech stack

| Layer | Choice | Why this, not the obvious alternative |
|---|---|---|
| **Backend** | FastAPI (Python 3.12) | Async, typed, great DX. Flask would work but lacks built-in type validation. |
| **LLM** | OpenAI `gpt-4o-mini`, T=0.0 | Cheap, fast, deterministic. Larger models don't measurably reduce hallucination once the guardrail is in place. |
| **Embeddings** | `BAAI/bge-small-en-v1.5` (384-dim) | General-purpose. PubMedBERT (domain-tuned) collapsed our score space — *every* query scored ~0.92 against medical content. BGE preserves the score gap that the abstention floor depends on. |
| **Vector store** | ChromaDB (persistent, on-disk) | Embedded — no server, no ops. Pinecone/Weaviate are overkill for a prototype with ~2,200 chunks. |
| **NLI** | `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` | Strong on entailment with low VRAM. The guardrail's per-claim verification is the single most important component for the zero-hallucination guarantee. |
| **Frontend** | Vanilla HTML / CSS / JS | No build step, no framework lock-in, no dependency tree. The UI is small enough to live in two files. |
| **Sources** | PubMed (NCBI E-utilities) + Europe PMC (REST API) + curated WHO / NICE / ICMR / Cochrane guidelines | Free, authoritative, complementary. PubMed has reach; Europe PMC has open-access full text; curated guidelines provide the Tier 1 backbone. |

---

## Key design decisions

A few of the more defensible choices, in case judges want to pull on threads.

**Why retrieval-augmented generation, not fine-tuning a medical LLM?** Fine-tuning bakes knowledge into model weights — it can't be audited, can't be updated without re-training, and can't show its sources. RAG keeps every claim traceable to a real document. For clinical use, traceability is the whole point.

**Why an NLI guardrail and not just a stronger prompt?** Prompts are best-effort; guardrails are checks. A grounded prompt makes hallucination *less likely*, but it cannot make it *impossible*. The NLI layer takes the LLM's output as input and asks a different model — one that was trained on entailment, not generation — whether each claim is actually supported. Two independent checks beats one strong one.

**Why three abstention layers instead of one good one?** Each layer catches a different failure mode. The retrieval score floor catches "no relevant evidence exists in the corpus" — cheap, fires before the LLM. The LLM self-abstention catches "the model knows it's bluffing" — free, fires inside the LLM call. The NLI guardrail catches "the model thinks it's grounded but isn't" — expensive (~2–3s of NLI inference), but it's the only layer that can catch confident-and-wrong. Stacking lets each layer do what it's good at and skip what the previous layer already handled.

**Why in-prompt conflict detection instead of pairwise NLI between sources?** Pairwise NLI would scale O(n²) in retrieved chunks and produce too many false positives (two papers can use different terminology without genuinely conflicting). The LLM is already reading every chunk; asking it to also flag disagreements adds essentially zero latency and is far more semantically aware. The auditable artifact is the structured `conflicts` JSON — a downstream check could still be added in production.

**Why tier-weighted re-ranking and not strict tier filtering?** Strict filtering ("only show Tier 1 results") creates blind spots when no Tier 1 source has covered a question. Soft re-ranking preserves coverage — a Tier 3 chunk that strongly matches the query still beats a Tier 1 chunk that loosely matches. The doctor sees the tier badge and decides how much to weight each citation.

For deeper "why this, not that" reasoning across every component, see [`MedQA_Architecture.pdf`](docs/MedQA_Architecture.pdf).

---

## Setup & run

```bash
# 1. Clone and create venv
git clone <repo-url> medqa
cd medqa
python3.12 -m venv .venv
source .venv/bin/activate

# 2. Install
pip install -r requirements.txt

# 3. Configure
cp .env.example .env
# Add your OPENAI_API_KEY and NCBI_EMAIL to .env

# 4. Build the index (one-time, ~5–10 min)
python -m app.ingestion.run_ingest

# 5. Start the server
uvicorn app.main:app --reload --port 8000

# 6. Open the UI
# http://localhost:8000/ui
```

First-run notes: ingestion downloads ~2,200 chunks from PubMed and Europe PMC, then embeds them locally. The BGE-small model (~130MB) and DeBERTa NLI model (~440MB) will download on first use.

---

## Project structure

```
medqa/
├── app/
│   ├── main.py                 # FastAPI app, lifespan model warmup
│   ├── api/
│   │   ├── answer.py           # POST /api/answer — the main endpoint
│   │   ├── retrieve.py         # POST /api/retrieve — diagnostic
│   │   └── stats.py            # GET  /api/stats    — index health
│   ├── ingestion/
│   │   ├── pubmed.py           # NCBI E-utilities adapter
│   │   ├── europepmc.py        # Europe PMC REST adapter
│   │   ├── guidelines.py       # Curated WHO/NICE/ICMR loader
│   │   ├── schema.py           # Article + Chunk dataclasses
│   │   ├── chunker.py          # Sentence-aware chunker
│   │   ├── embedder.py         # BGE-small wrapper
│   │   └── run_ingest.py       # Entry point
│   ├── retrieval/
│   │   ├── store.py            # ChromaDB client
│   │   └── rerank.py           # Tier-weighted re-ranking
│   ├── synthesis/
│   │   ├── prompts.py          # SYSTEM_PROMPT_V2, grounded format
│   │   └── llm.py              # OpenAI client, JSON parsing
│   ├── guardrail/
│   │   ├── nli.py              # DeBERTa entailment
│   │   ├── verify.py           # Per-claim verification
│   │   └── audit.py            # Uncited-claim auditor
│   └── core/
│       ├── config.py           # Pydantic settings
│       └── logging.py          # Structured logging
├── frontend/
│   ├── index.html              # UI shell
│   ├── app.js                  # Query, render, citations, conflicts
│   └── styles.css              # Dark theme, tier badges
├── data/
│   ├── curated_guidelines.json # Tier 1 hand-curated entries
│   └── seed_queries.json       # Topics to seed ingestion
├── docs/
│   ├── MedQA_Architecture.pdf  # 70-page deep-dive
│   └── screenshots/            # Images shown above
├── .chroma/                    # Persistent vector index (gitignored)
├── requirements.txt
└── README.md
```

---

## Limitations & what we'd do in production

The prototype is honest about what it doesn't do yet. The full discussion is in the architecture document; the headlines:

- **No formal evaluation harness.** We don't have a labeled benchmark of clinical questions with gold answers. We have manual sanity checks and an edge-case test plan, but no quantitative claims about accuracy. Production would require a held-out evaluation set built in collaboration with clinicians.
- **Curated guidelines are summaries, not full documents.** The 22 Tier 1 entries are hand-written summaries of actual published positions, not parsed PDFs. Production would ingest the source PDFs directly with structured extraction (date, authority, exact recommendation language).
- **Corpus is small (~2,200 chunks).** Enough for the demo's clinical domains; not enough for production. Scaling to PubMed's full ~37M abstracts requires a different vector store strategy (Qdrant with quantization, or a managed service).
- **No user accounts, no audit log, no PHI handling.** The prototype assumes single-user local deployment. Production would need authentication, per-query audit logs (what was retrieved, what the LLM said, what the guardrail decided), and a hard policy on never accepting PHI in queries.
- **Latency is 8–14 seconds end-to-end.** The NLI guardrail dominates. Production targets would be in the 3–5 second range — achievable via batched NLI inference, async retrieval, and possibly a faster entailment model.
- **Conflict detection has no second opinion.** It depends entirely on the LLM noticing the disagreement. A pairwise NLI step over the retrieved chunks (rejected for the prototype on latency grounds) is the obvious production addition.

The system is designed so that the doctor — not the system — is the safety-critical layer. We surface citations, tiers, conflicts, and abstentions so the doctor can decide how much to trust each answer. Production would lean even harder into that framing.

---

## Roadmap

In rough priority order: real PDF ingestion for guidelines · formal eval harness with clinical SMEs · pairwise-NLI second opinion on conflicts · scaled retrieval (Qdrant + quantized embeddings) · per-query audit logging · authentication and rate-limiting · faster guardrail (batched inference, distilled NLI) · multi-language support starting with Indian regional languages.

---

## Author

Built as a hackathon prototype to explore whether LLM-based clinical Q&A can be made trustworthy enough for real use. Companion document: [`MedQA_Architecture.pdf`](docs/MedQA_Architecture.pdf) (70 pages, technical deep-dive).