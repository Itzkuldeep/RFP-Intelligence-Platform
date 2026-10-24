"""Deterministic regression tests for the SYNTHETIC Bid3_Test / Bid4_Test fixtures.

Runs the real parser, ingestion, indexer, retriever and LangGraph workflow against the generated
documents, using an isolated tmp index and an injected gold-grounded fake LLM. These tests verify
pipeline plumbing and citation grounding; they do NOT measure live Gemini answer quality
(see test_additional_bid_fixtures_live.py).
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "fixtures" / "additional_bids"))
import fixture_tools as ft  # noqa: E402

from rfp_intelligence.config import settings  # noqa: E402
from rfp_intelligence.ingestion.parser import DocumentParser  # noqa: E402
from rfp_intelligence.ingestion.pipeline import IngestionPipeline  # noqa: E402
from rfp_intelligence.schemas import REQUIRED_FIELDS, BidExtractionResult  # noqa: E402
from rfp_intelligence.search.hybrid_retriever import HybridRetriever  # noqa: E402
from rfp_intelligence.search.keyword_store import KeywordStore  # noqa: E402
from rfp_intelligence.search.vector_store import VectorStore  # noqa: E402

EXPECTED_CHUNKS = {"Bid3_Test": 18, "Bid4_Test": 21}
QA = ft.load_qa()
REGISTRY = ft.evidence_registry()
GOLD = {b: ft.load_gold(b) for b in ft.BIDS}

# Known, documented gaps (see tests/fixtures/additional_bids/README.md "Defects found").
KNOWN_RETRIEVAL_GAPS = {"QA-B3-05", "QA-B4-01"}
KNOWN_EXTRACTION_MISSES = {"Bid3_Test": {"Delivery Date", "Bid Summary"}, "Bid4_Test": {"Model_no", "Bid Summary"}}
PARTIAL_OVERRIDE_FIELDS = {"Bid4_Test": {"Product Specification", "Part_no"}}


@pytest.fixture(scope="module")
def sources():
    return ft.ensure_sources()


@pytest.fixture(scope="module")
def index_dirs(tmp_path_factory, sources):
    root = tmp_path_factory.mktemp("fixture_index")
    dirs = {"chroma": str(root / "chroma"), "bm25": str(root / "bm25"), "manifest": str(root / "manifest.json")}
    retriever = HybridRetriever(vector_store=VectorStore(dirs["chroma"]), keyword_store=KeywordStore(dirs["bm25"]))
    for bid_id, chunks in IngestionPipeline(manifest_path=dirs["manifest"]).process_all_bids(sources).items():
        retriever.index_chunks(chunks)
    return dirs


def _retriever(dirs):
    return HybridRetriever(vector_store=VectorStore(dirs["chroma"]), keyword_store=KeywordStore(dirs["bm25"]))


@pytest.fixture(scope="module")
def retriever(index_dirs):
    return _retriever(index_dirs)


@pytest.fixture(scope="module")
def isolated_runtime(index_dirs):
    """Keep run_qa's semantic cache and telemetry away from production data."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "CHROMA_PERSIST_DIR", index_dirs["chroma"])
        mp.setattr(settings, "SEMANTIC_CACHE_ENABLED", False)
        try:
            from rfp_intelligence.telemetry.tracker import tracker
            mp.setattr(tracker, "record_execution", lambda **kw: None)
        except ImportError:
            pass
        yield


@pytest.fixture(scope="module")
def units():
    return {b: ft.parsed_units(b) for b in ft.BIDS}


# --- discovery, parsing, metadata -------------------------------------------------------
def test_discovery_finds_both_fixture_bids(sources):
    found = {b for b, _ in IngestionPipeline(manifest_path=str(sources / "unused.json")).discover_bid_folders(sources)}
    assert set(ft.BIDS) <= found


@pytest.mark.parametrize("bid_id", ft.BIDS)
def test_parsed_doc_types_pages_and_addendum_numbers(sources, bid_id):
    parser = DocumentParser()
    for doc in GOLD[bid_id]["fixture_metadata"]["documents"]:
        parsed = parser.parse_file(sources / bid_id / doc["file"])
        assert parsed, doc["file"]
        assert {p.doc_type for p in parsed} == {doc["expected_doc_type"]}, doc["file"]
        assert {p.addendum_number for p in parsed} == {doc["expected_addendum_number"]}, doc["file"]
        if doc["format"] == "pdf":
            assert [p.page_number for p in parsed] == list(range(1, doc["pages"] + 1)), doc["file"]
            assert all("SYNTHETIC EVALUATION FIXTURE" in p.text for p in parsed)
        else:
            assert all(p.page_number is None and p.section for p in parsed)


def test_addendum_number_parsed_from_no_style_filename(sources):
    parsed = DocumentParser().parse_file(sources / "Bid4_Test" / "SYN-MLPHL-26-0088_Addendum_No_2.pdf")
    assert {p.addendum_number for p in parsed} == {2}


