"""Main CLI entry point for the RFP Intelligence Platform."""
import argparse
import json
import sys
from pathlib import Path

# Add src to sys.path so rfp_intelligence package is resolvable
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import uvicorn
from rfp_intelligence.config import settings
from rfp_intelligence.ingestion.pipeline import IngestionPipeline
from rfp_intelligence.search.hybrid_retriever import HybridRetriever
from rfp_intelligence.agents.graph import run_extraction, run_qa

def cmd_index(args):
    """Index bid documents incrementally."""
    input_dir = Path(args.input_dir)
    pipeline = IngestionPipeline()
    retriever = HybridRetriever()

    print(f"[*] Discovering and processing documents in {input_dir} (force={args.force})...")
    bid_chunks = pipeline.process_all_bids(input_dir, force=args.force)

    total_chunks = 0
    for bid_id, chunks in bid_chunks.items():
        if chunks:
            print(f"[*] Indexing {len(chunks)} chunks for {bid_id}...")
            retriever.index_chunks(chunks)
            total_chunks += len(chunks)
        else:
            print(f"[*] {bid_id}: Unchanged, skipped re-indexing.")

    print(f"[OK] Indexing complete! Indexed {total_chunks} new/updated chunks across {len(bid_chunks)} bids.")

def cmd_extract(args):
    """Extract 20 structured fields from a bid."""
    bid_id = args.bid_id
    output_dir = Path(args.output_dir or settings.OUTPUTS_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    out_file = output_dir / f"{bid_id}.json"

    force = getattr(args, "force", False)
    if not force and out_file.exists():
        try:
            with open(out_file, "r", encoding="utf-8") as f:
                result = json.load(f)
            if isinstance(result, dict) and result.get("fields"):
                val = result.get("validation", {})
                changes = result.get("addendum_changes", [])
                print(f"[OK] Loaded cached extraction for {bid_id} from {out_file} (use --force to re-extract)")
                print(f"    Validation: {val.get('passed', 0)} passed, {val.get('failed', 0)} failed, {val.get('not_found', 0)} not found")
                print(f"    Addendum Changes: {len(changes)} recorded")
                return result
        except Exception:
            pass

    print(f"[*] Running multi-agent extraction workflow for {bid_id}...")
    result = run_extraction(bid_id)

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    val = result.get("validation", {})
    changes = result.get("addendum_changes", [])
    print(f"[OK] Successfully extracted {bid_id} to {out_file}")
    print(f"    Validation: {val.get('passed', 0)} passed, {val.get('failed', 0)} failed, {val.get('not_found', 0)} not found")
    print(f"    Addendum Changes: {len(changes)} recorded")
    return result

def cmd_ask(args):
    """Ask a question with evidence citations."""
    print(f"[*] Answering: '{args.question}' (Target Bid: {args.bid_id or 'All'})...")
    resp = run_qa(question=args.question, bid_id=args.bid_id)

    print("\n" + "=" * 60)
    print("ANSWER:")
    print(resp.get("answer"))
    print("\nSOURCES & CITATIONS:")
    sources = resp.get("sources", [])
    if sources:
        for idx, s in enumerate(sources, 1):
            page_str = f"p.{s['page']}" if s.get("page") is not None else "HTML section"
            print(f"  [{idx}] {s['file']} ({page_str}): \"{s['quote']}\"")
    else:
        print("  None cited.")
    print("=" * 60 + "\n")

def cmd_search(args):
    """Search documents via hybrid retrieval."""
    retriever = HybridRetriever()
    print(f"[*] Searching for '{args.query}' (mode={args.mode}, top_k={args.top_k})...")
    results = retriever.search(
        query=args.query,
        bid_id=args.bid_id,
        doc_type=args.doc_type,
        addendum_number=args.addendum_number,
        top_k=args.top_k,
        mode=args.mode,
    )
    print(f"\n[Found {len(results)} matches]:")
    for r in results:
        page_info = f"p.{r.page_number}" if r.page_number is not None else f"Section: {r.section}"
        print(f"  Rank {r.rank} [Score {r.score:.4f}] | {r.file_name} ({page_info})")
        print(f"    Snippet: {r.chunk_text[:120].strip()}...\n")

def cmd_serve(args):
    """Start the FastAPI REST server."""
    print(f"[*] Starting RFP Intelligence Platform API on {args.host}:{args.port}...")
    src_dir = str(Path(__file__).resolve().parent / "src")
    uvicorn.run("rfp_intelligence.api.routes:app", host=args.host, port=args.port, reload=args.reload, app_dir=src_dir)

def cmd_run(args):
    """Run full end-to-end pipeline: index and extract all bids."""
    cmd_index(args)
    input_dir = Path(args.input_dir)
    pipeline = IngestionPipeline()
    folders = pipeline.discover_bid_folders(input_dir)
    for bid_id, _ in folders:
        args.bid_id = bid_id
        cmd_extract(args)

def cmd_single_bid(args):
    """Run pipeline on a single bid specified by path or ID (e.g. python main.py --bid ./Bid1)."""
    bid_raw = str(args.bid).strip()
    p = Path(bid_raw)

    # Resolve folder and bid_id
    if p.is_dir():
        bid_id = p.name
        folder_path = p.resolve()
    else:
        # Check standard data/raw location
        candidate = Path("data/raw") / bid_raw
        if candidate.is_dir():
            bid_id = candidate.name
            folder_path = candidate.resolve()
        else:
            bid_id = p.name
            folder_path = p.resolve()

    pipeline = IngestionPipeline()
    retriever = HybridRetriever()

    if folder_path.is_dir():
        print(f"[*] Ensuring documents for '{bid_id}' in {folder_path} are indexed...")
        chunks = pipeline.process_bid_folder(bid_id, folder_path, force=getattr(args, "force", False), retriever=retriever)
        if chunks:
            print(f"[*] Indexing {len(chunks)} chunks for {bid_id}...")
            retriever.index_chunks(chunks)
        else:
            print(f"[*] Chunks for {bid_id} already up-to-date in index.")
    else:
        print(f"[*] Processing extraction for bid_id '{bid_id}'...")

    args.bid_id = bid_id
    args.output_dir = getattr(args, "output_dir", None) or "outputs"
    cmd_extract(args)

def main():
    parser = argparse.ArgumentParser(
        description="RFP Intelligence Platform: Multi-agent ingestion, hybrid search, extraction, and Q&A."
    )
    parser.add_argument("--bid", default=None, help="Process and extract a single bid folder or identifier (e.g. ./Bid1 or Bid1)")
    parser.add_argument("--output-dir", default="outputs", help="Output directory for structured extraction JSON")
    parser.add_argument("--force", action="store_true", help="Force re-indexing even if file hash matches")

    subparsers = parser.add_subparsers(dest="command", required=False)

    # index
    p_index = subparsers.add_parser("index", help="Index raw bid documents")
    p_index.add_argument("--input-dir", default="data/raw", help="Path to raw bid directory")
    p_index.add_argument("--force", action="store_true", help="Force re-indexing")
    p_index.set_defaults(func=cmd_index)

    # extract
    p_extract = subparsers.add_parser("extract", help="Extract 20 structured fields from a bid")
    p_extract.add_argument("--bid-id", required=True, help="Bid identifier (e.g. Bid1, Bid2)")
    p_extract.add_argument("--output-dir", default="outputs", help="Output directory")
    p_extract.add_argument("--force", action="store_true", help="Force re-extraction even if cached output exists")
    p_extract.set_defaults(func=cmd_extract)

    # ask
    p_ask = subparsers.add_parser("ask", help="Ask a question over bid documents")
    p_ask.add_argument("--question", required=True, help="Question to ask")
    p_ask.add_argument("--bid-id", default=None, help="Target bid identifier")
    p_ask.set_defaults(func=cmd_ask)

    # search
    p_search = subparsers.add_parser("search", help="Direct hybrid search")
    p_search.add_argument("--query", required=True, help="Search query")
    p_search.add_argument("--bid-id", default=None, help="Filter by bid ID")
    p_search.add_argument("--doc-type", default=None, help="Filter by doc type")
    p_search.add_argument("--addendum-number", type=int, default=None, help="Filter by addendum number")
    p_search.add_argument("--top-k", type=int, default=5, help="Number of results")
    p_search.add_argument("--mode", default="hybrid", choices=["hybrid", "vector", "keyword"], help="Search mode")
    p_search.set_defaults(func=cmd_search)

    # serve
    p_serve = subparsers.add_parser("serve", help="Run FastAPI web server")
    p_serve.add_argument("--host", default=settings.API_HOST, help="Host address")
    p_serve.add_argument("--port", type=int, default=settings.API_PORT, help="Port")
    p_serve.add_argument("--reload", action="store_true", help="Enable auto-reload")
    p_serve.set_defaults(func=cmd_serve)

    # run
    p_run = subparsers.add_parser("run", help="Run full pipeline: index and extract all bids")
    p_run.add_argument("--input-dir", default="data/raw", help="Raw bid directory")
    p_run.add_argument("--output-dir", default="outputs", help="Output directory")
    p_run.add_argument("--force", action="store_true", help="Force re-indexing")
    p_run.set_defaults(func=cmd_run)

    args = parser.parse_args()
    if args.bid:
        cmd_single_bid(args)
    elif args.command and hasattr(args, "func"):
        args.func(args)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
