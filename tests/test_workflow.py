"""Smoke tests for LangGraph multi-agent workflow."""
import pytest
from rfp_intelligence.agents.graph import run_extraction, run_qa
from rfp_intelligence.llm.mock import MockLLMService

def test_bid1_extraction():
    res = run_extraction("Bid1", llm_service=MockLLMService())
    assert res is not None
    assert res["bid_id"] == "Bid1"
    assert len(res["fields"]) == 20
    assert "Due Date" in res["fields"]
    assert "July 9" in res["fields"]["Due Date"]["value"]
    assert res["validation"]["passed"] >= 18

def test_bid2_extraction():
    res = run_extraction("Bid2", llm_service=MockLLMService())
    assert res is not None
    assert res["bid_id"] == "Bid2"
    assert len(res["fields"]) == 20
    assert "Latitude 5550" in res["fields"]["Product"]["value"]
    assert res["validation"]["passed"] >= 18

def test_qa_workflow():
    res = run_qa("What is the submission deadline for Bid1 after all addendums?", bid_id="Bid1", llm_service=MockLLMService())
    assert res is not None
    assert "July 9" in res["answer"]
    assert len(res["sources"]) > 0

def test_cli_single_bid(monkeypatch, tmp_path):
    import main
    monkeypatch.setattr(main, "run_extraction", lambda bid_id: {"bid_id": bid_id, "fields": {}, "validation": {"passed": 20}, "addendum_changes": []})

    class DummyArgs:
        bid = "Bid1"
        output_dir = str(tmp_path)
        force = False

    main.cmd_single_bid(DummyArgs())
    out_file = tmp_path / "Bid1.json"
    assert out_file.exists()

