"""Tests for chunking strategy and metadata attachment."""
from rfp_intelligence.ingestion.parser import ParsedPage
from rfp_intelligence.ingestion.chunker import DocumentChunker

def test_chunker_deterministic_ids():
    chunker = DocumentChunker()
    page = ParsedPage(
        file_name="test.pdf",
        file_path="/dummy/test.pdf",
        file_hash="abc123hash",
        doc_type="rfp",
        addendum_number=None,
        page_number=3,
        printed_page_number="Page 2",
        section=None,
        text="Sample paragraph 1.\n\nSample paragraph 2.",
        is_low_text=False,
        ocr_applied=False,
    )

    chunks1 = chunker.chunk_page(page, "BidTest")
    chunks2 = chunker.chunk_page(page, "BidTest")

    assert len(chunks1) == len(chunks2)
    assert chunks1[0].chunk_id == chunks2[0].chunk_id
    assert chunks1[0].page_number == 3
    assert chunks1[0].doc_type == "rfp"

def test_chunker_long_text_split():
    chunker = DocumentChunker(target_tokens=50, overlap_tokens=10)
    long_text = "\n\n".join([f"This is paragraph number {i} with sufficient text length." for i in range(20)])
    page = ParsedPage(
        file_name="long.pdf",
        file_path="/dummy/long.pdf",
        file_hash="hash456",
        doc_type="specs",
        addendum_number=None,
        page_number=1,
        printed_page_number=None,
        section="Specs",
        text=long_text,
        is_low_text=False,
        ocr_applied=False,
    )
    chunks = chunker.chunk_page(page, "BidTest")
    assert len(chunks) > 1
    for c in chunks:
        assert c.page_number == 1
