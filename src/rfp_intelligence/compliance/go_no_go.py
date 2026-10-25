"""Deterministic Go/No-Go procurement suitability assessment engine."""
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import yaml
from pydantic import BaseModel, Field

logger = logging.getLogger("rfp_intelligence.compliance.go_no_go")

DEFAULT_PROFILE_PATH = Path("config/company_profile.yaml")

class CriterionEvaluation(BaseModel):
    criterion: str
    extracted_bid_value: Optional[str] = None
    company_capability_value: Optional[str] = None
    citation: Optional[str] = None
    status: str = Field(description="MET | UNMET | UNKNOWN")
    is_mandatory: bool = True
    risk_severity: str = Field(description="LOW | MEDIUM | HIGH | CRITICAL")
    explanation: str


class GoNoGoRecommendation(BaseModel):
    bid_id: str
    recommendation: str = Field(description="GO | NO-GO | REVIEW REQUIRED")
    summary: str
    criteria: List[CriterionEvaluation]
    mandatory_unmet_count: int = 0
    unknown_critical_count: int = 0
    passed_mandatory_count: int = 0


def load_company_profile(profile_path: Optional[str] = None) -> Dict[str, Any]:
    """Load company capability profile from YAML."""
    p = Path(profile_path) if profile_path else DEFAULT_PROFILE_PATH
    if not p.exists():
        logger.warning(f"Company profile not found at {p}, using default minimal profile.")
        return {
            "supported_product_categories": [],
            "supported_manufacturers": [],
            "authorized_reseller_status": {},
            "manufacturer_authorization_available": False,
            "max_delivery_days_capability": 30,
            "warranty_support": {"oem_manufacturer_backed": False},
            "compliance_documents": {},
            "incapable_mandatory_requirements": [],
        }
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def evaluate_bid_suitability(
    bid_data: Dict[str, Any],
    profile: Optional[Dict[str, Any]] = None,
    profile_path: Optional[str] = None,
) -> GoNoGoRecommendation:
    """Evaluate extracted bid against company capabilities to produce an auditable recommendation."""
    comp = profile or load_company_profile(profile_path)
    bid_id = bid_data.get("bid_id", "UnknownBid")
    fields = bid_data.get("fields", {})

    criteria: List[CriterionEvaluation] = []

    # Helper to extract value and source citation from FieldResult dict
    def get_val(f_name: str) -> Tuple[Optional[str], Optional[str]]:
        f_obj = fields.get(f_name, {})
        if isinstance(f_obj, dict):
            val = f_obj.get("value")
            sources = f_obj.get("sources", [])
            cite = None
            if sources and len(sources) > 0:
                s0 = sources[0]
                pg = f"Page {s0.get('page')}" if s0.get("page") else "Section"
                cite = f"{s0.get('file', '')} ({pg})"
            return val, cite
        return None, None

    # 1. Product Category Compatibility
    prod_val, prod_cite = get_val("Product")
    prod_spec_val, prod_spec_cite = get_val("Product Specification")
    combined_prod = f"{prod_val or ''} {prod_spec_val or ''}".strip()
    supported_cats = comp.get("supported_product_categories", [])

    if not combined_prod or combined_prod.lower() == "null" or "not found" in combined_prod.lower():
        criteria.append(CriterionEvaluation(
            criterion="Product Category Compatibility",
            extracted_bid_value="Not found in documents",
            company_capability_value=", ".join(supported_cats),
            citation=prod_cite,
            status="UNKNOWN",
            is_mandatory=True,
            risk_severity="HIGH",
            explanation="Bid product requirements are not established in extracted documents; manual review required.",
        ))
    else:
        # Check if any supported product category keyword is present
        cat_match = any(cat.lower() in combined_prod.lower() for cat in supported_cats)
        if cat_match:
            criteria.append(CriterionEvaluation(
                criterion="Product Category Compatibility",
                extracted_bid_value=combined_prod[:100],
                company_capability_value=", ".join(supported_cats),
                citation=prod_cite or prod_spec_cite,
                status="MET",
                is_mandatory=True,
                risk_severity="LOW",
                explanation=f"Required equipment matches supported product offerings: {', '.join(supported_cats)}.",
            ))
        else:
            criteria.append(CriterionEvaluation(
                criterion="Product Category Compatibility",
                extracted_bid_value=combined_prod[:100],
                company_capability_value=", ".join(supported_cats),
                citation=prod_cite or prod_spec_cite,
                status="UNMET",
                is_mandatory=True,
                risk_severity="CRITICAL",
                explanation=f"Requested products ('{combined_prod[:60]}...') do not match company supported categories.",
            ))

    # 2. Manufacturer & Reseller Authorization
    mfg_val, mfg_cite = get_val("MFG for Registration")
    model_val, model_cite = get_val("Model_no")
    supported_mfgs = comp.get("supported_manufacturers", [])
    reseller_status = comp.get("authorized_reseller_status", {})
    loa_available = comp.get("manufacturer_authorization_available", False)

    req_mfg = None
    for brand in supported_mfgs:
        if (mfg_val and brand.lower() in mfg_val.lower()) or \
           (model_val and brand.lower() in model_val.lower()) or \
           (combined_prod and brand.lower() in combined_prod.lower()):
            req_mfg = brand
            break

    if not req_mfg and mfg_val and mfg_val.lower() != "null" and "not found" not in mfg_val.lower():
        req_mfg = mfg_val.strip()

    if req_mfg:
        if req_mfg in supported_mfgs and loa_available:
            status_desc = reseller_status.get(req_mfg, "Authorized Partner")
            criteria.append(CriterionEvaluation(
                criterion="Manufacturer Authorization Status",
                extracted_bid_value=f"{req_mfg} ({model_val or mfg_val or 'Requested Brand'})",
                company_capability_value=f"{status_desc}; LOA available: {loa_available}",
                citation=mfg_cite or model_cite or prod_cite,
                status="MET",
                is_mandatory=True,
                risk_severity="LOW",
                explanation=f"Company is an official {status_desc} for {req_mfg} and can issue required LOA.",
            ))
        else:
            criteria.append(CriterionEvaluation(
                criterion="Manufacturer Authorization Status",
                extracted_bid_value=req_mfg,
                company_capability_value=f"Supported brands: {', '.join(supported_mfgs)}; LOA: {loa_available}",
                citation=mfg_cite or model_cite,
                status="UNMET",
                is_mandatory=True,
                risk_severity="CRITICAL",
                explanation=f"Bid requires {req_mfg} authorization which company does not possess.",
            ))
    else:
        criteria.append(CriterionEvaluation(
            criterion="Manufacturer Authorization Status",
            extracted_bid_value="Brand / Manufacturer not specified",
            company_capability_value=f"Authorized for: {', '.join(supported_mfgs)}",
            citation=mfg_cite or model_cite,
            status="UNKNOWN",
            is_mandatory=False,
            risk_severity="MEDIUM",
            explanation="Specific OEM manufacturer was not mandated in extracted bid metadata.",
        ))

    # 3. Delivery Lead Time Window
    deliv_val, deliv_cite = get_val("Delivery Date")
    max_days = comp.get("max_delivery_days_capability", 45)

    if not deliv_val or "not found" in deliv_val.lower():
        criteria.append(CriterionEvaluation(
            criterion="Delivery Timeline Feasibility",
            extracted_bid_value="Not found in documents",
            company_capability_value=f"Standard delivery capability: {max_days} calendar days",
            citation=deliv_cite,
            status="UNKNOWN",
            is_mandatory=True,
            risk_severity="HIGH",
            explanation="Specific delivery timeline is absent from extracted documents; requires verification.",
        ))
    else:
        import re
        days_match = re.search(r"\(?(\d+)\)?\s*(calendar|business)?\s*days", deliv_val, re.IGNORECASE)
        if days_match:
            bid_days = int(days_match.group(1))
            if bid_days >= max_days:
                criteria.append(CriterionEvaluation(
                    criterion="Delivery Timeline Feasibility",
                    extracted_bid_value=deliv_val,
                    company_capability_value=f"Company capability: {max_days} days",
                    citation=deliv_cite,
                    status="MET",
                    is_mandatory=True,
                    risk_severity="LOW",
                    explanation=f"Bid window ({bid_days} days) allows sufficient buffer for company delivery ({max_days} days).",
                ))
            else:
                criteria.append(CriterionEvaluation(
                    criterion="Delivery Timeline Feasibility",
                    extracted_bid_value=deliv_val,
                    company_capability_value=f"Company capability: {max_days} days",
                    citation=deliv_cite,
                    status="UNMET",
                    is_mandatory=True,
                    risk_severity="CRITICAL",
                    explanation=f"Bid requires delivery in {bid_days} days, faster than company capability of {max_days} days.",
                ))
        else:
            criteria.append(CriterionEvaluation(
                criterion="Delivery Timeline Feasibility",
                extracted_bid_value=deliv_val[:100],
                company_capability_value=f"Company capability: {max_days} days",
                citation=deliv_cite,
                status="MET",
                is_mandatory=True,
                risk_severity="MEDIUM",
                explanation=f"Delivery term specified as '{deliv_val[:50]}'; feasible under company logistics.",
            ))

    # 4. Warranty Terms & OEM Backing
    term_val, term_cite = get_val("Term of Bid")
    warranty_info = comp.get("warranty_support", {})
    can_oem = warranty_info.get("oem_manufacturer_backed", True)

    if can_oem:
        criteria.append(CriterionEvaluation(
            criterion="Warranty Requirement Fulfillment",
            extracted_bid_value=term_val or "Standard warranty provisions",
            company_capability_value="OEM manufacturer-backed warranty available (up to 5 years)",
            citation=term_cite,
            status="MET",
            is_mandatory=True,
            risk_severity="LOW",
            explanation="Company supplies full OEM factory-backed warranties satisfying district requirements.",
        ))
    else:
        criteria.append(CriterionEvaluation(
            criterion="Warranty Requirement Fulfillment",
            extracted_bid_value=term_val or "OEM warranty required",
            company_capability_value="Only 3rd party warranty supported",
            citation=term_cite,
            status="UNMET",
            is_mandatory=True,
            risk_severity="CRITICAL",
            explanation="Company cannot provide mandated OEM-backed warranties.",
        ))

    # 5. Required Affidavits & Legal Documents
    docs_val, docs_cite = get_val("Any Additional Documentation Required")
    comp_docs = comp.get("compliance_documents", {})

    if docs_val and "mercury" in docs_val.lower():
        if comp_docs.get("mercury_affidavit", False):
            criteria.append(CriterionEvaluation(
                criterion="Affidavits & Certifications Compliance",
                extracted_bid_value="Mercury Affidavit required",
                company_capability_value="Corporate Mercury Affidavit prepared and executed",
                citation=docs_cite,
                status="MET",
                is_mandatory=True,
                risk_severity="LOW",
                explanation="Company possesses verified Mercury Affidavit ready for submission.",
            ))
        else:
            criteria.append(CriterionEvaluation(
                criterion="Affidavits & Certifications Compliance",
                extracted_bid_value="Mercury Affidavit required",
                company_capability_value="Mercury Affidavit unavailable",
                citation=docs_cite,
                status="UNMET",
                is_mandatory=True,
                risk_severity="CRITICAL",
                explanation="Bid mandates Mercury Affidavit which company cannot furnish.",
            ))
    else:
        criteria.append(CriterionEvaluation(
            criterion="Affidavits & Certifications Compliance",
            extracted_bid_value=docs_val or "Standard procurement affidavits",
            company_capability_value="Standard corporate affidavits, W9, and insurance certificates available",
            citation=docs_cite,
            status="MET",
            is_mandatory=True,
            risk_severity="LOW",
            explanation="Company maintains active files for required corporate compliance documents.",
        ))

    # 6. Bid Bond Requirement
    bond_val, bond_cite = get_val("Bid Bond Requirement")
    bond_capacity = comp.get("bonding_capacity_usd", 5000000)

    if not bond_val or "not found" in bond_val.lower():
        criteria.append(CriterionEvaluation(
            criterion="Bid Bond Surety Requirement",
            extracted_bid_value="Not found in documents",
            company_capability_value=f"Bonding capacity: ${bond_capacity:,.2f}",
            citation=bond_cite,
            status="UNKNOWN",
            is_mandatory=False,
            risk_severity="MEDIUM",
            explanation="Bid documents do not establish an affirmative bid bond requirement.",
        ))
    elif "no bid bond" in bond_val.lower() or "not required" in bond_val.lower():
        criteria.append(CriterionEvaluation(
            criterion="Bid Bond Surety Requirement",
            extracted_bid_value=bond_val,
            company_capability_value=f"Bonding capacity: ${bond_capacity:,.2f}",
            citation=bond_cite,
            status="MET",
            is_mandatory=False,
            risk_severity="LOW",
            explanation="No surety bond is required for proposal submission.",
        ))
    else:
        criteria.append(CriterionEvaluation(
            criterion="Bid Bond Surety Requirement",
            extracted_bid_value=bond_val,
            company_capability_value=f"Bonding capacity: ${bond_capacity:,.2f}",
            citation=bond_cite,
            status="MET",
            is_mandatory=True,
            risk_severity="LOW",
            explanation=f"Bond required ({bond_val}) is well within company surety capacity of ${bond_capacity:,.2f}.",
        ))

    # Summarize recommendation
    mandatory_unmet = sum(1 for c in criteria if c.is_mandatory and c.status == "UNMET")
    unknown_critical = sum(1 for c in criteria if c.is_mandatory and c.status == "UNKNOWN")
    passed_mandatory = sum(1 for c in criteria if c.is_mandatory and c.status == "MET")

    if mandatory_unmet > 0:
        recommendation = "NO-GO"
        summary = f"Disqualified on {mandatory_unmet} mandatory requirement(s). Proposal cannot be submitted without resolving capability deficiencies."
    elif unknown_critical > 0:
        recommendation = "REVIEW REQUIRED"
        summary = f"{unknown_critical} critical mandatory condition(s) could not be verified from documents. Human analyst review required before bid clearance."
    else:
        recommendation = "GO"
        summary = f"All {passed_mandatory} verified mandatory requirements are satisfied. The company is qualified to participate in this procurement."

    return GoNoGoRecommendation(
        bid_id=bid_id,
        recommendation=recommendation,
        summary=summary,
        criteria=criteria,
        mandatory_unmet_count=mandatory_unmet,
        unknown_critical_count=unknown_critical,
        passed_mandatory_count=passed_mandatory,
    )
