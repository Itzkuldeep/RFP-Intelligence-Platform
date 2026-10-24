# Additional bid fixtures: Bid3_Test and Bid4_Test (SYNTHETIC)

These are **synthetic evaluation fixtures**. Every agency, person, product, phone number and email in them is fictional. They are not real solicitations and create no legal obligation. Each PDF page footer reads `SYNTHETIC EVALUATION FIXTURE - NOT AN ACTUAL SOLICITATION`, and the PDF metadata and HTML pages carry the same notice.

They test whether the platform handles unseen procurement documents (new layouts, IDs, vocabulary, addendum styles) **without code changes**.

## Layout

| Path | Purpose |
|------|---------|
| `generate_fixtures.py` | Deterministic generator (PyMuPDF). Output is byte-identical on rerun. |
| `Bid3_Test/gold_extraction.json`, `Bid4_Test/gold_extraction.json` | Hand-derived gold for all 20 fields, the addendum changes, and an evidence registry (`B3-Exx` / `B4-Exx`: file, physical page or HTML section, verbatim quote). |
| `qa_gold.json` | 21 gold questions (3 require abstention), each with a bid filter, expected facts, required sources, pages or sections, and evidence IDs. |
| `fixture_tools.py` | Gold loading, evidence verification against real parser output, fact-based scoring, and `GoldGroundedFakeLLM`. |
| `run_fixture_pipeline.py` | Runs the real pipeline against an isolated index. |
| `data/tests/fixtures/additional_bids/<bid>/` | Generated source documents (regenerated automatically if missing). |

The gold was written by hand from the generator's text. It was not taken from application or LLM output. Every gold quote is verified verbatim against `DocumentParser` output in `tests/test_additional_bid_fixtures.py`.

## Documents

**Bid3_Test** (`SYN-HV-NET-2026-031`) is an office network refresh for a fictional regional authority, with Veltrix switches and access points.

- Base RFP (6 pages), technical specifications (4 pages), Addendum 1 (2 pages), and an HTML bid information page (6 sections).
- Addendum 1 moves the due date from Oct 15, 2026 to **Oct 22, 2026 at 2:00 PM ET**. The HTML page still shows the stale Oct 15 date.
- Other traps:
  - There is no bid bond, but there is a 100% performance bond.
  - The pre-proposal conference is recommended, not mandatory.
  - Installation terms are split across two documents.
  - Several model numbers are near-identical.
- The contract vehicle is absent, so that field is null.

**Bid4_Test** (`SYN-MLPHL-26-0088`) is a public health lab RFQ for fictional Orvane workstations and displays.

- RFQ (5 pages), workstation spec sheet (3), pricing schedule (2), vendor affidavits (2), Addendum No. 1 (1, Q&A confirming the due date is unchanged), Addendum No. 2 (2), and an HTML procurement notice (6 sections).
- Addendum No. 2 raises the quantities (24 to 30 workstations, 48 to 60 displays), raises memory from 32 to 64 GB, and changes the part number from OLS-T7-32-W11 to OLS-T7-64-W11.
- Other traps:
  - Part numbers appear only in the spec sheet.
  - CLIN 0003 (UPS) is optional.
  - Form D is optional while Forms A–C are mandatory.
- There is no pre-bid meeting, so that field is null.

## Commands

All runner commands use `data/tests/fixture_index/` and `data/tests/fixture_outputs/`. They refuse to start if the index paths fall outside that directory. They also disable the semantic Q&A cache and send telemetry to the fixture directory. The production `data/index/` and `outputs/` folders are never written.

