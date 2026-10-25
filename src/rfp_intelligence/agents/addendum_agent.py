"""Addendum Reconciliation Agent: compares original requirements with addendums and records changes."""
import json
import logging
from typing import Any, Dict, List, Tuple
from rfp_intelligence.llm.client import LLMService
from rfp_intelligence.schemas import AddendumChange

logger = logging.getLogger("rfp_intelligence.agents.addendum")

ADDENDUM_SYSTEM_PROMPT = """You are an expert addendum reconciliation analyst for procurement contracts.
Your task is to examine addendums and identify any EXPLICIT changes, revisions, extensions, or clarifications to the original RFP requirements.

RULES:
1. Only record changes that are explicitly stated in the addendum text (e.g. revised due date, clarified warranty, mandatory etching/tagging).
2. Do NOT assume an addendum overrides a field unless the text actually mentions or changes that requirement.
3. For each real change, specify:
   - "field_name": one of the 20 RFP fields (e.g., "Due Date", "Installation", "Product Specification")
   - "original_value": the prior requirement from the base RFP
   - "new_value": the updated/overriding requirement established by the addendum
   - "source_file": the exact addendum filename
   - "source_page": the physical page number (int) where the change appears
   - "quote": the exact verbatim passage from the addendum text proving the change (NOT an explanation or summary)
   - "reason": clear explanation of what changed
4. Do NOT record a change if the new value is identical to the original value.
5. Output as a JSON array of objects with the keys above."""

class AddendumReconciliationAgent:
    """Detects addendum changes and updates draft fields while maintaining an audit trail."""

    def __init__(self, llm_service: LLMService):
        self.llm = llm_service

    def reconcile(
        self,
        bid_id: str,
        draft_fields: Dict[str, Dict[str, Any]],
        addendum_chunks: List[Dict[str, Any]],
    ) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
        if not addendum_chunks:
            logger.info(f"No addendum chunks found for {bid_id}. Skipping reconciliation.")
            return draft_fields, []

        passages_text = []
        for i, c in enumerate(addendum_chunks, start=1):
            page_info = f"Physical Page {c.get('page_number')}" if c.get('page_number') is not None else f"Section {c.get('section')}"
            passages_text.append(f"--- Addendum Passage {i} [{c.get('file_name')} | {page_info}] ---\n{c.get('chunk_text')}\n")

        draft_summary_lines = [
            f"- {k}: {v.get('value')}"
            for k, v in draft_fields.items()
            if v and v.get("value") is not None
        ]
        draft_summary = "\n".join(draft_summary_lines) if draft_summary_lines else "None yet extracted"

        prompt = f"""Bid ID: {bid_id}
Current Extracted Draft Fields:
{draft_summary}

Addendum Evidence Passages:
{chr(10).join(passages_text)}

Identify all explicit modifications or clarifications made by the addendums. Output as JSON list."""

        recorded_changes: List[Dict[str, Any]] = []
        try:
            resp = self.llm.generate(prompt=prompt, system_prompt=ADDENDUM_SYSTEM_PROMPT, json_mode=True)
            changes = resp.parsed_json or self.llm.parse_json_from_text(resp.content)
            if isinstance(changes, list):
                recorded_changes = changes
        except Exception as e:
            from rfp_intelligence.llm.client import GeminiError, LLMConfigurationError
            if isinstance(e, (GeminiError, LLMConfigurationError)):
                logger.error(f"Provider failure during addendum reconciliation for {bid_id}: {e}")
                raise e
            logger.error(f"Addendum reconciliation failed for {bid_id}: {e}")

        # Apply changes to draft fields with strict verification
        updated_fields = dict(draft_fields)
        valid_changes: List[Dict[str, Any]] = []

        for ch in recorded_changes:
            fname = ch.get("field_name")
            if not fname or fname not in updated_fields:
                continue

            current_val = updated_fields[fname].get("value")
            new_val = ch.get("new_value")
            orig_val = ch.get("original_value") or current_val

            # Do not create an addendum change when before and after values are identical
            if orig_val and new_val and str(orig_val).strip().lower() == str(new_val).strip().lower():
                logger.debug(f"Skipping redundant addendum change for {fname} in {bid_id}: values identical ('{orig_val}').")
                continue

            # Ensure verbatim quote is drawn from source text, not reason string
            quote_text = ch.get("quote") or ch.get("exact_quote")
            if not quote_text or quote_text == ch.get("reason"):
                # Locate verbatim text in matching addendum chunk
                target_file = ch.get("source_file")
                for ac in addendum_chunks:
                    if not target_file or ac.get("file_name") == target_file:
                        txt = ac.get("chunk_text", "")
                        if new_val and str(new_val).lower() in txt.lower():
                            quote_text = txt.strip()
                            break
                if not quote_text:
                    quote_text = str(new_val)

            ch_clean = {
                "field_name": fname,
                "original_value": orig_val,
                "new_value": new_val,
                "source_file": ch.get("source_file", ""),
                "source_page": ch.get("source_page"),
                "reason": ch.get("reason", f"Revised by {ch.get('source_file')}"),
                "quote": quote_text,
            }
            valid_changes.append(ch_clean)

            orig_str = str(orig_val).strip()
            curr_str = str(current_val).strip()
            new_str = str(new_val).strip()

            if orig_str and orig_str in curr_str and orig_str.lower() != curr_str.lower():
                merged_val = curr_str.replace(orig_str, new_str)
                updated_sources = (updated_fields[fname].get("sources") or []) + [{
                    "file": ch_clean["source_file"],
                    "page": ch_clean["source_page"],
                    "quote": quote_text,
                }]
            else:
                merged_val = new_val
                updated_sources = [{
                    "file": ch_clean["source_file"],
                    "page": ch_clean["source_page"],
                    "quote": quote_text,
                }]

            updated_fields[fname]["value"] = merged_val
            updated_fields[fname]["sources"] = updated_sources
            updated_fields[fname]["confidence"] = 0.99
            updated_fields[fname]["notes"] = f"Overridden by addendum: {ch_clean['reason']} (Prior value: '{orig_val}')"
            logger.info(f"Reconciled {fname} in {bid_id}: '{orig_val}' -> '{new_val}'")

        return updated_fields, valid_changes

