"""Regression and integration tests for dynamic bid discovery, lifecycle management, and selector consistency."""
import io
import json
import zipfile
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from fastapi.testclient import TestClient

from rfp_intelligence.api.routes import app
from rfp_intelligence.ingestion.bid_registry import BidRegistry, BidLifecycleStatus, bid_registry
from rfp_intelligence.schemas import DocumentChunk
from ui.api_client import RFPClient
from streamlit.testing.v1 import AppTest


@pytest.fixture
def api_client():
    return TestClient(app)


def _create_sample_zip(filename: str = "doc.pdf", content: bytes = b"%PDF-1.4 sample content") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(filename, content)
    return buf.getvalue()


def test_canonical_bid_id_derivation_from_archive_name(api_client, tmp_path, monkeypatch):
    """Ensure Bid3_Test.zip is derived canonically as 'Bid3_Test' and not silently renamed to 'Bid3'."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    monkeypatch.setattr("rfp_intelligence.config.settings.DATA_RAW_DIR", str(raw_dir))

    # ZIP contains a nested internal folder 'Bid3/document.pdf'
    zip_bytes = _create_sample_zip(filename="Bid3/sample_specs.pdf")

    response = api_client.post(
        "/upload",
        files={"file": ("Bid3_Test.zip", zip_bytes, "application/zip")},
    )
    assert response.status_code == 200, response.text
    data = response.json()

    # Canonical identifier must be Bid3_Test, matching the archive stem
    assert data["bid_id"] == "Bid3_Test"
    assert (raw_dir / "Bid3_Test").exists()
    assert (raw_dir / "Bid3_Test" / "sample_specs.pdf").exists()


def test_canonical_bid_id_explicit_override(api_client, tmp_path, monkeypatch):
    """Ensure explicit bid_id form field overrides default archive stem."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    monkeypatch.setattr("rfp_intelligence.config.settings.DATA_RAW_DIR", str(raw_dir))

    zip_bytes = _create_sample_zip(filename="specs.pdf")

    response = api_client.post(
        "/upload",
        files={"file": ("archive.zip", zip_bytes, "application/zip")},
        data={"bid_id": "Custom_Bid_99"},
    )
    assert response.status_code == 200
    assert response.json()["bid_id"] == "Custom_Bid_99"
    assert (raw_dir / "Custom_Bid_99").exists()


def test_bid_lifecycle_states(tmp_path):
    """Test BidRegistry accurately tracks uploaded -> indexed -> extracted lifecycle states."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    index_dir = tmp_path / "index"
    index_dir.mkdir()
    out_dir = tmp_path / "outputs"
    out_dir.mkdir()

    manifest_path = index_dir / "manifest.json"
    registry = BidRegistry(raw_dir=str(raw_dir), manifest_path=str(manifest_path), outputs_dir=str(out_dir))

    # 1. Uploaded bid (raw files present, 0 chunks in manifest)
    b_up = raw_dir / "Bid_Uploaded"
    b_up.mkdir()
    (b_up / "doc1.pdf").write_bytes(b"%PDF-1.4 dummy")

    bids = registry.list_bids()
    up_info = next(b for b in bids if b.bid_id == "Bid_Uploaded")
    assert up_info.status == BidLifecycleStatus.UPLOADED
    assert up_info.is_ready_for_query is False
    assert "Bid_Uploaded" not in registry.list_indexed_bid_ids()
    assert "Bid_Uploaded" in registry.list_all_bid_ids()

    # 2. Indexed bid (tracked in manifest with chunk_count > 0)
    manifest_data = {
        str(b_up / "doc1.pdf"): {
            "file_name": "doc1.pdf",
            "file_hash": "abc123hash",
            "bid_id": "Bid_Uploaded",
            "chunk_count": 12,
        }
    }
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

    indexed_bids = registry.list_bids()
    idx_info = next(b for b in indexed_bids if b.bid_id == "Bid_Uploaded")
    assert idx_info.status == BidLifecycleStatus.INDEXED
    assert idx_info.is_ready_for_query is True
    assert "Bid_Uploaded" in registry.list_indexed_bid_ids()

    # 3. Extracted bid (datasheet exists in outputs/<bid_id>.json)
    (out_dir / "Bid_Uploaded.json").write_text("{}", encoding="utf-8")
    ext_bids = registry.list_bids()
    ext_info = next(b for b in ext_bids if b.bid_id == "Bid_Uploaded")
    assert ext_info.status == BidLifecycleStatus.EXTRACTED
    assert ext_info.has_extraction is True
    assert "Bid_Uploaded" in registry.list_extracted_bid_ids()


def test_actionable_error_on_querying_unindexed_bid(api_client, tmp_path, monkeypatch):
    """Ensure querying or extracting an uploaded-only bid produces an actionable error."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    index_dir = tmp_path / "index"
    index_dir.mkdir()
    manifest_path = index_dir / "manifest.json"
    manifest_path.write_text("{}", encoding="utf-8")

    monkeypatch.setattr("rfp_intelligence.config.settings.DATA_RAW_DIR", str(raw_dir))
    monkeypatch.setattr("rfp_intelligence.ingestion.bid_registry.bid_registry.raw_dir", raw_dir)
    monkeypatch.setattr("rfp_intelligence.ingestion.bid_registry.bid_registry.manifest_path", manifest_path)

    # Create raw folder (uploaded, but 0 chunks indexed)
    (raw_dir / "Bid_Pending").mkdir()
    (raw_dir / "Bid_Pending" / "test.pdf").write_bytes(b"%PDF-1.4 dummy")

    # 1. Attempt extraction on unindexed bid
    ext_res = api_client.post("/extract", json={"bid_id": "Bid_Pending", "save_output": False})
    assert ext_res.status_code == 400
    assert "uploaded but not indexed yet" in ext_res.json()["detail"]

    # 2. Attempt search on unindexed bid
    search_res = api_client.get("/search", params={"q": "warranty terms", "bid_id": "Bid_Pending"})
    assert search_res.status_code == 400
    assert "uploaded but not indexed yet" in search_res.json()["detail"]

    # 3. Attempt Q&A on unindexed bid
    qa_res = api_client.post("/ask", json={"question": "What is due date?", "bid_id": "Bid_Pending"})
    assert qa_res.status_code == 400
    assert "uploaded but not indexed yet" in qa_res.json()["detail"]


