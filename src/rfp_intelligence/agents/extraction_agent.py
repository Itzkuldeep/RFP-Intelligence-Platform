"""Extraction Agent: Extracts 20 structured fields from retrieved evidence."""
import json
import logging
from typing import Any, Dict, List
from rfp_intelligence.llm.client import LLMService
from rfp_intelligence.schemas import FieldResult, REQUIRED_FIELDS

logger = logging.getLogger("rfp_intelligence.agents.extraction")

EXTRACTION_SYSTEM_PROMPT = """You are a rigorous procurement document extraction agent.
Your task is to extract specified RFP/Bid fields ONLY from the provided evidence passages.

CRITICAL GROUNDING RULES:
1. Every non-null value MUST be directly supported by the provided evidence passages.
2. For every non-null value, provide at least one source citation:
   - "file": exact filename from the evidence header
   - "page": physical page number as an integer, or null if from an HTML file
   - "quote": an exact or verbatim excerpt from the passage proving the value
3. If the evidence does NOT state or establish a requirement/value, set "value": null, "sources": [], "confidence": 0.0, and "notes": "Not found in documents".
4. Do NOT confuse "not mentioned" with "not required".
5. Never invent or hallucinate dates, dollar amounts, part numbers, or contact info.
6. Output MUST be valid JSON mapping each field name to an object with:
   {"value": str or null, "sources": [{"file": str, "page": int or null, "quote": str}], "confidence": float between 0.0 and 1.0, "notes": str}
   Always escape quotes inside string values (e.g. \\" for inch marks). If there are no notes, set "notes": "".
"""

GROUP_FIELDS = {
    "identity": ["Bid Number", "Title", "Bid Submission Type", "contact_info", "company_name"],
    "dates_and_terms": ["Due Date", "Term of Bid", "Pre Bid Meeting", "Delivery Date", "Payment Terms"],
    "legal_and_commercial": ["Bid Bond Requirement", "Installation", "Any Additional Documentation Required", "MFG for Registration", "Contract or Cooperative to use"],
    "products_and_specs": ["Model_no", "Part_no", "Product", "Bid Summary", "Product Specification"],
}

def _normalize_group_result(raw: Any, fields_to_extract: List[str]) -> Dict[str, Dict[str, Any]]:
    """Normalizes various JSON shapes (dict, list, wrapped dict) into Dict[field_name, field_dict]."""
    result: Dict[str, Dict[str, Any]] = {}
    if not raw:
        return result

    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                f_name = item.get("field") or item.get("name") or item.get("field_name") or item.get("title")
                if not f_name:
                    for k in item.keys():
                        if k in fields_to_extract:
                            f_name = k
                            item = item[k]
                            break
                if f_name and isinstance(item, dict):
                    result[f_name] = item
                elif f_name:
                    result[f_name] = {"value": str(item) if item is not None else None, "sources": [], "confidence": 0.8, "notes": ""}

    elif isinstance(raw, dict):
        # Check for wrapper keys like "fields", "data", or group_name
        for wrapper_key in ["fields", "data", "results", "extracted_fields"]:
            if wrapper_key in raw and isinstance(raw[wrapper_key], (dict, list)):
                return _normalize_group_result(raw[wrapper_key], fields_to_extract)

        if len(raw) == 1:
            only_key = next(iter(raw.keys()))
            if only_key not in fields_to_extract and isinstance(raw[only_key], (dict, list)):
                return _normalize_group_result(raw[only_key], fields_to_extract)

        for k, v in raw.items():
            if isinstance(v, dict):
                result[k] = v
            else:
                result[k] = {"value": str(v) if v is not None else None, "sources": [], "confidence": 0.8, "notes": ""}

    return result

class ExtractionAgent:
    """Extracts field groups grounded on retrieved evidence."""

    def __init__(self, llm_service: LLMService):
        self.llm = llm_service

    def extract_group(self, bid_id: str, group_name: str, evidence_chunks: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        fields_to_extract = GROUP_FIELDS.get(group_name, [])
        if not fields_to_extract:
            return {}

        # Format context passages
        passages_text = []
        for i, c in enumerate(evidence_chunks, start=1):
            page_info = f"Physical Page {c.get('page_number')}" if c.get('page_number') is not None else f"Section {c.get('section')}"
            passages_text.append(f"--- Evidence Passage {i} [{c.get('file_name')} | {page_info}] ---\n{c.get('chunk_text')}\n")

        context_str = "\n".join(passages_text)

        prompt = f"""Bid ID: {bid_id}
Field Group: {group_name}
Required Fields to Extract:
{json.dumps(fields_to_extract, indent=2)}

Retrieved Evidence Passages:
{context_str}

Extract the requested fields now as JSON mapping field names to objects."""

        try:
            resp = self.llm.generate(prompt=prompt, system_prompt=EXTRACTION_SYSTEM_PROMPT, json_mode=True)
            
            # Normalize structure from parsed_json or text
            parsed = resp.parsed_json or self.llm.parse_json_from_text(resp.content)
            normalized = _normalize_group_result(parsed, fields_to_extract)
            if normalized:
                return normalized

            logger.warning(f"Could not parse valid field dictionary for group {group_name} in {bid_id}. Output was: {resp.content[:150]}")
            return {
                f: {
                    "value": None,
                    "sources": [],
                    "confidence": 0.0,
                    "notes": f"Extraction format parsing failed for {group_name}",
                }
                for f in fields_to_extract
            }
        except Exception as e:
            from rfp_intelligence.llm.client import GeminiError, LLMConfigurationError
            if isinstance(e, (GeminiError, LLMConfigurationError)):
                logger.error(f"Provider failure during extraction for {bid_id} group {group_name}: {e}")
                raise e
            logger.warning(f"Extraction error for group {group_name} in {bid_id}: {e}. Returning default fields.")
            return {
                f: {
                    "value": None,
                    "sources": [],
                    "confidence": 0.0,
                    "notes": f"Extraction error: {e}",
                }
                for f in fields_to_extract
            }


    def extract_all_groups(self, bid_id: str, evidence_by_group: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Dict[str, Any]]:
        combined_fields: Dict[str, Dict[str, Any]] = {}
        for group in ["identity", "dates_and_terms", "legal_and_commercial", "products_and_specs"]:
            evidence = evidence_by_group.get(group, [])
            group_res = self.extract_group(bid_id, group, evidence)
            combined_fields.update(group_res)

        # Ensure all 20 required fields are present
        for req_field in REQUIRED_FIELDS:
            if req_field not in combined_fields:
                combined_fields[req_field] = {
                    "value": None,
                    "sources": [],
                    "confidence": 0.0,
                    "notes": "Not found in documents",
                }

        return combined_fields
