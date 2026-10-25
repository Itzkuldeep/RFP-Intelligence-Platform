"""Tests for document parsing, page tracking, and low-text OCR detection."""
from pathlib import Path
from rfp_intelligence.ingestion.parser import DocumentParser

def test_bid1_pdf_parsing_and_page_count():
    parser = DocumentParser()
    pdf_path = Path("data/raw/Bid1/JA-207652 Student and Staff Computing Devices FINAL.pdf")
    pages = parser.parse_pdf(pdf_path)
    assert len(pages) == 62, "Bid1 main PDF must contain 62 physical pages"
    assert pages[0].page_number == 1
    assert pages[61].page_number == 62
    assert pages[0].doc_type == "rfp"

def test_bid1_low_text_detection_pages_55_59():
    parser = DocumentParser()
    pdf_path = Path("data/raw/Bid1/JA-207652 Student and Staff Computing Devices FINAL.pdf")
    pages = parser.parse_pdf(pdf_path)
    low_text_nums = [p.page_number for p in pages if p.is_low_text]
    for p in [55, 56, 57, 58, 59]:
        assert p in low_text_nums, f"Physical page {p} must be detected as low-text / drawing page"

def test_addendum_classification():
    parser = DocumentParser()
    add2_path = Path("data/raw/Bid1/Addendum 2 RFP JA-207652 Student and Staff Computing Devices.pdf")
    pages = parser.parse_pdf(add2_path)
    assert len(pages) == 1
    assert pages[0].doc_type == "addendum"
    assert pages[0].addendum_number == 2

def test_html_parsing_and_sections():
    parser = DocumentParser()
    html_path = Path("data/raw/Bid1/Student and Staff Computing Devices __SOURCING #168884__ - Bid Information - {3} _ BidNet Direct.html")
    pages = parser.parse_html(html_path)
    assert len(pages) > 0
    assert pages[0].page_number is None, "HTML pages must have page_number=None"
    assert pages[0].doc_type == "bid_page"
    assert any("Dates" in (p.section or "") for p in pages)

def test_empty_and_corrupt_pdf_handling(tmp_path):
    parser = DocumentParser()
    empty_pdf = tmp_path / "empty.pdf"
    empty_pdf.write_bytes(b"")

    corrupt_pdf = tmp_path / "corrupt.pdf"
    corrupt_pdf.write_bytes(b"%PDF-1.4 completely broken content not a real pdf \x00\xff")

    # Ensure empty and corrupt files return [] gracefully without throwing unhandled exceptions
    pages_empty = parser.parse_file(empty_pdf)
    assert pages_empty == []

    pages_corrupt = parser.parse_file(corrupt_pdf)
    assert pages_corrupt == []

def test_configure_tesseract_autodiscovery():
    """Verify that configure_tesseract discovers Tesseract on PATH or in standard Windows install dirs."""
    is_available = DocumentParser.configure_tesseract()
    assert is_available is True, "Tesseract OCR should be auto-discovered when installed"

def test_configure_tesseract_path_fast_path(monkeypatch):
    """When tesseract is already on PATH, autodiscovery should succeed immediately."""
    monkeypatch.setattr("shutil.which", lambda _: "/usr/bin/tesseract")
    assert DocumentParser.configure_tesseract() is True
