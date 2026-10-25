"""Tests for addendum reconciliation logic and audit trail."""
from rfp_intelligence.agents.addendum_agent import AddendumReconciliationAgent
from rfp_intelligence.llm.mock import MockLLMService

def test_addendum_due_date_override():
    mock_llm = MockLLMService()
    agent = AddendumReconciliationAgent(mock_llm)

    draft_fields = {
        "Due Date": {
            "value": "June 27, 2024 14:00:00 CST",
            "sources": [{"file": "JA-207652.pdf", "page": 2, "quote": "Due Date: 27-JUN-2024"}],
            "confidence": 0.9,
            "notes": "Original RFP date",
        }
    }
    addendum_chunks = [
        {
            "file_name": "Addendum 2 RFP JA-207652 Student and Staff Computing Devices.pdf",
            "page_number": 1,
            "section": None,
            "chunk_text": "ADDENDUM No. 2\nThe Purpose of this Addendum is to extend the due date of this RFP.\nThe new due date for this RFP will be July 9, 2024 at 2:00 PM CST.",
        }
    ]

    updated, changes = agent.reconcile("Bid1", draft_fields, addendum_chunks)
    assert len(changes) > 0
    assert "July 9, 2024" in updated["Due Date"]["value"]
    assert "Addendum 2" in updated["Due Date"]["sources"][0]["file"]
