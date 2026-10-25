"""Document parser for PDFs and HTML files with layout preservation and OCR fallback."""
import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple
from bs4 import BeautifulSoup
import fitz  # PyMuPDF

logger = logging.getLogger("rfp_intelligence.ingestion.parser")

@dataclass
class ParsedPage:
    file_name: str
    file_path: str
    file_hash: str
    doc_type: str
    addendum_number: Optional[int]
    page_number: Optional[int]  # 1-indexed for PDF, None for HTML
    printed_page_number: Optional[str]
    section: Optional[str]
    text: str
    is_low_text: bool
    ocr_applied: bool

class DocumentParser:
    """Extracts text and metadata from PDF and HTML documents."""

    def __init__(self):
        self.configure_tesseract()

    @staticmethod
    def configure_tesseract() -> bool:
        """Auto-discover and configure Tesseract executable path if not in system PATH."""
        try:
            import os
            import shutil
            import pytesseract
            from rfp_intelligence.config import settings

            if shutil.which("tesseract"):
                return True

            candidates = [
                getattr(settings, "TESSERACT_PATH", None),
                os.environ.get("TESSERACT_PATH"),
                os.environ.get("TESSERACT_CMD"),
                str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Tesseract-OCR/tesseract.exe"),
                "C:/Program Files/Tesseract-OCR/tesseract.exe",
                "C:/Program Files (x86)/Tesseract-OCR/tesseract.exe",
            ]
            for c in candidates:
                if c and Path(c).is_file():
                    pytesseract.pytesseract.tesseract_cmd = str(c)
                    tess_dir = str(Path(c).parent)
                    if tess_dir not in os.environ.get("PATH", ""):
                        os.environ["PATH"] = tess_dir + os.pathsep + os.environ.get("PATH", "")
                    tessdata = Path(c).parent / "tessdata"
                    if tessdata.is_dir() and "TESSDATA_PREFIX" not in os.environ:
                        os.environ["TESSDATA_PREFIX"] = str(tessdata)
                    return True
        except Exception:
            pass
        return False

    def compute_file_hash(self, file_path: Path) -> str:
        h = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(8192):
                h.update(chunk)
        return h.hexdigest()

    def classify_document(self, file_name: str, content_snippet: str = "") -> Tuple[str, Optional[int]]:
        """Classify document type and extract addendum number if applicable."""
        fn_lower = file_name.lower()
        snippet_lower = content_snippet[:1000].lower()
        # Addendum detection ("Addendum 2", "Addendum_No_2", "Addendum No. 2", "Addendum #2")
        addendum_re = r"addendum[\s_-]*(?:no\.?|number|#)?[\s_.#-]*(\d+)"
        addendum_match = re.search(addendum_re, fn_lower)
        if not addendum_match and not (fn_lower.endswith(".html") or fn_lower.endswith(".htm")):
            addendum_match = re.search(addendum_re, snippet_lower)
        if addendum_match:
            return "addendum", int(addendum_match.group(1))

        if "addendum" in fn_lower:
            return "addendum", 1

        # BidNet / Web bid page
        if fn_lower.endswith(".html") or fn_lower.endswith(".htm") or "bid information" in fn_lower or "bidnet" in fn_lower:
            return "bid_page", None

        # Specs
        if "spec" in fn_lower or "specification" in fn_lower or "specifications" in snippet_lower:
            return "specs", None

        # Affidavit
        if "affidavit" in fn_lower or "affidavit" in snippet_lower:
            return "affidavit", None

        # RFP / PORFP
        if "rfp" in fn_lower or "porfp" in fn_lower or "request for proposal" in snippet_lower or "solicitation" in snippet_lower:
            return "rfp", None

        return "other", None

    def clean_text(self, text: str) -> str:
        """Clean noise while preserving critical numbers, punctuation, dates, and tables."""
        if not text:
            return ""
        # Remove null bytes
        text = text.replace("\x00", "")
        # Normalize non-breaking spaces
        text = text.replace("\xa0", " ")
        # Fix broken hyphens across lines (e.g., com-\nputing -> computing)
        text = re.sub(r"(\w+)-\n(\w+)", r"\1\2", text)
        # Normalize excessive newlines (keep at most 2 for paragraph separation)
        text = re.sub(r"\n{3,}", "\n\n", text)
        # Normalize trailing spaces on lines
        lines = [line.strip() for line in text.split("\n")]
        text = "\n".join(line for line in lines if line)
        return text.strip()

    def parse_pdf(self, file_path: Path) -> List[ParsedPage]:
        """Parse PDF page by page using PyMuPDF with low-text detection and OCR fallback."""
        file_name = file_path.name
        if not file_path.exists() or file_path.stat().st_size == 0:
            logger.warning(f"Skipping empty or missing PDF file: {file_name}")
            return []

        try:
            doc = fitz.open(file_path)
        except Exception as e:
            logger.error(f"Failed to open PDF {file_name}: {e}. Skipping corrupt file.")
            return []

        file_hash = self.compute_file_hash(file_path)
        pages: List[ParsedPage] = []

        # Read first page snippet to aid classification
        snippet = ""
        if len(doc) > 0:
            snippet = doc[0].get_text()[:1000]
        doc_type, addendum_num = self.classify_document(file_name, snippet)

        for page_idx in range(len(doc)):
            phys_page = page_idx + 1  # 1-indexed
            page = doc[page_idx]
            raw_text = page.get_text("text") or ""
            cleaned = self.clean_text(raw_text)

            has_images = len(page.get_images()) > 0
            has_drawings = len(page.get_drawings()) > 0
            is_low_text = len(cleaned.strip()) < 60 and (has_images or has_drawings)
            ocr_applied = False

            if is_low_text:
                logger.warning(f"{file_name} physical p.{phys_page}: Low text detected ({len(cleaned)} chars, {len(page.get_images())} images, {len(page.get_drawings())} vector drawings). Attempting OCR fallback...")
                try:
                    self.configure_tesseract()
                    import pytesseract
                    from PIL import Image
                    import io
                    pix = page.get_pixmap(dpi=150)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    ocr_text = pytesseract.image_to_string(img)
                    if ocr_text and len(ocr_text.strip()) > 30:
                        cleaned = self.clean_text(ocr_text)
                        ocr_applied = True
                        logger.info(f"{file_name} physical p.{phys_page}: OCR recovered {len(cleaned)} characters.")
                    else:
                        cleaned = f"[Low-text / Form Page on Physical Page {phys_page}. Minimal OCR output.]\n" + cleaned
                except Exception as e:
                    logger.info(f"{file_name} physical p.{phys_page}: OCR engine unavailable ({e}). Marking as OCR-needed.")
                    cleaned = f"[Low-text / Scanned / Visual Content on Physical Page {phys_page}. Tesseract OCR not in PATH - marked as OCR-needed.]\n" + cleaned

            # Extract printed page number if visible near header/footer
            printed_page = None
            page_num_match = re.search(r"(?:Page|PAGE)\s*(\d+)(?:\s*of\s*\d+)?", raw_text[-300:] if len(raw_text) > 300 else raw_text)
            if page_num_match:
                printed_page = page_num_match.group(1)

            pages.append(
                ParsedPage(
                    file_name=file_name,
                    file_path=str(file_path),
                    file_hash=file_hash,
                    doc_type=doc_type,
                    addendum_number=addendum_num,
                    page_number=phys_page,
                    printed_page_number=printed_page,
                    section=None,
                    text=cleaned,
                    is_low_text=is_low_text,
                    ocr_applied=ocr_applied,
                )
            )

        doc.close()
        return pages

    def parse_html(self, file_path: Path) -> List[ParsedPage]:
        """Parse HTML file, removing scripts/styles, retaining sections and key-value tables."""
        file_name = file_path.name
        file_hash = self.compute_file_hash(file_path)

        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            html_content = f.read()

        soup = BeautifulSoup(html_content, "html.parser")
        # Remove noisy elements
        for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
            tag.decompose()

        doc_type, addendum_num = self.classify_document(file_name, soup.get_text()[:1000])

        # Extract structured content by major sections or tables
        sections_found: List[Tuple[str, str]] = []

        # Check for headings or panels
        headings = soup.find_all(["h1", "h2", "h3", "h4", "legend", "th"])
        if headings:
            # Group content by sections
            for h in headings:
                section_title = h.get_text(strip=True)
                if not section_title:
                    continue
                # Collect subsequent sibling elements until next heading
                content_parts = []
                for sib in h.find_next_siblings():
                    if sib.name in ["h1", "h2", "h3", "h4"]:
                        break
                    txt = sib.get_text(separator=" ", strip=True)
                    if txt:
                        content_parts.append(txt)
                if content_parts:
                    sections_found.append((section_title, "\n".join(content_parts)))

        # Fallback to general text if no distinct sections
        if not sections_found:
            body_text = soup.get_text(separator="\n", strip=True)
            cleaned = self.clean_text(body_text)
            return [
                ParsedPage(
                    file_name=file_name,
                    file_path=str(file_path),
                    file_hash=file_hash,
                    doc_type=doc_type,
                    addendum_number=addendum_num,
                    page_number=None,
                    printed_page_number=None,
                    section="Main Content",
                    text=cleaned,
                    is_low_text=False,
                    ocr_applied=False,
                )
            ]

        pages: List[ParsedPage] = []
        for sec_title, sec_text in sections_found:
            cleaned = self.clean_text(sec_text)
            if cleaned:
                pages.append(
                    ParsedPage(
                        file_name=file_name,
                        file_path=str(file_path),
                        file_hash=file_hash,
                        doc_type=doc_type,
                        addendum_number=addendum_num,
                        page_number=None,
                        printed_page_number=None,
                        section=sec_title,
                        text=f"### Section: {sec_title}\n{cleaned}",
                        is_low_text=False,
                        ocr_applied=False,
                    )
                )

        return pages

    def parse_file(self, file_path: Path) -> List[ParsedPage]:
        try:
            ext = file_path.suffix.lower()
            if ext == ".pdf":
                return self.parse_pdf(file_path)
            elif ext in [".html", ".htm"]:
                return self.parse_html(file_path)
            else:
                logger.warning(f"Unsupported file extension {ext} for {file_path}. Skipping.")
                return []
        except Exception as e:
            logger.error(f"Failed parsing file {file_path}: {e}")
            return []
