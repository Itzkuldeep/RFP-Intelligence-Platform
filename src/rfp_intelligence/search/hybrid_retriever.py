"""Hybrid retrieval combining dense vector similarity and BM25 via Reciprocal Rank Fusion (RRF)."""
import logging
from typing import Dict, List, Optional
from rfp_intelligence.search.vector_store import VectorStore
from rfp_intelligence.search.keyword_store import KeywordStore
from rfp_intelligence.schemas import DocumentChunk, SearchResultItem

logger = logging.getLogger("rfp_intelligence.search.hybrid_retriever")

class HybridRetriever:
    """Combines dense semantic search and sparse BM25 retrieval using RRF."""

    def __init__(
        self,
        vector_store: Optional[VectorStore] = None,
        keyword_store: Optional[KeywordStore] = None,
        rrf_k: int = 60,
        dense_weight: float = 0.6,
        sparse_weight: float = 0.4,
    ):
        self.vector_store = vector_store or VectorStore()
        self.keyword_store = keyword_store or KeywordStore()
        self.rrf_k = rrf_k
        self.dense_weight = dense_weight
        self.sparse_weight = sparse_weight

    def index_chunks(self, chunks: List[DocumentChunk]):
        """Index a batch of chunks into both dense and keyword indices."""
        if not chunks:
            return
        self.vector_store.upsert_chunks(chunks)
        self.keyword_store.upsert_chunks(chunks)
        logger.info(f"HybridRetriever successfully indexed {len(chunks)} chunks.")

    def delete_by_file(self, file_name: str, bid_id: Optional[str] = None):
        self.vector_store.delete_by_file(file_name, bid_id=bid_id)
        self.keyword_store.delete_by_file(file_name, bid_id=bid_id)

    def search(
        self,
        query: str,
        bid_id: Optional[str] = None,
        doc_type: Optional[str] = None,
        addendum_number: Optional[int] = None,
        top_k: int = 5,
        mode: str = "hybrid",
    ) -> List[SearchResultItem]:
        candidate_k = max(top_k * 6, 60)

        if mode == "vector":
            dense_res = self.vector_store.search(
                query=query, bid_id=bid_id, doc_type=doc_type, addendum_number=addendum_number, top_k=top_k
            )
            return [
                SearchResultItem(
                    chunk_id=r["chunk_id"],
                    bid_id=r["bid_id"],
                    file_name=r["file_name"],
                    page_number=r["page_number"],
                    section=r["section"],
                    doc_type=r["doc_type"],
                    addendum_number=r["addendum_number"],
                    chunk_text=r["chunk_text"],
                    score=r["score"],
                    rank=r["dense_rank"],
                    dense_rank=r["dense_rank"],
                    sparse_rank=None,
                )
                for r in dense_res
            ]

        if mode == "keyword":
            sparse_res = self.keyword_store.search(
                query=query, bid_id=bid_id, doc_type=doc_type, addendum_number=addendum_number, top_k=top_k
            )
            return [
                SearchResultItem(
                    chunk_id=r["chunk_id"],
                    bid_id=r["bid_id"],
                    file_name=r["file_name"],
                    page_number=r["page_number"],
                    section=r["section"],
                    doc_type=r["doc_type"],
                    addendum_number=r["addendum_number"],
                    chunk_text=r["chunk_text"],
                    score=r["score"],
                    rank=r["sparse_rank"],
                    dense_rank=None,
                    sparse_rank=r["sparse_rank"],
                )
                for r in sparse_res
            ]

        # Hybrid mode: query both and apply Reciprocal Rank Fusion
        dense_results = self.vector_store.search(
            query=query, bid_id=bid_id, doc_type=doc_type, addendum_number=addendum_number, top_k=candidate_k
        )
        sparse_results = self.keyword_store.search(
            query=query, bid_id=bid_id, doc_type=doc_type, addendum_number=addendum_number, top_k=candidate_k
        )

        all_candidates: Dict[str, Dict] = {}
        rrf_scores: Dict[str, float] = {}

        # Process dense
        for item in dense_results:
            cid = item["chunk_id"]
            all_candidates[cid] = item
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (self.dense_weight / (self.rrf_k + item["dense_rank"]))

        # Process sparse
        for item in sparse_results:
            cid = item["chunk_id"]
            if cid not in all_candidates:
                all_candidates[cid] = item
            else:
                all_candidates[cid]["sparse_rank"] = item["sparse_rank"]
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (self.sparse_weight / (self.rrf_k + item["sparse_rank"]))

        # Sort by final RRF score descending with deterministic tie-breaking
        sorted_cids = sorted(rrf_scores.keys(), key=lambda cid: (-round(rrf_scores[cid], 7), cid))

        final_results: List[SearchResultItem] = []
        for rank, cid in enumerate(sorted_cids[:top_k], start=1):
            cand = all_candidates[cid]
            final_results.append(
                SearchResultItem(
                    chunk_id=cid,
                    bid_id=cand.get("bid_id", ""),
                    file_name=cand.get("file_name", ""),
                    page_number=cand.get("page_number"),
                    section=cand.get("section"),
                    doc_type=cand.get("doc_type", "other"),
                    addendum_number=cand.get("addendum_number"),
                    chunk_text=cand.get("chunk_text", ""),
                    score=round(rrf_scores[cid], 5),
                    rank=rank,
                    dense_rank=cand.get("dense_rank"),
                    sparse_rank=cand.get("sparse_rank"),
                )
            )

        return final_results
