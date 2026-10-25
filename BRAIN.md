# BRAIN.md — RFP Intelligence Platform

> **Purpose**: Single source of truth for any AI agent or developer. Read this before exploring code. Prefer this file over rediscovering architecture from scratch.
>
> **Product one-liner**: Local RAG platform that ingests government/corporate RFP packets (PDF + HTML), hybrid-searches them, extracts 20 procurement fields with citations, reconciles addendum overrides, and answers questions with page-level evidence. Google Gemini primary LLM (fail-fast on quota exhaustion; optional Groq failover when configured), MockLLM strictly isolated to offline test doubles.

**Version**: 0.2.0 (API) / 0.1.0 (package) · **Stack**: Python 3.10–3.12, FastAPI, Streamlit, LangGraph, ChromaDB, BM25, PyMuPDF

---

## 1. Mental model (start here)

```
┌─────────────────┐     HTTP      ┌──────────────────┐
│  streamlit_app  │ ────────────► │  FastAPI routes  │
│  (UI :8501)     │  RFPClient    │  (API :8000)     │
└─────────────────┘               └────────┬─────────┘
                                           │
              ┌────────────────────────────┼────────────────────────────┐
              ▼                            ▼                            ▼
     IngestionPipeline              HybridRetriever              LangGraph agents
     parser → chunker               Chroma + BM25 + RRF          extract / qa graphs
              │                            ▲                            │
              └────────── index_chunks ────┘                            │
                                                                       ▼
                                                              LLMService
                                                   Gemini (live) → fail-fast
                                                   (or Groq if key configured)
                                                   MockLLM (isolated test double)
```

**Persistence**: Filesystem + ChromaDB + BM25 pickle + JSON manifest + SQLite Telemetry DB.

| Store | Path | Role |
|-------|------|------|
| Raw bids | `data/raw/<BidId>/` | Source PDFs/HTML |
| Manifest | `data/index/manifest.json` | SHA-256 file hashes → skip unchanged files |
| Vectors | `data/index/chroma/` | Dense embeddings (cosine / HNSW) |
| Semantic Cache | Chroma `rfp_qa_cache` | Q&A semantic & exact cache entries (auto-isolated/disabled in pytest via conftest) |
| Keywords | `data/index/bm25/bm25_index.pkl` | Sparse BM25Okapi corpus |
| Telemetry | `data/telemetry.db` | SQLite execution runs, timings, token usage & verified cost |
| Extractions | `outputs/<BidId>.json` | Last structured extraction |
| Logs | `logs/app.log`, `logs/agents.jsonl` | App logs + agent step traces |
| Reports | `reports/` | Sample Q&A (MD/PDF), agent trace, retrieval evaluation |

**Sample domain data**:
- **Bid1** — Dallas ISD RFP `JA-207652` (base RFP + Addendum 1 + Addendum 2 + BidNet HTML). Addendum 2 moves due date → July 9, 2024 2:00 PM CST.
- **Bid2** — Maryland PORFP `E20P4600040` / eMMA `BPM044557` (PORFP + Dell specs + affidavits + BidNet HTML).

---

## 2. Repository map

