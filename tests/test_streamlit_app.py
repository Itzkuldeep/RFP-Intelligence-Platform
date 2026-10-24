"""Smoke and integration tests for single-page Streamlit App."""
from pathlib import Path
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).parent.parent / "streamlit_app.py"


def test_single_page_app_loads():
    """Test that single-page streamlit_app.py compiles and renders without unhandled exceptions."""
    at = AppTest.from_file(str(APP_PATH), default_timeout=20.0)
    at.run()
    assert not at.exception, f"Streamlit app raised an unhandled exception: {at.exception}"

    # Verify key sections exist in subheaders
    subheaders = [s.value for s in at.subheader]
    combined_titles = " ".join(subheaders)

    assert "Section A — System Status" in combined_titles
    assert "Section B — Upload Bid Documents" in combined_titles
    assert "Section C — Index Documents" in combined_titles
    assert "Section D — Search Documents" in combined_titles
    assert "Section E — Ask Questions" in combined_titles
    assert "Section F — Extract Bid Information" in combined_titles
    assert "Section G — Compare Bids" in combined_titles
    assert "Section H — Go/No-Go Procurement Suitability Assessment" in combined_titles
    assert "Section I — Unified Telemetry & Cache Diagnostics" in combined_titles


def test_single_page_interactive_widgets():
    """Verify presence of upload, search input, and chat controls."""
    at = AppTest.from_file(str(APP_PATH), default_timeout=20.0)
    at.run()
    assert not at.exception

    # Upload widget exists
    assert len(at.file_uploader) > 0

    # Search inputs exist
    assert len(at.text_input) >= 2

    # Chat input exists
    assert len(at.chat_input) > 0
