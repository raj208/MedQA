# MedQA — Complete Architecture Document (Part 1)
## Evidence-Based Medical Q&A System

> **Purpose**: This document explains every architectural decision, trade-off, and implementation detail so you can walk an interviewer through the entire system from scratch.

---

## 1. Executive Summary

MedQA is a **Retrieval-Augmented Generation (RAG)** system that answers clinical questions by:
1. **Ingesting** medical literature from PubMed, Europe PMC, and hand-curated clinical guidelines
2. **Chunking** articles into semantically meaningful pieces and storing them in a vector database
3. **Retrieving** the most relevant chunks for a user's question using semantic similarity
4. **Synthesizing** a grounded, cited answer using GPT-4o-mini
5. **Verifying** every claim in the answer using a local NLI (Natural Language Inference) model
6. **Presenting** the result with citations, conflict detection, follow-ups, and full transparency

The system is designed for **clinicians** (busy doctors) and prioritizes **safety over completeness** — it will refuse to answer rather than risk hallucination.

---

## 2. The Problem Statement

### Why does this exist?

Doctors face an information overload problem:
- **5,000+ new articles** published on PubMed daily
- A typical clinical question takes **15–30 minutes** to research manually
- Existing tools (UpToDate, DynaMed) are expensive and not always accessible in resource-limited settings
- Generic LLMs (ChatGPT, Gemini) **hallucinate** medical facts — dangerous in clinical contexts

### What MedQA solves:
- **Speed**: Answer a clinical question in < 30 seconds (vs. 15+ minutes manual research)
- **Grounding**: Every claim is backed by a citation from real medical literature
- **Safety**: Multiple guardrails ensure the system abstains rather than hallucinate
- **Transparency**: The doctor sees exactly which sources the answer came from, including source quality tiers and conflicts between sources

---

## 3. Why RAG? (The Core Architectural Decision)

### Interview Question: "Why not just fine-tune an LLM on medical data?"

| Approach | Pros | Cons |
|---|---|---|
| **Fine-tuning** | Fast inference, no retrieval needed | Expensive ($10K+), knowledge frozen at training time, still hallucinates, can't cite sources, needs retraining for new evidence |
| **RAG (our choice)** | Citations are traceable, knowledge is always fresh (re-ingest anytime), cheaper (uses a base LLM), can audit every answer against its source | Retrieval adds latency, answer quality depends on retrieval quality, more moving parts |
| **Prompt stuffing** | Simple to implement | Context window limits, can't scale to thousands of documents, expensive per query |

### Why RAG wins for medical Q&A:
1. **Citability** — Doctors won't trust an answer they can't verify. RAG naturally produces traceable citations.
2. **Freshness** — Medical guidelines change (e.g., WHO updated TB treatment in 2022). RAG lets us re-ingest without retraining.
3. **Auditability** — We can run NLI verification on every claim because we know exactly which passage it came from.
4. **Cost** — Fine-tuning GPT-4 costs thousands. RAG with GPT-4o-mini costs pennies per query.

---

## 4. Technology Stack — Why Each Choice

### 4.1 Backend: FastAPI (Python)

**Why FastAPI over Flask/Django?**
- **Async support** — Our ingestion pipeline uses `httpx.AsyncClient` for concurrent API calls to PubMed/EuropePMC. FastAPI is async-native.
- **Automatic validation** — Pydantic models (which FastAPI uses natively) validate every request/response. If a doctor sends a query shorter than 3 chars, FastAPI rejects it before our code runs.
- **Auto-generated docs** — FastAPI generates Swagger UI at `/docs`, useful for debugging and demonstrating the API.
- **Type safety** — Python type hints + Pydantic catch bugs at development time, not in production.

**Why not Django?** Overkill — we don't need an ORM, admin panel, or template engine. This is a pure API service.

### 4.2 Vector Database: ChromaDB

**Why ChromaDB over Pinecone/Weaviate/Milvus?**
- **Embedded** — Runs in-process, no separate server to manage. Perfect for a prototype/interview demo.
- **Persistent** — Data survives server restarts (stored in `.chroma/` directory).
- **Zero config** — No Docker, no cloud account, no API keys needed.
- **Good enough** — For our scale (~1000 articles, ~3000 chunks), ChromaDB's HNSW index is more than adequate.

**Trade-off acknowledged**: For production with millions of documents, we'd migrate to Pinecone or Weaviate for better scalability and managed infrastructure.