```
RFP-Intelligence-Platform/
├── main.py                 # CLI: index | extract | ask | search | serve | run | --bid
├── streamlit_app.py        # ACTIVE UI (consolidated single-page).
├── BRAIN.md                # System truth doc for agents & developers
├── README.md               # User onboarding, ops & architecture guide
├── .env / .env.example     # Secrets + tunables (never commit .env)
├── config/                 # Configuration files
│   └── company_profile.yaml# Capability profile for Go/No-Go assessment
├── pyproject.toml          # Package + pytest pythonpath=["src","."]
├── requirements.txt        # Runtime deps (FastAPI, Streamlit, Chroma, PyYAML, PyMuPDF, etc.)
├── scripts/                # Utility & automated deliverable scripts
│   ├── generate_all_reports.py # Generates all 6 deliverable reports & runs evaluation
│   └── export_reports.py   # Exports markdown reports to standalone artifacts
├── src/rfp_intelligence/   # Library root (import as rfp_intelligence.*)
│   ├── config.py           # pydantic-settings; creates standard directories on import
│   ├── schemas.py          # REQUIRED_FIELDS (20) + all Pydantic DTOs
│   ├── observability.py    # correlation_id ContextVar, rotating logs, ExecutionTracer
│   ├── api/routes.py       # FastAPI app + all HTTP endpoints (/health, /bids, /upload, etc.)
│   ├── ingestion/          # parser, chunker, pipeline, bid_registry
│   │   ├── parser.py       # PyMuPDF/BeautifulSoup parser + low-text & OCR detection
│   │   ├── chunker.py      # Page-bounded, ~600-token layout-aware chunker
│   │   ├── pipeline.py     # SHA-256 manifest incremental ingestion pipeline
│   │   └── bid_registry.py # Authoritative bid lifecycle discovery & status tracking
│   ├── search/             # vector_store, keyword_store, hybrid_retriever, semantic_cache
│   │   ├── vector_store.py # ChromaDB cosine embeddings + LRU query cache
│   │   ├── keyword_store.py# BM25Okapi exact part/ID search + pickle cache
│   │   ├── hybrid_retriever.py # Reciprocal Rank Fusion (RRF k=60) search engine
│   │   └── semantic_cache.py # Exact (NFKD) & semantic (cosine >= 0.88) QA cache
│   ├── llm/                # client (Gemini live + optional Groq) + mock (isolated tests)
│   │   ├── client.py       # Gemini primary with fail-fast 429 & optional Groq failover
│   │   └── mock.py         # Deterministic offline mock service for test doubles
│   ├── agents/             # LangGraph state, graph, 5 specialized agents
│   ├── compliance/         # Procurement suitability assessment engine
│   │   └── go_no_go.py     # Deterministic Go/No-Go evaluation against company profile
│   └── telemetry/          # Unified SQLite telemetry and official cost calculation
│       └── tracker.py      # Thread-safe SQLite execution logger (data/telemetry.db)
├── ui/                     # Streamlit helpers
│   ├── api_client.py       # httpx client + per-op timeouts + correlation headers
│   ├── components.py       # citations expander, confidence badges
│   └── pages/              # MOSTLY LEGACY — not wired by active streamlit_app.py
├── tests/                  # Automated pytest suite (unit, security, search, agents, UI)
├── eval/                   # Evaluation harnesses and regression benchmarks
│   ├── evaluate.py         # 16-pair passage retrieval evaluation
│   ├── evaluate_qa_regression.py # 14-question multi-doc agent retrieval benchmark
│   ├── golden_questions.json # PRD 16 gold question-passage pairs
│   └── qa_regression_questions.json # Multi-document regression test queries
├── data/                   # gitignored runtime data (raw, index, telemetry.db)
├── outputs/                # Structured extraction outputs (Bid1.json, Bid2.json)
├── logs/                   # Runtime logs (app.log, agents.jsonl)
└── reports/                # Production deliverable reports (MD, PDF, JSON traces)
```

### Entry points

| How | Command / module | What happens |
|-----|------------------|--------------|
| API server | `python main.py serve` | uvicorn → `rfp_intelligence.api.routes:app` with `app_dir=src` |
| UI | `streamlit run streamlit_app.py` | Calls API via `RFP_API_BASE_URL` (default `http://127.0.0.1:8000`) |
| Single-command bid | `python main.py --bid ./data/raw/Bid1` | Auto-indexes unindexed files & extracts structured JSON to `outputs/<BidId>.json` |
| Index CLI | `python main.py index [--force]` | Pipeline + HybridRetriever.index_chunks |
| Extract CLI | `python main.py extract --bid-id Bid1` | `run_extraction` → `outputs/Bid1.json` |
| Ask CLI | `python main.py ask --question "..." [--bid-id Bid1]` | `run_qa` |
| Search CLI | `python main.py search --query "..."` | HybridRetriever only (no LLM) |
| Full batch | `python main.py run` | index all bids then extract each |
| Tests | `pytest -v` | Uses MockLLM where graphs are built without keys; TestClient for API |

`main.py` inserts `src/` onto `sys.path`. Package installs via setuptools `where = ["src"]`.

---

## 3. Why each layer exists

| Layer | Why it exists | What breaks if you gut it |
|-------|---------------|---------------------------|
| **Parser** | RFPs are multi-file PDF+HTML; citations need **physical** page numbers and doc_type (rfp/addendum/specs/…). | Wrong pages in UI; addendum reconciliation can't prioritize addenda; low-text scans become empty chunks. |
| **Chunker** | Keep page provenance; ~600-token targets with overlap for retrieval. | Misses mid-page facts; duplicate/orphan chunk_ids; citation drift. |
| **Manifest + hash** | Incremental re-index without re-embedding unchanged PDFs. | Every index run becomes slow; force=true always needed. |
| **Hybrid search** | Part numbers need BM25; paraphrases need vectors; RRF merges both. | SKUs miss (vector-only) or synonym misses (keyword-only). |
| **LangGraph agents** | Separate retrieve → extract → reconcile → validate; QA is a shorter path. | Unbounded hallucination; no addendum audit trail; no validation retry. |
| **LLM provider** | Grounded generation via Google Gemini; fail-fast with correlation ID on quota exhaustion; optional Groq failover if configured. | Speculative / ungrounded answers; runaway retries on quota limit. |
| **MockLLM** | Deterministic CI / no-key demos with Bid1/Bid2 ground truth baked in; strictly isolated from live runs. | Tests need live API keys; flaky CI. |
| **Upload security** | Untrusted ZIPs on a server path. | Zip Slip write-outside-`data/raw`; zip bombs. |
| **Correlation + tracer** | Debug multi-agent latency across UI→API→LLM. | Can't tie Streamlit errors to `agents.jsonl` steps. |

---

## 4. Configuration

Source of truth: `src/rfp_intelligence/config.py` (`Settings` + module-level `settings`). Loads `.env` via `load_dotenv()` and pydantic-settings.

