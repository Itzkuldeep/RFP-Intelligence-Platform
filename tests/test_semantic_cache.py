"""Tests for Semantic Cache: exact/semantic matches, bid isolation, invalidation, and safety."""
import concurrent.futures
import shutil
import tempfile
import pytest
from pathlib import Path
from rfp_intelligence.search.semantic_cache import SemanticQACache, normalize_query

@pytest.fixture
def temp_cache_dir():
    d = tempfile.mkdtemp()
    yield d
    shutil.rmtree(d, ignore_errors=True)

def test_query_normalization():
    assert normalize_query("What is the Due Date?") == "what is the due date"
    assert normalize_query("  WHAT IS   THE DUE-DATE?! ") == "what is the due date"

def test_exact_repeated_query(temp_cache_dir):
    cache = SemanticQACache(persist_dir=temp_cache_dir)
    q = "What is the final submission deadline for Bid1?"
    qa_payload = {
        "bid_id": "Bid1",
        "question": q,
        "answer": "July 9, 2024 at 2:00 PM CST",
        "sources": [{"file": "Addendum 2.pdf", "page": 1, "quote": "New due date July 9"}],
        "confidence": 0.95,
        "provider_used": "gemini",
    }
    
    # 1. Put
    ok = cache.put(query=q, bid_id="Bid1", qa_data=qa_payload, manifest_version="v1")
    assert ok is True
    
    # 2. Get exact
    hit, hit_type = cache.get(query=q, bid_id="Bid1", manifest_version="v1")
    assert hit is not None
    assert hit_type == "exact"
    assert hit["answer"] == qa_payload["answer"]
    assert len(hit["sources"]) == 1
    assert hit["sources"][0]["quote"] == "New due date July 9"

def test_paraphrased_repeated_query(temp_cache_dir):
    cache = SemanticQACache(persist_dir=temp_cache_dir, similarity_threshold=0.85)
    q1 = "What is the final submission deadline for Bid1?"
    qa_payload = {
        "bid_id": "Bid1",
        "question": q1,
        "answer": "July 9, 2024 at 2:00 PM CST",
        "sources": [{"file": "Addendum 2.pdf", "page": 1, "quote": "New due date"}],
        "confidence": 0.95,
        "provider_used": "gemini",
    }
    cache.put(query=q1, bid_id="Bid1", qa_data=qa_payload, manifest_version="v1")
    
    # Semantic paraphrase
    q2 = "When is the final submission due date for Bid1?"
    hit, hit_type = cache.get(query=q2, bid_id="Bid1", manifest_version="v1")
    assert hit is not None
    assert hit_type in ("exact", "semantic")
    assert hit["answer"] == qa_payload["answer"]

def test_different_intent_similar_words_is_cache_miss(temp_cache_dir):
    cache = SemanticQACache(persist_dir=temp_cache_dir, similarity_threshold=0.90)
    q1 = "What is the submission deadline for Bid1?"
    qa_payload = {
        "bid_id": "Bid1",
        "question": q1,
        "answer": "July 9, 2024",
        "sources": [{"file": "Addendum 2.pdf", "page": 1, "quote": "July 9"}],
        "confidence": 0.95,
        "provider_used": "gemini",
    }
    cache.put(query=q1, bid_id="Bid1", qa_data=qa_payload, manifest_version="v1")
    
    # Different intent: asking who to contact rather than when is the deadline
    q_diff = "Who is the contact person for the submission of Bid1?"
    hit, hit_type = cache.get(query=q_diff, bid_id="Bid1", manifest_version="v1")
    assert hit is None
    assert hit_type is None

def test_strict_bid_isolation(temp_cache_dir):
    cache = SemanticQACache(persist_dir=temp_cache_dir)
    q = "What is the delivery date?"
    qa_payload = {
        "bid_id": "Bid1",
        "question": q,
        "answer": "Delivery within 30 days",
        "sources": [{"file": "RFP.pdf", "page": 5, "quote": "30 days"}],
        "confidence": 0.95,
        "provider_used": "gemini",
    }
    cache.put(query=q, bid_id="Bid1", qa_data=qa_payload, manifest_version="v1")
    
    # Query for Bid2 must NOT hit Bid1
    hit_bid2, _ = cache.get(query=q, bid_id="Bid2", manifest_version="v1")
    assert hit_bid2 is None

def test_manifest_invalidation(temp_cache_dir):
    cache = SemanticQACache(persist_dir=temp_cache_dir)
    q = "What is the warranty period?"
    qa_payload = {
        "bid_id": "Bid1",
        "question": q,
        "answer": "3 years",
        "sources": [{"file": "RFP.pdf", "page": 10, "quote": "3 years"}],
        "confidence": 0.95,
        "provider_used": "gemini",
    }
    cache.put(query=q, bid_id="Bid1", qa_data=qa_payload, manifest_version="v1_old")
    
    # New manifest version must bypass stale cache
    hit, _ = cache.get(query=q, bid_id="Bid1", manifest_version="v2_reindexed")
    assert hit is None

def test_unsupported_or_failed_responses_never_cached(temp_cache_dir):
    cache = SemanticQACache(persist_dir=temp_cache_dir)
    q = "Is bid bond required?"
    
    # 1. Negative / Not found
    ok_negative = cache.put(
        query=q,
        bid_id="Bid1",
        qa_data={"answer": "Not found in the supplied bid documents.", "sources": [], "confidence": 0.0},
        manifest_version="v1",
    )
    assert ok_negative is False
    
    # 2. Empty sources
    ok_empty_sources = cache.put(
        query=q,
        bid_id="Bid1",
        qa_data={"answer": "Some answer", "sources": [], "confidence": 0.8},
        manifest_version="v1",
    )
    assert ok_empty_sources is False
    
    # 3. Provider error
    ok_err = cache.put(
        query=q,
        bid_id="Bid1",
        qa_data={"answer": "Error", "sources": [{"file": "a", "page": 1, "quote": "q"}], "provider_used": "gemini_error"},
        manifest_version="v1",
    )
    assert ok_err is False

def test_cache_disabled_mode(temp_cache_dir):
    cache = SemanticQACache(persist_dir=temp_cache_dir, enabled=False)
    q = "What is the title?"
    qa_payload = {
        "bid_id": "Bid1",
        "question": q,
        "answer": "Title",
        "sources": [{"file": "a.pdf", "page": 1, "quote": "t"}],
        "confidence": 1.0,
    }
    assert cache.put(q, "Bid1", qa_payload, manifest_version="v1") is False
    hit, _ = cache.get(q, "Bid1", manifest_version="v1")
    assert hit is None

def test_concurrent_lookups_and_writes(temp_cache_dir):
    cache = SemanticQACache(persist_dir=temp_cache_dir)
    
    def worker(i: int):
        q = f"Question number {i} regarding hardware specs"
        payload = {
            "bid_id": f"Bid{i % 2 + 1}",
            "question": q,
            "answer": f"Answer for {i}",
            "sources": [{"file": "f.pdf", "page": i, "quote": f"text {i}"}],
            "confidence": 0.9,
            "provider_used": "gemini",
        }
        cache.put(query=q, bid_id=f"Bid{i % 2 + 1}", qa_data=payload, manifest_version="v1")
        hit, _ = cache.get(query=q, bid_id=f"Bid{i % 2 + 1}", manifest_version="v1")
        return hit is not None

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        results = list(executor.map(worker, range(10)))
    assert all(results)
