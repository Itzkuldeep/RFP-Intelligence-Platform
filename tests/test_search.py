"""Tests for dense, keyword, and hybrid retrieval with metadata filtering."""
from rfp_intelligence.search.hybrid_retriever import HybridRetriever

def test_exact_sku_and_id_search():
    retriever = HybridRetriever()

    # Search for Bid1 solicitation ID
    res1 = retriever.search("JA-207652", bid_id="Bid1", top_k=3, mode="hybrid")
    assert len(res1) > 0
    assert any("JA-207652" in r.file_name or "JA-207652" in r.chunk_text for r in res1)

    # Search for Bid2 PORFP ID
    res2 = retriever.search("E20P4600040", bid_id="Bid2", top_k=3, mode="hybrid")
    assert len(res2) > 0
    assert any("PORFP" in r.file_name or "E20P4600040" in r.chunk_text for r in res2)

def test_metadata_filtering():
    retriever = HybridRetriever()

    # Filter by doc_type addendum
    res = retriever.search("due date", bid_id="Bid1", doc_type="addendum", top_k=5, mode="hybrid")
    for r in res:
        assert r.doc_type == "addendum"

def test_vector_and_keyword_modes():
    retriever = HybridRetriever()
    dense_res = retriever.search("Dell Latitude 5550 laptops", bid_id="Bid2", top_k=3, mode="vector")
    assert len(dense_res) > 0

    sparse_res = retriever.search("Dell Latitude 5550 laptops", bid_id="Bid2", top_k=3, mode="keyword")
    assert len(sparse_res) > 0
