"""Tests for citation validation and null field handling."""
from rfp_intelligence.agents.validator_agent import ValidatorAgent

def test_valid_and_null_citation_rules():
    validator = ValidatorAgent()

    fields = {
        "Bid Number": {
            "value": "JA-207652",
            "sources": [{"file": "JA-207652.pdf", "page": 1, "quote": "Valid quote"}],
            "confidence": 0.95,
            "notes": "Found in title",
        },
        "Bid Bond Requirement": {
            "value": None,
            "sources": [],
            "confidence": 0.0,
            "notes": "Not found in documents.",
        },
    }

    # Pad remaining fields as null
    for f in [
        "Title", "Due Date", "Bid Submission Type", "Term of Bid", "Pre Bid Meeting",
        "Installation", "Delivery Date", "Payment Terms", "Any Additional Documentation Required",
        "MFG for Registration", "Contract or Cooperative to use", "Model_no", "Part_no",
        "Product", "contact_info", "company_name", "Bid Summary", "Product Specification"
    ]:
        fields[f] = {"value": None, "sources": [], "confidence": 0.0, "notes": "Not found in documents."}

    summary, issues, retry = validator.validate_fields("Bid1", fields, [])
    assert summary.passed == 20
    assert summary.failed == 0
    assert summary.not_found == 19

def test_reject_null_with_fabricated_citations():
    validator = ValidatorAgent()
    fields = {
        "Bid Bond Requirement": {
            "value": None,
            "sources": [{"file": "dummy.pdf", "page": 1, "quote": "Fabricated quote"}],
            "confidence": 0.5,
            "notes": "Not found",
        }
    }
    for f in [
        "Bid Number", "Title", "Due Date", "Bid Submission Type", "Term of Bid", "Pre Bid Meeting",
        "Installation", "Delivery Date", "Payment Terms", "Any Additional Documentation Required",
        "MFG for Registration", "Contract or Cooperative to use", "Model_no", "Part_no",
        "Product", "contact_info", "company_name", "Bid Summary", "Product Specification"
    ]:
        fields[f] = {"value": None, "sources": [], "confidence": 0.0, "notes": "Not found in documents."}

    summary, issues, retry = validator.validate_fields("Bid1", fields, [])
    assert summary.failed == 1
    assert summary.passed == 19
    assert any("fabricated" in issue for issue in issues)
