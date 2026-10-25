"""Q&A Agent: Synthesizes accurate, evidence-cited answers to natural language questions."""
import json
import logging
from typing import Any, Dict, List, Optional
from rfp_intelligence.llm.client import LLMService
from rfp_intelligence.schemas import QAResponse, SourceCitation

logger = logging.getLogger("rfp_intelligence.agents.qa")

QA_SYSTEM_PROMPT = """You are an AI Procurement Intelligence Analyst.
Answer the user's question accurately using ONLY the provided retrieved evidence passages.

CRITICAL INSTRUCTIONS:
1. Every factual statement must be grounded in the retrieved evidence passages.
2. CITATIONS: Each factual claim must cite the exact source document and physical page number (or HTML section) where it is found.
3. ADDENDUM RECONCILIATION:
   - When evidence includes both the original RFP and one or more addendums, inspect both to determine if an addendum modifies or clarifies the requirement.
   - If the question asks for the final value (e.g. final deadline), state the controlling requirement from the latest applicable addendum with citations.
   - If the question asks about original vs. revised values or what changed, clearly distinguish the original requirement from the addendum revision and cite both documents.
4. SIDE-BY-SIDE COMPARISONS: When comparing multiple bids, present distinct evidence and separate citations for each bid.
5. GENUINELY ABSENT INFORMATION: If the retrieved evidence does not contain the answer, explicitly state: "Not found in the supplied bid documents." or explain clearly that the documents do not establish the answer. Do NOT guess, extrapolate, or hallucinate. For absent information, output sources as [] and confidence as 0.0.
6. Output JSON with the exact format:
{
  "answer": "Concise, precise natural language answer supported by evidence...",
  "sources": [
    {"file": "exact_filename.pdf", "page": 1, "quote": "verbatim text excerpt supporting the statement"}
  ],
  "confidence": 0.95
}"""

class QAAgent:
    """Answers user inquiries over bid documents with strict citations and addendum reconciliation."""

    def __init__(self, llm_service: LLMService):
        self.llm = llm_service

    def answer_question(
        self,
        question: str,
        evidence_chunks: List[Dict[str, Any]],
        bid_id: Optional[str] = None,
        run_id: Optional[str] = None,
        retrieval_ms: float = 0.0,
    ) -> QAResponse:
        import time
        t_ctx_start = time.time()

        if not evidence_chunks:
            return QAResponse(
                bid_id=bid_id,
                question=question,
                answer="Not found in the supplied bid documents. No relevant evidence passages were found in the indexed documents for this query.",
                sources=[],
                confidence=0.0,
                execution_time_ms=round(retrieval_ms, 2),
                provider_used="deterministic",
                fallback_triggered=False,
                run_id=run_id,
                timings={"retrieval_ms": round(retrieval_ms, 2), "context_ms": 0.0, "llm_ms": 0.0, "total_ms": round(retrieval_ms, 2)},
            )

        passages_text = []
        for i, c in enumerate(evidence_chunks, start=1):
            page_info = f"Physical Page {c.get('page_number')}" if c.get('page_number') is not None else f"Section {c.get('section')}"
            passages_text.append(f"--- Evidence Passage {i} [{c.get('file_name')} | {page_info} | {c.get('doc_type', 'other')}] ---\n{c.get('chunk_text')}\n")

        context_str = "\n".join(passages_text)
        context_ms = round((time.time() - t_ctx_start) * 1000, 2)

        prompt = f"""Question: {question}
Target Bid: {bid_id or 'All Documents'}

Retrieved Evidence Passages:
{context_str}

Provide a cited answer as JSON."""

        try:
            resp = self.llm.generate(prompt=prompt, system_prompt=QA_SYSTEM_PROMPT, json_mode=True)
            data = resp.parsed_json or self.llm.parse_json_from_text(resp.content)
            if isinstance(data, dict):
                answer_text = data.get("answer", resp.content)
                raw_sources = data.get("sources", [])
                citations = []
                # Map available files in retrieved context for validation
                evidence_files = {c.get("file_name"): c for c in evidence_chunks if c.get("file_name")}

                for s in raw_sources:
                    if isinstance(s, dict):
                        s_file = s.get("file", "")
                        s_page = s.get("page")
                        s_quote = s.get("quote", "")
                        # Ground citation against retrieved chunks
                        if s_file in evidence_files and s_page is None:
                            s_page = evidence_files[s_file].get("page_number")

                        citations.append(
                            SourceCitation(
                                file=s_file,
                                page=s_page,
                                quote=s_quote,
                            )
                        )

                total_ms = round(retrieval_ms + context_ms + resp.latency_ms, 2)
                is_live = getattr(resp, "is_live", True) if resp.provider != "mock" else False
                return QAResponse(
                    bid_id=bid_id,
                    question=question,
                    answer=answer_text,
                    sources=citations,
                    confidence=data.get("confidence", 0.9 if citations else 0.0),
                    execution_time_ms=total_ms,
                    provider_used=resp.provider,
                    fallback_triggered=resp.fallback_occurred,
                    run_id=run_id,
                    is_live=is_live,
                    timings={
                        "retrieval_ms": round(retrieval_ms, 2),
                        "context_ms": round(context_ms, 2),
                        "llm_ms": round(resp.latency_ms, 2),
                        "total_ms": total_ms,
                    },
                )
            else:
                total_ms = round(retrieval_ms + context_ms + resp.latency_ms, 2)
                return QAResponse(
                    bid_id=bid_id,
                    question=question,
                    answer=resp.content,
                    sources=[],
                    confidence=0.5,
                    execution_time_ms=total_ms,
                    provider_used=resp.provider,
                    fallback_triggered=False,
                    run_id=run_id,
                    is_live=True,
                    timings={
                        "retrieval_ms": round(retrieval_ms, 2),
                        "context_ms": round(context_ms, 2),
                        "llm_ms": round(resp.latency_ms, 2),
                        "total_ms": total_ms,
                    },
                )
        except Exception as e:
            from rfp_intelligence.llm.client import GeminiError
            err_cat = e.category if isinstance(e, GeminiError) else type(e).__name__
            logger.error(f"QA Agent LLM generation error [{err_cat}]: {e}", exc_info=True)
            total_ms = round(retrieval_ms + context_ms, 2)
            return QAResponse(
                bid_id=bid_id,
                question=question,
                answer=f"Error generating answer: [{err_cat}] {e}",
                sources=[],
                confidence=0.0,
                execution_time_ms=total_ms,
                provider_used="gemini_error",
                fallback_triggered=False,
                run_id=run_id,
                is_live=False,
                error_category=err_cat,
                error_details=str(e),
                timings={
                    "retrieval_ms": round(retrieval_ms, 2),
                    "context_ms": round(context_ms, 2),
                    "llm_ms": 0.0,
                    "total_ms": total_ms,
                },
            )