# --- gold dataset integrity ----------------------------------------------------------------
@pytest.mark.parametrize("eid", sorted(REGISTRY))
def test_gold_evidence_quote_is_on_cited_page(units, eid):
    ev = REGISTRY[eid]
    assert ft.quote_on_unit(ev["quote"], ev["file"], ev["page"], ev.get("section"), units[ev["bid_id"]]), eid


@pytest.mark.parametrize("bid_id", ft.BIDS)
def test_gold_extraction_schema_and_explicit_nulls(units, bid_id):
    gold = GOLD[bid_id]
    BidExtractionResult.model_validate(gold)
    assert set(gold["fields"]) == set(REQUIRED_FIELDS)
    for name, f in gold["fields"].items():
        if name in gold["fixture_metadata"]["null_fields"]:
            assert f["value"] is None and f["sources"] == [] and f.get("notes"), name
        else:
            assert f["value"] and f["sources"] and set(f["evidence_ids"]) <= set(gold["evidence"]), name
            for s in f["sources"]:
                assert ft.quote_on_unit(s["quote"], s["file"], s["page"], s.get("section"), units[bid_id]), name
    for c in gold["addendum_changes"]:
        assert set(c["original_evidence_ids"] + c["new_evidence_ids"]) <= set(gold["evidence"])


def test_qa_gold_integrity():
    qs = QA["questions"]
    assert len(qs) >= 15 and len({q["id"] for q in qs}) == len(qs)
    assert any(q["expect_abstention"] for q in qs)
    for q in qs:
        ids = q["required_evidence_ids"] + q.get("supporting_evidence_ids", []) + sum(q.get("alternate_evidence_ids", {}).values(), [])
        assert set(ids) <= set(REGISTRY), q["id"]
        if q["expect_abstention"]:
            assert not q["required_evidence_ids"]
        if q["category"] == "original_vs_revised":
            files = {REGISTRY[e]["file"] for e in q["required_evidence_ids"]}
            assert any("Addendum" in f for f in files) and any("Addendum" not in f for f in files), q["id"]


# --- indexing, persistence, isolation, ranking ---------------------------------------------
def test_index_counts_persist_reload_and_skip_unchanged(index_dirs, sources):
    reloaded = _retriever(index_dirs)
    counts = {}
    for c in reloaded.keyword_store.chunks_map.values():
        counts[c.bid_id] = counts.get(c.bid_id, 0) + 1
    assert counts == EXPECTED_CHUNKS
    assert reloaded.vector_store.collection.count() == sum(EXPECTED_CHUNKS.values())
    again = IngestionPipeline(manifest_path=index_dirs["manifest"]).process_all_bids(sources)
    assert sum(len(c) for c in again.values()) == 0


@pytest.mark.parametrize("query,bid_id,mode,file_suffix,page", [
    ("VX-2400-48P-NA", "Bid3_Test", "keyword", "_Technical_Specifications.pdf", 1),
    ("OCV-27M-4K", "Bid4_Test", "keyword", "_Attachment_1_Workstation_Spec_Sheet.pdf", 2),
    ("revised proposal due date addendum", "Bid3_Test", "hybrid", "_Addendum_1.pdf", 1),
])
def test_search_ranking(retriever, query, bid_id, mode, file_suffix, page):
    top = retriever.search(query, bid_id=bid_id, top_k=3, mode=mode)
    assert top and top[0].file_name.endswith(file_suffix) and top[0].page_number == page, [(r.file_name, r.page_number) for r in top]


@pytest.mark.parametrize("bid_id", ft.BIDS)
def test_search_is_bid_isolated(retriever, bid_id):
    for q in ("due date", "warranty", "payment terms", "part number"):
        assert {r.bid_id for r in retriever.search(q, bid_id=bid_id, top_k=8)} == {bid_id}


def test_resolve_effective_bid_for_unseen_ids(retriever):
    from rfp_intelligence.agents.retrieval_agent import RetrievalAgent
    agent = RetrievalAgent(retriever)
    assert agent.resolve_effective_bid(None, "What is the due date for Bid3_Test?") == ("Bid3_Test", ["Bid3_Test"], False)
    eff, targets, cmp_ = agent.resolve_effective_bid(None, "Compare payment terms in Bid3_Test and Bid4_Test")
    assert eff is None and sorted(targets) == list(ft.BIDS) and cmp_
    _, targets, cmp_ = agent.resolve_effective_bid(None, "Compare the warranty terms of both bids")
    assert cmp_ and sorted(targets) == list(ft.BIDS)