def test_bids_endpoint_and_client_consistency(api_client):
    """Verify /bids returns valid structure and RFPClient.get_bids aligns with it."""
    res = api_client.get("/bids")
    assert res.status_code == 200
    data = res.json()
    assert "bids" in data
    assert "indexed_bids" in data
    assert "all_bids" in data
    assert len(data["indexed_bids"]) > 0

    # Ensure existing Bid1 and Bid2 are present
    assert "Bid1" in data["indexed_bids"]
    assert "Bid2" in data["indexed_bids"]

    # RFPClient list_available_bids
    client = RFPClient()
    indexed = client.list_available_bids(status="indexed")
    assert "Bid1" in indexed
    assert "Bid2" in indexed


def test_cross_bid_isolation_and_no_leakage(tmp_path):
    """Verify selecting Bid1 strictly isolates search and Q&A evidence from other bids."""
    from rfp_intelligence.search.hybrid_retriever import HybridRetriever
    from rfp_intelligence.search.vector_store import VectorStore
    from rfp_intelligence.search.keyword_store import KeywordStore
    from rfp_intelligence.agents.retrieval_agent import RetrievalAgent

    retriever = HybridRetriever(
        vector_store=VectorStore(persist_dir=str(tmp_path / "chroma")),
        keyword_store=KeywordStore(persist_dir=str(tmp_path / "bm25")),
    )

    # Index two distinct chunks for Bid1 and Bid3_Test
    chunk_b1 = DocumentChunk(
        chunk_id="b1_test_cid",
        bid_id="Bid1",
        file_name="JA-207652.pdf",
        folder_path="data/raw/Bid1",
        file_hash="hash_b1",
        page_number=5,
        section=None,
        chunk_text="Dallas ISD computing device procurement contract deadline is July 9.",
        doc_type="rfp",
        addendum_number=None,
        token_count=15,
    )
    chunk_b3 = DocumentChunk(
        chunk_id="b3_test_cid",
        bid_id="Bid3_Test",
        file_name="SYN-HV-NET.pdf",
        folder_path="data/raw/Bid3_Test",
        file_hash="hash_b3",
        page_number=2,
        section=None,
        chunk_text="High Valley Network enterprise firewall switch procurement deadline is August 20.",
        doc_type="rfp",
        addendum_number=None,
        token_count=15,
    )

    retriever.index_chunks([chunk_b1, chunk_b3])
    agent = RetrievalAgent(retriever)

    # 1. Search with bid_id='Bid1'
    b1_results = retriever.search(query="procurement deadline", bid_id="Bid1", top_k=5)
    assert all(r.bid_id == "Bid1" for r in b1_results)
    assert not any(r.bid_id == "Bid3_Test" for r in b1_results)

    # 2. Search with bid_id='Bid3_Test'
    b3_results = retriever.search(query="procurement deadline", bid_id="Bid3_Test", top_k=5)
    assert all(r.bid_id == "Bid3_Test" for r in b3_results)
    assert not any(r.bid_id == "Bid1" for r in b3_results)

    # 3. RetrievalAgent Q&A retrieval with bid_id='Bid1'
    qa_b1_evidence = agent.retrieve_for_qa(bid_id="Bid1", question="What is the procurement deadline?")
    assert all(e["bid_id"] == "Bid1" for e in qa_b1_evidence)
    assert not any(e["bid_id"] == "Bid3_Test" for e in qa_b1_evidence)

    # 4. RetrievalAgent Q&A retrieval with bid_id='All' or None
    qa_all_evidence = agent.retrieve_for_qa(bid_id="All", question="Compare the procurement deadlines of the bids.")
    bids_found = {e["bid_id"] for e in qa_all_evidence}
    assert len(bids_found) >= 1  # Multi-bid allowed when All requested


def test_streamlit_ui_dynamic_selectors():
    """Verify single-page Streamlit app populates all selectors dynamically with available bids."""
    app_path = Path(__file__).parent.parent / "streamlit_app.py"
    at = AppTest.from_file(str(app_path), default_timeout=25.0)
    at.run()
    assert not at.exception

    expected_bids = RFPClient.list_available_bids(status="all")

    # Locate selectboxes by key
    search_sel = at.selectbox(key="search_bid_scope")
    assert search_sel is not None
    assert "All" in search_sel.options
    for b in expected_bids:
        assert b in search_sel.options

    qa_sel = at.selectbox(key="qa_bid_target")
    assert qa_sel is not None
    assert "All" in qa_sel.options
    for b in expected_bids:
        assert b in qa_sel.options

    ext_sel = at.selectbox(key="ext_bid_sel")
    assert ext_sel is not None
    for b in expected_bids:
        assert b in ext_sel.options

    comp1_sel = at.selectbox(key="comp_bid1_sel")
    comp2_sel = at.selectbox(key="comp_bid2_sel")
    assert comp1_sel is not None
    assert comp2_sel is not None
    for b in expected_bids:
        assert b in comp1_sel.options
        assert b in comp2_sel.options

    gng_sel = at.selectbox(key="gng_bid_sel")
    assert gng_sel is not None
    for b in expected_bids:
        assert b in gng_sel.options
