# MedQA — Complete Architecture Document (Part 3)
## UX, Frontend, Configuration, Performance & Interview Prep

---

## 11. UX Intelligence Features

### 11.1 Follow-Up Questions (Post-Answer)

**When**: After a successful answer is returned.
**Why**: Doctors' questions are iterative. After learning about first-line treatment, they naturally want to ask about drug interactions, special populations, or monitoring.

```python
temperature=0.3  # mild variety so follow-ups don't all sound the same
max_tokens=250
```

**Why temperature=0.3?** (Not 0.0 like synthesis)
Follow-ups benefit from mild creativity. Three identical-sounding follow-ups are useless. 0.3 adds enough variety to suggest genuinely different angles (drug interactions, special populations, duration, alternatives) without going off-topic.

**Failure handling**: Follow-ups are **best-effort**. If the LLM call fails, we return an empty list. The answer is still complete — follow-ups are a nice-to-have.

### 11.2 Query Reformulation (On Abstention)

**When**: The system abstains (couldn't answer).
**Why**: When we can't answer, we shouldn't just say "sorry." We should help the doctor try again with better phrasing.

**The reformulator is biased toward clinical terminology:**
```
"hyperemesis gravidarum" retrieves better than "vomiting in pregnancy"
```

**Key rule in the prompt:**
```
"NOT add clinical details the user didn't mention (don't assume severity, age, comorbidities)"
```
This prevents the reformulator from accidentally narrowing the question.

### 11.3 The Clarify → Answer → Follow-up Flow

```
User submits query
  ↓
/api/clarify → "Is this ambiguous?"
  ├── No → proceed to /api/answer
  └── Yes → show clarification UI
              ├── User picks an option → merge into query → /api/answer
              └── User clicks "Skip" → /api/answer with original query
                    ↓
              Answer returned
                ├── Abstained → show reformulations
                └── Success → show answer + citations + follow-ups
                                    ↓
                              User clicks follow-up → auto-submits as new query
```

This creates a **conversational exploration** experience, even though there's no chat history or memory.

---

## 12. Frontend Architecture

### 12.1 State Machine Approach

The UI has exactly 4 mutually exclusive states:
```
IDLE → LOADING → CLARIFY → RESULT (or ERROR)
```

```javascript
function showOnly(el) {
  loadingEl.classList.add("hidden");
  errorEl.classList.add("hidden");
  resultEl.classList.add("hidden");
  clarifyEl.classList.add("hidden");
  if (el) el.classList.remove("hidden");
}
```

**Why hide-all-then-show-one?** Prevents state leakage. You never see loading + result simultaneously. Simple and bulletproof.

### 12.2 Network Layer with Timeout

```javascript
const REQUEST_TIMEOUT_MS = 60_000;  // 60 seconds
const controller = new AbortController();
const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
```

**Why AbortController?** The standard `fetch()` API has no built-in timeout. We use AbortController to cancel requests that take too long. 60 seconds is generous — well under any clinical SLA but short enough to prevent infinite hangs.

**Error classification:**
```javascript
if (err.name === "AbortError") → "Request timed out"
if (err instanceof TypeError) → "Network error (server down?)"
else → re-throw with server's error message
```

### 12.3 XSS Prevention

```javascript
const escaped = answer
  .replace(/&/g, "&amp;")
  .replace(/</g, "&lt;")
  .replace(/>/g, "&gt;");
```

**Why manual escaping?** We use `innerHTML` to render citation links (`<a>` tags). Without escaping, a malicious passage could inject HTML/JS into the answer. We escape first, then replace `[N]` patterns with safe `<a>` elements.

### 12.4 Loading UX

```javascript
const LOADING_MESSAGES = [
  "Searching trusted sources…",
  "Reading the most relevant articles…",
  "Synthesizing an evidence-based answer…",
  "Verifying every citation…",
];
```

**Why cycling messages?** A static "Loading..." for 10+ seconds feels broken. Cycling messages with fade transitions tell the user what's happening and build trust (the system IS doing work — searching, reading, verifying).

---

## 13. Configuration Design

### 13.1 Pydantic BaseSettings

```python
class Settings(BaseSettings):
    openai_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    
    class Config:
        env_file = ".env"
        extra = "ignore"
```

**Why Pydantic BaseSettings over `os.environ`?**
- **Type safety**: `chunk_size_tokens: int = 350` — Pydantic converts the env var string to int and validates it
- **Defaults**: Every setting has a sensible default. The app runs with just an `.env` containing OPENAI_API_KEY.
- **Documentation**: The class IS the documentation. Every setting, its type, and its default are in one place.
- **`extra = "ignore"`**: Unknown env vars don't crash the app.

### 13.2 Key Thresholds — All Tunable

| Setting | Value | Why |
|---|---|---|
| `chunk_size_tokens` | 350 | Balance between context and precision |
| `chunk_overlap_tokens` | 50 | ~14% overlap preserves cross-boundary context |
| `synthesis_top_k` | 6 | Enough evidence without noise |
| `abstain_score_floor` | 0.55 | Below this, retrieval is hopeless |
| `nli_entailment_threshold` | 0.50 | NLI scores above this = "supported" |
| `max_unsupported_fraction` | 0.40 | > 40% unsupported claims = abstain |
| `llm_temperature` | 0.0 | Deterministic medical answers |
| `llm_max_tokens` | 600 | Concise answers for busy doctors |

---

## 14. API Schema Design

### 14.1 Separate API and Internal Schemas

```python
# API layer: app/api/schemas.py
class AnswerResponse(BaseModel): ...

# Internal layer: app/ingestion/schema.py  
class Article(BaseModel): ...

# Internal layer: app/retrieval/schema.py
class Chunk(BaseModel): ...
```

**Interview Question: "Why not reuse the same models?"**

The API surface should evolve independently of internal representation. If we change how chunks are stored internally, the API contract with the frontend shouldn't break. This is the **anti-corruption layer** pattern from Domain-Driven Design.

### 14.2 Latency Transparency

```python
class AnswerResponse(BaseModel):
    retrieval_latency_ms: int
    synthesis_latency_ms: int
    guardrail_latency_ms: int
    total_latency_ms: int
    followups_latency_ms: int
    reformulations_latency_ms: int
```

**Why expose all latencies?** Two reasons:
1. **Debugging** — If a request takes 30 seconds, you can see it's 25 seconds in synthesis (LLM slow) vs. 25 seconds in retrieval (embedding model issue).
2. **Trust** — The diagnostics panel shows the doctor exactly what happened and how long each step took.

---

## 15. The Complete Request Lifecycle

```
┌─ Doctor types: "first-line treatment for type 2 diabetes"
│
├─ Frontend: POST /api/clarify {"query": "..."}
│   └─ Clarifier LLM call (~500ms)
│   └─ Response: {"needs_clarification": false}
│
├─ Frontend: POST /api/answer {"query": "...", "top_k": 6}
│   │
│   ├─ Stage 1: RETRIEVE (~200ms)
│   │   ├─ Embed query with BGE (~5ms)
│   │   ├─ ChromaDB query (fetch 18 candidates) (~10ms)
│   │   ├─ Tier-weighted re-ranking
│   │   └─ Return top 6 chunks
│   │
│   ├─ Stage 2: PRE-LLM CHECK (~0ms)
│   │   └─ top_score=0.82 > 0.55 → proceed
│   │
│   ├─ Stage 3: SYNTHESIZE (~3000ms)
│   │   ├─ Build prompt with tier-tagged passages
│   │   ├─ GPT-4o-mini call (JSON mode)
│   │   ├─ Parse JSON → answer + cited_indices + conflicts
│   │   ├─ Regex citation extraction
│   │   └─ Conflict normalization
│   │
│   ├─ Stage 4: NLI GUARDRAIL (~500ms)
│   │   ├─ Split answer into sentences
│   │   ├─ Extract claims (sentences with [N])
│   │   ├─ For each claim, NLI against cited chunks
│   │   ├─ Flag uncited clinical sentences
│   │   └─ Verdict: pass (unsupported_fraction=0.0)
│   │
│   ├─ Stage 5: BUILD RESPONSE (~800ms)
│   │   ├─ Generate follow-up questions (LLM call)
│   │   ├─ Build Citation objects with tier badges
│   │   └─ Assemble AnswerResponse
│   │
│   └─ Total: ~4500ms
│
└─ Frontend renders: answer + citations + conflicts + follow-ups + diagnostics
```

---

## 16. Server Startup — Lifespan Events

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    _get_model()          # Load BGE embedding model (~500MB, ~5s)
    nli_warmup()          # Load DeBERTa NLI model (~440MB, ~5s)
    stats = collection_stats()  # Verify ChromaDB is accessible
    yield                 # Server is now ready
```

**Why warm up at startup?**
Without warmup, the first request would trigger model downloads and loading — adding 10+ seconds to the first query. Warming up during startup means the first query is as fast as every subsequent one.

**The warmup NLI inference:**
```python
entailment_score("The sky is blue.", "The sky has a color.")
```
This isn't just loading the model — it runs one inference to ensure the tokenizer and model are fully cached in memory.

---

## 17. Security Considerations

### 17.1 CORS Configuration

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],         # Permissive for prototype
    allow_credentials=False,     # No cookies/auth tokens
    allow_methods=["GET", "POST"],
)
```

**Why `allow_origins=["*"]`?** This is a prototype. For production, restrict to the actual frontend domain.

**Why `allow_credentials=False`?** There's no authentication system. Setting this to True with `*` origins would be a security vulnerability.

### 17.2 API Key Management

```python
# .env file — never committed to git
OPENAI_API_KEY=sk-proj-...
```

The `.gitignore` ensures `.env` never enters version control. Pydantic loads it automatically.

### 17.3 Input Validation

```python
query: str = Field(..., min_length=3, max_length=500)
top_k: int = Field(default=6, ge=1, le=10)
```

Pydantic validates every field. A query of 2 characters or a top_k of 100 is rejected with a clear 422 error before any processing begins.

---

## 18. Known Limitations & Production Roadmap

### Current Limitations

| Limitation | Why it exists | Production fix |
|---|---|---|
| Curated guidelines are hand-written JSON | No PDF parsing pipeline yet | Build PDF parser for WHO/NICE/ICMR documents |
| Single-user, no auth | Prototype scope | Add OAuth2 + rate limiting |
| No conversation memory | Each query is independent | Add session management with context window |
| English only | BGE model is English-only | Use multilingual embedding model |
| CPU inference for NLI | No GPU requirement for prototype | Deploy with GPU for faster NLI |
| ChromaDB (embedded) | Single-node, not distributed | Migrate to Pinecone/Weaviate |
| No caching | Every query re-embeds and re-queries | Add Redis cache for common queries |
| Synchronous LLM calls | Follow-ups run after guardrail, not in parallel | Use asyncio.gather for parallel LLM calls |

---

## 19. Interview Q&A — Anticipated Questions

### Architecture Questions

**Q: "How do you handle LLM hallucinations?"**
A: Three layers: (1) RAG constrains the LLM to cited passages only, (2) the LLM prompt has strict grounding rules, (3) post-hoc NLI verification checks every claim against its source. If > 40% of claims fail verification, we abstain entirely.

**Q: "What happens if PubMed is down?"**
A: The ingestion pipeline catches exceptions per-source and continues with remaining sources. The curated guidelines are local (no network dependency). At query time, we only hit the local vector DB — no external dependency.

**Q: "How would you scale this to millions of documents?"**
A: Replace ChromaDB with Pinecone (managed, distributed), add Redis caching for frequent queries, use GPU inference for embedding/NLI, and batch-process ingestion with Celery workers.

**Q: "Why not use LangChain?"**
A: LangChain adds abstraction without value for our use case. Our pipeline is linear (retrieve → synthesize → verify), not a complex agent graph. Writing it directly gives us full control over error handling, latency measurement, and prompt engineering — all critical for a medical system.

### Design Decision Questions

**Q: "Why temperature=0?"**
A: Medical answers must be deterministic. Same question + same evidence = same answer. Temperature > 0 introduces randomness — a doctor might get different drug recommendations on different queries. That's unacceptable.

**Q: "Why not use GPT-4 for higher quality?"**
A: For our constrained task (synthesize from provided passages), GPT-4o-mini performs comparably. The prompt is highly structured — the model follows rules, it doesn't need to reason deeply. And it's 30x cheaper, which matters at scale.

**Q: "Why a separate NLI model instead of asking GPT-4 to verify?"**
A: Using the same model to generate AND verify creates a circular dependency — the model is biased toward agreeing with itself. An independent model (DeBERTa, trained on NLI datasets) provides genuine third-party verification.

**Q: "Why do you show conflicts to the doctor?"**
A: Transparency builds trust. In medicine, legitimate disagreements exist (e.g., WHO vs. NICE on HRT). Hiding them would be dishonest. Showing them with resolution context ("Led with WHO, Tier 1") lets the doctor make an informed decision.

### Data Questions

**Q: "How do you ensure data freshness?"**
A: Re-run `python -m app.ingestion.run` to re-fetch from PubMed/EuropePMC. New articles are deduplicated and added. The `--reset` flag in the loader wipes and rebuilds from scratch. Guidelines are updated manually in the JSON file.

**Q: "What if the same information appears in multiple chunks?"**
A: By design, overlap creates some redundancy. But deduplication at the article level prevents the same article from being ingested twice. At retrieval time, the top-6 chunks might include 2-3 from the same article — this is actually beneficial, as it gives the LLM more context from the best source.

---

## 20. Architecture Diagram

```
┌────────────────────────────────────────────────────────────┐
│                        FRONTEND                            │
│  ┌──────────┐  ┌──────────┐  ┌────────────┐  ┌─────────┐ │
│  │  Query    │  │ Clarify  │  │   Answer   │  │  Diag   │ │
│  │  Form     │→ │   UI     │→ │  + Cites   │  │  Panel  │ │
│  └──────────┘  └──────────┘  │ + Conflicts │  └─────────┘ │
│                              │ + Follow-ups│               │
│                              └────────────┘               │
└───────────────────────┬────────────────────────────────────┘
                        │ HTTP (JSON)
┌───────────────────────▼────────────────────────────────────┐
│                      FastAPI                               │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐                │
│  │/api/      │  │/api/     │  │/api/     │                │
│  │clarify    │  │answer    │  │retrieve  │                │
│  └─────┬────┘  └─────┬────┘  └─────┬────┘                │
│        │             │             │                       │
│  ┌─────▼────┐  ┌─────▼────────────▼────┐                 │
│  │Clarifier │  │   ANSWER PIPELINE      │                 │
│  │(LLM)     │  │                        │                 │
│  └──────────┘  │  1. Retrieve (ChromaDB)│                 │
│                │  2. Pre-LLM Abstain    │                 │
│                │  3. Synthesize (GPT-4) │                 │
│                │  4. NLI Guardrail      │                 │
│                │  5. Follow-ups (LLM)   │                 │
│                └────────────────────────┘                 │
└───────────────────────┬────────────────────────────────────┘
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
  ┌──────────┐   ┌──────────┐   ┌──────────┐
  │ ChromaDB │   │  OpenAI  │   │ DeBERTa  │
  │ (local)  │   │  API     │   │ NLI      │
  │          │   │ (GPT-4o  │   │ (local)  │
  │ BGE      │   │  -mini)  │   │          │
  │ embeddings│  │          │   │          │
  └──────────┘   └──────────┘   └──────────┘
      LOCAL         CLOUD          LOCAL
```

---

## 21. Key Files Quick Reference

| File | Purpose | Lines | Key Concepts |
|---|---|---|---|
| `main.py` | App entrypoint, middleware, lifespan | 69 | FastAPI, CORS, model warmup |
| `config.py` | All settings in one place | 47 | Pydantic BaseSettings, env loading |
| `schemas.py` | API contracts | 116 | Request/response validation, tier metadata |
| `answer.py` | 5-stage pipeline orchestrator | 177 | Pipeline pattern, latency tracking |
| `pubmed.py` | PubMed E-utilities client | 149 | Async HTTP, XML parsing, retry |
| `europepmc.py` | Europe PMC REST client | 86 | JSON API, tier detection |
| `curated.py` | Local guideline loader | 37 | File I/O, schema validation |
| `run.py` | Ingestion orchestrator | 185 | Seed queries, dedup, async flow |
| `schema.py` (ingestion) | Article model + tiers | 43 | Evidence pyramid, tier labels |
| `chunker.py` | Sentence-aware text splitting | 97 | NLP, overlap strategy |
| `vectorstore.py` | ChromaDB wrapper + re-ranking | 195 | Embeddings, tier-weighted search |
| `load.py` | Batch chunk loader | 57 | Batch processing, progress |
| `prompts.py` | LLM system prompts | 107 | Prompt engineering, tier rules |
| `synthesizer.py` | LLM call + conflict detection | 185 | JSON mode, defensive parsing |
| `clarifier.py` | Query ambiguity detection | 103 | Fail-open design |
| `followups.py` | Follow-up generation | 75 | Best-effort LLM feature |
| `reformulator.py` | Query rephrasing on abstention | 79 | Clinical terminology bias |
| `claims.py` | Sentence → claim extraction | 89 | Regex, NLP |
| `nli.py` | NLI model wrapper | 59 | HuggingFace transformers |
| `verifier.py` | Guardrail orchestrator | 109 | Triple-layer safety |

---

> **Final Note for the Interviewer**: This system demonstrates production-grade thinking applied to a prototype: separation of concerns, defensive programming, graceful degradation, evidence-based design decisions, and safety-first architecture for a high-stakes domain.
