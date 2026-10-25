# RFP Intelligence Platform

A reliable, evidence-grounded AI platform that reads complex government and corporate Request for Proposal (RFP) solicitations, extracts key requirements, tracks addendum updates, and answers questions with physical page numbers and verbatim citations.

---

## A. What This Application Does

When public agencies, school districts, or corporations purchase goods and services, they publish lengthy Request for Proposal (RFP) packets. These packets often contain hundreds of pages across multiple PDF files, web pages, and late-breaking addendums (official update notices).

This platform acts like a diligent procurement research analyst:
1. **Reads All Documents**: Ingests original solicitations, technical specifications, and addendums.
2. **Finds the Right Passages**: Uses AI search to quickly locate exact clauses, part numbers, and deadlines.
3. **Extracts 20 Key Business Fields**: Automatically extracts essential parameters such as submission deadlines, warranty terms, bid bonds, and product specifications.
4. **Tracks Addendum Changes**: If an addendum pushes the deadline from June 27 to July 9, the platform automatically flags and updates the date with an audit trail.
5. **Answers Questions with Citations**: Answers plain-English questions and backs up every fact with the source filename, page number, and quote.

**Real-World Example**: A sales team needs to know if Bid1 requires a bid surety bond and what the final submission deadline is. Instead of reading through a 60-page PDF and 2 addendum files, the user types *"What is the final submission deadline for Bid1 after all addendums?"* The platform answers: *"July 9, 2024 at 2:00 PM CST"*, citing `Addendum 2...pdf, Page 1` with the exact sentence from the document.

---

## 🎥 Demo Video

[▶️ Watch the RFP Intelligence Platform Demo](Demo.mp4)

---

## B. What Each Part Means

To make the platform easy to understand, here is an explanation of the core concepts in simple terms:

- **Bid Folders (`Bid1`, `Bid2`)**: A bid folder is simply a folder on your computer or server that holds all the files for a specific project. For example, `Bid1` contains the Dallas Independent School District solicitation, its addendums, and its web bid page.
- **Document Processing**: The computer opens PDF and HTML documents, extracts clean text, identifies headings, detects page numbers, and divides the text into manageable "chunks" (paragraphs of about 500 words).
- **The Searchable Knowledge Base**: A local library where processed document chunks are stored. Once documents are indexed, the application can look up any topic in fractions of a second without re-reading the raw files.
- **RAG (Retrieval-Augmented Generation)**: Instead of asking an AI model to guess from memory, RAG first retrieves the exact relevant paragraphs from your documents and hands them to the AI, saying: *"Answer the user's question using ONLY these paragraphs, and show your sources."*
- **Hybrid Search**: A search method that combines two strategies:
  1. *Keyword Search (BM25)*: Finds exact model numbers, acronyms, or codes (e.g. `JA-207652` or `WD22TB4`).
  2. *Semantic Vector Search*: Finds passages based on meaning even if the wording differs (e.g., searching for *"deadline"* finds *"proposals must be received no later than"*).
  The two result lists are merged together using Reciprocal Rank Fusion (RRF).
- **AI Agents**: Specialized software helpers that work as a team:
  - *Retrieval Agent*: Gathers the right document passages.
  - *Extraction Agent*: Fills out the 20 structured fields.
  - *Addendum Agent*: Checks if any later document modified an earlier rule.
  - *Validator Agent*: Verifies that every extracted value is actually backed by evidence.
  - *Q&A Agent*: Writes clear, natural-language answers citing page numbers.
- **LLM Provider Architecture**:
  - *Google Gemini Primary (`GEMINI_MODEL=gemini-flash-lite-latest` or `gemini-3.5-flash`)*: The primary live intelligence provider that reads retrieved passages and generates cited answers and structured extractions.
  - *Fail-Fast & Strict Error Classification*: On 429 quota exhaustion, the system fails fast and protects existing data, providing structured diagnostic error messages and unique correlation IDs.
  - *Optional Groq Secondary Fallback*: When `GROQ_API_KEY` is configured in `.env`, the system provides seamless automatic failover (`qwen/qwen3.8-27b`) for network or rate-limit interruptions.
  - *Mock Isolation*: `MockLLMService` is strictly restricted to offline test doubles and never runs silently in live production.