| Variable | Default | Notes |
|----------|---------|-------|
| `GEMINI_API_KEY` / `GEMINI_MODEL` | `""` / `gemini-3.5-flash` | Primary LLM |
| `GROQ_API_KEY` / `GROQ_MODEL` | `""` / `llama-3.3-70b-versatile` | Fallback |
| `LLM_TIMEOUT` | `25` | Per-attempt seconds |
| `LLM_MAX_RETRIES` | `1` | Gemini attempts before Groq |
| `TEMPERATURE` | `0.0` | Deterministic extraction |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Used if sentence-transformers installed; else Chroma ONNX default |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `600` / `80` | Approx tokens (chars ≈ tokens×4) |
| `CHROMA_PERSIST_DIR` | `data/index/chroma` | |
| `BM25_PERSIST_DIR` | `data/index/bm25` | |
| `DATA_RAW_DIR` | `data/raw` | |
| `OUTPUTS_DIR` / `REPORTS_DIR` / `LOGS_DIR` | `outputs` / `reports` / `logs` | |
| `API_HOST` / `API_PORT` | `0.0.0.0` / `8000` | CLI serve defaults |
| `LOG_LEVEL` | `INFO` | |
| `RFP_API_BASE_URL` | (UI only) `http://127.0.0.1:8000` | Read by `ui/api_client.py`, **not** in Settings |

**Dead / unused env**: `.env.example` lists `LLM_MODE=live` — **not read** by `Settings`. Changing it does nothing.

**Import side effect**: importing `config` creates all standard directories. Safe but surprising in tests.

---

## 5. Data model (schemas.py)

Canonical 20 fields (`REQUIRED_FIELDS`) — **names are API/UI contract**; renaming breaks MockLLM, extractor groups, UI comparison, and saved JSON:

```
Bid Number, Title, Due Date, Bid Submission Type, Term of Bid,
Pre Bid Meeting, Installation, Bid Bond Requirement, Delivery Date,
Payment Terms, Any Additional Documentation Required, MFG for Registration,
Contract or Cooperative to use, Model_no, Part_no, Product,
contact_info, company_name, Bid Summary, Product Specification
```

Key types:
- `DocumentChunk` — indexed unit (chunk_id MD5 of bid/file/page/section/idx)
- `SourceCitation` — `{file, page?, quote, chunk_id?}`
- `FieldResult` — `{value?, sources[], confidence 0–1, notes}`
- `AddendumChange` — audit row for overrides
- `BidExtractionResult` — full extract payload
- `QAResponse` — answer + sources + provider/fallback + timings
- `SearchResultItem` — ranked hit with dense/sparse ranks

**Null semantics**: `value: null` + `notes: "Not found in documents"` means “not established,” not “not required.” Validator treats fabricating sources on null as failure.

---

## 6. Ingestion workflow

```
data/raw/<bid_id>/**
        │
        ▼
 DocumentParser.parse_file
   PDF: PyMuPDF page text, printed page heuristic, low-text→optional OCR
   HTML: BeautifulSoup; section-per-heading or single "Main Content"
   classify_document → doc_type + addendum_number
        │
        ▼
 DocumentChunker.chunk_page (page-bounded; paragraph split + overlap)
        │
        ▼
 IngestionPipeline
   discover_bid_folders (subdir names = bid_id)
   SHA-256 vs manifest → skip unchanged unless force
   write manifest.json
        │
        ▼
 HybridRetriever.index_chunks → Chroma upsert + BM25 rebuild/save
```

### Doc type classification (`parser.classify_document`)

Order matters: HTML/BidNet → addendum(+N) → specs → affidavit → rfp/porfp → other.

### Critical assumptions
1. Bid identity = **folder name** under `data/raw` (e.g. `Bid1`).
2. Physical PDF page is 1-indexed (`page_idx + 1`). Citations must use this, not printed footer numbers (those are stored separately as `printed_page_number`).
3. OCR requires `pytesseract` + Pillow. Automatically discovers Tesseract on PATH or standard install directories (`LOCALAPPDATA/Programs/Tesseract-OCR`, `Program Files/Tesseract-OCR`) or configurable `TESSERACT_PATH`. Without them, low-text pages get a marker string, not empty silence.
4. Unsupported extensions are skipped (upload only allows `.pdf/.html/.htm`).

### What can break
- Renaming files after index without `force` → stale index until hash changes.
- **Stale chunk prevention**: Pipeline calls `retriever.delete_by_file(file_name)` before upserting changed or forced files, and purges deleted disk files from manifest and retriever stores.
- Changing `CHUNK_SIZE` without `force` + clearing indexes → inconsistent corpus.

---

## 7. Search / retrieval

