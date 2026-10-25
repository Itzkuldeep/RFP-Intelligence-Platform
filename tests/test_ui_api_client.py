"""Unit tests for RFPClient API client and UI behaviors."""
import json
import pytest
from unittest.mock import MagicMock, patch
import httpx
from ui.api_client import RFPClient, APIError


@pytest.fixture
def client():
    return RFPClient(base_url="http://testserver:8000", timeout=5.0)


def test_health_check_healthy(client):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "status": "healthy",
        "service": "rfp-intelligence-platform",
        "primary_model": "gemini-3.8-flash",
    }

    with patch.object(httpx.Client, "get", return_value=mock_resp):
        res = client.check_health()
        assert res["status"] == "healthy"
        assert client.is_connected() is True


def test_health_check_unavailable(client):
    with patch.object(httpx.Client, "get", side_effect=httpx.ConnectError("Connection refused")):
        with pytest.raises(APIError) as exc_info:
            client.check_health()
        assert "Cannot connect" in exc_info.value.message
        assert client.is_connected() is False


def test_search_successful(client):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = [
        {
            "chunk_id": "c1",
            "bid_id": "Bid1",
            "file_name": "JA-207652.pdf",
            "page_number": 1,
            "section": None,
            "doc_type": "rfp",
            "chunk_text": "Sample bid text",
            "score": 0.032,
            "rank": 1,
        }
    ]

    with patch.object(httpx.Client, "get", return_value=mock_resp) as mock_get:
        results = client.search(query="deadline", bid_id="Bid1", top_k=3, mode="hybrid")
        assert len(results) == 1
        assert results[0]["rank"] == 1
        assert results[0]["score"] == 0.032
        mock_get.assert_called_once()
        call_params = mock_get.call_args[1]["params"]
        assert call_params["q"] == "deadline"
        assert call_params["bid_id"] == "Bid1"
        assert call_params["top_k"] == 3


def test_search_no_results(client):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = []

    with patch.object(httpx.Client, "get", return_value=mock_resp):
        results = client.search(query="nonexistent term")
        assert results == []


def test_search_server_error(client):
    mock_resp = MagicMock()
    mock_resp.status_code = 500
    mock_resp.text = "Internal Server Error"

    with patch.object(httpx.Client, "get", return_value=mock_resp):
        with pytest.raises(APIError) as exc_info:
            client.search(query="test")
        assert exc_info.value.status_code == 500


def test_ask_cited_qa(client):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "question": "What is the due date?",
        "answer": "The due date is July 9, 2024.",
        "sources": [
            {
                "file": "Addendum 2.pdf",
                "page": 1,
                "quote": "Due date extended to July 9, 2024",
                "chunk_id": "c2",
            }
        ],
        "provider_used": "gemini-3.8-flash",
    }

    with patch.object(httpx.Client, "post", return_value=mock_resp):
        resp = client.ask(question="What is the due date?", bid_id="Bid1")
        assert "July 9" in resp["answer"]
        assert len(resp["sources"]) == 1
        assert resp["sources"][0]["page"] == 1


def test_ask_empty_citations(client):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "question": "General question",
        "answer": "General answer without direct citation.",
        "sources": [],
    }

    with patch.object(httpx.Client, "post", return_value=mock_resp):
        resp = client.ask(question="General question")
        assert resp["sources"] == []


def test_extract_success_and_json_load(client, tmp_path):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    sample_data = {
        "bid_id": "Bid1",
        "fields": {
            "Due Date": {"value": "July 9, 2024", "confidence": 0.99, "sources": [], "notes": "Verified"},
            "Missing Param": {"value": None, "confidence": 0.0, "sources": [], "notes": "Not found in documents"},
        },
        "addendum_changes": [],
        "validation": {"passed": 1, "failed": 0, "not_found": 1},
    }
    mock_resp.json.return_value = sample_data

    with patch.object(httpx.Client, "post", return_value=mock_resp):
        res = client.extract(bid_id="Bid1")
        assert res["bid_id"] == "Bid1"
        assert res["fields"]["Due Date"]["value"] == "July 9, 2024"
        assert res["fields"]["Missing Param"]["value"] is None

    # Test load_local_extraction helper
    bid_file = tmp_path / "Bid1.json"
    bid_file.write_text(json.dumps(sample_data), encoding="utf-8")
    loaded = RFPClient.load_local_extraction("Bid1", outputs_dir=str(tmp_path))
    assert loaded is not None
    assert loaded["bid_id"] == "Bid1"


def test_indexing_success_and_failure(client):
    # Success
    mock_ok = MagicMock()
    mock_ok.status_code = 200
    mock_ok.json.return_value = {"status": "success", "chunks_indexed": 42}

    with patch.object(httpx.Client, "post", return_value=mock_ok):
        res = client.index(input_dir="data/raw", force=True)
        assert res["status"] == "success"
        assert res["chunks_indexed"] == 42

    # 404 Failure
    mock_err = MagicMock()
    mock_err.status_code = 404
    mock_err.text = "Directory not found"

    with patch.object(httpx.Client, "post", return_value=mock_err):
        with pytest.raises(APIError) as exc_info:
            client.index(input_dir="nonexistent")
        assert exc_info.value.status_code == 404


def test_timeout_error_handling(client):
    with patch.object(httpx.Client, "post", side_effect=httpx.TimeoutException("Request timed out")):
        with pytest.raises(APIError) as exc_info:
            client.ask("test timeout")
        assert "Network error" in exc_info.value.message


def test_get_telemetry_latest(client):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"total": 1, "records": [{"run_id": "r1", "status": "completed"}]}

    with patch.object(httpx.Client, "get", return_value=mock_resp):
        res = client.get_telemetry_latest(limit=10)
        assert res["total"] == 1
        assert res["records"][0]["run_id"] == "r1"


def test_list_available_bids(tmp_path):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    (raw_dir / "Bid1").mkdir()
    (raw_dir / "Bid2").mkdir()
    (raw_dir / "Bid3").mkdir()

    out_dir = tmp_path / "outputs"
    out_dir.mkdir()
    (out_dir / "Bid4.json").write_text("{}", encoding="utf-8")

    bids = RFPClient.list_available_bids(raw_dir=str(raw_dir), outputs_dir=str(out_dir))
    assert bids == ["Bid1", "Bid2", "Bid3", "Bid4"]
