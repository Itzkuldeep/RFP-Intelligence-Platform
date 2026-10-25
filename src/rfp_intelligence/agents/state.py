"""Typed shared state definition for LangGraph workflow."""
from typing import Any, Dict, List, Optional
from typing_extensions import TypedDict

class AgentState(TypedDict):
    run_id: str
    mode: str  # "extract" or "qa"
    bid_id: str
    question: Optional[str]
    plan: List[str]
    retrieved_evidence: Dict[str, Any]  # group_key -> list of evidence chunks
    draft_fields: Dict[str, Any]  # field_name -> dict(value, sources, confidence, notes)
    addendum_changes: List[Dict[str, Any]]  # list of AddendumChange dicts
    validation_results: Dict[str, Any]  # passed, failed, not_found, issues, retry_fields
    retry_count: int
    max_retries: int
    final_output: Optional[Dict[str, Any]]
    error: Optional[str]
    retrieval_ms: Optional[float]