### Components
- `VectorStore`: Chroma collection `rfp_documents`, cosine, metadata filters (`bid_id`, `doc_type`, `addendum_number`). Null page/addendum stored as `-1`. Features LRU-cached query embeddings (`compute_query_embedding`, maxsize=512) so multi-query expansion and multi-bid comparisons execute warm queries in ~5ms rather than ~350ms ONNX inference.
- `KeywordStore`: full corpus in memory + pickle; fast path loads pre-tokenized corpus and pre-compiled `BM25Okapi` index from `bm25_index.pkl` on startup (<5ms) without redundant re-tokenization; tokenize preserves `JA-207652`, `WD22TB4`-style IDs.
- `HybridRetriever.search(mode=hybrid|vector|keyword)`:
  - Hybrid: fetch `candidate_k = max(top_k*6, 60)` from each, RRF with `k=60`, dense_weight=0.6, sparse_weight=0.4, deterministic `(-score, cid)` tie-breaking.

### RetrievalAgent (agents layer)
- **Effective Bid Filter**: Resolves `requested_bid` and question text. When question explicitly mentions Bid1 (Dallas ISD, JA-207652) or Bid2 (Maryland, Dell, E20P4600040), the agent targets that bid. When cross-bid comparison is requested, both bids are searched. Single-bid retrieval strictly isolates evidence from unrelated bids.
- **Deterministic Expansions**: Multi-query expansion for deadlines, addenda, warranty, delivery, payment/invoicing, affidavits, manufacturer auth.
- **Targeted Addendum Retrieval**: Automatic targeted query for `doc_type="addendum"` on deadline inquiries.
- **Multi-Document Diversity**: Caps chunks to prevent context flooding while guaranteeing representation from all relevant solicitation documents.

---

## 8. LLM layer (Google Gemini Primary with Groq Fallback)

### Live path (`llm/client.py` → `LLMService`)
1. **Google Gemini Primary Provider**:
   - Default model: `GEMINI_MODEL=gemini-flash-lite-latest` (fast ~1-2s response, avoiding experimental 504 timeouts).
   - Per-attempt timeout: `LLM_TIMEOUT=25` seconds.
2. **Groq Fast Fallback**:
   - Secondary provider: Groq (`GROQ_MODEL=qwen/qwen3.8-27b` or `openai/gpt-oss-120b`).
   - Seamless Automatic Failover: When Gemini encounters `504 DEADLINE_EXCEEDED`, `503 SERVICE_UNAVAILABLE`, `429 RESOURCE_EXHAUSTED`, or network errors, `LLMService` immediately routes the request to Groq without waiting through compounding retries.
   - Provider Provenance: Returns `provider="gemini"` or `provider="groq"`, configured model, latency in ms, and `fallback_occurred=True/False`.
3. **Strict Error Classification**:
   - When Groq is not configured: fails fast immediately on `429 QUOTA_EXHAUSTED` and bounded retry on retryable errors before raising structured `GeminiError`.
   - When Groq is configured: immediate fallback execution to avoid operation timeouts.
4. **Mock Isolation**: `MockLLMService` is restricted solely to explicitly injected unit-test doubles.

### Test Double (`llm/mock.py`)
Deterministic mock service providing realistic ground-truth extractions and Q&A answers for offline regression testing and keyless CI environments.

---

## 9. Agent state & graphs

### `AgentState` (TypedDict)
```
run_id, mode ("extract"|"qa"), bid_id, question?,
plan[], retrieved_evidence{group→chunks}, draft_fields{},
addendum_changes[], validation_results{},
retry_count, max_retries, final_output?, error?, retrieval_ms?
```

### Extraction graph & Disk Caching

```
planner → retrieval → extraction → addendum → validation ─┬→ finalize → END
                              ▲                           │
                              └──── retry if failed>0 ────┘
                                   and retry_count < max_retries (default 2)
```

- **Extraction Disk Caching**:
  - Structured extraction results are persisted to `outputs/<bid_id>.json`.
  - Both `/extract` endpoint and CLI `cmd_extract` inspect `outputs/<bid_id>.json`. If valid and `force=False`, extraction is returned in <15ms with `cached=True` without making LLM calls.
  - Users can force re-extraction at any time by toggling "Force re-extraction" in UI or passing `force=True` / `--force`.

Nodes (all traced to `logs/agents.jsonl` via `ExecutionTracer`):
1. **Planner** — sets plan list only.
2. **Retrieval** — `retrieve_for_extraction(bid_id)`.
3. **Extraction** — LLM per group (`GROUP_FIELDS`); fills missing REQUIRED_FIELDS with null.
4. **Addendum** — LLM over `retrieved_evidence["addendums"]`; reconciles matching draft fields (partial string substitution when original_value is a substring, preserving unchanged specs/parts) + audit list.
5. **Validator** — deterministic schema/citation checks; Bid1 Due Date special-case expects “July 9”.
6. **Finalize** — builds `BidExtractionResult` with `cached` boolean flag.

### QA graph

```
planner → retrieval → qa_node → finalize → END
```