**Why cosine similarity?** Our embedding model (BGE) produces normalized vectors. For normalized vectors, cosine similarity = dot product. Cosine is the standard metric for sentence embeddings because it measures directional similarity regardless of magnitude.

### 4.3 Embedding Model: BAAI/bge-small-en-v1.5

**Why this specific model?**
- **Size**: 33M parameters, ~130MB — loads in seconds, runs on CPU
- **Quality**: Ranked #1 on MTEB leaderboard for its size class when we chose it
- **Dimension**: 384-dim vectors — compact storage, fast similarity search
- **Normalization**: Produces pre-normalized embeddings, so cosine distance = 1 - dot product

**Why not OpenAI's text-embedding-3-small?**
- **Cost**: Every query and every chunk would need an API call ($0.02/1M tokens). With local embeddings, cost is zero after initial download.
- **Latency**: Local inference is ~5ms vs. ~200ms for an API call.
- **Privacy**: Medical queries never leave the machine.
- **Offline capability**: Works without internet after model download.

### 4.4 LLM: GPT-4o-mini

**Why GPT-4o-mini over GPT-4/Claude/Llama?**
- **Cost**: ~$0.15 per 1M input tokens vs. $5 for GPT-4. At scale, this is 30x cheaper.
- **Speed**: ~2-5 second response time vs. 10-30 seconds for full GPT-4.
- **Quality**: For our constrained task (synthesize from provided passages), GPT-4o-mini performs comparably to GPT-4. The prompt is highly structured and the model just needs to follow rules, not reason deeply.
- **JSON mode**: Supports `response_format={"type": "json_object"}` natively, critical for our structured output.

**Why `temperature=0.0`?** Medical answers must be deterministic. The same question with the same evidence should produce the same answer. Temperature=0 eliminates randomness.

**Why `max_tokens=600`?** Doctors don't want walls of text. 4-8 sentences ≈ 200-400 tokens. We set 600 as the cap with +200 headroom for the JSON wrapper (conflicts array, cited_indices).

### 4.5 NLI Model: DeBERTa-v3-base-mnli-fever-anli

**Why a dedicated NLI model instead of asking GPT-4 to verify?**
- **Independence**: Using the same LLM to generate AND verify creates a circular dependency. An independent model provides genuine verification.
- **Speed**: Local NLI inference is ~20ms per claim. GPT-4 verification would add another 2-5 second API call.
- **Cost**: Zero per-query cost after model download.
- **Determinism**: Same input always produces the same score. No temperature randomness.

**Why DeBERTa specifically?** It's trained on three NLI datasets (MNLI, FEVER, ANLI), giving it robust performance on varied claim types. It understands medical text well enough for our threshold-based approach.

### 4.6 Frontend: Vanilla HTML/CSS/JS

**Why no React/Vue/Next.js?**
- **Zero build step** — The frontend is served as static files. No npm, no webpack, no node_modules.
- **Instant loading** — Three files total: `index.html` (8KB), `styles.css` (22KB), `app.js` (16KB). Loads in < 100ms.
- **Interview-friendly** — An interviewer can read the entire frontend in 10 minutes. No framework abstractions to explain.
- **Deployment simplicity** — FastAPI serves the frontend via `StaticFiles`. One process, one port.

---

## 5. Project Structure — Why This Layout

