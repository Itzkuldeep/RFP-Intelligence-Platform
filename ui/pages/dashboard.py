"""Dashboard page for RFP Intelligence Platform."""
import streamlit as st
from ui.api_client import RFPClient
from ui.components import render_header, render_connection_banner


def render_dashboard(client: RFPClient):
    render_header(
        title="Procurement Intelligence Dashboard",
        subtitle="Real-time multi-agent analysis, hybrid vector-keyword retrieval, and structured RFP extractions",
        badge="Enterprise v0.1.0",
    )

    # Health & connection check
    health_info = None
    is_connected = False
    try:
        health_info = client.check_health()
        is_connected = True
    except Exception:
        is_connected = False

    render_connection_banner(is_connected, client.base_url)

    # System Status Metrics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(
            label="Backend Status",
            value="Operational" if is_connected else "Disconnected",
            delta="Online" if is_connected else "-Offline",
            delta_color="normal" if is_connected else "inverse",
        )
    with col2:
        primary_model = health_info.get("primary_model", "Unavailable") if health_info else "Unavailable"
        st.metric(label="Primary LLM", value=primary_model)
    with col3:
        fallback_model = health_info.get("fallback_model", "Unavailable") if health_info else "Unavailable"
        st.metric(label="Fallback LLM", value=fallback_model)
    with col4:
        emb_model = health_info.get("embedding_model", "Unavailable") if health_info else "Unavailable"
        st.metric(label="Embedding Model", value=emb_model)

    st.markdown("---")

    # Document Index & Manifest Information
    manifest = client.load_manifest()
    total_docs = len(manifest) if manifest else 0
    total_chunks = sum(item.get("chunk_count", 0) for item in manifest.values()) if manifest else 0

    st.subheader("📑 Targeted Bids Overview")
    col_bid1, col_bid2 = st.columns(2)

    # Check for existing extraction files
    bid1_data = client.load_local_extraction("Bid1")
    bid2_data = client.load_local_extraction("Bid2")

    with col_bid1:
        with st.container(border=True):
            st.markdown("### 📘 Bid1: Student & Staff Computing Devices")
            st.caption("Dallas Independent School District • Solicitation JA-207652")
            if bid1_data:
                val = bid1_data.get("validation", {})
                changes = bid1_data.get("addendum_changes", [])
                st.markdown(
                    f"""
                    - **Due Date:** `{bid1_data['fields'].get('Due Date', {}).get('value', 'N/A')}`
                    - **Submission:** {bid1_data['fields'].get('Bid Submission Type', {}).get('value', 'N/A')}
                    - **Validation:** ✅ `{val.get('passed', 0)} verified` | ⚠️ `{val.get('not_found', 0)} absent`
                    - **Addenda Reconciled:** `{len(changes)} overriding changes`
                    """
                )
            else:
                st.info("Extraction not run yet. Run extraction via the Extraction page.")

            if st.button("Inspect Bid1 Extractions", key="btn_nav_bid1", use_container_width=True):
                st.session_state["nav_page"] = "Extraction"
                st.session_state["selected_bid"] = "Bid1"
                st.rerun()

    with col_bid2:
        with st.container(border=True):
            st.markdown("### 📙 Bid2: Dell Laptops w/ Extended Warranty")
            st.caption("State of Maryland / DoIT • PORFP Solicitation")
            if bid2_data:
                val = bid2_data.get("validation", {})
                changes = bid2_data.get("addendum_changes", [])
                st.markdown(
                    f"""
                    - **Due Date:** `{bid2_data['fields'].get('Due Date', {}).get('value', 'N/A')}`
                    - **Submission:** {bid2_data['fields'].get('Bid Submission Type', {}).get('value', 'N/A')}
                    - **Validation:** ✅ `{val.get('passed', 0)} verified` | ⚠️ `{val.get('not_found', 0)} absent`
                    - **Addenda Reconciled:** `{len(changes)} overriding changes`
                    """
                )
            else:
                st.info("Extraction not run yet. Run extraction via the Extraction page.")

            if st.button("Inspect Bid2 Extractions", key="btn_nav_bid2", use_container_width=True):
                st.session_state["nav_page"] = "Extraction"
                st.session_state["selected_bid"] = "Bid2"
                st.rerun()

    st.markdown("---")

    # Quick Actions & Catalog
    st.subheader("⚡ Quick Intelligence Actions")
    qa_col1, qa_col2, qa_col3 = st.columns(3)
    with qa_col1:
        with st.container(border=True):
            st.markdown("#### 🔍 Hybrid Retrieval")
            st.write("Execute dense semantic and BM25 sparse queries with RRF score fusion.")
            if st.button("Launch Search", use_container_width=True):
                st.session_state["nav_page"] = "Hybrid Search"
                st.rerun()
    with qa_col2:
        with st.container(border=True):
            st.markdown("#### 💬 Bid Assistant")
            st.write("Ask natural-language questions with precise page and quote citations.")
            if st.button("Open Assistant", use_container_width=True):
                st.session_state["nav_page"] = "Ask Assistant"
                st.rerun()
    with qa_col3:
        with st.container(border=True):
            st.markdown("#### ⚖️ Side-by-Side Comparison")
            st.write("Compare Bid1 vs Bid2 across 20 required specifications and legal terms.")
            if st.button("Compare Bids", use_container_width=True):
                st.session_state["nav_page"] = "Bid Comparison"
                st.rerun()

    # Genuine Manifest Document Activity
    if manifest:
        st.markdown("---")
        st.subheader("📁 Indexed Document Catalog")
        st.caption(f"Currently indexing {total_docs} source documents across {total_chunks} chunk segments.")

        catalog_rows = []
        for file_path, item in manifest.items():
            catalog_rows.append({
                "Document Name": item.get("file_name", file_path),
                "Target Bid": item.get("bid_id", "Unknown"),
                "Indexed Chunks": item.get("chunk_count", 0),
                "Hash Digest": item.get("file_hash", "")[:12] + "...",
            })
        st.dataframe(catalog_rows, use_container_width=True, hide_index=True)
