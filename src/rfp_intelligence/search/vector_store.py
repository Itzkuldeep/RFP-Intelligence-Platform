"""Persistent ChromaDB vector store for dense retrieval."""
import functools
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import chromadb
from chromadb.utils import embedding_functions
from rfp_intelligence.config import settings
from rfp_intelligence.schemas import DocumentChunk

logger = logging.getLogger("rfp_intelligence.search.vector_store")

class VectorStore:
    """Manages dense embeddings and vector similarity search in persistent ChromaDB."""

    COLLECTION_NAME = "rfp_documents"

    def __init__(self, persist_dir: Optional[str] = None):
        self.persist_dir = persist_dir or settings.CHROMA_PERSIST_DIR
        Path(self.persist_dir).mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(path=self.persist_dir)
        self.embedding_fn = self._get_embedding_function()
        self.collection = self.client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"}
        )

    def _get_embedding_function(self):
        """Use sentence-transformers if installed, else Chroma's built-in ONNX all-MiniLM-L6-v2."""
        try:
            from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
            import sentence_transformers
            logger.info(f"Using SentenceTransformerEmbeddingFunction ({settings.EMBEDDING_MODEL})")
            return SentenceTransformerEmbeddingFunction(model_name=settings.EMBEDDING_MODEL)
        except Exception:
            logger.info("Sentence-transformers not installed; using built-in Chroma ONNX all-MiniLM-L6-v2.")
            return embedding_functions.DefaultEmbeddingFunction()

    @functools.lru_cache(maxsize=512)
    def _cached_embedding_tuple(self, model_key: str, query: str) -> Tuple[float, ...]:
        """Compute query embedding using underlying embedding function, returning immutable tuple for caching."""
        embs = self.embedding_fn([query])
        return tuple(float(x) for x in embs[0])

    def compute_query_embedding(self, query: str) -> Optional[List[float]]:
        """Compute or retrieve cached query embedding for vector search, isolated by model configuration."""
        try:
            model_key = getattr(self.embedding_fn, "model_name", None) or type(self.embedding_fn).__name__
            return list(self._cached_embedding_tuple(model_key, query))
        except Exception as e:
            logger.debug(f"Failed to precompute embedding for query '{query}': {e}")
            return None

    def clear_embedding_cache(self):
        """Clear query embedding LRU cache."""
        self._cached_embedding_tuple.cache_clear()

    def upsert_chunks(self, chunks: List[DocumentChunk]):
        """Upsert document chunks into ChromaDB."""
        if not chunks:
            return

        ids: List[str] = []
        documents: List[str] = []
        metadatas: List[Dict[str, Any]] = []

        for c in chunks:
            ids.append(c.chunk_id)
            documents.append(c.chunk_text)
            meta = {
                "chunk_id": c.chunk_id,
                "bid_id": c.bid_id,
                "file_name": c.file_name,
                "page_number": c.page_number if c.page_number is not None else -1,
                "section": c.section or "",
                "doc_type": c.doc_type,
                "addendum_number": c.addendum_number if c.addendum_number is not None else -1,
                "token_count": c.token_count,
            }
            metadatas.append(meta)

        # Batch upsert in sizes of 200 to prevent oversized payloads
        batch_size = 200
        for i in range(0, len(ids), batch_size):
            self.collection.upsert(
                ids=ids[i:i + batch_size],
                documents=documents[i:i + batch_size],
                metadatas=metadatas[i:i + batch_size],
            )
        logger.info(f"Upserted {len(chunks)} chunks into ChromaDB.")

    def delete_by_file(self, file_name: str, bid_id: Optional[str] = None):
        """Delete chunks belonging to a specific file, optionally restricted to a bid."""
        try:
            if bid_id:
                self.collection.delete(where={"$and": [{"file_name": file_name}, {"bid_id": bid_id}]})
            else:
                self.collection.delete(where={"file_name": file_name})
            logger.info(f"Deleted old chunks for file {file_name} (bid={bid_id}) from ChromaDB.")
        except Exception as e:
            logger.warning(f"Error deleting chunks for {file_name}: {e}")

    def search(
        self,
        query: str,
        bid_id: Optional[str] = None,
        doc_type: Optional[str] = None,
        addendum_number: Optional[int] = None,
        top_k: int = 15,
    ) -> List[Dict[str, Any]]:
        """Dense similarity search with metadata filtering."""
        where_conditions = []
        if bid_id:
            where_conditions.append({"bid_id": bid_id})
        if doc_type:
            where_conditions.append({"doc_type": doc_type})
        if addendum_number is not None:
            where_conditions.append({"addendum_number": addendum_number})

        where_clause = None
        if len(where_conditions) == 1:
            where_clause = where_conditions[0]
        elif len(where_conditions) > 1:
            where_clause = {"$and": where_conditions}

        try:
            query_emb = self.compute_query_embedding(query)
            if query_emb is not None:
                results = self.collection.query(
                    query_embeddings=[query_emb],
                    n_results=top_k,
                    where=where_clause,
                    include=["documents", "metadatas", "distances"],
                )
            else:
                results = self.collection.query(
                    query_texts=[query],
                    n_results=top_k,
                    where=where_clause,
                    include=["documents", "metadatas", "distances"],
                )
        except Exception as e:
            logger.error(f"Vector search failed: {e}")
            return []

        out = []
        if not results or not results["ids"] or not results["ids"][0]:
            return []

        for rank, (cid, doc, meta, dist) in enumerate(
            zip(results["ids"][0], results["documents"][0], results["metadatas"][0], results["distances"][0]),
            start=1,
        ):
            # Cosine distance to similarity: 1.0 - dist
            sim_score = max(0.0, 1.0 - dist)
            page_num = meta.get("page_number")
            if page_num == -1:
                page_num = None
            addendum_num = meta.get("addendum_number")
            if addendum_num == -1:
                addendum_num = None

            out.append({
                "chunk_id": cid,
                "bid_id": meta.get("bid_id", ""),
                "file_name": meta.get("file_name", ""),
                "page_number": page_num,
                "section": meta.get("section") or None,
                "doc_type": meta.get("doc_type", "other"),
                "addendum_number": addendum_num,
                "chunk_text": doc,
                "score": sim_score,
                "dense_rank": rank,
            })
        return out
