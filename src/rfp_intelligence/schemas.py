"""Pydantic data schemas for the RFP Intelligence Platform."""
from typing import Optional, List, Dict, Any, Union
from pydantic import BaseModel, Field, field_validator

REQUIRED_FIELDS = [
    "Bid Number",
    "Title",
    "Due Date",
    "Bid Submission Type",
    "Term of Bid",
    "Pre Bid Meeting",
    "Installation",
    "Bid Bond Requirement",
    "Delivery Date",
    "Payment Terms",
    "Any Additional Documentation Required",
    "MFG for Registration",
    "Contract or Cooperative to use",
    "Model_no",
    "Part_no",
    "Product",
    "contact_info",
    "company_name",
    "Bid Summary",
    "Product Specification",
]

class SourceCitation(BaseModel):
    file: str = Field(description="Name of the source file")
    page: Optional[int] = Field(default=None, description="Physical 1-indexed PDF page number, null for HTML")
    quote: str = Field(description="Exact or near-exact supporting text passage")
    chunk_id: Optional[str] = Field(default=None, description="Deterministic chunk identifier")

    @field_validator("page", mode="before")
    @classmethod
    def normalize_page(cls, v: Any) -> Optional[int]:
        if v is None or v == "" or v == "null" or v == "None":
            return None
        if isinstance(v, int):
            return v if v > 0 else None
        if isinstance(v, float):
            return int(v) if v > 0 else None
        if isinstance(v, str):
            v_str = v.strip()
            if v_str.isdigit():
                val = int(v_str)
                return val if val > 0 else None
        return None

class FieldResult(BaseModel):
    value: Optional[str] = Field(default=None, description="Extracted value or null if not found")
    sources: List[SourceCitation] = Field(default_factory=list, description="List of source citations supporting this value")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="Confidence score from 0.0 to 1.0")
    notes: Optional[str] = Field(default="", description="Explanatory notes, reconciliation details, or 'Not found in documents'")

    @field_validator("notes", mode="before")
    @classmethod
    def normalize_notes(cls, v: Any) -> str:
        if v is None:
            return ""
        return str(v)

    @field_validator("value", mode="before")
    @classmethod
    def normalize_value(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        if isinstance(v, (list, tuple)):
            return ", ".join(str(x) for x in v)
        if isinstance(v, (int, float, bool)):
            return str(v)
        return str(v).strip()

    @field_validator("confidence", mode="before")
    @classmethod
    def normalize_confidence(cls, v: Any) -> float:
        if v is None:
            return 0.0
        try:
            val = float(v)
            if val > 1.0 and val <= 100.0:
                val = val / 100.0
            return max(0.0, min(1.0, val))
        except (ValueError, TypeError):
            return 0.0

class AddendumChange(BaseModel):
    field_name: str = Field(description="Name of the affected field")
    original_value: Optional[str] = Field(default=None, description="Original value from base RFP or prior document")
    new_value: Optional[str] = Field(default=None, description="Overriding value established by addendum")
    source_file: str = Field(description="Addendum file name")
    source_page: Optional[int] = Field(default=None, description="Physical page number of the change")
    reason: str = Field(description="Explanation of what changed and why")

    @field_validator("source_page", mode="before")
    @classmethod
    def normalize_source_page(cls, v: Any) -> Optional[int]:
        if v is None or v == "" or v == "null" or v == "None":
            return None
        if isinstance(v, int):
            return v if v > 0 else None
        if isinstance(v, float):
            return int(v) if v > 0 else None
        if isinstance(v, str):
            v_str = v.strip()
            if v_str.isdigit():
                val = int(v_str)
                return val if val > 0 else None
        return None

class ValidationSummary(BaseModel):
    passed: int = Field(default=0, description="Number of validated fields")
    failed: int = Field(default=0, description="Number of fields that failed validation rules")
    not_found: int = Field(default=0, description="Number of fields genuinely not established in documents")

class BidExtractionResult(BaseModel):
    bid_id: str = Field(description="Identifier for the bid, e.g. Bid1, Bid2")
    fields: Dict[str, FieldResult] = Field(description="Extracted 20 required fields")
    addendum_changes: List[AddendumChange] = Field(default_factory=list, description="Chronological addendum changes")
    validation: ValidationSummary = Field(default_factory=ValidationSummary, description="Validation totals")
    cached: bool = Field(default=False, description="Whether this result was served from cache")

class SearchResultItem(BaseModel):
    chunk_id: str
    bid_id: str
    file_name: str
    page_number: Optional[int] = None
    section: Optional[str] = None
    doc_type: str
    addendum_number: Optional[int] = None
    chunk_text: str
    score: float
    rank: int
    dense_rank: Optional[int] = None
    sparse_rank: Optional[int] = None

class QAResponse(BaseModel):
    bid_id: Optional[str] = None
    question: str
    answer: str
    sources: List[SourceCitation]
    confidence: float = 1.0
    execution_time_ms: Optional[float] = None
    provider_used: Optional[str] = "gemini"
    fallback_triggered: bool = False
    run_id: Optional[str] = None
    timings: Optional[Dict[str, float]] = None
    is_live: bool = True
    error_category: Optional[str] = None
    error_details: Optional[str] = None
    cached: bool = False
    cache_hit_type: Optional[str] = None
    cache_similarity: Optional[float] = None


class DocumentChunk(BaseModel):
    chunk_id: str
    bid_id: str
    folder_path: str
    file_name: str
    file_hash: str
    doc_type: str
    addendum_number: Optional[int] = None
    page_number: Optional[int] = None
    printed_page_number: Optional[str] = None
    document_date: Optional[str] = None
    section: Optional[str] = None
    chunk_text: str
    token_count: int