- **Bid Lifecycle & Authoritative Registry (`BidRegistry`)**:
  - Automatically discovers and tracks bid folders across standard lifecycle states:
    - `uploaded`: Raw documents received under `data/raw/<BidId>/`.
    - `indexed`: Chunks parsed and indexed into ChromaDB and BM25 (query-ready).
    - `extracted`: Structured 20-field JSON verified and saved in `outputs/<BidId>.json`.
    - `failed`: Empty or invalid bid directories.
  - Synchronizes dynamically with the UI via the `GET /bids` endpoint.
- **Two-Tier Semantic Q&A Cache**:
  - *Tier 1 (Exact Match)*: Instant lookup via NFKD-normalized query matching (<5ms).
  - *Tier 2 (Semantic Match)*: Conservative cosine similarity matching ($\ge 0.88$) in Chroma collection `rfp_qa_cache`.
  - *Invalidation*: Changes to raw documents or manifest immediately invalidate cached entries via SHA-256 hash checking.
- **Extraction Disk Caching & Force Refresh**:
  - Valid structured extractions are cached in `outputs/<BidId>.json` and served in <15ms with `cached=True` without making redundant LLM calls.
  - Users can force complete re-extraction at any time by toggling "Force re-extraction" in the UI or passing `--force` via CLI.
- **Source Citations and Confidence**:
  - *Citation*: The exact filename, page number, and quote supporting an answer.
  - *Confidence Score*: A rating from 0% to 100% indicating how clearly the source text supports the answer.
- **Extraction vs. Asking a Question**:
  - *Extraction*: Systematically extracts all 20 required fields for a single bid into a complete structured datasheet.
  - *Asking a Question*: A fast conversational lookup focused only on answering one specific question.

---

## C. Before You Start

### 1. Software Required
- **Operating System**: Windows 10/11, macOS, or Linux.
- **Python**: Version 3.10, 3.11, or 3.12 installed on your computer.
- **Web Browser**: Microsoft Edge, Google Chrome, Mozilla Firefox, or Safari.