### Fragile spots
- **Retry routing**: `route_after_validation` does `state["retry_count"] = retries + 1` but returns only `validation_results` from the node. LangGraph may not persist that in-place mutation as intended — retries can miscount. Prefer returning `{"retry_count": retries+1}` from the node.
- **Validator Bid1 hardcode**: production bids other than Bid1 won't get that due-date sanity check; Bid1 without Addendum 2 indexed will keep retrying Due Date.
- **Addendum quote misuse**: reconciliation stores `reason` into citation `quote` field (not verbatim passage).
- Re-running extraction always rebuilds graph (`create_rfp_graph` each call) — OK for correctness, wasteful for high QPS.

---

## 10. HTTP API contract

App: `src/rfp_intelligence/api/routes.py`  
Singletons at import: `retriever`, `pipeline`, `llm`.

Middleware: sets `correlation_id` from `X-Correlation-ID` / `X-Request-ID` or new UUID; echoes on response; catches unhandled → 500 JSON with `correlation_id`.

| Method | Path | Body/Query | Success |
|--------|------|------------|---------|
| GET | `/health` | — | status, models, primary/fallback flags, indexed counts |
| GET | `/bids` | — | authoritative list of bids with lifecycle status (`uploaded`, `indexed`, `extracted`, `failed`) |
| POST | `/upload` | multipart: `file`, form `bid_id?`, `overwrite` | extracted file list under `data/raw/<bid_id>` (canonical ID from archive name) |
| POST | `/index` | `{input_dir, force}` | per-bid chunk counts |
| GET | `/search` | `q`, filters, `top_k`, `mode` | `SearchResultItem[]` (guards against unindexed bids) |
| POST | `/extract` | `{bid_id, save_output, force?, run_id?}` | `BidExtractionResult` (`cached` flag, serves `outputs/` in ~10ms if not force) |
| POST | `/ask` | `{question, bid_id?, run_id?}` | `QAResponse` (cached flag + provenance) |
| POST | `/cache/clear` | — | `{cleared_count, status}` |
| GET | `/telemetry/latest` | `limit` (default 20) | Array of recent execution run records |
| GET | `/telemetry/export` | `format` (`csv` or `json`) | Downloadable telemetry export string |
| POST | `/compliance/go-no-go` | `bid_id`, `company_profile_path?` | Go/No-Go recommendation, breakdown & risk |

### Upload security (do not weaken casually)
- `.zip` only; max 50MB compressed / 100MB uncompressed / 500 entries
- Skip `__MACOSX` / dotfiles; only pdf/html/htm
- Resolve dest under `DATA_RAW_DIR`; reject Zip Slip (`../`)
- 409 if target non-empty and `overwrite=false`
- Sanitize `bid_id` to `[\w\-.]`

Tests: `tests/test_upload_security.py`.

---

## 11. UI / frontend

**Active**: `streamlit_app.py` — one scrollable page (status, upload, index, search, ask, extract, compare, compliance, telemetry). Theme: `.streamlit/config.toml` dark slate.

**Bid Discovery & Lifecycle Synchronization**:
- Single source of truth via `BidRegistry` (`src/rfp_intelligence/ingestion/bid_registry.py`) and `RFPClient.list_available_bids`.
- Supports granular status query filtering:
  - `status="indexed"`: strictly query-ready bids with chunks > 0 in ChromaDB / BM25 (used for Section D Search Scope and Section E Q&A Target Scope).
  - `status="valid"`: all non-failed bids across `uploaded`, `indexed`, and `extracted` states (used for Section F Extraction, Section G Comparison, Section H Suitability Assessment).
  - `status="uploaded"`: raw files present under `data/raw/<bid_id>`, pending chunk indexing.
  - `status="failed"`: empty raw directories or invalid formats; excluded from query-ready and valid candidate lists.
  - `status="all"`: authoritative registry of all tracked bids across raw directories, manifest, and outputs.
- Dynamic synchronization: `RFPClient.list_available_bids` queries the live FastAPI backend `/bids` endpoint first when connected, falling back to local `BidRegistry` when running disconnected.
- Auto-indexing hook: extracting an unindexed uploaded bid triggers automatic indexing before multi-agent extraction.
- Upload automatically triggers UI refresh via `st.rerun()`.

**Client**: `ui/api_client.py` timeouts — health 5s, search 15s, upload 35s, QA 45s, index 60s, extract 90s. Tracks `last_operation` for diagnostics.

**Legacy**: `ui/pages/*.py` (dashboard, assistant, …) are **not imported** by `streamlit_app.py`. `tests/test_ui_comparison.py` still imports `COMPARISON_FIELDS` from `ui.pages.comparison`. Treat pages as dead code unless you rewire multi-page Streamlit.

Session state keys: `api_client`, `messages`, `extraction_results`, `search_results`, `last_diagnostics`.

Comparison uses `determine_match_status` (match / differ / missing) over `COMPARISON_KEY_FIELDS`.

---

## 12. Observability, Telemetry & Semantic Caching

