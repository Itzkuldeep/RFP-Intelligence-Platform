"""Tests for correlation ID tracking, structured logging, and Q&A timing instrumentation."""
import json
import uuid
from pathlib import Path
from fastapi.testclient import TestClient

from rfp_intelligence.api.routes import app
from rfp_intelligence.config import settings
from rfp_intelligence.observability import tracer

client = TestClient(app)


def test_correlation_id_propagated_in_response():
    """Verify X-Correlation-ID is returned in HTTP headers."""
    cid = f"test-corr-{uuid.uuid4()}"
    res = client.get("/health", headers={"X-Correlation-ID": cid})
    assert res.status_code == 200
    assert res.headers.get("X-Correlation-ID") == cid
    data = res.json()
    assert data.get("correlation_id") == cid


def test_app_log_written():
    """Verify application events are written to logs/app.log."""
    log_file = Path(settings.LOGS_DIR) / "app.log"
    assert log_file.exists()

    unique_query = f"UniqueAuditQuery_{uuid.uuid4().hex[:8]}"
    client.get("/search", params={"q": unique_query})

    with open(log_file, "r", encoding="utf-8") as f:
        content = f.read()
    assert unique_query in content or "Completed GET /search" in content


def test_agent_traces_jsonl_written():
    """Verify agent execution steps are appended to logs/agents.jsonl."""
    trace_file = Path(settings.LOGS_DIR) / "agents.jsonl"
    test_run_id = f"run-audit-{uuid.uuid4().hex[:8]}"

    tracer.log_step(
        run_id=test_run_id,
        agent_name="TestAuditorAgent",
        step="audit_check",
        input_data={"test": "input"},
        output_data={"test": "output"},
        start_time=1000.0,
    )

    assert trace_file.exists()
    found = False
    with open(trace_file, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                if rec.get("run_id") == test_run_id:
                    assert rec.get("agent_name") == "TestAuditorAgent"
                    assert rec.get("step") == "audit_check"
                    found = True
                    break
    assert found, f"Run ID {test_run_id} not found in {trace_file}"


def test_qa_latency_and_timings_instrumentation(monkeypatch):
    """Verify Q&A response includes execution timing breakdown and correlation run_id."""
    from rfp_intelligence.api import routes
    from rfp_intelligence.llm.client import LLMResponse

    monkeypatch.setattr(
        routes.llm,
        "generate",
        lambda *args, **kwargs: LLMResponse(
            content='{"answer": "July 9, 2024", "sources": [], "confidence": 0.95}',
            provider="gemini",
            model="gemini-3.5-flash",
            parsed_json={"answer": "July 9, 2024", "sources": [], "confidence": 0.95},
            is_live=True,
        ),
    )
    res = client.post(
        "/ask",
        json={"question": "What is the submission deadline?", "bid_id": "Bid1"},
    )
    assert res.status_code == 200
    data = res.json()
    assert "answer" in data
    assert "sources" in data
    assert data.get("execution_time_ms") is not None
    assert data.get("execution_time_ms") >= 0.0
    assert "run_id" in data
    assert "timings" in data
    if data.get("timings"):
        assert "retrieval_ms" in data["timings"]
