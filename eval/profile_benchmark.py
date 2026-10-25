"""Reproducible profiling and latency benchmark for retriever, cache, and search components."""
import sys
import time
import tracemalloc
from pathlib import Path

# Ensure src is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rfp_intelligence.search.hybrid_retriever import HybridRetriever
from rfp_intelligence.agents.retrieval_agent import RetrievalAgent
from rfp_intelligence.search.semantic_cache import SemanticQACache

def run_benchmarks():
    tracemalloc.start()

    # 1. Measure Retriever initialization
    t0 = time.perf_counter()
    retriever = HybridRetriever()
    init_time_ms = (time.perf_counter() - t0) * 1000
    current_mem, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    bm25_count = len(retriever.keyword_store.chunks_map)
    chroma_count = retriever.vector_store.collection.count()
    print(f"Retriever init time: {init_time_ms:.2f}ms")
    print(f"Retriever init memory: current={current_mem / (1024*1024):.2f}MB, peak={peak_mem / (1024*1024):.2f}MB")
    print(f"Corpus size: {bm25_count} BM25 docs, {chroma_count} Chroma vectors")

    agent = RetrievalAgent(retriever)

    # 2. Measure search queries
    queries = [
        ("WD22TB4", "Bid2"),
        ("due date deadline", "Bid1"),
        ("warranty extended", None),
        ("Intel Core Ultra processor RAM", "Bid2"),
        ("What is the final submission deadline for Bid1 after all addendums?", "Bid1"),
        ("Which affidavits are required for Bid2?", "Bid2"),
        ("Compare the warranty requirements of both bids.", "All"),
    ]

    print("\n--- Search Benchmarks ---")
    for q, b in queries:
        t1 = time.perf_counter()
        res = retriever.search(q, bid_id=b, top_k=5, mode="hybrid")
        hybrid_ms = (time.perf_counter() - t1) * 1000

        t2 = time.perf_counter()
        agent_res = agent.retrieve_for_qa(b, q, top_k=8)
        agent_ms = (time.perf_counter() - t2) * 1000

        print(f"Query '{q[:35]}' (bid={b}): HybridSearch={hybrid_ms:.2f}ms, AgentQA(multi-query)={agent_ms:.2f}ms, hits={len(agent_res)}")

    # 3. Measure Semantic Cache Performance
    print("\n--- Semantic Cache Benchmarks ---")
    cache = SemanticQACache()
    t_c_put = time.perf_counter()
    dummy_qa = {
        "answer": "Test answer with valid citations.",
        "sources": [{"file": "PORFP_-_Dell_Laptop_Final.pdf", "page": 1, "quote": "Test quote"}],
        "provider_used": "gemini",
        "timings": {"retrieval_ms": 10.0, "llm_ms": 500.0, "total_ms": 510.0}
    }
    cache.put(query="What is the test question for caching?", bid_id="Bid2", qa_data=dummy_qa)
    put_ms = (time.perf_counter() - t_c_put) * 1000

    t_c_exact = time.perf_counter()
    resp_exact, hit_type = cache.get("What is the test question for caching?", bid_id="Bid2")
    exact_ms = (time.perf_counter() - t_c_exact) * 1000

    t_c_sem = time.perf_counter()
    resp_sem, hit_type_sem = cache.get("What is the test question for caching lookup?", bid_id="Bid2")
    sem_ms = (time.perf_counter() - t_c_sem) * 1000

    print(f"Cache Put: {put_ms:.2f}ms")
    print(f"Cache Exact Hit: {exact_ms:.2f}ms (hit_type={hit_type})")
    print(f"Cache Semantic Hit: {sem_ms:.2f}ms (hit_type={hit_type_sem}, sim={resp_sem.get('cache_similarity') if resp_sem else None})")

    # 4. Detailed timing breakdown
    print("\n--- Detailed Hybrid Breakdown ---")
    for q in ["WD22TB4", "due date July 9", "warranty specifications Dell Latitude"]:
        t_d0 = time.perf_counter()
        dense = retriever.vector_store.search(q, top_k=60)
        t_dense = (time.perf_counter() - t_d0) * 1000

        t_s0 = time.perf_counter()
        sparse = retriever.keyword_store.search(q, top_k=60)
        t_sparse = (time.perf_counter() - t_s0) * 1000

        t_h0 = time.perf_counter()
        res = retriever.search(q, top_k=5)
        t_hybrid = (time.perf_counter() - t_h0) * 1000

        print(f"Query '{q}': DenseChroma={t_dense:.2f}ms, SparseBM25={t_sparse:.2f}ms, TotalHybrid={t_hybrid:.2f}ms")

if __name__ == "__main__":
    run_benchmarks()
