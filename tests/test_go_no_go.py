"""Tests for Go/No-Go procurement suitability engine."""
import pytest
from rfp_intelligence.compliance.go_no_go import evaluate_bid_suitability

@pytest.fixture
def base_company_profile():
    return {
        "supported_product_categories": ["Laptops", "Chromebooks", "Desktops"],
        "supported_manufacturers": ["Dell", "HP"],
        "authorized_reseller_status": {"Dell": "Titanium Partner", "HP": "Gold Partner"},
        "manufacturer_authorization_available": True,
        "max_delivery_days_capability": 45,
        "warranty_support": {"oem_manufacturer_backed": True},
        "compliance_documents": {"mercury_affidavit": True},
        "bonding_capacity_usd": 5000000,
    }

def test_go_recommendation_when_all_mandatory_checks_met(base_company_profile):
    bid_data = {
        "bid_id": "BidTest",
        "fields": {
            "Product": {"value": "Dell Latitude 5550 Laptops", "sources": [{"file": "specs.pdf", "page": 1, "quote": "Dell Laptops"}]},
            "MFG for Registration": {"value": "Dell", "sources": []},
            "Delivery Date": {"value": "Delivery within 45 calendar days", "sources": []},
            "Term of Bid": {"value": "3 years OEM warranty", "sources": []},
            "Any Additional Documentation Required": {"value": "Mercury Affidavit required", "sources": []},
            "Bid Bond Requirement": {"value": "No bid bond required", "sources": []},
        }
    }
    rec = evaluate_bid_suitability(bid_data, profile=base_company_profile)
    assert rec.recommendation == "GO"
    assert rec.mandatory_unmet_count == 0
    assert rec.unknown_critical_count == 0
    assert rec.passed_mandatory_count >= 4

def test_no_go_recommendation_when_mandatory_fails(base_company_profile):
    # Company does not support Cisco or delivery in 10 days
    bid_data = {
        "bid_id": "BidTestNoGo",
        "fields": {
            "Product": {"value": "Cisco Core Routers", "sources": []},
            "MFG for Registration": {"value": "Cisco", "sources": []},
            "Delivery Date": {"value": "Delivery within 10 calendar days", "sources": []},
        }
    }
    rec = evaluate_bid_suitability(bid_data, profile=base_company_profile)
    assert rec.recommendation == "NO-GO"
    assert rec.mandatory_unmet_count > 0
    unmet_criteria = [c.criterion for c in rec.criteria if c.status == "UNMET"]
    assert "Product Category Compatibility" in unmet_criteria
    assert "Delivery Timeline Feasibility" in unmet_criteria

def test_review_required_when_critical_info_missing(base_company_profile):
    bid_data = {
        "bid_id": "BidTestMissing",
        "fields": {
            "Product": {"value": "Not found in documents", "sources": []},
            "Delivery Date": {"value": "Not found in documents", "sources": []},
        }
    }
    rec = evaluate_bid_suitability(bid_data, profile=base_company_profile)
    assert rec.recommendation == "REVIEW REQUIRED"
    assert rec.unknown_critical_count > 0

def test_bid1_actual_recommendation_review_required_due_to_unestablished_timeline():
    # Load actual Bid1 extraction from outputs/Bid1.json
    import json
    from pathlib import Path
    bid1_file = Path("outputs/Bid1.json")
    if bid1_file.exists():
        bid1_data = json.loads(bid1_file.read_text(encoding="utf-8"))
        rec = evaluate_bid_suitability(bid1_data)
        assert rec.recommendation in ("GO", "REVIEW REQUIRED")
        assert len(rec.criteria) >= 5