```
new-med-assist/
├── app/                        # All backend Python code
│   ├── main.py                 # FastAPI entrypoint, lifespan, middleware
│   ├── core/                   # Cross-cutting concerns
│   │   ├── config.py           # Centralized settings (Pydantic BaseSettings)
│   │   └── logging_config.py   # Structured logging setup
│   ├── api/                    # HTTP layer (thin controllers)
│   │   ├── schemas.py          # Request/response Pydantic models
│   │   ├── answer.py           # POST /api/answer — the main pipeline
│   │   ├── retrieve.py         # POST /api/retrieve — raw retrieval
│   │   └── clarify.py          # POST /api/clarify — query clarification
│   ├── ingestion/              # Data acquisition layer
│   │   ├── schema.py           # Article model + tier definitions
│   │   ├── pubmed.py           # PubMed E-utilities fetcher
│   │   ├── europepmc.py        # Europe PMC REST API fetcher
│   │   ├── curated.py          # Local JSON guideline loader
│   │   └── run.py              # Orchestrator — fetches all, deduplicates, saves
│   ├── retrieval/              # Vector search layer
│   │   ├── schema.py           # Chunk model
│   │   ├── chunker.py          # Sentence-aware text splitting
│   │   ├── vectorstore.py      # ChromaDB wrapper (embed, upsert, query)
│   │   ├── load.py             # Batch loader — reads JSONs, chunks, embeds
│   │   └── test_query.py       # CLI testing utility
│   ├── synthesis/              # LLM interaction layer
│   │   ├── prompts.py          # System prompts (V1 legacy + V2 current)
│   │   ├── synthesizer.py      # Core LLM call + conflict detection
│   │   ├── clarifier.py        # Query ambiguity detection
│   │   ├── followups.py        # Follow-up question generation
│   │   └── reformulator.py     # Alternative phrasing on abstention
│   └── guardrail/              # Safety verification layer
│       ├── claims.py           # Sentence splitting + claim extraction
│       ├── nli.py              # NLI model wrapper
│       └── verifier.py         # End-to-end guardrail orchestrator
├── data/
│   ├── raw/                    # Individual article JSONs from ingestion
│   ├── processed/              # (Reserved for future pre-processing)
│   └── curated_guidelines.json # Hand-curated Tier-1 guidelines
├── frontend/
│   ├── index.html              # Single-page UI
│   ├── styles.css              # Full design system
│   └── app.js                  # Client-side logic
├── .chroma/                    # ChromaDB persistent storage
├── .env                        # Secrets (OPENAI_API_KEY)
└── requirements.txt            # Python dependencies
```

### Design Principle: Separation of Concerns

Each directory is a **bounded context** with a single responsibility:
- `ingestion/` knows HOW to fetch data but not WHERE to store it
- `retrieval/` knows HOW to search but not WHAT to do with results
- `synthesis/` knows HOW to generate answers but not HOW to verify them
- `guardrail/` knows HOW to verify but not HOW to generate

This means you can swap any layer independently. Want to use Pinecone instead of ChromaDB? Change only `vectorstore.py`. Want Claude instead of GPT-4? Change only `synthesizer.py`.

---

## 6. Data Ingestion Pipeline — Deep Dive

### 6.1 The Three-Source Strategy

**Interview Question: "Why three sources instead of just PubMed?"**

