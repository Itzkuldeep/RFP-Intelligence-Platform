"""Tests for Gemini-only LLM execution, accurate error classification, and fail-fast policies."""
from unittest.mock import MagicMock
import pytest
from rfp_intelligence.llm.client import LLMService, LLMResponse, GeminiError
from rfp_intelligence.llm.mock import MockLLMService


def test_retryable_error_classification():
    service = LLMService(gemini_api_key="mock", max_retries=2)
    # 503 is retryable
    err = service.classify_error(Exception("503 Service Unavailable: High demand"))
    assert err.category == "SERVICE_UNAVAILABLE"
    assert err.is_retryable is True
    assert err.is_quota_exhausted is False

    # 504 timeout is retryable
    err = service.classify_error(Exception("504 Gateway Timeout: DEADLINE_EXCEEDED"))
    assert err.category == "DEADLINE_EXCEEDED"
    assert err.is_retryable is True

    # 429 Quota Exhausted is NOT retryable (must fail fast)
    err = service.classify_error(Exception("429 RESOURCE_EXHAUSTED: GenerateRequestsPerDayPerProjectPerModel-FreeTier limit: 20"))
    assert err.category == "QUOTA_EXHAUSTED"
    assert err.is_retryable is False
    assert err.is_quota_exhausted is True

    # 400 Bad Request is not retryable
    err = service.classify_error(Exception("400 Bad Request: Invalid field name"))
    assert err.category == "INVALID_REQUEST"
    assert err.is_retryable is False


def test_json_parsing_resilience():
    assert LLMService.parse_json_from_text('{"key": "value"}') == {"key": "value"}

    # Trailing commas and control characters
    trailing = '{\n  "key": "value",\n  "notes": "line 1\nline 2",\n}'
    assert LLMService.parse_json_from_text(trailing) == {"key": "value", "notes": "line 1\nline 2"}

    fenced = """```json
    {
      "value": "12345",
      "status": "ok",
    }
    ```"""
    assert LLMService.parse_json_from_text(fenced) == {"value": "12345", "status": "ok"}

    wrapped = "Here is your output:\n\n{\"extracted\": true}\n\nHope this helps!"
    assert LLMService.parse_json_from_text(wrapped) == {"extracted": True}


def test_field_result_null_notes_and_type_coercion():
    from rfp_intelligence.schemas import FieldResult, SourceCitation
    fr = FieldResult(value=["A", "B"], confidence=95.0, notes=None)
    assert fr.value == "A, B"
    assert fr.confidence == 0.95
    assert fr.notes == ""

    # Check source page coercion
    sc = SourceCitation(file="doc.pdf", page="12", quote="text")
    assert sc.page == 12
    sc_section = SourceCitation(file="doc.html", page="Section Dates", quote="text")
    assert sc_section.page is None


def test_extraction_agent_group_normalization():
    from rfp_intelligence.agents.extraction_agent import _normalize_group_result
    fields = ["Model_no", "Product"]

    # Wrapped under group name
    wrapped = {"products_and_specs": {"Model_no": {"value": "Latitude 5440"}}}
    norm = _normalize_group_result(wrapped, fields)
    assert norm["Model_no"]["value"] == "Latitude 5440"

    # List of field objects
    as_list = [{"field": "Product", "value": "Dell Laptop"}]
    norm_list = _normalize_group_result(as_list, fields)
    assert norm_list["Product"]["value"] == "Dell Laptop"



def test_gemini_200_returns_live_answer():
    mock_gemini = MagicMock()
    mock_response = MagicMock()
    mock_response.text = '{"answer": "July 9, 2024"}'
    mock_gemini.models.generate_content.return_value = mock_response

    service = LLMService(gemini_api_key="test-key", gemini_client=mock_gemini)
    resp = service.generate("What is the due date?", json_mode=True)

    assert resp.provider == "gemini"
    assert resp.fallback_occurred is False
    assert resp.parsed_json == {"answer": "July 9, 2024"}
    assert mock_gemini.models.generate_content.call_count == 1


def test_gemini_503_retry_and_success():
    mock_gemini = MagicMock()
    mock_success = MagicMock()
    mock_success.text = '{"status": "recovered"}'

    # First call 503 UNAVAILABLE, second succeeds
    mock_gemini.models.generate_content.side_effect = [
        Exception("503 UNAVAILABLE: The model is overloaded. Please try again later."),
        mock_success,
    ]

    service = LLMService(gemini_api_key="test-key", groq_api_key="", max_retries=2, retry_delay=0.01, gemini_client=mock_gemini, groq_client=None)
    resp = service.generate("Test prompt", json_mode=True)

    assert resp.provider == "gemini"
    assert resp.parsed_json == {"status": "recovered"}
    assert mock_gemini.models.generate_content.call_count == 2


