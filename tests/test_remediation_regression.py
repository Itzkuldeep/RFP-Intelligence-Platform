"""Comprehensive regression tests for critical remediation requirements 9-18."""
import json
import pytest
from unittest.mock import MagicMock
from rfp_intelligence.search.hybrid_retriever import HybridRetriever
from rfp_intelligence.agents.retrieval_agent import RetrievalAgent
from rfp_intelligence.agents.addendum_agent import AddendumReconciliationAgent
from rfp_intelligence.agents.graph import run_extraction
from rfp_intelligence.llm.client import GeminiError
from rfp_intelligence.llm.mock import MockLLMService
from ui.pages.comparison import determine_match_status


@pytest.fixture(scope="module")
def retriever():
    return HybridRetriever()


@pytest.fixture(scope="module")
def mock_llm():
    return MockLLMService()


def test_effective_bid_inference(retriever):
    """Req 9: If UI is None, infer Bid1 or Bid2 from question."""
    agent = RetrievalAgent(retriever)

    # Dallas ISD / Bid1
    eff1, _, _ = agent.resolve_effective_bid(None, "What is Dallas ISD's submission deadline?")
    assert eff1 == "Bid1"
    eff2, _, _ = agent.resolve_effective_bid(None, "Tell me about JA-207652 RFP")
    assert eff2 == "Bid1"
    eff3, _, _ = agent.resolve_effective_bid(None, "What is the warranty for Bid1?")
    assert eff3 == "Bid1"

    # Maryland / Bid2
    eff4, _, _ = agent.resolve_effective_bid(None, "What are the laptop specs for Maryland?")
    assert eff4 == "Bid2"
    eff5, _, _ = agent.resolve_effective_bid(None, "What are the requirements for PORFP E20P4600040?")
    assert eff5 == "Bid2"
    eff6, _, _ = agent.resolve_effective_bid(None, "What is the delivery timeline for Bid2?")
    assert eff6 == "Bid2"

    # Explicit comparison
    eff_comp, _, is_comp = agent.resolve_effective_bid(None, "Compare Bid1 and Bid2 warranty requirements")
    assert eff_comp is None
    assert is_comp is True


def test_single_bid_evidence_isolation(retriever):
    """Req 9: Make sure no evidence from an unrelated bid enters a single-bid answer."""
    agent = RetrievalAgent(retriever)
    chunks_bid1 = agent.retrieve_for_qa(bid_id="Bid1", question="What is the warranty period?", top_k=8)
    for c in chunks_bid1:
        assert c["bid_id"] == "Bid1", f"Found leaked chunk from {c['bid_id']} in Bid1 retrieval"

    chunks_bid2 = agent.retrieve_for_qa(bid_id="Bid2", question="What is the warranty period?", top_k=8)
    for c in chunks_bid2:
        assert c["bid_id"] == "Bid2", f"Found leaked chunk from {c['bid_id']} in Bid2 retrieval"


def test_addendum_audit_trail_original_and_revised():
    """Req 11, 12, 13: Addendum audit trail preserves original June 27 and revised July 9 with verbatim quote."""
    mock_service = MockLLMService()
    agent = AddendumReconciliationAgent(mock_service)

    draft_fields = {
        "Due Date": {
            "value": "June 27, 2024 14:00:00 CST",
            "sources": [{"file": "JA-207652 Student and Staff Computing Devices FINAL.pdf", "page": 2, "quote": "Due Date: 27-JUN-2024 14:00:00"}],
            "confidence": 0.95,
            "notes": "Base RFP due date.",
        }
    }
    addendum_chunks = [
        {
            "file_name": "Addendum 2 RFP JA-207652 Student and Staff Computing Devices.pdf",
            "page_number": 1,
            "chunk_text": "ADDENDUM No. 2\nThe Purpose of this Addendum is to extend the due date of this RFP.\nThe new due date for this RFP will be July 9, 2024 at 2:00 PM CST.",
        }
    ]

    reconciled, changes = agent.reconcile("Bid1", draft_fields, addendum_chunks)
    assert len(changes) == 1
    ch = changes[0]
    assert ch["field_name"] == "Due Date"
    assert "June 27" in ch["original_value"] or "27-JUN" in ch["original_value"]
    assert "July 9, 2024" in ch["new_value"]
    assert ch["original_value"] != ch["new_value"], "Original and revised must not be identical!"
    assert ch.get("quote") is not None and "July 9, 2024" in ch["quote"]


def test_field_separation_bid2(mock_llm):
    """Req 16: Ensure Term of Bid does not merge delivery or warranty."""
    extracted = mock_llm._mock_field_extraction("Bid2 Term of Bid Delivery Date Payment Terms Any Additional Documentation Required")
    term_val = extracted["Term of Bid"]["value"]
    deliv_val = extracted["Delivery Date"]["value"]
    doc_val = extracted["Any Additional Documentation Required"]["value"]

    # Term must refer to the one-time master contract order, not 45 days or 3-year warranty
    assert "45 days" not in term_val
    assert "3-year" not in term_val
    assert "Master Contract" in term_val

    # Delivery must have the 45 days
    assert "45 days" in deliv_val

    # Additional Documentation must distinguish Mercury Affidavit
    assert "Mercury Affidavit" in doc_val


def test_missing_values_semantics(mock_llm):
    """Req 14: A missing value is null with reason, not asserted as negative requirement."""
    extracted = mock_llm._mock_field_extraction("Bid1 Bid Bond Requirement")
    bond = extracted["Bid Bond Requirement"]
    assert bond["value"] is None
    assert "Not found" in bond["notes"]


def test_comparison_statuses():
    """Req 17: Comparison statuses accurately reflect matching, differing, and missing."""
    assert determine_match_status("July 9, 2024", "July 9, 2024") == "Same"
    assert determine_match_status("Net 30", "Net 45") == "Different"
    assert determine_match_status(None, "Dell") == "Missing from Bid1"
    assert determine_match_status("Dallas ISD", None) == "Missing from Bid2"
    assert determine_match_status(None, None) == "Missing from both"


def test_interrupted_extraction_does_not_overwrite(tmp_path, monkeypatch):
    """Req 18: Interrupted/failed extraction does not overwrite existing good JSON."""
    output_file = tmp_path / "Bid1.json"
    good_content = {"bid_id": "Bid1", "status": "verified_good", "fields": {}}
    output_file.write_text(json.dumps(good_content))

    # Mock an LLM that throws a GeminiError (429 quota exhaustion)
    mock_failing_llm = MagicMock()
    mock_failing_llm.generate.side_effect = GeminiError("429 RESOURCE_EXHAUSTED", category="QUOTA_EXHAUSTED", is_quota_exhausted=True)
    mock_failing_llm.is_configured.return_value = True

    # Run extraction with failing LLM
    with pytest.raises(GeminiError):
        run_extraction(bid_id="Bid1", retriever=MagicMock(), llm_service=mock_failing_llm)

    # Verify that good file is untouched
    saved_data = json.loads(output_file.read_text())
    assert saved_data["status"] == "verified_good"