```powershell
.\.venv\Scripts\python.exe tests\fixtures\additional_bids\generate_fixtures.py
.\.venv\Scripts\python.exe tests\fixtures\additional_bids\run_fixture_pipeline.py index
.\.venv\Scripts\python.exe tests\fixtures\additional_bids\run_fixture_pipeline.py retrieval-eval
.\.venv\Scripts\python.exe tests\fixtures\additional_bids\run_fixture_pipeline.py extract --bid-id Bid3_Test --fake
.\.venv\Scripts\python.exe tests\fixtures\additional_bids\run_fixture_pipeline.py qa-eval --fake
# live Gemini (quota-consuming):
.\.venv\Scripts\python.exe tests\fixtures\additional_bids\run_fixture_pipeline.py extract --bid-id Bid3_Test
.\.venv\Scripts\python.exe tests\fixtures\additional_bids\run_fixture_pipeline.py qa-eval --ids QA-B3-02,QA-B4-02

.\.venv\Scripts\python.exe -m pytest tests\test_additional_bid_fixtures.py -q
$env:RFP_LIVE_FIXTURE_TESTS="1"; .\.venv\Scripts\python.exe -m pytest tests\test_additional_bid_fixtures_live.py -q
```

Reports are written to `reports/fixture_validation/`.

**Mock vs live:** `--fake` and `test_additional_bid_fixtures.py` inject `GoldGroundedFakeLLM`. It returns a gold value only when that value's verbatim evidence reached the prompt. That tests retrieval, agent wiring, addendum reconciliation and citation plumbing. It says **nothing** about live Gemini answer quality, which only the opt-in live tests measure.

## Defects found

Fixed with general-purpose changes, none of which name a fixture:

1. `parser.py`: "Addendum No. 2" was parsed as addendum 1. The number regex now accepts `No.` / `Number` / `#`.
2. `retrieval_agent.py`: comparisons were hard-coded to Bid1/Bid2, and bid IDs named in a question were not inferred. Indexed bid IDs are now used.
3. `addendum_agent.py`: a hard-coded Bid1 "July 9, 2024" quote fallback was removed.
4. `addendum_agent.py`: partial addendum overrides now merge with `current_val` when `orig_val` is a substring, preserving unchanged parts and specifications.
8. `retrieval_agent.py`: independent Q&A query expansion branches prevent "deadline" from shadowing "delivery", and Bid2-specific phrases ("within 45 days of award", "Net 30 ... 10 days") were replaced with general procurement terminology.
9. `ui/pages/comparison.py`, `ui/pages/search.py`, `ui/pages/extraction.py`, `ui/pages/assistant.py`: bid selectors and comparisons dynamically discover bids via `client.list_available_bids()`. `determine_match_status` accepts custom bid names defaulting to `Bid1` and `Bid2`.
10. `parser.py`, `vector_store.py`, `keyword_store.py`, `hybrid_retriever.py`, `pipeline.py`: HTML addenda are checked prior to web page classification. `delete_by_file` accepts an optional `bid_id` to isolate file removals to specific bids.
11. `graph.py`, `semantic_cache.py`, `conftest.py`: `run_qa` infers cache persistence directory from retriever when not explicitly supplied. `SemanticQACache` uses its local manifest path, and tests isolate or disable the cache so production Chroma is never polluted during test runs.
12. `api/routes.py`, `ui/api_client.py`: `/telemetry/latest` verified and covered with client tests.

Documented, not fixed (architectural trade-offs / deferred reindexing):

5. Extraction retrieval uses Bid1/Bid2-flavoured queries ("laptop chromebook dock", "white glove asset tagging") with an 8-chunk cap per group. The cover page and some body pages never reach the prompt, so Bid3 Delivery Date and Bid Summary and Bid4 Model_no and Bid Summary are missed. Retuning would change Bid1/Bid2 behaviour, so it needs a live re-evaluation.
6. Q&A retrieval misses the Bid3 base RFP page 3 delivery clause (QA-B3-05) and the Bid4 RFQ cover page and HTML summary for "solicitation number" (QA-B4-01). Strict xfail.
7. The chunker effectively emits one chunk per page (`clean_text` strips the blank lines it splits on), so long pages are truncated by the MiniLM embedder. Fixing this needs a production reindex.