### 12.1 Unified Telemetry & Cost Tracking (`src/rfp_intelligence/telemetry/tracker.py`)
- **Persistence**: SQLite database at `data/telemetry.db` (`execution_runs` table). Thread-safe writes with automatic retention trimming (default 10,000 runs).
- **Correlation**: `run_id` (UUID4) generated at API boundary or request client, correlated across FastAPI middleware, LangGraph nodes, retrieval, cache, and LLM calls.
- **Fields Captured**:
  - `run_id`, `request_id`, `operation_type` (`qa`, `extraction`, `search`, `compliance`), `bid_scope`.
  - Timings: `start_time`, `end_time`, `total_latency_ms`, `retrieval_latency_ms`, `query_expansion_latency_ms`, `cache_lookup_latency_ms`.
  - Cache: `cache_hit` (boolean), `cache_hit_type` (`exact` / `semantic` / `none`).
  - LLM Usage: `retrieved_chunks_count`, `llm_call_count`, `provider`, `model`, `per_call_latencies`, `retry_count`.
  - Tokens: `input_tokens`, `output_tokens` (from Gemini usage metadata).
  - Cost: `estimated_cost_usd` based on verified official Gemini pricing ($0.075 / 1M input tokens, $0.30 / 1M output tokens for `gemini-3.5-flash`). Cache hits report 0 LLM calls and $0.00 new LLM cost.
  - Verification: `validation_passed`, `citation_validation_passed`, `final_status` (`SUCCESS` / `FAILED`), `error_category`.
- **Export**: Full CSV and JSON export via `/telemetry/export` or UI Section I.

### 12.2 Semantic QA Caching (`src/rfp_intelligence/search/semantic_cache.py`)
- **Isolation**: Separate Chroma collection `rfp_qa_cache` (never pollutes source document chunks).
- **Exact & Semantic Tiers**:
  1. Exact match lookup on normalized question string (`NFKD`, lowercase, stripped punctuation).
  2. Conservative cosine similarity matching (default threshold `0.88`) using Chroma embeddings.
- **Invalidation & Identity Checks**:
  - `bid_id` isolation: Bid1 queries never match Bid2 queries. Comparison queries (`cross_bid`) never match single-bid queries.
  - `manifest_version`: Hash of `manifest.json`. Re-indexing or modifying raw documents immediately invalidates cache.
  - `index_version` and `prompt_version`: Model or schema changes bypass stale answers.
  - `ttl_seconds`: Configurable expiration (default 3600s).
- **Grounded Responses Only**: Answers with ungrounded content ("Not found in documents", 0 citations, or validation failures) are never cached.
- **UI & Telemetry**: Cached responses are tagged with `cached=True`, `cache_hit_type`, and `cache_similarity`, marked with `⚡ [Cached Response - 0 LLM Calls]` in UI.

### 12.3 Procurement Suitability / Go/No-Go Assessment (`src/rfp_intelligence/compliance/go_no_go.py`)
- **Config**: Configurable company capability profile at `config/company_profile.yaml`.
- **Statuses**:
  - `GO`: All verified mandatory requirements met; no disqualifying risks.
  - `NO-GO`: At least one verified mandatory requirement cannot be met based on explicit capabilities.
  - `REVIEW REQUIRED`: Missing bid facts, unstated company capability, or unverified conditions. Missing information is never treated as a confirmed inability to comply.
- **Auditable Criteria**: Evaluates product category, authorized OEM reseller status, delivery windows, warranty terms, bonding, and required compliance affidavits.
- **Citation-Backed**: Every evaluated criterion cites the underlying document excerpt and page number.

---

## 13. Critical end-to-end workflows

### A. First-time local demo
1. `.env` with `GEMINI_API_KEY` (optional Groq).
2. Ensure `data/raw/Bid1` and `Bid2` present (or upload ZIPs).
3. `python main.py serve` + `streamlit run streamlit_app.py`.
4. UI: Index → Search `Dell Latitude 5550` (Bid2) → Ask Bid1 deadline → Extract Bid1 → Compare.

### B. Add Bid3
1. Upload `Bid3.zip` or drop files in `data/raw/Bid3/`.
2. Index (`force` if replacing same filenames with new content and orphans suspected).
3. Extract / Ask with `bid_id=Bid3`. No code changes required **unless** you need MockLLM coverage (mock is Bid1/Bid2-only).

### C. Addendum override (Bid1 Due Date)
1. Retrieval pulls addendum chunks into group `addendums`.
2. Extraction may still see base June 27 from RFP group.
3. Addendum agent should set Due Date → July 9 + `addendum_changes[]`.
4. Validator flags if Bid1 due date string lacks July 9.

### D. Offline test
Unset keys → `create_rfp_graph()` uses MockLLM. API server with empty keys will fail live extract/ask (see §8).

---

## 14. Dependency map (code)

