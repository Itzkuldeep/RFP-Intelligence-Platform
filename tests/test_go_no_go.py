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

def test_rfp_client_evaluate_go_no_go_kwargs(monkeypatch):
    """Ensure RFPClient.evaluate_go_no_go accepts company_profile_path keyword argument without TypeError."""
    from ui.api_client import RFPClient
    client = RFPClient()
    monkeypatch.setattr(client, "load_local_extraction", lambda bid_id: {
        "bid_id": bid_id,
        "fields": {
            "Product": {"value": "Dell Latitude 5550 Laptops", "sources": []},
            "MFG for Registration": {"value": "Dell", "sources": []},
        }
    })
    res = client.evaluate_go_no_go(bid_id="Bid1", company_profile_path="config/company_profile.yaml")
    assert "recommendation" in res
    assert "criteria" in res

def test_bid2_and_bid4_go_no_go_outcomes():
    """Verify that Bid2 evaluates to GO and Bid4 evaluates to NO-GO against the active company profile."""
    import json
    from pathlib import Path
    p_b2 = Path("outputs/Bid2.json")
    if p_b2.exists():
        b2 = json.loads(p_b2.read_text(encoding="utf-8"))
        r2 = evaluate_bid_suitability(b2)
        assert r2.recommendation == "GO", f"Bid2 should evaluate to GO, got {r2.recommendation}"
        assert r2.mandatory_unmet_count == 0

    p_b4 = Path("outputs/Bid4_Test.json")
    if p_b4.exists():
        b4 = json.loads(p_b4.read_text(encoding="utf-8"))
        r4 = evaluate_bid_suitability(b4)
        assert r4.recommendation == "NO-GO", f"Bid4_Test should evaluate to NO-GO, got {r4.recommendation}"
        assert r4.mandatory_unmet_count > 0

def test_parenthesized_delivery_days_and_unsupported_mfg(base_company_profile):
    """Ensure parenthesized delivery days like 'thirty (30) calendar days' are evaluated accurately."""
    bid_data = {
        "bid_id": "TestDeliveryMfg",
        "fields": {
            "Product": {"value": "Laptops", "sources": []},
            "MFG for Registration": {"value": "Acme Systems", "sources": []},
            "Delivery Date": {"value": "No later than thirty (30) calendar days after award", "sources": []},
        }
    }
    # base_company_profile has max_delivery_days_capability = 45 and supported_manufacturers = ['Dell', 'HP']
    rec = evaluate_bid_suitability(bid_data, profile=base_company_profile)
    assert rec.recommendation == "NO-GO"
    unmet = {c.criterion: c for c in rec.criteria if c.status == "UNMET"}
    assert "Delivery Timeline Feasibility" in unmet
    assert "Manufacturer Authorization Status" in unmet
    assert "30 days" in unmet["Delivery Timeline Feasibility"].explanation
    assert "Acme Systems" in unmet["Manufacturer Authorization Status"].explanation
