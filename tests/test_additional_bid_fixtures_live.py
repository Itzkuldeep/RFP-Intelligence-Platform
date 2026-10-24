"""OPTIONAL LIVE GEMINI smoke tests for the synthetic Bid3_Test / Bid4_Test fixtures.

Skipped unless RFP_LIVE_FIXTURE_TESTS=1 and GEMINI_API_KEY is configured. These call the real
Gemini API (quota-consuming) against an isolated tmp index; results reflect live model quality
and may vary run to run. Quota/rate-limit responses skip rather than fail.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "fixtures" / "additional_bids"))
import fixture_tools as ft  # noqa: E402

from rfp_intelligence.config import settings  # noqa: E402

pytestmark = pytest.mark.skipif(
    os.getenv("RFP_LIVE_FIXTURE_TESTS") != "1" or not settings.GEMINI_API_KEY,
    reason="Live Gemini fixture smoke tests are opt-in: set RFP_LIVE_FIXTURE_TESTS=1",
)
QUOTA = ("QUOTA_EXHAUSTED", "RATE_LIMITED")
SMOKE_IDS = ("QA-B3-02", "QA-B4-02", "QA-B3-10", "QA-X-02")


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    from rfp_intelligence.ingestion.pipeline import IngestionPipeline
    from rfp_intelligence.llm.client import LLMService
    from rfp_intelligence.search.hybrid_retriever import HybridRetriever
    from rfp_intelligence.search.keyword_store import KeywordStore
    from rfp_intelligence.search.vector_store import VectorStore
    root = tmp_path_factory.mktemp("live_fixture_index")
    retriever = HybridRetriever(vector_store=VectorStore(str(root / "chroma")), keyword_store=KeywordStore(str(root / "bm25")))
    for chunks in IngestionPipeline(manifest_path=str(root / "manifest.json")).process_all_bids(ft.ensure_sources()).values():
        retriever.index_chunks(chunks)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "CHROMA_PERSIST_DIR", str(root / "chroma"))
        mp.setattr(settings, "SEMANTIC_CACHE_ENABLED", False)
        try:
            from rfp_intelligence.telemetry.tracker import tracker
            mp.setattr(tracker, "record_execution", lambda **kw: None)
        except ImportError:
            pass
        yield retriever, LLMService()


@pytest.mark.parametrize("qid", SMOKE_IDS)
def test_live_gemini_qa_smoke(live, qid):
    from rfp_intelligence.agents.graph import run_qa
    retriever, llm = live
    qa = ft.load_qa()
    q = next(q for q in qa["questions"] if q["id"] == qid)
    resp = run_qa(q["question"], bid_id=q["bid_filter"], retriever=retriever, llm_service=llm, use_cache=False)
    if resp.get("error_category") in QUOTA:
        pytest.skip(f"Gemini quota: {resp['error_category']}")
    units = {b: ft.parsed_units(b) for b in ft.BIDS}
    score = ft.score_qa_response(q, resp, qa["abstention_phrases"], units)
    assert not score["cross_bid_contamination"]
    assert score["passed"], score


def test_live_gemini_extraction_smoke(live):
    from rfp_intelligence.agents.graph import run_extraction
    retriever, llm = live
    from rfp_intelligence.llm.client import GeminiError
    try:
        result = run_extraction("Bid3_Test", retriever=retriever, llm_service=llm)
    except GeminiError as e:
        if e.category in QUOTA:
            pytest.skip(f"Gemini quota: {e.category}")
        raise
    report = ft.compare_extraction(ft.load_gold("Bid3_Test"), result, ft.parsed_units("Bid3_Test"))
    assert report["summary"]["hallucinated_value"] == 0, report["summary"]
    assert "october 22, 2026" in ft.norm(result["fields"]["Due Date"]["value"])