### 2. API Key Configuration
An API key allows the software to consult Google Gemini:
- **Google Gemini API Key**: Needed for live AI generation. Obtain one at [Google AI Studio](https://aistudio.google.com/). Configure it in `.env` as `GEMINI_API_KEY`.
- **Understanding Quota Limits**: On Google's Free Tier, Gemini has a daily limit of 20 requests per day (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`). When this limit is reached, Google returns `429 RESOURCE_EXHAUSTED`. The platform immediately detects this, fails fast, and protects previously saved data from being overwritten. For production or extensive testing, attach a billing account in Google AI Studio or use a paid tier key.

> [!NOTE]
> Offline unit and regression tests use an included deterministic test double (`MockLLMService`) with verified ground truth so that CI pipelines and local verification run completely without consuming API quota or requiring internet access. MockLLM is strictly restricted to injected test doubles and is never used in live production.

### 3. Keeping Credentials Private
Never commit your API keys to git or share them publicly. Your keys are stored locally in a private file named `.env`, which is automatically ignored by Git.

---

## D. Quick Start for Windows

### Option 1: Docker (One Command)
If you have Docker Desktop running:
```powershell
# 1. Ensure your .env has GEMINI_API_KEY
Copy-Item .env.example .env

# 2. Build and run containers (FastAPI on :8000, Streamlit on :8501)
docker compose up --build -d

# 3. View logs
docker compose logs -f

# 4. Open in browser: http://localhost:8501
# 5. Stop containers when done:
docker compose down
```

### Option 2: Native PowerShell (Without Docker)

Here are the step-by-step PowerShell commands to start and use the application on Windows.

### Step 1: Open the Project Directory
Open **PowerShell** and navigate to the project directory:
```powershell
cd D:\RFP-Intelligence-Platform
```

### Step 2: Create and Activate the Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
*(If PowerShell shows an execution policy warning, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` once, then activate again.)*

### Step 3: Install Dependencies
```powershell
pip install -r requirements.txt
```

### Step 4: Configure the Environment File
Copy `.env.example` to create your active `.env` file:
```powershell
Copy-Item .env.example .env
```

### Step 5: Add Your API Credentials
Open `.env` in Notepad or your editor:
```powershell
notepad .env
```
Ensure your Gemini key is set:
```ini
GEMINI_API_KEY=AIzaSyYourActualKeyHere
GEMINI_MODEL=gemini-3.5-flash
```
Save and close the file.

### Step 6: Single-Command Direct Bid Extraction (CLI)
You can index and extract 20 structured fields from any bid packet with a single command:
```powershell
.\.venv\Scripts\python.exe main.py --bid ./data/raw/Bid1
```
This automatically indexes any unindexed files for `Bid1`, runs the multi-agent extraction workflow, validates all fields and citations, and writes `outputs/Bid1.json`.

### Step 7: Run Automated Tests
Verify that all unit, regression, security, cache, and compliance tests pass:
```powershell
.\.venv\Scripts\pytest.exe -v
```

### Step 8: Start the Backend Server (Terminal 1)
In your first PowerShell window, launch the FastAPI backend:
```powershell
.\.venv\Scripts\python.exe main.py serve
```
You will see:
`[*] Starting RFP Intelligence Platform API on 0.0.0.0:8000...`
Keep this window open.

### Step 9: Start the Streamlit User Interface (Terminal 2)
Open a **second PowerShell window**, navigate to the project folder, activate the virtual environment, and launch Streamlit:
```powershell
cd D:\RFP-Intelligence-Platform
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\streamlit.exe run streamlit_app.py
```
Your browser will automatically open:
`http://localhost:8501`

---

## E. First Successful Test

Follow this quick walkthrough to test the platform from start to finish:

1. **Check Status**: Look at **Section A — System Status** at the top of the web page. You will see green indicators confirming **Backend Status: Operational** and **Primary LLM: Configured**.
2. **Index the Sample Documents**: In **Section C — Index Documents**, click **"⚡ Run Document Indexing"**. Within 15–20 seconds, the platform indexes the documents for `Bid1` and `Bid2` into ChromaDB and BM25.
3. **Search for a Product**: In **Section D — Search Documents**, enter:
   `Dell Latitude 5550`
   Select **Target Bid: Bid2** and click **"🔍 Execute Search"**. You will see ranked passages from `Dell_Laptop_Specs.pdf` showing technical specifications.
4. **Ask a Cited Question**: In **Section E — Ask Questions**, click the suggested question button:
   *"What is the final submission deadline for Bid1 after all addendums?"*
   Click **"Ask"**.
   Within 3–5 seconds, the platform responds:
   > *"The final submission deadline for Bid1 is July 9, 2024 at 2:00 PM CST."*
   Open the **"Supporting Document Citations"** expander to see the cited source:
   `Addendum 2 RFP JA-207652 Student and Staff Computing Devices.pdf` • `Page 1` with the exact quote.
5. **Extract 20 Structured Fields**: Scroll to **Section F — Extract Bid Information**, select **Bid1**, and click **"🚀 Extract Bid Fields"**. The table displays all 20 procurement fields with confidence scores and primary citations. Click **"📥 Download Bid1 Extraction JSON"** to save the verified record.
6. **Compare Both Bids**: Scroll to **Section G — Compare Bids**. The side-by-side matrix highlights which parameters match between Bid1 and Bid2 and where specifications differ.
7. **Assess Go / No-Go Procurement Suitability**: Scroll to **Section H — Go/No-Go Suitability Assessment**. Select **Bid1**, verify the company profile path (`config/company_profile.yaml`), and click **"⚖️ Evaluate Go / No-Go"**. The platform evaluates mandatory requirements (OEM authorization, warranty capability, delivery lead times) and displays a clear `GO`, `NO-GO`, or `REVIEW REQUIRED` determination with full audit citations.
8. **Inspect Execution Telemetry & Semantic Cache**: Scroll to **Section I — Unified Telemetry & Cache Diagnostics**. Inspect execution latencies, token consumption, and verified Gemini costs across recent runs from the SQLite database (`data/telemetry.db`). Click **"📥 Download Telemetry CSV"** or **"🧹 Clear Semantic Cache"** as needed.

---

## F. How to Understand the Results

- **Reading Citations**: Every citation shows `[Document Name]` and `Page X` (or `Section Name` for web pages). Expand the citation box to see the exact verbatim text that supports the answer.
- **Handling Missing Fields**: If a document does not mention a requirement (for example, if a bid does not require a pre-bid conference), the platform marks it as `Not found in documents` with a gray badge. The system never guesses.
- **Confidence Badges**:
  - 🟢 **85%–100% (High)**: Explicitly stated in the text with direct wording.
  - 🟡 **50%–84% (Moderate)**: Inferred from standard clauses or surrounding context.
  - 🔴 **Below 50% (Low)**: Ambiguous or weak supporting text.
- **Addendum Overrides**: Under Section F, the **"Reconciled Addendum Changes"** panel shows an audit log of any terms modified by an addendum:
  `Due Date: Changed from 'June 27, 2024' ➡️ 'July 9, 2024 at 2:00 PM CST' via Addendum 2 p.1`
- **Go/No-Go Statuses**:
  - 🟢 **GO**: All verified mandatory solicitation requirements are satisfied by the configured company capabilities.
  - 🔴 **NO-GO**: At least one verified mandatory requirement cannot be met based on explicit capabilities.
  - 🟡 **REVIEW REQUIRED**: Missing facts or unverified capabilities require human procurement review before bidding. Missing information is never assumed to be non-compliance.
- **Downloaded JSON**: The downloaded `.json` file contains machine-readable structured data formatted according to the standard procurement schema.

---

## G. Troubleshooting Guide

| Problem | Cause | Solution |
| :--- | :--- | :--- |
| **Backend Offline banner in UI** | FastAPI backend server is not running. | Open a terminal and run `.\.venv\Scripts\python.exe main.py serve`. Check that port 8000 is open. |
| **Q&A takes longer than 30 seconds** | Model timeout or network connectivity issue to LLM provider. | In `.env`, ensure `GEMINI_MODEL=gemini-3.5-flash` (do not use deprecated or high-latency models). Check `logs/app.log` for error details. |
| **Gemini 429 RESOURCE_EXHAUSTED** | Google Free Tier daily request limit (20 req/day) exceeded. | Attach a billing account to your project in Google AI Studio or use a paid tier key. The platform immediately fails fast with a correlation ID and protects saved extractions from being overwritten. |
| **API Error: Network error during Q&A: timed out** | Gemini request took longer than the timeout budget. | The platform uses bounded per-attempt timeouts (25s) with bounded retries. Check network connectivity and API key validity. |
| **Missing or Invalid API Key** | `.env` has placeholder keys or missing values. | Open `.env` and verify your `GEMINI_API_KEY`. If no key is available, unit tests automatically use `MockLLMService`. |
| **Upload Rejected (409 Conflict)** | The destination bid folder already contains documents. | Check the **"Allow Overwrite Existing Bid"** checkbox in Section B before clicking Upload. |
| **Zip Slip / Path Traversal Error (400)** | Uploaded archive contains unsafe `../` relative paths. | The platform security filter blocks malicious archives to protect server storage. |
| **Search results are empty** | Documents have not been indexed yet. | Go to Section C and click **"Run Document Indexing"**. |
| **Scanned PDF pages require OCR** | A PDF page contains image-only scans without selectable text (e.g. Bid1 pages 55–59). | The platform detects low-text pages and logs a notice. Install Tesseract OCR if you need optical character recognition on scanned images. |
| **Where to find detailed logs** | You want to inspect server events or agent traces. | Open `logs/app.log` for application logs, `logs/agents.jsonl` for step-by-step agent traces, and `data/telemetry.db` for execution runs. Each request includes a unique Correlation ID. |

---

## H. Architecture & System Flow

```mermaid
flowchart TD
    subgraph Ingestion["1. Document Ingestion & Search Engine"]
        RAW["Raw Bid Files (PDF + HTML)"] --> PARSE["DocumentParser (PyMuPDF + BeautifulSoup)"]
        PARSE --> CHUNK["DocumentChunker (Page-bounded, ~600 tokens)"]
        CHUNK --> HASH["IngestionPipeline (SHA-256 Manifest)"]
        HASH --> VEC[("VectorStore (ChromaDB all-MiniLM-L6-v2)")]
        HASH --> BM25[("KeywordStore (BM25Okapi)")]
    end

    subgraph Retrieval["2. Hybrid Retrieval Layer"]
        QUERY["User Goal / Query"] --> RET_AGENT["Retrieval Agent (Query Expansion + Filter)"]
        RET_AGENT --> RRF["HybridRetriever (Reciprocal Rank Fusion k=60)"]
        VEC --> RRF
        BM25 --> RRF
        RRF --> EVIDENCE["Ranked Evidence Passages (File, Page, Chunk ID)"]
    end

    subgraph Agents["3. Multi-Agent Orchestration (LangGraph)"]
        ORCH["Orchestrator / Planner"] --> RET_AGENT
        EVIDENCE --> EXT["Extraction Agent (Group Specialists)"]
        EXT --> ADD["Addendum Reconciliation Agent"]
        ADD --> VAL{"Validator / Critic Agent"}
        VAL -- "Failed Validation (Retries < 2)" --> EXT
        VAL -- "Validated" --> FIN["Finalize Node"]
        EVIDENCE --> QA["Q&A Agent"]
        QA --> FIN
    end

    subgraph Outputs["4. Structured Deliverables"]
        FIN --> JSON["Structured JSON (20 Fields + Citations + Confidence)"]
        FIN --> QA_ANS["Natural Language Answer (Page Citations)"]
        FIN --> TELEM[("Unified Telemetry (data/telemetry.db)")]
    end
```

---

## I. Design Decisions & Technical Justifications

### 1. Chunking Strategy & Size Justification
- **Chunk Size (~600 tokens / 2,400 chars) with 80-token overlap**: RFPs contain dense legal clauses, technical specification matrices, and administrative instructions. A 600-token window is sufficiently large to encapsulate complete procurement clauses or specification tables without chunk truncation, yet compact enough to prevent semantic dilution during dense vector embedding.
- **Strict Page Provenance**: Chunks never cross physical PDF page boundaries (`page_number` is 1-indexed physical page). This prevents citation ambiguity and guarantees that any cited excerpt maps to an exact physical page.
- **Section-Aware HTML Chunking**: For web portal pages (BidNet Direct), chunking segments by semantic HTML headings (`<section>`, `<h3>`, `<dt>/<dd>`) preserving key-value attribute pairings.

### 2. Embedding Model Choice
- **Primary Embedding**: `all-MiniLM-L6-v2` (384-dimensional dense embeddings) deployed locally via ChromaDB.
- **Justification**:
  - Extremely fast query inference (~5ms per query with our LRU query embedding cache).
  - High semantic retrieval accuracy on dense domain texts without consuming external API rate limits or incurring per-token embedding fees.
  - Zero external dependency for retrieval; functions completely offline in air-gapped CI and Docker environments.
  - Clean fallback to Chroma's default ONNX embedding engine if sentence-transformers is not natively present.

### 3. Retrieval Strategy: Hybrid Reciprocal Rank Fusion (RRF)
- **Problem**: Dense embeddings frequently misplace exact alphanumeric procurement identifiers (e.g. `JA-207652`, `WD22TB4`, `E20P4600040`, `BPM044557`, `Core Ultra 5 125U`), while keyword-only search fails on semantic paraphrasing (e.g. "deadline" vs "proposals must be received no later than").
- **Solution**: We implement dual-channel retrieval merging dense vector search (cosine distance) and sparse BM25Okapi keyword search via Reciprocal Rank Fusion ($k=60$):
  $$\text{RRF Score}(d) = \frac{w_{\text{dense}}}{60 + r_{\text{dense}}(d)} + \frac{w_{\text{sparse}}}{60 + r_{\text{sparse}}(d)}$$
  with $w_{\text{dense}}=0.6$ and $w_{\text{sparse}}=0.4$.

### 4. Agent Framework: LangGraph State Machine
- **Choice**: LangGraph state machine with cyclic feedback loops (`rfp_intelligence/agents/graph.py`).
- **Justification**:
  - Unlike naive linear chains, LangGraph provides an explicit, inspectable `AgentState` object holding execution plans, retrieved evidence by group, draft fields, addendum changes, and validation results.
  - Enables an automated **feedback loop**: when the Validator Agent flags a missing citation or format discrepancy, the orchestrator triggers targeted re-retrieval and re-extraction (bounded by `max_retries=2` to prevent infinite loops).
  - Every agent step emits structured execution telemetry and correlated traces to `logs/agents.jsonl` and `data/telemetry.db`.

### 5. Prompt Engineering, LLM Provider Strategy & Guardrails

- **Grounding Mandate**: Prompts explicitly forbid speculative answering. If a parameter is not explicitly found in the retrieved evidence passages, the model is instructed to output `value: null` with `notes: "Not found in documents"`.
- **Primary LLM Provider — Google Gemini**: Gemini (`gemini-3.5-flash`, configurable via `GEMINI_MODEL`) is the primary live LLM provider for extraction, retrieval-assisted Q&A, and answer generation.
- **Optional Secondary Provider — Groq**: When `GROQ_API_KEY` is configured in `.env`, the system can use Groq (`qwen/qwen3.8-27b`) as a fallback during supported network or rate-limit interruptions. This provides an alternative inference path when the primary provider is temporarily unavailable.
- **Fail-Fast & Data Integrity**: Gemini quota exhaustion (`429 RESOURCE_EXHAUSTED`) is classified explicitly. The system avoids silently replacing live inference with `MockLLMService` in production and protects previously saved extraction results from being overwritten by failed runs.
- **Mock LLM Isolation**: `MockLLMService` is reserved for deterministic unit tests and offline regression testing. It is not used as an automatic fallback for live production requests.
---

## J. Retrieval Evaluation Benchmarks

The repository includes two distinct, reproducible evaluation suites measuring different layers of the retrieval hierarchy:

### 1. Canonical 16-Question Passage Benchmark (`eval/golden_questions.json`)
As mandated by PRD Section 6.4, pure passage retrieval performance was evaluated over 16 gold question-passage pairs covering both `Bid1` and `Bid2` via `python eval/evaluate.py`:

| Configuration | Recall@1 | Recall@3 | Recall@5 | MRR@10 |
| :--- | :---: | :---: | :---: | :---: |
| **Vector-Only (Dense all-MiniLM-L6-v2)** | 31.25% (5/16) | 50.00% (8/16) | 68.75% (11/16) | 0.4350 |
| **Hybrid Retrieval (RRF Dense + BM25)** | **31.25% (5/16)** | **56.25% (9/16)** | **68.75% (11/16)** | **0.4904** |

- **Exact Identifier Precision**: BM25 keyword matching provides decisive rank elevation for exact part numbers, model numbers, and RFP IDs (`JA-207652`, `WD22TB4`, `E20P4600040`).
- **Semantic Generalization**: Vector retrieval captures conceptual intent for logistical queries such as contract term renewals and pre-proposal meeting schedules.
- **RRF Synergy**: Hybrid RRF achieves superior Mean Reciprocal Rank (MRR@10 of 0.4904 vs 0.4350) and higher top-3 precision (+6.25% Recall@3).

### 2. Multi-Document Agent Regression Benchmark (`eval/qa_regression_questions.json`)
Evaluated via `python eval/evaluate_qa_regression.py` over 14 complex, multi-document procurement queries (plus 1 ungrounded negative control query) testing whether all required source documents reach the agent prompt through `RetrievalAgent.retrieve_for_qa()`:

| Retrieval Mode | Recall@1 | Recall@3 | Recall@5 | MRR@10 | All-Sources Coverage |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Vector Only** | 64.29% | 78.57% | 92.86% | 0.7483 | 92.86% |
| **Keyword (BM25) Only** | 50.00% | 85.71% | 85.71% | 0.6548 | 78.57% |
| **Standard Hybrid (RRF)** | 64.29% | 85.71% | 100.00% | 0.7702 | 100.00% |
| **Enhanced Multi-Doc Hybrid** | **57.14%** | **92.86%** | **92.86%** | **0.7245** | **100.00%** |

---

## K. Developer Reference

### Project Directory Structure
```text
RFP-Intelligence-Platform/
├── Dockerfile                    # Multi-stage container build (api on :8000, ui on :8501)
├── docker-compose.yml            # Container orchestration with health checks and volume persistence
├── .github/workflows/ci.yml      # CI pipeline: test, index, eval, report generation, artifact upload
├── config/
│   └── company_profile.yaml      # Configurable capabilities for Go/No-Go assessment
├── main.py                       # CLI entry point (index, extract, ask, search, serve, --bid)
├── streamlit_app.py              # Consolidated single-page user interface
├── scripts/                      # Automated production report & benchmark scripts
│   ├── generate_all_reports.py   # Generates all 6 deliverable reports & runs evaluation
│   └── export_reports.py         # Exports markdown reports to standalone artifacts
├── eval/                         # Evaluation benchmarks & golden question datasets
│   ├── evaluate.py               # 16-pair passage retrieval evaluation
│   ├── evaluate_qa_regression.py # 14-question multi-doc agent retrieval benchmark
│   ├── golden_questions.json     # PRD 16 gold question-passage pairs
│   └── qa_regression_questions.json # Multi-document regression test queries
├── src/
│   └── rfp_intelligence/
│       ├── config.py             # Pydantic Settings and path configuration
│       ├── schemas.py            # Pydantic models for chunks, citations, extractions, Q&A
│       ├── observability.py      # Rotating file logging and correlation ID tracking
│       ├── telemetry/
│       │   └── tracker.py        # SQLite unified execution telemetry and cost calculation
│       ├── compliance/
│       │   └── go_no_go.py       # Deterministic Go/No-Go suitability assessment engine
│       ├── api/
│       │   └── routes.py         # FastAPI endpoints (/health, /bids, /upload, /index, /search, /extract, /ask, /compliance, /telemetry)
│       ├── ingestion/
│       │   ├── parser.py         # PyMuPDF and BeautifulSoup parser with low-text detection
│       │   ├── chunker.py        # Token-bounded, layout-aware document chunker
│       │   ├── pipeline.py       # Incremental indexing pipeline with SHA-256 hash manifest
│       │   └── bid_registry.py   # Authoritative bid lifecycle discovery & status tracking
│       ├── search/
│       │   ├── vector_store.py   # Persistent ChromaDB vector store
│       │   ├── keyword_store.py  # BM25 tokenized keyword search
│       │   ├── hybrid_retriever.py # Reciprocal Rank Fusion (RRF) search engine
│       │   └── semantic_cache.py # Semantic and exact Q&A response caching
│       ├── llm/
│       │   ├── client.py         # Gemini primary live LLM service with fail-fast 429 & optional Groq
│       │   └── mock.py           # Deterministic offline mock service for unit testing
│       └── agents/
│           ├── state.py          # LangGraph typed workflow state
│           ├── graph.py          # StateGraph workflow assembly (extraction & Q&A)
│           ├── retrieval_agent.py # Multi-group query expansion
│           ├── extraction_agent.py# 20-field structured extraction
│           ├── addendum_agent.py # Addendum override reconciliation
│           ├── validator_agent.py # Citation ground truth verification
│           └── qa_agent.py       # Cited natural-language answer synthesis
├── tests/                        # Automated pytest unit, regression, cache, and compliance tests
├── data/
│   ├── raw/                      # Server-side storage for raw bid documents
│   ├── index/                    # ChromaDB, BM25, and manifest.json storage
│   └── telemetry.db              # SQLite execution telemetry and cost database
├── logs/                         # Rotating server logs (app.log) and agent traces (agents.jsonl)
├── outputs/                      # Saved extraction JSON outputs (Bid1.json, Bid2.json)
└── reports/                      # Submission-ready reports
    ├── sample_qa_log.md          # 20 live cited Q&As with review notes
    ├── sample_qa_log.pdf         # Printable PDF version of sample Q&A log
    ├── agent_trace_extraction.md # Full trace of real Bid1 extraction run
    ├── agent_trace_extraction.json # Structured JSON of agent trace
    ├── retrieval_evaluation.md   # Retrieval benchmark report (vector vs BM25 vs hybrid)
    └── retrieval_evaluation.json # Machine-readable retrieval metrics
```

### API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Returns service status, model configuration, and indexed document count. |
| `GET` | `/bids` | Returns authoritative list of bids with lifecycle status (`uploaded`, `indexed`, `extracted`, `failed`). |
| `POST` | `/upload` | Securely uploads and extracts multipart ZIP archives to `data/raw/<bid_id>`. |
| `POST` | `/index` | Discovers and indexes PDF and HTML documents incrementally. |
| `GET` | `/search` | Executes hybrid, vector, or keyword search with metadata filtering. |
| `POST` | `/ask` | Answers natural language questions with page citations and cache provenance. |
| `POST` | `/extract` | Runs the multi-agent LangGraph workflow to extract all 20 fields (served from cache in <15ms if available). |
| `POST` | `/cache/clear` | Clears all cached Q&A responses from Chroma `rfp_qa_cache`. |
| `GET` | `/telemetry/latest` | Retrieves recent unified execution records from `data/telemetry.db`. |
| `GET` | `/telemetry/export` | Exports execution telemetry to downloadable CSV or JSON format. |
| `POST` | `/compliance/go-no-go` | Evaluates procurement suitability against configured company capabilities. |

### Running the Test Suite
Run all unit, security, cache, and compliance tests offline:
```powershell
.\.venv\Scripts\pytest.exe -v
```

### CI Pipeline & Quality Gate (`.github/workflows/ci.yml`)
The platform includes an automated GitHub Actions CI pipeline executing on every push and pull request:
1. **Environment Setup**: Installs Python 3.12, system dependencies (`tesseract-ocr`, `tesseract-ocr-eng`), and Python packages (`requirements.txt` + `pip install -e .`).
2. **Offline Test Suite**: Executes 245+ automated tests via `pytest -v --tb=short` using deterministic fixtures and `MockLLMService` without requiring live API keys.
3. **Corpus Indexing**: Builds fresh Chroma vector and BM25 keyword indexes from raw documents via `python main.py index --force`.
4. **Reproducible Report Generation**: Executes `python scripts/generate_all_reports.py` generating all 6 deliverable reports in `reports/` (Markdown, PDF, and JSON traces).
5. **Quality Gate Verification**: Asserts that enhanced multi-document hybrid retrieval meets strict PRD thresholds:
   - `all_sources_coverage_rate >= 0.90` (verified at 100%)
   - `recall_at_5 >= 0.85` (verified at 92.86%)
6. **Artifact Storage**: Automatically uploads the `reports/` directory as downloadable GitHub Actions build artifacts (14-day retention).

### Adding a New Bid
To add a new solicitation (e.g. `Bid3`):
1. **Via UI**: In Section B, upload `Bid3.zip`.
2. **Via Filesystem**: Place your PDF or HTML files inside `data/raw/Bid3/`.
3. In Section C, click **"Run Document Indexing"**. The new bid is immediately searchable and ready for extraction without any code changes.