@pytest.mark.parametrize("q", QA["questions"], ids=[q["id"] for q in QA["questions"]])
def test_qa_retrieval_evidence_coverage(retriever, request, q):
    if q["id"] in KNOWN_RETRIEVAL_GAPS:
        request.applymarker(pytest.mark.xfail(strict=True, reason="Known gap: required page not in top-8 (B3 RFP p3 / B4 RFQ cover p1)"))
    from rfp_intelligence.agents.retrieval_agent import RetrievalAgent
    chunks = RetrievalAgent(retriever).retrieve_for_qa(q["bid_filter"], q["question"], top_k=8)
    allowed = set(q.get("compare_bids") or [q["bid_filter"]])
    assert {c["bid_id"] for c in chunks} <= allowed
    assert ft.evidence_coverage(q, chunks, REGISTRY)["missing"] == []


# --- LangGraph workflow with injected fake LLM ---------------------------------------------
@pytest.fixture(scope="module")
def extraction_reports(retriever, isolated_runtime, units):
    from rfp_intelligence.agents.graph import run_extraction
    out = {}
    for bid_id in ft.BIDS:
        result = run_extraction(bid_id, retriever=retriever, llm_service=ft.GoldGroundedFakeLLM())
        out[bid_id] = (result, ft.compare_extraction(GOLD[bid_id], result, units[bid_id]))
    return out


@pytest.mark.parametrize("bid_id", ft.BIDS)
def test_fake_extraction_matches_gold(extraction_reports, bid_id):
    result, report = extraction_reports[bid_id]
    BidExtractionResult.model_validate(result)
    s = report["summary"]
    assert s["hallucinated_value"] == 0 and s["spurious_addendum_changes"] == 0
    assert s["addendum_changes_matched"] == s["addendum_changes_expected"]
    missed = {n for n, f in report["fields"].items() if f["status"] == "missed_value"}
    mismatched = {n for n, f in report["fields"].items() if f["status"] == "value_mismatch"}
    assert missed <= KNOWN_EXTRACTION_MISSES[bid_id]
    assert mismatched <= PARTIAL_OVERRIDE_FIELDS.get(bid_id, set())
    for name, f in report["fields"].items():
        if f["status"] == "value_match":
            assert f["citation_page_match"] and f["citation_quotes_verified"], name


def test_addendum_overrides_bid3_due_date_only(extraction_reports):
    b3, _ = extraction_reports["Bid3_Test"]
    assert "october 22, 2026" in ft.norm(b3["fields"]["Due Date"]["value"])
    b4, _ = extraction_reports["Bid4_Test"]
    assert "december 3, 2026" in ft.norm(b4["fields"]["Due Date"]["value"])
    assert not any(c["field_name"] == "Due Date" for c in b4["addendum_changes"])


@pytest.mark.parametrize("field", sorted(PARTIAL_OVERRIDE_FIELDS["Bid4_Test"]))
def test_addendum_override_preserves_unchanged_parts(extraction_reports, field):
    assert extraction_reports["Bid4_Test"][1]["fields"][field]["status"] == "value_match"


@pytest.mark.parametrize("q", QA["questions"], ids=[q["id"] for q in QA["questions"]])
def test_fake_qa_answers_grounded(retriever, isolated_runtime, units, request, q):
    if q["id"] in KNOWN_RETRIEVAL_GAPS:
        request.applymarker(pytest.mark.xfail(strict=True, reason="Known retrieval gap"))
    from rfp_intelligence.agents.graph import run_qa
    resp = run_qa(q["question"], bid_id=q["bid_filter"], retriever=retriever, llm_service=ft.GoldGroundedFakeLLM(), use_cache=False)
    score = ft.score_qa_response(q, resp, QA["abstention_phrases"], units)
    assert not score["cross_bid_contamination"] and score["citations_valid"]
    assert score["passed"], score


# --- comparison logic and generalization guards ---------------------------------------------
def test_comparison_status_on_gold_values():
    from ui.pages.comparison import determine_match_status
    f3, f4 = GOLD["Bid3_Test"]["fields"], GOLD["Bid4_Test"]["fields"]
    assert determine_match_status(f3["Payment Terms"]["value"], f4["Payment Terms"]["value"]) == "Different"
    assert determine_match_status(f3["Contract or Cooperative to use"]["value"], f4["Contract or Cooperative to use"]["value"]).startswith("Missing from")
    assert determine_match_status(f3["Pre Bid Meeting"]["value"], f4["Pre Bid Meeting"]["value"]).startswith("Missing from")
    assert determine_match_status(f3["Title"]["value"], f3["Title"]["value"]) == "Same"


def test_no_fixture_specific_hardcoding_in_src():
    src = Path(__file__).parents[1] / "src"
    banned = re.compile(r"SYN-HV|SYN-MLPHL|Veltrix|Orvane|LRCPA|Harrowgate|Meridian Lakes|Bid3_Test|Bid4_Test")
    hits = [str(p) for p in src.rglob("*.py") if banned.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert hits == []
    assert "July 9" not in (src / "rfp_intelligence" / "agents" / "addendum_agent.py").read_text(encoding="utf-8")
