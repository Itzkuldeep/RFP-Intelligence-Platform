"""Chunking strategy preserving page boundaries, table integrity, and metadata."""
import hashlib
import re
from typing import List
from rfp_intelligence.ingestion.parser import ParsedPage
from rfp_intelligence.schemas import DocumentChunk
from rfp_intelligence.config import settings

class DocumentChunker:
    """Splits parsed pages into retrieval chunks while keeping page provenance."""

    def __init__(self, target_tokens: int = settings.CHUNK_SIZE, overlap_tokens: int = settings.CHUNK_OVERLAP):
        self.target_tokens = target_tokens
        self.overlap_tokens = overlap_tokens
        # Character approximations (~4 chars per token)
        self.target_chars = target_tokens * 4
        self.overlap_chars = overlap_tokens * 4

    def estimate_tokens(self, text: str) -> int:
        return max(1, int(len(text.split()) * 1.3))

    def chunk_page(self, page: ParsedPage, bid_id: str) -> List[DocumentChunk]:
        text = page.text.strip()
        if not text:
            return []

        chunks: List[DocumentChunk] = []

        # If text easily fits within one chunk, keep as single page chunk (best for citations)
        if len(text) <= self.target_chars:
            chunk_id = self._generate_chunk_id(bid_id, page.file_name, page.page_number, page.section, 0)
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    bid_id=bid_id,
                    folder_path=page.file_path,
                    file_name=page.file_name,
                    file_hash=page.file_hash,
                    doc_type=page.doc_type,
                    addendum_number=page.addendum_number,
                    page_number=page.page_number,
                    printed_page_number=page.printed_page_number,
                    section=page.section,
                    chunk_text=text,
                    token_count=self.estimate_tokens(text),
                )
            )
            return chunks

        # Split on paragraph boundaries
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
        current_text = ""
        chunk_idx = 0

        for p in paragraphs:
            if not current_text:
                current_text = p
            elif len(current_text) + len(p) + 2 <= self.target_chars:
                current_text += "\n\n" + p
            else:
                # Flush current chunk
                chunk_id = self._generate_chunk_id(bid_id, page.file_name, page.page_number, page.section, chunk_idx)
                chunks.append(
                    DocumentChunk(
                        chunk_id=chunk_id,
                        bid_id=bid_id,
                        folder_path=page.file_path,
                        file_name=page.file_name,
                        file_hash=page.file_hash,
                        doc_type=page.doc_type,
                        addendum_number=page.addendum_number,
                        page_number=page.page_number,
                        printed_page_number=page.printed_page_number,
                        section=page.section,
                        chunk_text=current_text,
                        token_count=self.estimate_tokens(current_text),
                    )
                )
                chunk_idx += 1
                # Add overlap from previous text
                overlap_text = current_text[-self.overlap_chars:] if len(current_text) > self.overlap_chars else current_text
                current_text = overlap_text + "\n\n" + p

        if current_text.strip():
            chunk_id = self._generate_chunk_id(bid_id, page.file_name, page.page_number, page.section, chunk_idx)
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    bid_id=bid_id,
                    folder_path=page.file_path,
                    file_name=page.file_name,
                    file_hash=page.file_hash,
                    doc_type=page.doc_type,
                    addendum_number=page.addendum_number,
                    page_number=page.page_number,
                    printed_page_number=page.printed_page_number,
                    section=page.section,
                    chunk_text=current_text.strip(),
                    token_count=self.estimate_tokens(current_text),
                )
            )

        return chunks

    def _generate_chunk_id(self, bid_id: str, file_name: str, page_num: any, section: any, idx: int) -> str:
        key = f"{bid_id}::{file_name}::p{page_num}::s{section}::c{idx}"
        return hashlib.md5(key.encode("utf-8")).hexdigest()[:16]
