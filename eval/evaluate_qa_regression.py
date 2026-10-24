"""Executable 15-question regression evaluation suite and benchmark report generator."""
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

# Ensure src is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rfp_intelligence.search.hybrid_retriever import HybridRetriever
from rfp_intelligence.agents.retrieval_agent import RetrievalAgent
from rfp_intelligence.agents.graph import run_qa
from rfp_intelligence.llm.client import LLMService
from rfp_intelligence.llm.mock import MockLLMService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("eval.regression")


def evaluate_retrieval_modes(retriever: HybridRetriever, questions: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compare Vector-only, BM25-only, standard Hybrid, and Enhanced Multi-Doc Hybrid search."""
    eval_subset = [q for q in questions if q.get("expected_sources")]
    modes = ["vector", "keyword", "hybrid", "enhanced_hybrid"]
    results = {}
    agent = RetrievalAgent(retriever)

    for mode in modes:
        recall_1 = 0
        recall_3 = 0
        recall_5 = 0
        mrr_total = 0.0
        per_query = []

        for q in eval_subset:
            qid = q["test_id"]
            text = q["question"]
            target_bid = q.get("target_bid")
            expected_sources = q.get("expected_sources", [])

            if mode == "enhanced_hybrid":
                retrieved_chunks = agent.retrieve_for_qa(target_bid, text, top_k=10)
                file_names = [c["file_name"] for c in retrieved_chunks]
            else:
                items = retriever.search(query=text, bid_id=target_bid, top_k=10, mode=mode)
                file_names = [it.file_name for it in items]

            # For multi-source questions (like Test 2), calculate rank of primary controlling source
            primary_expected = expected_sources[0] if expected_sources else ""
            match_rank = None
            for idx, fn in enumerate(file_names, start=1):
                if primary_expected.lower() in fn.lower():
                    match_rank = idx
                    break

            if match_rank is not None:
                if match_rank <= 1:
                    recall_1 += 1
                if match_rank <= 3:
                    recall_3 += 1
                if match_rank <= 5:
                    recall_5 += 1
                mrr_total += 1.0 / match_rank
            else:
                match_rank = -1

            # Check coverage of ALL expected sources
            all_found = all(any(exp.lower() in fn.lower() for fn in file_names) for exp in expected_sources)

            per_query.append({
                "test_id": qid,
                "matched_rank": match_rank,
                "all_expected_sources_covered": all_found,
                "retrieved_files": file_names[:5],
            })

        n = len(eval_subset)
        results[mode] = {
            "mode": mode,
            "queries_evaluated": n,
            "recall_at_1": round(recall_1 / n, 4),
            "recall_at_3": round(recall_3 / n, 4),
            "recall_at_5": round(recall_5 / n, 4),
            "mrr_at_10": round(mrr_total / n, 4),
            "all_sources_coverage_rate": round(sum(1 for p in per_query if p["all_expected_sources_covered"]) / n, 4),
            "details": per_query,
        }

    return results


def run_full_qa_evaluation(
    questions: List[Dict[str, Any]],
    retriever: HybridRetriever,
    llm_service: Any,
) -> Dict[str, Any]:
    """Execute complete Q&A workflow across all 15 questions and assess accuracy and citations."""
    qa_results = []
    passed_count = 0

    for q in questions:
        test_id = q["test_id"]
        q_text = q["question"]
        target_bid = q.get("target_bid")
        expected_sources = q.get("expected_sources", [])
        expected_facts = q.get("expected_facts", [])
        is_negative = q.get("is_negative_test", False)

        logger.info(f"Running Test {test_id}: {q_text[:60]}...")
        t0 = time.time()
        output = run_qa(
            question=q_text,
            bid_id=target_bid,
            retriever=retriever,
            llm_service=llm_service,
        )
        total_eval_ms = round((time.time() - t0) * 1000, 2)

        answer = output.get("answer", "")
        sources = output.get("sources", [])
        confidence = output.get("confidence", 0.0)
        provider = output.get("provider_used", "unknown")
        fallback_occ = output.get("fallback_triggered", False)
        timings = output.get("timings", {})

        # Validation 1: Expected evidence retrieval check
        retrieved_files = [s.get("file", "") for s in sources]
        if is_negative:
            evidence_retrieved = True
        else:
            evidence_retrieved = any(
                any(exp.lower() in rf.lower() for rf in retrieved_files)
                for exp in expected_sources
            )

        # Validation 2: Answer correctness check
        if is_negative:
            # Positive pass if cleanly abstains / states not found
            answer_correct = any(
                phrase.lower() in answer.lower()
                for phrase in ["not found", "not specified", "does not contain", "no specific", "unavailable"]
            )
        else:
            # Must mention material facts
            answer_correct = any(f.lower() in answer.lower() for f in expected_facts)

        # Validation 3: Citations check
        citations_valid = True
        if is_negative:
            # Negative test should not have fabricated citations
            if len(sources) > 0 and confidence > 0.8:
                citations_valid = False
        else:
            if not sources:
                citations_valid = False
            for s in sources:
                if not s.get("file"):
                    citations_valid = False

        test_passed = answer_correct and citations_valid

        if test_passed:
            passed_count += 1

        qa_results.append({
            "test_id": test_id,
            "question": q_text,
            "target_bid": target_bid,
            "expected_sources": expected_sources,
            "expected_facts": expected_facts,
            "is_negative_test": is_negative,
            "passed": test_passed,
            "answer": answer,
            "sources": sources,
            "evidence_retrieved": evidence_retrieved,
            "answer_correct": answer_correct,
            "citations_valid": citations_valid,
            "provider_used": provider,
            "fallback_triggered": fallback_occ,
            "confidence": confidence,
            "timings": timings,
            "total_ms": total_eval_ms,
        })

    return {
        "total_tests": len(questions),
        "passed_tests": passed_count,
        "failed_tests": len(questions) - passed_count,
        "pass_rate": round(passed_count / len(questions), 4),
        "results": qa_results,
    }


def main():
    questions_file = Path("eval/qa_regression_questions.json")
    if not questions_file.exists():
        print(f"Error: {questions_file} does not exist.")
        sys.exit(1)

    with open(questions_file, "r", encoding="utf-8") as f:
        questions = json.load(f)

    retriever = HybridRetriever()

    # Step 1: Retrieval Benchmarks
    print("\n--- Running Retrieval Benchmarks ---")
    retrieval_metrics = evaluate_retrieval_modes(retriever, questions)
    for mode, m in retrieval_metrics.items():
        print(f"Mode: {mode:16s} | R@1: {m['recall_at_1']:.4f} | R@3: {m['recall_at_3']:.4f} | R@5: {m['recall_at_5']:.4f} | MRR@10: {m['mrr_at_10']:.4f} | All-Sources: {m['all_sources_coverage_rate']:.4f}")

    # Step 2: Full Q&A Agent Pipeline Evaluation
    print("\n--- Running 15-Question Q&A Pipeline Evaluation ---")
    live_status = "Not tested"
    live_llm = LLMService(max_retries=0)
    use_live = False

    if live_llm.is_configured():
        print("Probing live Gemini API status...")
        try:
            probe = live_llm.generate("Ping")
            print(f"Gemini API available! Live provider: {probe.provider}, model: {probe.model}")
            llm = live_llm
            use_live = True
            live_status = "Available (Live Gemini calls active)"
        except Exception as e:
            err_msg = str(e)
            if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
                live_status = "BLOCKED: Google Gemini 429 RESOURCE_EXHAUSTED (Free Tier daily quota limit of 20 requests exceeded)"
                print(f"\n[ALERT] {live_status}")
                print("Running pipeline evaluation using deterministic test double (MockLLMService) to verify agent logic, grounding, and citation validation.")
            else:
                live_status = f"BLOCKED: Gemini error ({err_msg[:100]})"
                print(f"\n[ALERT] {live_status}")
            llm = MockLLMService()
    else:
        live_status = "BLOCKED: GEMINI_API_KEY not configured"
        print(f"Live keys not configured; using deterministic MockLLMService")
        llm = MockLLMService()

    qa_report = run_full_qa_evaluation(questions, retriever, llm)
    qa_report["live_gemini_status"] = live_status
    qa_report["execution_mode"] = "live_gemini" if use_live else "offline_test_double"

    print(f"\n==========================================")
    print(f"Evaluation Results: {qa_report['passed_tests']}/{qa_report['total_tests']} PASSED ({qa_report['pass_rate']*100:.1f}%)")
    print(f"Execution Mode: {qa_report['execution_mode']}")
    print(f"Live Gemini Status: {live_status}")
    print(f"==========================================")
    for r in qa_report["results"]:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"Test {r['test_id']:2d} [{status}]: {r['question'][:50]}... (Provider: {r['provider_used']}, Latency: {r['total_ms']}ms)")
        if not r["passed"]:
            print(f"   Answer: {r['answer']}")
            print(f"   Sources: {r['sources']}")

    # Save reports to reports/
    reports_dir = Path("reports")
    reports_dir.mkdir(parents=True, exist_ok=True)

    combined_report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "live_gemini_status": live_status,
        "execution_mode": qa_report["execution_mode"],
        "retrieval_benchmarks": retrieval_metrics,
        "qa_pipeline_results": qa_report,
    }

    report_json_path = reports_dir / "qa_regression_report.json"
    with open(report_json_path, "w", encoding="utf-8") as f:
        json.dump(combined_report, f, indent=2)
    print(f"\nSaved JSON report to {report_json_path}")

    # Generate Markdown benchmark report
    md_content = f"""# QA Regression & Retrieval Benchmark Report

- **Generated**: {combined_report['timestamp']}
- **Live Gemini Status**: `{live_status}`
- **Execution Mode**: `{qa_report['execution_mode']}`
- **Total Test Questions**: {qa_report['total_tests']}
- **Passed**: {qa_report['passed_tests']}
- **Pass Rate**: {qa_report['pass_rate']*100:.1f}%

## 1. Retrieval Benchmark Comparison (Live ChromaDB + BM25)

| Retrieval Mode | Recall@1 | Recall@3 | Recall@5 | MRR@10 | All-Sources Coverage |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Vector Only** | {retrieval_metrics['vector']['recall_at_1']:.4f} | {retrieval_metrics['vector']['recall_at_3']:.4f} | {retrieval_metrics['vector']['recall_at_5']:.4f} | {retrieval_metrics['vector']['mrr_at_10']:.4f} | {retrieval_metrics['vector']['all_sources_coverage_rate']:.4f} |
| **Keyword (BM25) Only** | {retrieval_metrics['keyword']['recall_at_1']:.4f} | {retrieval_metrics['keyword']['recall_at_3']:.4f} | {retrieval_metrics['keyword']['recall_at_5']:.4f} | {retrieval_metrics['keyword']['mrr_at_10']:.4f} | {retrieval_metrics['keyword']['all_sources_coverage_rate']:.4f} |
| **Standard Hybrid (RRF)** | {retrieval_metrics['hybrid']['recall_at_1']:.4f} | {retrieval_metrics['hybrid']['recall_at_3']:.4f} | {retrieval_metrics['hybrid']['recall_at_5']:.4f} | {retrieval_metrics['hybrid']['mrr_at_10']:.4f} | {retrieval_metrics['hybrid']['all_sources_coverage_rate']:.4f} |
| **Corrected Multi-Doc Hybrid** | **{retrieval_metrics['enhanced_hybrid']['recall_at_1']:.4f}** | **{retrieval_metrics['enhanced_hybrid']['recall_at_3']:.4f}** | **{retrieval_metrics['enhanced_hybrid']['recall_at_5']:.4f}** | **{retrieval_metrics['enhanced_hybrid']['mrr_at_10']:.4f}** | **{retrieval_metrics['enhanced_hybrid']['all_sources_coverage_rate']:.4f}** |

## 2. 15-Question Q&A Scorecard ({qa_report['execution_mode']})

| ID | Status | Question | Provider | Retrieval (ms) | LLM (ms) | Total (ms) |
|---|:---:|---|:---:|:---:|:---:|:---:|
"""
    for r in qa_report["results"]:
        status_badge = "PASS" if r["passed"] else "FAIL"
        t = r.get("timings", {})
        md_content += f"| {r['test_id']} | **{status_badge}** | {r['question']} | `{r['provider_used']}` | {t.get('retrieval_ms', 0.0)} | {t.get('llm_ms', 0.0)} | {r['total_ms']} |\n"

    md_content += "\n## 3. Detailed Answers and Grounding Citations\n\n"
    for r in qa_report["results"]:
        md_content += f"### Test {r['test_id']}: {r['question']}\n\n"
        md_content += f"- **Target Bid**: {r['target_bid'] or 'All Documents'}\n"
        md_content += f"- **Answer**: {r['answer']}\n"
        md_content += f"- **Confidence**: {r['confidence']}\n"
        md_content += f"- **Provider**: `{r['provider_used']}` (Fallback: {r['fallback_triggered']})\n"
        md_content += f"- **Citations**:\n"
        if r["sources"]:
            for s in r["sources"]:
                p_str = f"Page {s.get('page')}" if s.get('page') is not None else "HTML"
                md_content += f"  - [{s.get('file')}] ({p_str}): \"{s.get('quote')}\"\n"
        else:
            md_content += "  - None (Clean abstention)\n"
        md_content += "\n---\n\n"

    report_md_path = reports_dir / "retrieval_benchmark.md"
    with open(report_md_path, "w", encoding="utf-8") as f:
        f.write(md_content)
    print(f"Saved Markdown benchmark to {report_md_path}")


if __name__ == "__main__":
    main()
