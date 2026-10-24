"""Run the real application pipeline against the SYNTHETIC Bid3_Test / Bid4_Test fixtures
using an isolated index and output directory. Production data/index and outputs/ are never touched.

  python tests/fixtures/additional_bids/run_fixture_pipeline.py index [--force]
  python tests/fixtures/additional_bids/run_fixture_pipeline.py search --query "..." [--bid-id Bid3_Test]
  python tests/fixtures/additional_bids/run_fixture_pipeline.py retrieval-eval
  python tests/fixtures/additional_bids/run_fixture_pipeline.py extract --bid-id Bid3_Test [--fake]
  python tests/fixtures/additional_bids/run_fixture_pipeline.py compare --bid-id Bid3_Test
  python tests/fixtures/additional_bids/run_fixture_pipeline.py qa-eval [--fake] [--ids QA-B3-02,QA-X-01]

Without --fake, extract / qa-eval call live Gemini (GEMINI_API_KEY required).
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIXTURE_INDEX = ROOT / "data" / "tests" / "fixture_index"
FIXTURE_OUTPUTS = ROOT / "data" / "tests" / "fixture_outputs"
REPORTS = ROOT / "reports" / "fixture_validation"

# Must happen before rfp_intelligence.config is imported (env vars override .env).
os.environ["CHROMA_PERSIST_DIR"] = str(FIXTURE_INDEX / "chroma")
os.environ["BM25_PERSIST_DIR"] = str(FIXTURE_INDEX / "bm25")
os.environ["TELEMETRY_DB_PATH"] = str(FIXTURE_INDEX / "telemetry.db")
os.environ["SEMANTIC_CACHE_ENABLED"] = "false"  # evaluate the pipeline, not cached answers
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(HERE)]

from rfp_intelligence.config import settings  # noqa: E402

for p in (settings.CHROMA_PERSIST_DIR, settings.BM25_PERSIST_DIR):
    if FIXTURE_INDEX not in Path(p).resolve().parents:
        raise SystemExit(f"Refusing to run: index path {p} is outside {FIXTURE_INDEX}")

import fixture_tools as ft  # noqa: E402
from rfp_intelligence.ingestion.pipeline import IngestionPipeline  # noqa: E402
from rfp_intelligence.search.hybrid_retriever import HybridRetriever  # noqa: E402


def _write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def _llm(fake: bool):
    if fake:
        return ft.GoldGroundedFakeLLM()
    from rfp_intelligence.llm.client import LLMService
    llm = LLMService()
    if not llm.is_configured():
        raise SystemExit("GEMINI_API_KEY is not configured; use --fake for the deterministic double.")
    return llm


def cmd_index(args):
    ft.ensure_sources()
    pipeline = IngestionPipeline(manifest_path=str(FIXTURE_INDEX / "manifest.json"))
    retriever = HybridRetriever()
    results = pipeline.process_all_bids(ft.SOURCE_ROOT, force=args.force, retriever=retriever)
    for bid_id, chunks in results.items():
        retriever.index_chunks(chunks)
        print(f"[*] {bid_id}: {len(chunks)} new/updated chunks")
    counts = {}
    for c in retriever.keyword_store.chunks_map.values():
        counts[c.bid_id] = counts.get(c.bid_id, 0) + 1
    print(f"[OK] Fixture index at {FIXTURE_INDEX}: BM25 chunks per bid {counts}, Chroma total {retriever.vector_store.collection.count()}")


def cmd_search(args):
    for r in HybridRetriever().search(args.query, bid_id=args.bid_id, top_k=args.top_k, mode=args.mode):
        loc = f"p.{r.page_number}" if r.page_number is not None else f"section '{r.section}'"
        print(f"{r.rank:2d} [{r.score:.4f}] {r.bid_id} | {r.file_name} ({loc}) | {r.chunk_text[:90].strip()!r}")


def cmd_retrieval_eval(args):
    from rfp_intelligence.agents.retrieval_agent import RetrievalAgent
    agent, registry, qa = RetrievalAgent(HybridRetriever()), ft.evidence_registry(), ft.load_qa()
    rows = []
    for q in qa["questions"]:
        chunks = agent.retrieve_for_qa(q["bid_filter"], q["question"], top_k=8)
        cov = ft.evidence_coverage(q, chunks, registry)
        allowed = set(q.get("compare_bids") or [q["bid_filter"]])
        rows.append({"id": q["id"], **cov, "leaked_bids": sorted({c["bid_id"] for c in chunks} - allowed),
                     "retrieved": [(c["file_name"], c["page_number"] or c["section"]) for c in chunks]})
        print(f"{q['id']:10s} coverage={cov['rate']:.2f} missing={cov['missing']} leaked={rows[-1]['leaked_bids']}")
    graded = [r for r in rows if r["covered"] or r["missing"]]
    summary = {"questions": len(rows), "mean_evidence_coverage": round(sum(r["rate"] for r in graded) / len(graded), 4),
               "full_coverage": sum(r["rate"] == 1.0 for r in graded), "graded": len(graded),
               "questions_with_leakage": sum(bool(r["leaked_bids"]) for r in rows)}
    print(json.dumps(summary))
    print("report:", _write(REPORTS / "retrieval_eval.json", {"summary": summary, "rows": rows}))


def cmd_extract(args):
    from rfp_intelligence.agents.graph import run_extraction
    t0 = time.time()
    result = run_extraction(args.bid_id, retriever=HybridRetriever(), llm_service=_llm(args.fake))
    suffix = ".fake" if args.fake else ""
    out = _write(FIXTURE_OUTPUTS / f"{args.bid_id}{suffix}.json", result)
    print(f"[OK] {args.bid_id} extracted in {time.time() - t0:.1f}s -> {out}")
    args.generated = str(out)
    cmd_compare(args)


def cmd_compare(args):
    gen_path = Path(args.generated) if args.generated else FIXTURE_OUTPUTS / f"{args.bid_id}.json"
    report = ft.compare_extraction(ft.load_gold(args.bid_id), json.loads(gen_path.read_text(encoding="utf-8")),
                                   ft.parsed_units(args.bid_id))
    for name, f in report["fields"].items():
        print(f"  {name:40s} {f['status']:17s} page_ok={f['citation_page_match']} quote_ok={f['citation_quotes_verified']}")
    print(json.dumps(report["summary"]))
    print("report:", _write(REPORTS / f"compare_{gen_path.stem}.json", report))


def cmd_qa_eval(args):
    from rfp_intelligence.agents.graph import run_qa
    qa, llm, retriever = ft.load_qa(), _llm(args.fake), HybridRetriever()
    units = {b: ft.parsed_units(b) for b in ft.BIDS}
    ids = set(args.ids.split(",")) if args.ids else None
    rows = []
    for q in qa["questions"]:
        if ids and q["id"] not in ids:
            continue
        resp = run_qa(q["question"], bid_id=q["bid_filter"], retriever=retriever, llm_service=llm, use_cache=False)
        score = ft.score_qa_response(q, resp, qa["abstention_phrases"], units)
        rows.append({**score, "answer": resp.get("answer"), "provider": resp.get("provider_used"),
                     "error_category": resp.get("error_category")})
        print(f"{q['id']:10s} {'PASS' if score['passed'] else 'FAIL'} provider={resp.get('provider_used')} "
              f"facts={score['facts_ok']} cites_valid={score['citations_valid']} contamination={score['cross_bid_contamination']}")
        if resp.get("error_category") in ("QUOTA_EXHAUSTED", "RATE_LIMITED"):
            print("[!] Gemini quota exhausted; stopping.")
            break
    summary = {"mode": "fake" if args.fake else "live_gemini", "evaluated": len(rows), "passed": sum(r["passed"] for r in rows)}
    print(json.dumps(summary))
    print("report:", _write(REPORTS / f"qa_eval_{summary['mode']}.json", {"summary": summary, "rows": rows}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("index"); p.add_argument("--force", action="store_true"); p.set_defaults(func=cmd_index)
    p = sub.add_parser("search"); p.add_argument("--query", required=True); p.add_argument("--bid-id")
    p.add_argument("--top-k", type=int, default=5); p.add_argument("--mode", default="hybrid", choices=["hybrid", "vector", "keyword"])
    p.set_defaults(func=cmd_search)
    sub.add_parser("retrieval-eval").set_defaults(func=cmd_retrieval_eval)
    p = sub.add_parser("extract"); p.add_argument("--bid-id", required=True, choices=ft.BIDS); p.add_argument("--fake", action="store_true")
    p.set_defaults(func=cmd_extract, generated=None)
    p = sub.add_parser("compare"); p.add_argument("--bid-id", required=True, choices=ft.BIDS); p.add_argument("--generated")
    p.set_defaults(func=cmd_compare)
    p = sub.add_parser("qa-eval"); p.add_argument("--fake", action="store_true"); p.add_argument("--ids")
    p.set_defaults(func=cmd_qa_eval)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