```
main.py
  ├─ IngestionPipeline
  ├─ HybridRetriever
  ├─ agents.graph.run_extraction / run_qa
  └─ uvicorn → api.routes.app

api.routes
  ├─ IngestionPipeline, HybridRetriever, LLMService (singletons)
  ├─ upload security (stdlib zipfile)
  └─ run_extraction / run_qa

agents.graph
  ├─ RetrievalAgent → HybridRetriever
  ├─ ExtractionAgent → LLM
  ├─ AddendumReconciliationAgent → LLM
  ├─ ValidatorAgent (no LLM)
  └─ QAAgent → LLM

HybridRetriever
  ├─ VectorStore (chromadb + embedding fn)
  └─ KeywordStore (rank_bm25 + pickle)

IngestionPipeline
  ├─ DocumentParser (fitz, bs4; optional pytesseract)
  └─ DocumentChunker → DocumentChunk

streamlit_app
  └─ ui.api_client.RFPClient → HTTP → api.routes

config.settings ← .env
observability ← config (logs paths)
```

### External systems
| System | Role | Failure mode |
|--------|------|--------------|
| Google Gemini API | Primary generation | Retry → Groq or error |
| Groq API | Fallback generation | Hard fail if both down |
| Local disk Chroma/BM25 | Retrieval | Empty search if not indexed |
| Tesseract (optional) | OCR scanned pages | Marker text; weak retrieval on those pages |
| HuggingFace / ST model (optional) | Embeddings | Falls back to Chroma DefaultEmbeddingFunction |

**No Redis, no Postgres, no message queue, no auth layer.**

---

## 15. Security model

| Control | Where | Notes |
|---------|-------|-------|
| Secrets in `.env` | gitignored | Never commit keys |
| Zip Slip / bomb / type / size | `/upload` | Covered by tests |
| Path sanitize bid_id | `/upload` | |
| Overwrite opt-in | `/upload` | 409 otherwise |
| No authn/authz | entire API | **Local trusted network only**; binding `0.0.0.0` exposes LAN |
| Streamlit CSRF | `enableXsrfProtection = false` | Fine for local demo; tighten for shared hosts |
| LLM prompts | grounding rules | Soft guarantee — validator catches missing citations, not quote-fabrication vs source text |

---

## 16. Testing

| File | Focus |
|------|-------|
| `test_parsing.py` / `test_chunking.py` | Ingestion unit behavior |
| `test_search.py` | Hybrid / vector / keyword |
| `test_citations.py` | Citation shape |
| `test_addendum_reconciliation.py` | Override logic |
| `test_workflow.py` | LangGraph extract/QA with mocks |
| `test_provider_fallback.py` | Gemini→Groq behavior |
| `test_upload_security.py` | Zip attacks / overwrite |
| `test_logging_and_correlation.py` | Correlation middleware |
| `test_unseen_bid.py` | New bid folder behavior |
| `test_ui_*` / `test_streamlit_app.py` | Client + comparison helpers |

`pyproject.toml` sets `pythonpath = ["src", "."]` so both `rfp_intelligence` and `ui` import.

---

## 17. Deployment, Docker, CI & Reports

### 17.1 Local Native Execution
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # fill GEMINI_API_KEY
python main.py serve
# other terminal:
streamlit run streamlit_app.py
```

### 17.2 Docker Deployment
Multi-stage build (`Dockerfile`) targeting `api` (port 8000) and `ui` (port 8501) with persistent data mounts and health checks.
```powershell
# Build and start services in background
docker compose up --build -d

# Inspect running service logs
docker compose logs -f

# Check container health status
docker compose ps

# Stop containers
docker compose down
```
- **Service Boundaries**: `api` (FastAPI backend) listens on `8000`; `ui` (Streamlit) listens on `8501` communicating via `RFP_API_BASE_URL=http://api:8000`.
- **Persistence**: Volumes `./data`, `./outputs`, `./reports`, `./logs`, `./config` are mounted into the containers.
- **Secrets**: API keys are supplied via `.env` or environment variables; never baked into image.

### 17.3 CI Pipeline (`.github/workflows/ci.yml`)
1. Installs Python 3.12 and dependencies (including `pyyaml`, `pytesseract`, `Pillow`, `python-multipart`).
2. Runs unit, citation, upload security, and agent tests without external API keys (using MockLLM and deterministic fixtures).
3. Indexes raw solicitations (`python main.py index --force`) into persistent Chroma and BM25 stores.
4. Executes retrieval evaluation against golden question fixtures (`eval/qa_regression_questions.json`) across vector, BM25, and hybrid configurations.
5. Generates all deliverable reports (`scripts/generate_all_reports.py`).
6. Uploads test and evaluation reports as build artifacts.
7. Enforces quality gate (MRR@10, Coverage >= 0.90, and Recall@5 >= 0.85 thresholds).

### 17.4 Deliverable Reports (`reports/`)
- `reports/sample_qa_log.md` & `reports/sample_qa_log.pdf`: 20 live Gemini Q&As across 7 operational categories with physical citations, latencies, and review notes.
- `reports/agent_trace_extraction.md` & `reports/agent_trace_extraction.json`: Full 9-node execution trace of real Bid1 extraction run (`0bcbcfd1-71a4-49b6-8d85-3a1bdbcaaa58`) with addendum reconciliation.
- `reports/retrieval_evaluation.md` & `reports/retrieval_evaluation.json`: Multi-configuration benchmark (vector, BM25, hybrid RRF) across 14 golden questions with Recall@1/3/5, MRR@10, and All-Sources Coverage.

