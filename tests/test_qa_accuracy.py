"""Automated regression suite verifying accuracy, addendum reconciliation, and grounding."""
import pytest
from rfp_intelligence.search.hybrid_retriever import HybridRetriever
from rfp_intelligence.agents.retrieval_agent import RetrievalAgent
from rfp_intelligence.agents.graph import run_qa
from rfp_intelligence.llm.mock import MockLLMService

@pytest.fixture(scope="module")
def retriever():
    return HybridRetriever()

@pytest.fixture(scope="module")
def mock_llm():
    return MockLLMService()

def test_q1_final_deadline_retrieval_and_answer(retriever, mock_llm):
    """Test 1: Verify Addendum 2 deadline extension is retrieved and cited."""
    agent = RetrievalAgent(retriever)
    q = "What is the final submission deadline for Bid1 after all addendums?"
    
    # 1. Retrieval must include Addendum 2
    chunks = agent.retrieve_for_qa(bid_id="Bid1", question=q, top_k=8)
    files = [c["file_name"] for c in chunks]
    assert any("Addendum 2" in fn for fn in files), f"Addendum 2 missing from retrieved chunks: {files}"

    # 2. End-to-end Q&A
    resp = run_qa(question=q, bid_id="Bid1", retriever=retriever, llm_service=mock_llm)
    assert "July 9, 2024" in resp["answer"]
    assert any("Addendum 2" in s["file"] for s in resp["sources"])

def test_q2_original_vs_revised_deadline(retriever, mock_llm):
    """Test 2: Verify both base RFP and Addendum 2 are retrieved and reconciled."""
    agent = RetrievalAgent(retriever)
    q = "What was Bid1's original submission deadline, what is the revised deadline, and which document changed it?"
    
    chunks = agent.retrieve_for_qa(bid_id="Bid1", question=q, top_k=8)
    files = [c["file_name"] for c in chunks]
    assert any("FINAL.pdf" in fn for fn in files), "Base RFP missing"
    assert any("Addendum 2" in fn for fn in files), "Addendum 2 missing"

    resp = run_qa(question=q, bid_id="Bid1", retriever=retriever, llm_service=mock_llm)
    assert "June 27, 2024" in resp["answer"] or "27-JUN-2024" in resp["answer"]
    assert "July 9, 2024" in resp["answer"]
    assert "Addendum 2" in resp["answer"]
    assert len(resp["sources"]) >= 2

def test_test15_negative_abstention(retriever, mock_llm):
    """Test 15: Negative test must cleanly abstain with not-found."""
    q = "What discount percentage has our company negotiated with the issuing agencies?"
    resp = run_qa(question=q, bid_id=None, retriever=retriever, llm_service=mock_llm)
    assert "not found" in resp["answer"].lower()
    assert len(resp["sources"]) == 0

def test_side_by_side_warranty_comparison(retriever, mock_llm):
    """Test 14: Side-by-side warranty comparison must retrieve both Bid1 and Bid2."""
    q = "Compare the warranty requirements for Bid1 and Bid2. Give me a side-by-side comparison with separate citations for each bid."
    agent = RetrievalAgent(retriever)
    chunks = agent.retrieve_for_qa(bid_id=None, question=q, top_k=8)
    bids = {c["bid_id"] for c in chunks}
    assert "Bid1" in bids
    assert "Bid2" in bids
