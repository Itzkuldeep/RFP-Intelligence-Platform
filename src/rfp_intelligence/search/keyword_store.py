"""Persistent BM25 keyword store for exact SKU, ID, and keyword retrieval."""
import logging
import pickle
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from rank_bm25 import BM25Okapi
from rfp_intelligence.config import settings
from rfp_intelligence.schemas import DocumentChunk

logger = logging.getLogger("rfp_intelligence.search.keyword_store")

class KeywordStore:
    """BM25 Okapi retrieval over chunk corpus with persistent storage and metadata filtering."""

    def __init__(self, persist_dir: Optional[str] = None):
        self.persist_dir = Path(persist_dir or settings.BM25_PERSIST_DIR)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.persist_dir / "bm25_index.pkl"

        self.chunks_map: Dict[str, DocumentChunk] = {}
        self.tokenized_corpus: List[List[str]] = []
        self.chunk_ids: List[str] = []
        self.bm25: Optional[BM25Okapi] = None

        self._load()

    def tokenize(self, text: str) -> List[str]:
        """Tokenize preserving dashes, dots, and alphanumeric IDs (e.g., JA-207652, BPM044557)."""
        if not text:
            return []
        # Match words with embedded hyphens, underscores, dots, or numbers
        tokens = re.findall(r"[A-Za-z0-9]+(?:[-_.][A-Za-z0-9]+)*", text.lower())
        return tokens

    def _load(self):
        if self.index_file.exists():
            try:
                with open(self.index_file, "rb") as f:
                    data = pickle.load(f)
                    if isinstance(data, dict):
                        self.chunks_map = data.get("chunks_map", {})
                        self.chunk_ids = list(self.chunks_map.keys())
                        # Fast path: Load pre-tokenized corpus and compiled BM25 index if serialized
                        if "bm25" in data and "tokenized_corpus" in data and data["bm25"] is not None:
                            self.tokenized_corpus = data["tokenized_corpus"]
                            self.bm25 = data["bm25"]
                        else:
                            self.tokenized_corpus = [
                                self.tokenize(self.chunks_map[cid].chunk_text)
                                for cid in self.chunk_ids
                            ]
                            if self.tokenized_corpus:
                                self.bm25 = BM25Okapi(self.tokenized_corpus)
                            self._save()
                    else:
                        raise ValueError("Unexpected index file structure")
                logger.info(f"Loaded BM25 index with {len(self.chunk_ids)} documents.")
            except Exception as e:
                logger.warning(f"Failed to load BM25 index from {self.index_file}: {e}. Initializing clean store.")
                self.chunks_map = {}
                self.chunk_ids = []
                self.tokenized_corpus = []
                self.bm25 = None

    def _save(self):
        try:
            with open(self.index_file, "wb") as f:
                pickle.dump({
                    "chunks_map": self.chunks_map,
                    "tokenized_corpus": self.tokenized_corpus,
                    "bm25": self.bm25,
                }, f)
        except Exception as e:
            logger.warning(f"Failed to save BM25 index to {self.index_file}: {e}")

    def upsert_chunks(self, chunks: List[DocumentChunk]):
        if not chunks:
            return

        for c in chunks:
            self.chunks_map[c.chunk_id] = c

        self.chunk_ids = list(self.chunks_map.keys())
        self.tokenized_corpus = [
            self.tokenize(self.chunks_map[cid].chunk_text)
            for cid in self.chunk_ids
        ]
        if self.tokenized_corpus:
            self.bm25 = BM25Okapi(self.tokenized_corpus)

        self._save()
        logger.info(f"BM25 index updated with {len(chunks)} chunks (total: {len(self.chunk_ids)}).")

    def delete_by_file(self, file_name: str, bid_id: Optional[str] = None):
        keys_to_del = [
            cid for cid, c in self.chunks_map.items()
            if c.file_name == file_name and (bid_id is None or c.bid_id == bid_id)
        ]
        for k in keys_to_del:
            del self.chunks_map[k]
        if keys_to_del:
            self.chunk_ids = list(self.chunks_map.keys())
            self.tokenized_corpus = [
                self.tokenize(self.chunks_map[cid].chunk_text)
                for cid in self.chunk_ids
            ]
            self.bm25 = BM25Okapi(self.tokenized_corpus) if self.tokenized_corpus else None
            self._save()
            logger.info(f"Deleted {len(keys_to_del)} BM25 chunks for {file_name} (bid={bid_id}).")

    def search(
        self,
        query: str,
        bid_id: Optional[str] = None,
        doc_type: Optional[str] = None,
        addendum_number: Optional[int] = None,
        top_k: int = 15,
    ) -> List[Dict[str, Any]]:
        """Keyword search using BM25 with metadata filtering."""
        if not self.bm25 or not self.chunk_ids:
            return []

        tokens = self.tokenize(query)
        if not tokens:
            return []

        scores = self.bm25.get_scores(tokens)

        # Filter and rank candidates
        scored_candidates = []
        for idx, score in enumerate(scores):
            if score <= 0.0:
                continue
            cid = self.chunk_ids[idx]
            c = self.chunks_map[cid]

            # Filters
            if bid_id and c.bid_id != bid_id:
                continue
            if doc_type and c.doc_type != doc_type:
                continue
            if addendum_number is not None and c.addendum_number != addendum_number:
                continue

            scored_candidates.append((cid, c, float(score)))

        # Sort descending by BM25 score
        scored_candidates.sort(key=lambda x: x[2], reverse=True)

        results = []
        for rank, (cid, c, score) in enumerate(scored_candidates[:top_k], start=1):
            results.append({
                "chunk_id": cid,
                "bid_id": c.bid_id,
                "file_name": c.file_name,
                "page_number": c.page_number,
                "section": c.section,
                "doc_type": c.doc_type,
                "addendum_number": c.addendum_number,
                "chunk_text": c.chunk_text,
                "score": score,
                "sparse_rank": rank,
            })
        return results