def test_gemini_503_exhausted_retries_raises_gemini_error_not_mock():
    mock_gemini = MagicMock()
    mock_gemini.models.generate_content.side_effect = Exception("503 UNAVAILABLE: High demand")

    service = LLMService(gemini_api_key="test-key", groq_api_key="", max_retries=2, retry_delay=0.01, gemini_client=mock_gemini, groq_client=None)

    with pytest.raises(GeminiError) as exc_info:
        service.generate("Test prompt")

    assert exc_info.value.category == "SERVICE_UNAVAILABLE"
    assert mock_gemini.models.generate_content.call_count == 3


def test_gemini_504_timeout_raises_gemini_error_not_fabricated():
    mock_gemini = MagicMock()
    mock_gemini.models.generate_content.side_effect = Exception("504 DEADLINE_EXCEEDED: timed out")

    service = LLMService(gemini_api_key="test-key", groq_api_key="", max_retries=1, retry_delay=0.01, gemini_client=mock_gemini, groq_client=None)

    with pytest.raises(GeminiError) as exc_info:
        service.generate("Test prompt")

    assert exc_info.value.category == "DEADLINE_EXCEEDED"


def test_gemini_429_quota_exhausted_fails_fast_without_retries():
    mock_gemini = MagicMock()
    mock_gemini.models.generate_content.side_effect = Exception(
        "429 RESOURCE_EXHAUSTED: GenerateRequestsPerDayPerProjectPerModel-FreeTier limit: 20"
    )

    service = LLMService(gemini_api_key="test-key", groq_api_key="", max_retries=3, retry_delay=0.01, gemini_client=mock_gemini, groq_client=None)

    with pytest.raises(GeminiError) as exc_info:
        service.generate("Test prompt")

    assert exc_info.value.category == "QUOTA_EXHAUSTED"
    assert exc_info.value.is_quota_exhausted is True
    # Fail fast immediately on quota exhaustion: call count must be exactly 1!
    assert mock_gemini.models.generate_content.call_count == 1


def test_groq_fallback_when_gemini_fails():
    mock_gemini = MagicMock()
    mock_gemini.models.generate_content.side_effect = Exception("504 DEADLINE_EXCEEDED: timed out")
    mock_groq = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = "Groq fallback answer"
    mock_groq.chat.completions.create.return_value = MagicMock(choices=[mock_choice])

    service = LLMService(
        gemini_api_key="test-key",
        groq_api_key="test-groq-key",
        gemini_client=mock_gemini,
        groq_client=mock_groq,
    )
    resp = service.generate("Test prompt")
    assert resp.provider == "groq"
    assert resp.fallback_occurred is True
    assert "Groq fallback answer" in resp.content


def test_mock_llm_only_when_explicitly_injected():
    # Live LLMService never produces provider="mock"
    mock_gemini = MagicMock()
    mock_gemini.models.generate_content.side_effect = Exception("500 Internal Server Error")

    service = LLMService(gemini_api_key="test-key", groq_api_key="", max_retries=1, gemini_client=mock_gemini, groq_client=None)
    with pytest.raises(GeminiError):
        service.generate("Test prompt")

    # MockLLMService only when explicitly instantiated
    mock_service = MockLLMService()
    resp = mock_service.generate("Question: What is the due date?")
    assert resp.provider == "mock"


def test_api_key_redaction_in_error_classification():
    service = LLMService(gemini_api_key="test-key")
    fake_key = "AIzaSyD1234567890abcdefghijklmnopqrstuv"
    exc = Exception(f"HTTP 500 error connecting to https://generativelanguage.googleapis.com?key={fake_key}")
    classified = service.classify_error(exc)
    assert fake_key not in classified.message
    assert "REDACTED_API_KEY" in classified.message


def test_extraction_disk_cache(tmp_path, monkeypatch):
    import json
    from rfp_intelligence.api.routes import extract_bid, ExtractRequest
    from rfp_intelligence.config import settings

    monkeypatch.setattr(settings, "OUTPUTS_DIR", str(tmp_path))
    bid_file = tmp_path / "BidTest.json"
    cached_payload = {
        "bid_id": "BidTest",
        "fields": {
            "Due Date": {"value": "2026-11-01", "confidence": 0.95, "sources": [], "notes": ""}
        },
        "validation": {"passed": 1, "failed": 0, "not_found": 0},
        "addendum_changes": [],
    }
    with open(bid_file, "w", encoding="utf-8") as f:
        json.dump(cached_payload, f)

    # Request without force should return cached data instantly
    req = ExtractRequest(bid_id="BidTest", save_output=True, force=False)
    res = extract_bid(req)
    assert res.get("cached") is True
    assert res["fields"]["Due Date"]["value"] == "2026-11-01"
