"""Thread-safe semantic caching for Q&A queries using ChromaDB and exact normalization."""
import hashlib
import json
import logging
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
import chromadb
from rfp_intelligence.config import settings
from rfp_intelligence.schemas import QAResponse, SourceCitation

logger = logging.getLogger("rfp_intelligence.search.semantic_cache")

def normalize_query(query: str) -> str:
    """Normalize query text for exact-match deduplication."""
    q = query.lower().strip()
    q = re.sub(r"[^\w\s]", " ", q)
    return re.sub(r"\s+", " ", q).strip()

def get_manifest_version(manifest_path: Optional[str] = None) -> str:
    """Compute SHA-256 fingerprint of current document index manifest."""
    p = Path(manifest_path or "data/index/manifest.json")
    if not p.exists():
        return "empty_manifest"
    try:
        content = p.read_bytes()
        return hashlib.sha256(content).hexdigest()[:16]
    except Exception as e:
        logger.warning(f"Failed to read manifest for cache versioning: {e}")
        return "manifest_error"


class SemanticQACache:
    """Persistent, thread-safe semantic cache for Q&A responses."""

    COLLECTION_NAME = "rfp_qa_cache"

    def __init__(
        self,
        persist_dir: Optional[str] = None,
        similarity_threshold: Optional[float] = None,
        ttl_seconds: Optional[int] = None,
        enabled: Optional[bool] = None,
        manifest_path: Optional[str] = None,
    ):
        self.persist_dir = persist_dir or settings.CHROMA_PERSIST_DIR
        self.similarity_threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else settings.SEMANTIC_CACHE_SIMILARITY_THRESHOLD
        )
        self.ttl = ttl_seconds if ttl_seconds is not None else settings.SEMANTIC_CACHE_TTL_SECONDS
        self.enabled = enabled if enabled is not None else settings.SEMANTIC_CACHE_ENABLED
        self.manifest_path = manifest_path or (
            str(Path(self.persist_dir).parent / "manifest.json")
            if (Path(self.persist_dir).parent / "manifest.json").exists()
            else "data/index/manifest.json"
        )
        self._lock = threading.RLock()

        Path(self.persist_dir).mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=self.persist_dir)
        self.embedding_fn = self._get_embedding_function()
        self.collection = self.client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )

    def _get_embedding_function(self):
        try:
            from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
            return SentenceTransformerEmbeddingFunction(model_name=settings.EMBEDDING_MODEL)
        except Exception:
            from chromadb.utils import embedding_functions
            return embedding_functions.DefaultEmbeddingFunction()

    def get(
        self,
        query: str,
        bid_id: Optional[str] = None,
        manifest_version: Optional[str] = None,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Look up cached Q&A response via exact normalization or conservative semantic similarity.

        Returns: (cached_dict, hit_type) where hit_type is 'exact', 'semantic', or None
        """
        if not self.enabled or not query or not query.strip():
            return None, None

        norm_q = normalize_query(query)
        effective_bid = (bid_id or "ALL").strip()
        current_manifest = manifest_version or get_manifest_version(self.manifest_path)

        with self._lock:
            # 1. Exact match check
            try:
                exact_res = self.collection.get(
                    where={
                        "$and": [
                            {"normalized_query": {"$eq": norm_q}},
                            {"bid_id": {"$eq": effective_bid}},
                            {"manifest_version": {"$eq": current_manifest}},
                        ]
                    },
                    limit=1,
                )
                if exact_res and exact_res.get("ids") and len(exact_res["ids"]) > 0:
                    meta = exact_res["metadatas"][0]
                    created_at = meta.get("created_at", 0)
                    if time.time() - created_at < self.ttl:
                        ans_dict = json.loads(meta["answer_json"])
                        ans_dict["cached"] = True
                        ans_dict["cache_hit_type"] = "exact"
                        ans_dict["cache_similarity"] = 1.0
                        logger.info(f"SemanticCache EXACT hit for query='{query[:40]}...' (bid={effective_bid})")
                        return ans_dict, "exact"
            except Exception as e:
                logger.debug(f"Exact cache lookup non-critical error: {e}")

            # 2. Semantic match check via Chroma vector similarity
            try:
                query_res = self.collection.query(
                    query_texts=[norm_q],
                    n_results=1,
                    where={
                        "$and": [
                            {"bid_id": {"$eq": effective_bid}},
                            {"manifest_version": {"$eq": current_manifest}},
                        ]
                    },
                    include=["metadatas", "distances"],
                )
                if (
                    query_res
                    and query_res.get("ids")
                    and len(query_res["ids"]) > 0
                    and len(query_res["ids"][0]) > 0
                ):
                    distance = query_res["distances"][0][0]
                    # Cosine distance in Chroma: dist = 1 - cosine_similarity (range 0.0 to 2.0)
                    similarity = max(0.0, 1.0 - distance)
                    meta = query_res["metadatas"][0][0]
                    created_at = meta.get("created_at", 0)

                    # Conservative threshold requirement
                    if similarity >= self.similarity_threshold and (time.time() - created_at < self.ttl):
                        ans_dict = json.loads(meta["answer_json"])
                        ans_dict["cached"] = True
                        ans_dict["cache_hit_type"] = "semantic"
                        ans_dict["cache_similarity"] = round(similarity, 4)
                        logger.info(
                            f"SemanticCache SEMANTIC hit for query='{query[:40]}...' "
                            f"(bid={effective_bid}, sim={similarity:.3f} >= {self.similarity_threshold})"
                        )
                        return ans_dict, "semantic"
                    else:
                        logger.debug(
                            f"SemanticCache MISS: sim={similarity:.3f} below threshold {self.similarity_threshold}"
                        )
            except Exception as e:
                logger.warning(f"Semantic cache lookup failed: {e}")

        return None, None

    def put(
        self,
        query: str,
        bid_id: Optional[str],
        qa_data: Dict[str, Any],
        manifest_version: Optional[str] = None,
    ) -> bool:
        """Cache a validated Q&A response. Rejects failed, ungrounded, or empty responses."""
        if not self.enabled or not query or not query.strip():
            return False

        # Validation Rule: Only cache validated answers with valid source citations
        answer = qa_data.get("answer", "")
        sources = qa_data.get("sources", [])
        provider = qa_data.get("provider_used", "")

        if not answer or answer.strip().startswith("Not found in the supplied bid documents"):
            return False
        if provider == "gemini_error" or qa_data.get("error"):
            return False
        if not sources or len(sources) == 0:
            return False

        norm_q = normalize_query(query)
        effective_bid = (bid_id or "ALL").strip()
        current_manifest = manifest_version or get_manifest_version(self.manifest_path)

        doc_id = hashlib.sha256(f"{effective_bid}::{norm_q}".encode("utf-8")).hexdigest()

        # Clean payload for serialization
        payload = dict(qa_data)
        payload.pop("cached", None)
        payload.pop("cache_hit_type", None)
        payload.pop("cache_similarity", None)

        metadata = {
            "normalized_query": norm_q,
            "bid_id": effective_bid,
            "manifest_version": current_manifest,
            "created_at": time.time(),
            "ttl": self.ttl,
            "provider_used": provider,
            "answer_json": json.dumps(payload),
        }

        with self._lock:
            try:
                self.collection.upsert(
                    ids=[doc_id],
                    documents=[norm_q],
                    metadatas=[metadata],
                )
                logger.info(f"Cached Q&A response for query='{query[:40]}...' (bid={effective_bid})")
                return True
            except Exception as e:
                logger.warning(f"Failed to write to semantic cache: {e}")
                return False

    def clear(self) -> None:
        """Clear all cache records."""
        with self._lock:
            try:
                self.client.delete_collection(self.COLLECTION_NAME)
                self.collection = self.client.get_or_create_collection(
                    name=self.COLLECTION_NAME,
                    embedding_function=self.embedding_fn,
                    metadata={"hnsw:space": "cosine"},
                )
                logger.info("Semantic cache cleared.")
            except Exception as e:
                logger.error(f"Error clearing cache: {e}")

    def invalidate_for_bid(self, bid_id: str) -> None:
        """Invalidate entries for a specific bid."""
        target = (bid_id or "ALL").strip()
        with self._lock:
            try:
                res = self.collection.get(where={"bid_id": {"$eq": target}})
                if res and res.get("ids"):
                    self.collection.delete(ids=res["ids"])
                    logger.info(f"Invalidated {len(res['ids'])} cache entries for bid '{target}'.")
            except Exception as e:
                logger.warning(f"Failed to invalidate cache for bid '{target}': {e}")
