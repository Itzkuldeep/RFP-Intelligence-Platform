"""Indexing and System Status diagnostics page."""
import streamlit as st
from ui.api_client import RFPClient, APIError
from ui.components import render_header, render_connection_banner


def render_settings(client: RFPClient):
    render_header(
        title="Indexing & System Diagnostics",
        subtitle="Manage incremental document ingestion, monitor pipeline health, and review vector/lexical index states",
    )

    is_connected = client.is_connected()
    render_connection_banner(is_connected, client.base_url)

    # Health & Provider Details
    health_info = None
    if is_connected:
        try:
            health_info = client.check_health()
        except Exception:
            health_info = None

    st.subheader("🛡️ System & LLM Configuration")
    with st.container(border=True):
        if health_info:
            c1, c2, c3 = st.columns(3)
            with c1:
                st.markdown(f"**Service:** `{health_info.get('service', 'rfp-intelligence-platform')}`")
                st.markdown(f"**Version:** `{health_info.get('version', '0.1.0')}`")
                st.markdown(f"**LLM Configured:** `{'Yes' if health_info.get('llm_configured') else 'No'}`")
            with c2:
                st.markdown(f"**Primary LLM Model:** `{health_info.get('primary_model', 'N/A')}`")
                st.markdown(f"**Fallback Model:** `{health_info.get('fallback_model', 'N/A')}`")
            with c3:
                st.markdown(f"**Embedding Model:** `{health_info.get('embedding_model', 'N/A')}`")
                st.markdown(f"**API Base URL:** `{client.base_url}`")
        else:
            st.error("Unable to query `/health` endpoint. Backend is offline.")

    st.markdown("---")

    # Incremental Ingestion Trigger
    st.subheader("🔄 Ingestion & Indexing Pipeline")
    st.caption("Documents are processed server-side via PyMuPDF (PDF) and BeautifulSoup (HTML), hashed with SHA-256 for change detection.")

    with st.form("index_form"):
        input_dir = st.text_input(
            "Source Directory Path (Server-side)",
            value="data/raw",
            help="Directory on the server containing bid folders (e.g. data/raw/Bid1, data/raw/Bid2)",
        )
        force_reindex = st.checkbox(
            "Force Full Re-Indexing",
            value=False,
            help="Bypasses SHA-256 content hash check and re-extracts/re-embeds all documents.",
        )
        submit_index = st.form_submit_button("Start Document Ingestion", type="primary", use_container_width=True)

    if submit_index:
        if not is_connected:
            st.error("Cannot index documents while backend is offline. Please launch `python main.py serve`.")
        else:
            with st.spinner("Processing documents, generating chunks, and updating Chroma & BM25 indices..."):
                try:
                    res = client.index(input_dir=input_dir.strip(), force=force_reindex)
                    st.success(f"Indexing completed successfully!")
                    st.json(res)
                except APIError as e:
                    st.error(f"Indexing Error: {e.message}")
                except Exception as e:
                    st.error(f"Failed to trigger indexing: {e}")

    st.markdown("---")

    # Local Index Manifest State
    manifest = client.load_manifest()
    st.subheader("📊 Document Hash Manifest")
    if manifest:
        total_docs = len(manifest)
        total_chunks = sum(item.get("chunk_count", 0) for item in manifest.values())
        st.caption(f"Manifest `data/index/manifest.json`: {total_docs} tracked documents, {total_chunks} chunk segments.")

        records = []
        for path_str, item in manifest.items():
            records.append({
                "Document File": item.get("file_name", path_str),
                "Bid": item.get("bid_id", "N/A"),
                "Chunks": item.get("chunk_count", 0),
                "SHA-256 Hash": item.get("file_hash", "")[:16] + "...",
            })
        st.dataframe(records, use_container_width=True, hide_index=True)
    else:
        st.info("No index manifest found on disk (`data/index/manifest.json`). Run ingestion to generate.")