---

## 18. Technical debt & risks (honest)

| Item | Severity | Status / Detail |
|------|----------|-----------------|
| Pipeline `delete_by_file` | Resolved | Pipeline now deletes chunks before re-chunking files and purges removed files |
| Gemini-only execution | Enforced | Sole live provider; no Groq or MockLLM live fallback; fail-fast on 429 quota exhaustion |
| Addendum citation quote | Resolved | Verbatim document passages are cited rather than agent reason strings |
| Addendum audit trail | Resolved | Base RFP (June 27) vs Addendum 2 (July 9) correctly bridged; identical before/after suppressed |
| Bid2 field separation | Resolved | Term of Bid, Delivery, Payment, and Invoicing strictly separated into distinct fields |
| Effective bid routing | Resolved | Questions infer target bid from entity mentions when UI selector is All/None |
| Dynamic bid discovery | Resolved | Canonical bid derivation, BidRegistry single source of truth, lifecycle status tracking, and dynamic selectors across all UI sections |
| Go/No-Go UI table rendering | Resolved | Fixed field mismatches (criterion/requirement, status/evaluation_status, citation) in Section H |
| Corrupt / empty PDF parser safety | Resolved | Parser checks 0-byte files and wraps fitz.open in error guards, preventing batch indexing crashes |
| Go/No-Go regex & OEM authorization | Resolved | Robust regex for parenthesized days and generic OEM authorization check in suitability engine |
| Secrets leakage redaction | Resolved | Redacts API key patterns from Gemini error messages, logs, and HTTP responses |
| Validation passed count integrity | Resolved | Fixed validator double-counting where null fields with fabricated citations incremented passed |
| CLI `--bid` single-command | Resolved | Added top-level `--bid` flag support to main.py per PRD Section 9 with regression test |
| Vector embedding cache isolation | Resolved | Isolated LRU cache by `model_key` preventing cross-model embedding reuse |
| BM25 index corruption recovery | Resolved | Rebuilt empty store safely upon corrupted pickle deserialization |
| Validation retry_count mutation | Medium | Handled via bounded provider retries |
| Bid1-specific validator rule | Low–Med | Generic structural validation prioritized |
| No auth | High if exposed | Single-user local tool; do not expose on public internet without gateway |
| Embedding fn dual path | Low | Chroma ONNX default ensures consistent embeddings |

---

## 19. Conventions for future changes

1. **New extraction field**: add to `REQUIRED_FIELDS`, `GROUP_FIELDS` (+ query in `FIELD_GROUP_QUERIES`), MockLLM branches, UI comparison list, and regenerate sample outputs.
2. **New search filter**: thread through VectorStore + KeywordStore + HybridRetriever + `/search` + CLI.
3. **Never invent answers** without citations in agent prompts; keep validator null-vs-sourced rules.
4. Prefer extending existing agents over new frameworks.
5. Keep page numbers physical (1-based PDF). HTML → `page: null`, use `section`.
6. After changing chunking or embeddings: wipe `data/index` and reindex with `--force`.
7. Leave one small test for non-trivial logic (existing suite pattern).

---

## 20. File ↔ responsibility quick index

| Need to… | Open first |
|----------|------------|
| Change API surface | `api/routes.py` |
| Change 20 fields schema | `schemas.py` then agents + UI |
| Fix bad citations / pages | `ingestion/parser.py`, `chunker.py` |
| Improve search quality | `hybrid_retriever.py`, `retrieval_agent.py`, `eval/` |
| Change extract/QA behavior | `agents/*.py`, `graph.py` |
| LLM providers / timeouts | `llm/client.py`, `config.py` |
| UI copy / sections | `streamlit_app.py` |
| Client timeouts / errors | `ui/api_client.py` |
| Upload attacks | `api/routes.py` + `test_upload_security.py` |
| Logging / correlation | `observability.py` + middleware in routes |
| Env defaults | `config.py` + `.env.example` |

---

## 21. Mermaid — extract state machine

```mermaid
stateDiagram-v2
    [*] --> planner
    planner --> retrieval
    retrieval --> extraction: mode=extract
    retrieval --> qa: mode=qa
    extraction --> addendum
    addendum --> validation
    validation --> extraction: failed>0 and retries left
    validation --> finalize: ok or retries exhausted
    qa --> finalize
    finalize --> [*]
```

---

## 22. Agent playbook (minimal exploration)

When asked to change/debug this repo:
1. Read this BRAIN.md section relevant to the task.
2. Grep for the symbol / field name — don't invent parallel helpers.
3. Trace: UI/CLI → routes or main → graph/agent → search/LLM → disk.
4. Prefer shortest diff; don't resurrect `ui/pages` unless asked.
5. After retrieval/chunking changes, remind operator to reindex.
6. Never commit `.env` or secrets.

---

*Generated from full recursive reverse-engineering of the repository. Update this file when architecture or contracts change.*
