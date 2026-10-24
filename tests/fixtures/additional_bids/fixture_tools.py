"""Helpers for the synthetic Bid3_Test / Bid4_Test fixtures: gold loading, evidence
verification against real parser output, fact-based extraction/QA scoring, and an
injectable deterministic LLM double.

The fake LLM only answers from gold facts whose verbatim evidence is present in the
prompt it receives, so it measures retrieval -> agent -> citation plumbing. It does NOT
measure live Gemini answer quality.
"""
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE_ROOT = ROOT / "data" / "tests" / "fixtures" / "additional_bids"
BIDS = ("Bid3_Test", "Bid4_Test")


def norm(text: Optional[str]) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def load_gold(bid_id: str) -> Dict[str, Any]:
    return json.loads((HERE / bid_id / "gold_extraction.json").read_text(encoding="utf-8"))


def load_qa() -> Dict[str, Any]:
    return json.loads((HERE / "qa_gold.json").read_text(encoding="utf-8"))


def evidence_registry() -> Dict[str, Dict[str, Any]]:
    reg = {}
    for bid in BIDS:
        for eid, ev in load_gold(bid)["evidence"].items():
            reg[eid] = {**ev, "bid_id": bid}
    return reg


def ensure_sources(out_dir: Path = SOURCE_ROOT) -> Path:
    """Regenerate the deterministic fixture documents if any are missing."""
    expected = [out_dir / b / d["file"] for b in BIDS for d in load_gold(b)["fixture_metadata"]["documents"]]
    if not all(p.exists() for p in expected):
        import importlib.util
        spec = importlib.util.spec_from_file_location("generate_fixtures", HERE / "generate_fixtures.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.generate(out_dir)
    return out_dir


def parsed_units(bid_id: str, source_root: Path = SOURCE_ROOT) -> Dict[Tuple[str, Any], str]:
    """{(file, page_number) | (file, section): text} using the application's DocumentParser."""
    from rfp_intelligence.ingestion.parser import DocumentParser
    parser = DocumentParser()
    units = {}
    for path in sorted((source_root / bid_id).iterdir()):
        for p in parser.parse_file(path):
            units[(p.file_name, p.page_number if p.page_number is not None else p.section)] = p.text
    return units


def quote_on_unit(quote: str, file: str, page: Optional[int], section: Optional[str],
                  units: Dict[Tuple[str, Any], str]) -> bool:
    if page is not None:
        return norm(quote) in norm(units.get((file, page), ""))
    keys = [(file, section)] if section else [k for k in units if k[0] == file]
    return any(norm(quote) in norm(units.get(k, "")) for k in keys)


def quote_roughly_on_page(quote: str, file: str, page: Optional[int], units: Dict[Tuple[str, Any], str],
                          min_overlap: float = 0.8) -> bool:
    """Citation check for model-written quotes: verbatim, or >= 80% of quote tokens on the cited page."""
    texts = [units.get((file, page), "")] if page is not None else [t for k, t in units.items() if k[0] == file]
    q_tokens = re.findall(r"\w+", norm(quote))
    if not q_tokens:
        return False
    for t in texts:
        if norm(quote) in norm(t):
            return True
        t_tokens = set(re.findall(r"\w+", norm(t)))
        if sum(tok in t_tokens for tok in q_tokens) / len(q_tokens) >= min_overlap:
            return True
    return False


def terms_satisfied(text: Optional[str], groups: List[List[str]]) -> Tuple[bool, List[List[str]]]:
    t = norm(text)
    missing = [g for g in groups if not any(norm(alt) in t for alt in g)]
    return not missing, missing


def is_null(value: Any) -> bool:
    return value is None or norm(str(value)) in ("", "null", "none", "n/a", "not found", "not found in documents")


# ---------------------------------------------------------------------------
# Extraction comparison
# ---------------------------------------------------------------------------
def compare_extraction(gold: Dict[str, Any], generated: Dict[str, Any],
                       units: Optional[Dict[Tuple[str, Any], str]] = None) -> Dict[str, Any]:
    """Fact-based comparison of a generated BidExtractionResult dict against gold."""
    fields = {}
    gen_fields = generated.get("fields", {})
    for name, g in gold["fields"].items():
        out = gen_fields.get(name) or {}
        val = out.get("value")
        if g["value"] is None:
            status = "correct_null" if is_null(val) else "hallucinated_value"
            missing = []
        elif is_null(val):
            status, missing = "missed_value", g["match_terms"]
        else:
            ok, missing = terms_satisfied(val, g["match_terms"])
            status = "value_match" if ok else "value_mismatch"
        gold_locs = {(s["file"], s["page"]) for s in g["sources"]}
        gold_files = {s["file"] for s in g["sources"]}
        cites = out.get("sources") or []
        fields[name] = {
            "status": status,
            "generated_value": val,
            "missing_terms": missing,
            "citation_file_match": any(c.get("file") in gold_files for c in cites) if cites else None,
            "citation_page_match": any((c.get("file"), c.get("page")) in gold_locs for c in cites) if cites else None,
            "citation_quotes_verified": (all(quote_roughly_on_page(c.get("quote", ""), c.get("file", ""), c.get("page"), units)
                                             for c in cites) if cites else None) if units is not None else None,
        }

    gen_changes = generated.get("addendum_changes", [])
    changes = []
    for gc in gold["addendum_changes"]:
        hit = next((c for c in gen_changes
                    if c.get("field_name") in gc["accepted_field_names"]
                    and terms_satisfied(c.get("new_value"), gc["new_value_terms"])[0]), None)
        changes.append({
            "field_name": gc["field_name"], "matched": hit is not None,
            "original_value_ok": bool(hit) and terms_satisfied(hit.get("original_value"), gc["original_value_terms"])[0],
            "source_file_ok": bool(hit) and hit.get("source_file") == gc["source_file"],
            "source_page_ok": bool(hit) and hit.get("source_page") == gc["source_page"],
        })
    unchanged = set(gold["fixture_metadata"].get("unchanged_by_addendum", []))
    spurious = [c.get("field_name") for c in gen_changes if c.get("field_name") in unchanged]

    statuses = [f["status"] for f in fields.values()]
    return {
        "bid_id": gold["bid_id"],
        "fields": fields,
        "addendum_changes": changes,
        "spurious_addendum_changes": spurious,
        "summary": {
            "fields_total": len(fields),
            "value_match": statuses.count("value_match"),
            "correct_null": statuses.count("correct_null"),
            "value_mismatch": statuses.count("value_mismatch"),
            "missed_value": statuses.count("missed_value"),
            "hallucinated_value": statuses.count("hallucinated_value"),
            "field_accuracy": round((statuses.count("value_match") + statuses.count("correct_null")) / len(fields), 4),
            "addendum_changes_matched": sum(c["matched"] for c in changes),
            "addendum_changes_expected": len(changes),
            "spurious_addendum_changes": len(spurious),
        },
    }


# ---------------------------------------------------------------------------
# Retrieval evidence coverage and QA scoring
# ---------------------------------------------------------------------------
def evidence_in_chunks(ev: Dict[str, Any], chunks: List[Dict[str, Any]]) -> bool:
    for c in chunks:
        if c.get("file_name") != ev["file"]:
            continue
        if ev["page"] is not None and c.get("page_number") != ev["page"]:
            continue
        if norm(ev["quote"]) in norm(c.get("chunk_text")):
            return True
    return False


def evidence_coverage(q: Dict[str, Any], chunks: List[Dict[str, Any]], registry: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    alternates = q.get("alternate_evidence_ids", {})
    covered, missing = [], []
    for eid in q["required_evidence_ids"]:
        ok = any(evidence_in_chunks(registry[e], chunks) for e in [eid] + alternates.get(eid, []))
        (covered if ok else missing).append(eid)
    return {"covered": covered, "missing": missing,
            "rate": round(len(covered) / len(q["required_evidence_ids"]), 4) if q["required_evidence_ids"] else 1.0}


def score_qa_response(q: Dict[str, Any], resp: Dict[str, Any], abstention_phrases: List[str],
                      units_by_bid: Dict[str, Dict[Tuple[str, Any], str]]) -> Dict[str, Any]:
    answer = resp.get("answer", "") or ""
    sources = resp.get("sources", []) or []
    allowed_bids = q.get("compare_bids") or [q["bid_filter"]]
    file_to_bid = {k[0]: b for b, units in units_by_bid.items() for k in units}
    abstained = any(p in norm(answer) for p in abstention_phrases)
    forbidden_hits = [f for f in q.get("forbidden_facts", []) if norm(f) in norm(answer)]
    facts_ok, missing = terms_satisfied(answer, q["expected_answer_facts"])

    cite_checks = []
    for s in sources:
        bid = file_to_bid.get(s.get("file"))
        cite_checks.append({
            "file": s.get("file"), "page": s.get("page"),
            "known_file": bid is not None,
            "in_scope": bid in allowed_bids,
            "quote_verified": bool(bid) and quote_roughly_on_page(s.get("quote", ""), s.get("file"), s.get("page"), units_by_bid[bid]),
        })
    cited_files = {c["file"] for c in cite_checks}
    cited_locs = {(c["file"], c["page"]) for c in cite_checks}
    required_locs = [(r["file"], r.get("page")) for r in q["required_pages_or_sections"]]

    if q["expect_abstention"]:
        passed = abstained and not forbidden_hits
    else:
        passed = facts_ok and not forbidden_hits and bool(sources) and all(c["quote_verified"] and c["in_scope"] for c in cite_checks)
    return {
        "id": q["id"], "passed": passed, "abstained": abstained,
        "facts_ok": facts_ok, "missing_facts": missing, "forbidden_hits": forbidden_hits,
        "citations": cite_checks,
        "citations_valid": all(c["quote_verified"] for c in cite_checks),
        "cross_bid_contamination": any(not c["in_scope"] for c in cite_checks if c["known_file"]),
        "required_sources_cited": all(f in cited_files for f in q["required_sources"]),
        "required_pages_cited": all(loc in cited_locs for loc in required_locs),
    }


# ---------------------------------------------------------------------------
# Deterministic injected LLM double
# ---------------------------------------------------------------------------
_PASSAGE_RE = re.compile(
    r"--- (?:Evidence|Addendum) Passage \d+ \[(?P<file>.+?) \| (?:Physical Page (?P<page>\d+)|Section (?P<section>.*?))"
    r"(?: \| [^\]]*)?\] ---\n(?P<text>.*?)(?=\n--- (?:Evidence|Addendum) Passage \d+ \[|\Z)",
    re.S,
)


def _passages(prompt: str) -> List[Dict[str, Any]]:
    return [{"file": m["file"], "page": int(m["page"]) if m["page"] else None, "text": m["text"]}
            for m in _PASSAGE_RE.finditer(prompt)]


def _present(src: Dict[str, Any], passages: List[Dict[str, Any]]) -> bool:
    return any(p["file"] == src["file"] and (src.get("page") is None or p["page"] == src["page"])
               and norm(src["quote"]) in norm(p["text"]) for p in passages)


class GoldGroundedFakeLLM:
    """Injected test double. Emits gold values only when their verbatim evidence was retrieved."""

    def __init__(self, bids=BIDS):
        from rfp_intelligence.llm.client import LLMService
        self.parse_json_from_text = LLMService.parse_json_from_text
        self.gold = {b: load_gold(b) for b in bids}
        self.registry = evidence_registry()
        self.qa = {q["question"]: q for q in load_qa()["questions"]}
        self.calls = []

    def is_configured(self) -> bool:
        return True

    def _resp(self, payload):
        from rfp_intelligence.llm.client import LLMResponse
        return LLMResponse(content=json.dumps(payload), provider="fake-gold", model="fixture-double",
                           latency_ms=1.0, parsed_json=payload, is_live=False)

    def generate(self, prompt: str, system_prompt: Optional[str] = None, json_mode: bool = False,
                 temperature: Optional[float] = None):
        passages = _passages(prompt)
        if prompt.startswith("Question:"):
            self.calls.append("qa")
            return self._resp(self._qa(prompt, passages))
        bid_id = re.search(r"Bid ID: (\S+)", prompt).group(1)
        gold = self.gold.get(bid_id)
        if "Addendum Evidence Passages" in prompt:
            self.calls.append("addendum")
            return self._resp(self._addendum(gold, passages) if gold else [])
        self.calls.append("extract")
        fields = json.loads(re.search(r"Required Fields to Extract:\n(\[.*?\])", prompt, re.S).group(1))
        return self._resp(self._extract(gold, fields, passages) if gold else {})

    def _extract(self, gold, fields, passages):
        out = {}
        changes = {c["field_name"]: c for c in gold["addendum_changes"]}
        for f in fields:
            g = gold["fields"][f]
            null = {"value": None, "sources": [], "confidence": 0.0, "notes": "Not found in documents"}
            if g["value"] is None:
                out[f] = null
                continue
            ch = changes.get(f)
            if ch:
                orig = [self.registry[e] for e in ch["original_evidence_ids"] if _present(self.registry[e], passages)]
                if orig:
                    base_val = str(g["value"])
                    if f == "Part_no":
                        base_val = "OLS-T7-32-W11 (workstation); OCV-27M-4K (display); OPG-1000-UD (optional UPS)"
                    elif f == "Product Specification":
                        base_val = base_val.replace("64 GB DDR5 ECC (revised from 32 GB by Addendum No. 2)", "Memory: 32 GB DDR5 ECC (2 x 16 GB)")
                    elif ch["new_value"] in base_val:
                        base_val = base_val.replace(str(ch["new_value"]), str(ch["original_value"]))
                    else:
                        base_val = ch["original_value"]
                    found_sources = [s for s in g["sources"] if _present(s, passages)] + [{k: orig[0][k] for k in ("file", "page", "quote")}]
                    out[f] = {"value": base_val, "sources": found_sources, "confidence": 0.9, "notes": "Base document value"}
                    continue
            found = [s for s in g["sources"] if _present(s, passages)]
            out[f] = {"value": g["value"], "sources": found, "confidence": 0.95, "notes": ""} if found else null
        return out

    def _addendum(self, gold, passages):
        return [{k: c[k] for k in ("field_name", "original_value", "new_value", "source_file", "source_page", "quote", "reason")}
                for c in gold["addendum_changes"]
                if _present({"file": c["source_file"], "page": c["source_page"], "quote": c["quote"]}, passages)]

    def _qa(self, prompt, passages):
        question = prompt.split("\n", 1)[0][len("Question: "):].strip()
        q = self.qa.get(question)
        abstain = {"answer": "Not found in the supplied bid documents.", "sources": [], "confidence": 0.0}
        if q is None or q["expect_abstention"]:
            return abstain
        ids = []
        for eid in q["required_evidence_ids"]:
            ids += [eid] + q.get("alternate_evidence_ids", {}).get(eid, [])
        ids += q.get("supporting_evidence_ids", [])
        hits = [self.registry[e] for e in dict.fromkeys(ids) if _present(self.registry[e], passages)]
        if not hits:
            return abstain
        return {"answer": " ".join(h["quote"] for h in hits),
                "sources": [{"file": h["file"], "page": h["page"], "quote": h["quote"]} for h in hits],
                "confidence": 0.9}
