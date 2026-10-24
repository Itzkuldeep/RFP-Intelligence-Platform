"""Unit tests for UI comparison and field state determination logic."""
import pytest
from ui.pages.comparison import COMPARISON_FIELDS


def determine_status(val1, val2):
    """Mirror comparison page logic for test verification."""
    val1_str = str(val1).strip() if val1 is not None else ""
    val2_str = str(val2).strip() if val2 is not None else ""

    is_missing1 = not val1 or val1_str.lower() in ("null", "none", "not found in documents")
    is_missing2 = not val2 or val2_str.lower() in ("null", "none", "not found in documents")

    if is_missing1 and is_missing2:
        return "both_missing"
    elif is_missing1 or is_missing2:
        return "asymmetric_missing"
    elif val1_str.lower() == val2_str.lower():
        return "match"
    else:
        return "differ"


def test_comparison_status_matching():
    assert determine_status("July 9, 2024", "July 9, 2024") == "match"
    assert determine_status("Electronic submission", "electronic submission") == "match"


def test_comparison_status_differ():
    assert determine_status("July 9, 2024", "June 25, 2024") == "differ"
    assert determine_status("Dell Latitude 5550", "Chromebook 3110") == "differ"


def test_comparison_status_missing():
    assert determine_status(None, None) == "both_missing"
    assert determine_status("null", "Not found in documents") == "both_missing"
    assert determine_status("July 9, 2024", None) == "asymmetric_missing"
    assert determine_status(None, "June 25, 2024") == "asymmetric_missing"


def test_comparison_field_coverage():
    field_keys = [f[0] for f in COMPARISON_FIELDS]
    assert "Due Date" in field_keys
    assert "Bid Number" in field_keys
    assert "Product Specification" in field_keys
    assert "Payment Terms" in field_keys
    assert len(field_keys) >= 20
