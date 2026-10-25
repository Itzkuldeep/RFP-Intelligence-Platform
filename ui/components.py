"""Reusable UI components for RFP Intelligence Platform Streamlit interface."""
from typing import Any, Dict, List, Optional
import streamlit as st


def render_header(title: str, subtitle: str, badge: Optional[str] = None):
    """Render clean, robust page title and subtitle using native Streamlit elements."""
    badge_suffix = f" &nbsp; `{badge}`" if badge else ""
    st.markdown(f"## {title}{badge_suffix}")
    st.caption(subtitle)
    st.markdown("---")


def render_connection_banner(is_connected: bool, base_url: str = "http://127.0.0.1:8000"):
    """Show live status banner for backend connectivity."""
    if not is_connected:
        st.error(
            f"**⚠️ Backend Disconnected**: Cannot reach FastAPI service at `{base_url}`.\n\n"
            "To launch the backend, open a terminal and run:\n"
            "```powershell\n"
            "python main.py serve\n"
            "```\n"
            "*You can still inspect locally cached extractions.*"
        )


def get_confidence_badge(confidence: float) -> str:
    """Format confidence score into clean text badge."""
    pct = int(confidence * 100)
    if confidence >= 0.85:
        return f"🟢 {pct}% (High)"
    elif confidence >= 0.50:
        return f"🟡 {pct}% (Moderate)"
    else:
        return f"🔴 {pct}% (Low)"


def render_citations_expander(sources: List[Dict[str, Any]], title: str = "View Supporting Citations"):
    """Render cited sources inside a clean native expander."""
    if not sources:
        st.caption("No explicit citations returned.")
        return

    with st.expander(f"📚 {title} ({len(sources)})", expanded=False):
        for idx, src in enumerate(sources, 1):
            file_name = src.get("file", "Unknown document")
            page = src.get("page")
            page_text = f"Page {page}" if page is not None else "HTML Section"
            quote = src.get("quote", "")

            with st.container(border=True):
                st.markdown(f"**[{idx}] {file_name}** &nbsp;•&nbsp; `{page_text}`")
                st.markdown(f"> *\"{quote}\"*")