| Source | Type | Why it's included |
|---|---|---|
| **PubMed** (NCBI E-utilities) | Research articles | Largest biomedical database. 36M+ articles. Gold standard for medical literature search. |
| **Europe PMC** | Research articles | Complementary to PubMed. Includes open-access full texts, European clinical trials, and articles PubMed might miss. Single JSON API (simpler than PubMed's XML). |
| **Curated Guidelines** (local JSON) | Clinical guidelines | WHO, NICE, ICMR, IMA guidelines are the HIGHEST authority in medicine. PubMed doesn't index guideline documents well. We curate these manually as Tier-1 sources. |

**Why not just PubMed?** PubMed has gaps:
- Clinical guidelines (WHO, NICE) are often published as standalone PDFs, not indexed with good abstracts in PubMed
- Europe PMC catches European clinical trial literature that PubMed sometimes delays indexing
- Having multiple sources improves **source diversity** — doctors trust answers backed by independent sources

### 6.2 PubMed Fetcher — Two-Stage Flow

```
User query → esearch (get PMIDs) → efetch (get XML) → parse XML → Article objects
```

**Why two stages?** PubMed's API requires it:
1. `esearch` — Takes a text query, returns a list of PubMed IDs (PMIDs). We sort by `relevance` not `recency` because we want the *best* evidence, not the newest.
2. `efetch` — Takes PMIDs, returns full XML with title, abstract, authors, journal, etc.

**Key implementation decisions:**

- **`@retry(stop=stop_after_attempt(3), wait=wait_exponential)`** — PubMed's API is rate-limited and occasionally times out. Exponential backoff (1s, 2s, 4s) is the standard pattern for flaky external APIs.
- **Skip articles without abstracts** — An article without an abstract is useless for RAG. We can't embed or synthesize from just a title.
- **Async with httpx** — We fetch articles for 40+ seed queries sequentially (with 1-second pauses to be polite to the API), but each individual fetch is async to handle timeouts gracefully.

### 6.3 Europe PMC Fetcher — Single-Stage JSON

```
User query → REST search (JSON) → parse → Article objects
```

**Why is this simpler than PubMed?** Europe PMC has a modern REST API that returns JSON directly. No two-stage flow, no XML parsing. One request = full results with abstracts.

**URL construction logic:**
```
PMC ID available → europepmc.org/article/PMC/{pmcid}    (preferred — full text)
DOI available    → doi.org/{doi}                          (universal resolver)
PMID available   → pubmed.ncbi.nlm.nih.gov/{pmid}/       (fallback to PubMed)
Nothing          → europepmc.org/article/MED/{source_id}  (last resort)
```
This priority order ensures doctors get the most useful link — full-text over abstract-only.

### 6.4 Curated Guidelines — The Tier-1 Anchor

**Interview Question: "Why not just fetch guidelines from an API?"**

Guidelines from WHO, NICE, ICMR, and IMA are published as PDFs and web pages, not through APIs. In production, you'd build a PDF parsing pipeline. For this prototype, we **pre-curate** the key guidelines as a JSON file (`data/curated_guidelines.json`).

This is a **deliberate simplification**, not a shortcut. The schema and downstream code are identical — if we add PDF parsing later, the `Article` objects it produces flow through the same pipeline unchanged.

**Why 20 curated entries?** They cover the most common clinical topics (hypertension, diabetes, pneumonia, depression, TB, pregnancy, etc.) and provide Tier-1 authority that PubMed articles can't match.

### 6.5 Source Tiering System

```python
Tier 1 = Clinical Guideline   (WHO, NICE, ICMR, IMA)     → HIGHEST AUTHORITY
Tier 2 = Systematic Review    (Cochrane, meta-analyses)
Tier 3 = Research Article      (peer-reviewed studies)      → DEFAULT
Tier 4 = Other                 (case reports, editorials)   → LOWEST
```

**Interview Question: "Why a tiering system?"**

In evidence-based medicine, not all sources are equal. The **evidence pyramid** is a foundational concept:
- A WHO guideline synthesizes hundreds of studies → more reliable than any single study
- A Cochrane systematic review pools data from multiple RCTs → more reliable than one RCT
- A single case report is interesting but shouldn't drive treatment decisions

**How tiers are assigned:**
- Curated guidelines → Tier 1 (manually tagged)
- PubMed/EuropePMC articles → Tier 2 if the journal is "Cochrane Database" or keywords contain "systematic review" / "meta-analysis"
- Everything else → Tier 3 (default)

**How tiers are USED** (this is the key part):
1. **Retrieval re-ranking** — Tier-1 sources get a 15% similarity boost, Tier-2 gets 8%, Tier-4 gets an 8% penalty
2. **Synthesis priority** — The LLM prompt explicitly says "prioritize higher-tier sources" and "when sources disagree, lead with the highest-tier source"
3. **UI badges** — Citations show colored badges ("Clinical Guideline", "Systematic Review", etc.)

### 6.6 Deduplication Strategy

**Problem**: PubMed and Europe PMC both index the same articles. Without deduplication, we'd embed duplicate passages and waste vector DB space.

**Solution** — Three-tier dedup key priority:
```
1. DOI (Digital Object Identifier) — globally unique, most reliable
2. (source, source_id) — same PMID from different fetchers
3. Normalized title — last resort when DOI is missing
```

**Why this order?** DOI is the gold standard for academic dedup. But ~20% of PubMed articles lack DOIs (especially older ones). Falling back to source_id catches most, and title catches the rest.

**Why prefer first occurrence?** PubMed runs first in `fetch_all()`. PubMed's metadata (authors, journal, dates) is typically more complete than Europe PMC's, so we keep PubMed's version when there's a duplicate.

### 6.7 Seed Queries — Why 40+ Topics

```python
SEED_QUERIES = [
    "common cold treatment adult",
    "type 2 diabetes management guidelines",
    "hypertension first line treatment",
    # ... 40+ queries covering 10+ clinical domains
]
```

**Interview Question: "Why not just ingest all of PubMed?"**

1. **Scale** — PubMed has 36M+ articles. Embedding all of them would take days and require enterprise infrastructure.
2. **Relevance** — Most PubMed articles are irrelevant to primary care (e.g., mouse studies, rare genetic disorders). Seed queries focus on **common clinical presentations** that a GP would actually ask about.
3. **Cost** — Each seed query × 2 sources × 10 articles = ~800 articles. That's ~3000 chunks — manageable for a prototype.

**The domains were chosen deliberately** to cover the most common reasons patients visit a GP: respiratory, cardiovascular, GI, OB/GYN, pediatrics, infectious disease, mental health, pain, and dermatology.
