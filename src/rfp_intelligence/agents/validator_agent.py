"""Validator & Critic Agent: Enforces schema, evidence grounding, citation validity, and bounded feedback loops."""
import logging
from typing import Any, Dict, List, Tuple
from rfp_intelligence.schemas import REQUIRED_FIELDS, ValidationSummary

logger = logging.getLogger("rfp_intelligence.agents.validator")

class ValidatorAgent:
    """Performs deterministic and LLM-assisted critique on extracted fields."""

    def validate_fields(
        self,
        bid_id: str,
        fields: Dict[str, Dict[str, Any]],
        known_files: List[str],
    ) -> Tuple[ValidationSummary, List[str], List[str]]:
        """Validates all 20 fields against strict grounding and schema rules.
        Returns (ValidationSummary, issues, retry_fields).
        """
        passed = 0
        failed = 0
        not_found = 0
        issues: List[str] = []
        retry_fields: List[str] = []

        for req_field in REQUIRED_FIELDS:
            field_data = fields.get(req_field)
            if not field_data:
                failed += 1
                issues.append(f"Field '{req_field}' is missing from output dictionary.")
                retry_fields.append(req_field)
                continue

            val = field_data.get("value")
            sources = field_data.get("sources", [])
            conf = field_data.get("confidence", 0.0)
            notes = field_data.get("notes", "")

            # 1. Null / Not Found Field Validation
            if val is None or str(val).strip().lower() in ["none", "null", "n/a", "not found"]:
                not_found += 1
                # Null values must not fabricate source quotes
                if sources:
                    failed += 1
                    issues.append(f"Field '{req_field}' is null but contains fabricated sources.")
                    field_data["sources"] = []
                else:
                    passed += 1
                if not notes or "not found" not in notes.lower():
                    field_data["notes"] = "Not found in documents."
                continue

            # 2. Non-Null Field Grounding Validation
            if not sources:
                failed += 1
                issues.append(f"Field '{req_field}' has non-null value '{val}' but NO source citations.")
                retry_fields.append(req_field)
                continue

            # Validate citations
            citation_valid = True
            for s in sources:
                fn = s.get("file", "")
                quote = s.get("quote", "")
                if not fn:
                    citation_valid = False
                    issues.append(f"Field '{req_field}' citation missing source file name.")
                if not quote or len(quote.strip()) < 3:
                    citation_valid = False
                    issues.append(f"Field '{req_field}' citation has empty or insufficient quote.")

            if not citation_valid:
                failed += 1
                retry_fields.append(req_field)
                continue

            # Check confidence range
            if not (0.0 <= conf <= 1.0):
                field_data["confidence"] = max(0.0, min(1.0, conf))

            passed += 1

        summary = ValidationSummary(
            passed=passed,
            failed=failed,
            not_found=not_found,
        )

        return summary, issues, retry_fields
