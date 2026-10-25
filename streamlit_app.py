"""Single-Page Streamlit Application for RFP Intelligence Platform."""
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
import streamlit as st
# pyrefly: ignore [missing-import]
from ui.api_client import RFPClient, APIError
# pyrefly: ignore [missing-import]
from ui.components import render_citations_expander, get_confidence_badge

# Page Configuration
st.set_page_config(
    page_title="RFP Intelligence Platform",
    page_icon="📑",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Enterprise CSS
CUSTOM_CSS = """
<style>
    .stApp {
        background-color: #0F172A;
        color: #F8FAFC;
    }
    .section-card {
        background: #1E293B;
        border: 1px solid #334155;
        border-radius: 8px;
        padding: 18px 20px;
        margin-bottom: 20px;
    }
    .section-title {
        font-size: 1.25rem;
        font-weight: 700;
        color: #60A5FA;
        margin-bottom: 8px;
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .badge-match {
        background-color: rgba(34, 197, 94, 0.2);
        color: #4ADE80;
        border: 1px solid #22C55E;
        padding: 2px 8px;
        border-radius: 4px;
        font-weight: 600;
        font-size: 0.8rem;
    }
    .badge-differ {
        background-color: rgba(245, 158, 11, 0.2);
        color: #FBBF24;
        border: 1px solid #F59E0B;
        padding: 2px 8px;
        border-radius: 4px;
        font-weight: 600;
        font-size: 0.8rem;
    }
    .badge-missing {
        background-color: rgba(148, 163, 184, 0.2);
        color: #CBD5E1;
        border: 1px solid #64748B;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.8rem;
    }
    [data-testid="stSidebar"] {
        background-color: #111827;
        border-right: 1px solid #1F2937;
    }
</style>
"""
st.html(CUSTOM_CSS)

SAMPLE_QUESTIONS = [
    "What is the final submission deadline for Bid1 after all addendums?",
    "Which affidavits are required for Bid2?",
    "What are the main technical specifications of the Dell laptops?",
    "What changed in Addendum 2?",
    "Compare the warranty requirements of both bids.",
]

COMPARISON_KEY_FIELDS = [
    "Bid Number",
    "Title",
    "Due Date",
    "Bid Submission Type",
    "Term of Bid",
    "Pre Bid Meeting",
    "Bid Bond Requirement",
    "Delivery Date",
    "Payment Terms",
    "Any Additional Documentation Required",
    "Product",
    "Model_no",
    "Part_no",
    "Product Specification",
    "MFG for Registration",
    "Contract or Cooperative to use",
    "company_name",
    "contact_info",
    "Installation",
    "Bid Summary",
]


def determine_match_status(val1: Optional[str], val2: Optional[str]) -> str:
    s1 = str(val1).strip().lower() if val1 else ""
    s2 = str(val2).strip().lower() if val2 else ""
    is_miss1 = not s1 or s1 in ("null", "none", "not found in documents")
    is_miss2 = not s2 or s2 in ("null", "none", "not found in documents")

    if is_miss1 and is_miss2:
        return "both_missing"
    if is_miss1 or is_miss2:
        return "asymmetric_missing"
    if s1 == s2:
        return "match"
    return "differ"


def main():
    if "api_client" not in st.session_state:
        st.session_state["api_client"] = RFPClient()
    client: RFPClient = st.session_state["api_client"]

    # Session State initializations
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "extraction_results" not in st.session_state:
        st.session_state.extraction_results = {}
    if "search_results" not in st.session_state:
        st.session_state.search_results = None
    if "last_diagnostics" not in st.session_state:
        st.session_state.last_diagnostics = None

    # Check Backend Health
    health_info = None
    is_connected = False
    try:
        health_info = client.check_health()
        is_connected = True
    except Exception as e:
        is_connected = False

    # Dynamic Bid Discovery (Single source of truth)
    all_bids = client.list_available_bids(status="all")
    indexed_bids = client.list_available_bids(status="indexed")
    valid_bids = client.list_available_bids(status="valid")
    # Query-ready bids: strictly indexed bids ready for retrieval/search/Q&A
    query_bids = indexed_bids if indexed_bids else ["Bid1", "Bid2"]
    # Candidate bids for extraction, comparison, and assessment: all valid non-failed bids
    selectable_bids = valid_bids if valid_bids else (all_bids if all_bids else query_bids)

    # Sidebar: Platform Information & Quick Summary
    with st.sidebar:
        st.markdown("### 📑 RFP Intelligence Platform\n*Single-Page Procurement Suite*")
        if is_connected:
            st.success("🟢 **Backend Online**")
        else:
            st.error("🔴 **Backend Disconnected**")

        st.caption(f"**API Endpoint:** `{client.base_url}`")
        st.markdown("---")

        st.markdown("**Workflow Navigation:**")
        st.markdown(
            """
            - [A. System Status](#section-a-system-status)
            - [B. Upload Bid Documents](#section-b-upload-bid-documents)
            - [C. Index Documents](#section-c-index-documents)
            - [D. Search Documents](#section-d-search-documents)
            - [E. Ask Questions](#section-e-ask-questions)
            - [F. Extract Bid Information](#section-f-extract-bid-information)
            - [G. Compare Bids](#section-g-compare-bids)
            - [H. Go/No-Go Suitability](#section-h-go-no-go-suitability)
            - [I. Diagnostics & Telemetry](#section-i-diagnostics-and-telemetry)
            """
        )
        st.markdown("---")
        st.caption("Detailed logs stored at `logs/app.log` and `logs/agents.jsonl`.")

    # Main Hero Title
    st.markdown("# 📑 RFP Intelligence Platform")
    st.caption("Unified single-page system for document upload, hybrid indexing, cited question answering, and structured bid extraction.")
    st.markdown("---")

    # =========================================================================
    # Section A — System Status
    # =========================================================================
    st.markdown("<div id='section-a-system-status'></div>", unsafe_allow_html=True)
    st.subheader("Section A — System Status")

    if not is_connected:
        st.error(
            f"**⚠️ Backend Disconnected**: Could not reach FastAPI service at `{client.base_url}`.\n\n"
            "To start the backend, open a terminal in the project root and run:\n"
            "```powershell\n"
            ".\\.venv\\Scripts\\python.exe main.py serve\n"
            "```\n"
            "*You can still inspect previously extracted outputs on disk.*"
        )
    else:
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Backend Status", "Operational", delta="Online")
        with col2:
            docs_count = health_info.get("indexed_documents_count", 0)
            chunks_count = health_info.get("indexed_chunks_count", 0)
            st.metric("Indexed Documents", f"{docs_count} docs", delta=f"{chunks_count} chunks")
        with col3:
            primary_llm = health_info.get("primary_model", "N/A")
            active_str = "Configured" if health_info.get("primary_active") else "Unconfigured"
            st.metric("Primary LLM", primary_llm, delta=active_str)
        with col4:
            fallback_llm = health_info.get("fallback_model", "N/A")
            fallback_status = "Available" if health_info.get("fallback_active") else "Standby"
            st.metric("Fallback LLM", fallback_llm, delta=fallback_status)

    st.markdown("---")

    # =========================================================================
    # Section B — Upload Bid Documents
    # =========================================================================
    st.markdown("<div id='section-b-upload-bid-documents'></div>", unsafe_allow_html=True)
    st.subheader("Section B — Upload Bid Documents")
    st.caption("Upload raw bid document archives (`Bid1.zip`, `Bid2.zip`, or any unseen bid archive). The server validates safety, extracts files to `data/raw/<BidID>`, and preserves folder structure.")

    with st.container(border=True):
        up_col1, up_col2 = st.columns([2, 1])
        with up_col1:
            uploaded_zips = st.file_uploader(
                "Select one or more ZIP files containing PDF or HTML documents",
                type=["zip"],
                accept_multiple_files=True,
                key="zip_uploader",
            )
        with up_col2:
            override_bid_id = st.text_input(
                "Destination Bid ID (Optional)",
                placeholder="Leave blank to infer from ZIP",
                help="Specify a custom bid ID folder (e.g. Bid1, Bid2, Bid3). If blank, the archive root or file name is used.",
            )
            allow_overwrite = st.checkbox(
                "Allow Overwrite Existing Bid",
                value=False,
                help="If destination directory already contains files, overwrite them.",
            )

        if uploaded_zips:
            st.write(f"**Uploaded archives selected ({len(uploaded_zips)}):**")
            for zf in uploaded_zips:
                st.write(f"• `{zf.name}` ({zf.size / 1024:.1f} KB)")

            if st.button("🚀 Upload and Extract Archives", type="primary", use_container_width=True):
                if not is_connected:
                    st.error("Cannot upload: Backend service is offline. Please start `python main.py serve`.")
                else:
                    for zf in uploaded_zips:
                        with st.spinner(f"Validating and extracting {zf.name}..."):
                            try:
                                content = zf.getvalue()
                                target_id = override_bid_id if len(uploaded_zips) == 1 else None
                                res = client.upload_bid_zip(
                                    file_bytes=content,
                                    filename=zf.name,
                                    bid_id=target_id,
                                    overwrite=allow_overwrite,
                                )
                                st.success(f"✅ Successfully uploaded and extracted `{zf.name}` into `{res.get('destination')}`!")
                                st.info(f"📁 Registered bid: `{res.get('bid_id')}`. **Status: Uploaded (Pending Indexing)**. Please proceed to **Section C (Index Documents)** below to index this bid for Search and Q&A.")
                                with st.expander(f"Extracted files in {res.get('bid_id')} ({res.get('total_files')} files)", expanded=False):
                                    for f in res.get("files_extracted", []):
                                        st.write(f"📄 {f}")
                                if res.get("warnings"):
                                    for w in res["warnings"]:
                                        st.warning(w)
                                st.session_state.last_diagnostics = client.last_operation
                            except APIError as e:
                                st.error(f"❌ Upload failed for {zf.name}: {e.message}")
                                st.session_state.last_diagnostics = client.last_operation
                            except Exception as e:
                                st.error(f"❌ Unexpected upload error: {e}")
                    st.rerun()

    st.markdown("---")

    # =========================================================================
    # Section C — Index Documents
    # =========================================================================
    st.markdown("<div id='section-c-index-documents'></div>", unsafe_allow_html=True)
    st.subheader("Section C — Index Documents")
    st.caption("Incremental indexing: parses PDFs and HTML pages, tracks SHA-256 hashes, generates chunk embeddings, and updates ChromaDB & BM25 indexes.")

    with st.container(border=True):
        idx_col1, idx_col2 = st.columns([3, 1])
        with idx_col1:
            raw_input_dir = st.text_input("Server Raw Documents Directory", value="data/raw")
        with idx_col2:
            st.write("")
            st.write("")
            force_idx = st.checkbox("Force Full Re-Index", value=False, help="Re-chunks and re-embeds all files even if hash matches.")

        if st.button("⚡ Run Document Indexing", use_container_width=True):
            if not is_connected:
                st.error("Cannot index: Backend is offline.")
            else:
                with st.spinner("Indexing documents into ChromaDB and BM25..."):
                    try:
                        res = client.index(input_dir=raw_input_dir, force=force_idx)
                        st.success(f"✅ Indexing complete! Indexed {res.get('chunks_indexed', 0)} chunks across bids: {res.get('bids_discovered', [])}")
                        if res.get("per_bid_indexed"):
                            st.json(res["per_bid_indexed"])
                        st.session_state.last_diagnostics = client.last_operation
                        st.rerun()
                    except APIError as e:
                        st.error(f"❌ Indexing Error: {e.message}")
                        st.session_state.last_diagnostics = client.last_operation
                    except Exception as e:
                        st.error(f"❌ Indexing Failed: {e}")

        # Authoritative Bids Lifecycle Status Overview
        try:
            bids_payload = client.get_bids()
            reg_bids = bids_payload.get("bids", [])
            if reg_bids:
                with st.expander(f"📋 Registered Bids & Ingestion Lifecycle ({len(reg_bids)} tracked bids)", expanded=True):
                    reg_rows = []
                    for b in reg_bids:
                        st_val = b.get("status", "uploaded")
                        badge = "🟢 Extracted" if st_val == "extracted" else ("🟡 Indexed" if st_val == "indexed" else ("⚪ Uploaded (Not Indexed)" if st_val == "uploaded" else "🔴 Failed"))
                        reg_rows.append({
                            "Bid Identifier": b.get("bid_id"),
                            "Lifecycle Status": badge,
                            "Tracked Files": b.get("document_count", 0),
                            "Indexed Chunks": b.get("chunk_count", 0),
                            "Ready for Search & Q&A": "✅ Yes" if b.get("is_ready_for_query") else "❌ No (Requires Indexing)",
                        })
                    st.dataframe(reg_rows, use_container_width=True, hide_index=True)
        except Exception:
            pass

        # Manifest display
        manifest = client.load_manifest()
        if manifest:
            with st.expander(f"📊 Indexed Document Manifest ({len(manifest)} tracked files)", expanded=False):
                rows = []
                for p_str, item in manifest.items():
                    rows.append({
                        "Document": item.get("file_name", Path(p_str).name),
                        "Bid": item.get("bid_id", "N/A"),
                        "Chunks": item.get("chunk_count", 0),
                        "SHA-256": item.get("file_hash", "")[:12] + "...",
                    })
                st.dataframe(rows, use_container_width=True, hide_index=True)

    st.markdown("---")

    # =========================================================================
    # Section D — Search Documents
    # =========================================================================
    st.markdown("<div id='section-d-search-documents'></div>", unsafe_allow_html=True)
    st.subheader("Section D — Search Documents")
    st.caption("Hybrid search fusing dense vector similarity (SentenceTransformers) and lexical BM25 ranking via Reciprocal Rank Fusion.")

    with st.container(border=True):
        s_query = st.text_input("Search Query", placeholder="e.g., July 9 submission deadline, Dell Latitude 5550, or bid bond guaranty", key="search_query_input")

        sc1, sc2, sc3, sc4 = st.columns(4)
        with sc1:
            s_bid = st.selectbox("Target Bid", options=["All"] + query_bids, key="search_bid_scope")
        with sc2:
            s_doctype = st.selectbox("Document Type", options=["All", "rfp", "addendum", "specs", "bid_page", "affidavit"], key="search_doc_type")
        with sc3:
            s_topk = st.slider("Top Results", min_value=1, max_value=20, value=5, key="search_topk")
        with sc4:
            s_mode = st.selectbox("Mode", options=["hybrid", "vector", "keyword"], key="search_mode")

        if st.button("🔍 Execute Search", type="primary", use_container_width=True):
            if not s_query.strip():
                st.warning("Please enter a query string.")
            elif not is_connected:
                st.error("Cannot search: Backend service is offline.")
            else:
                with st.spinner("Retrieving and ranking passages..."):
                    try:
                        results = client.search(
                            query=s_query.strip(),
                            bid_id=s_bid,
                            doc_type=s_doctype,
                            top_k=s_topk,
                            mode=s_mode,
                        )
                        st.session_state.search_results = results
                        st.session_state.last_diagnostics = client.last_operation
                    except APIError as e:
                        st.error(f"Search Error: {e.message}")
                        st.session_state.last_diagnostics = client.last_operation

        if st.session_state.search_results is not None:
            res_list = st.session_state.search_results
            if not res_list:
                st.info("No matching document passages found.")
            else:
                st.markdown(f"**Found {len(res_list)} ranked passages:**")
                for item in res_list:
                    page_str = f"Page {item['page_number']}" if item.get("page_number") and item["page_number"] > 0 else f"Section: {item.get('section', 'General')}"
                    with st.container(border=True):
                        st.markdown(f"**Rank {item['rank']}** &nbsp;•&nbsp; `{item['file_name']}` &nbsp;•&nbsp; `{page_str}` &nbsp;•&nbsp; Score: `{item['score']:.4f}`")
                        st.markdown(f"> *{item['chunk_text']}*")

    st.markdown("---")

    # =========================================================================
    # Section E — Ask Questions
    # =========================================================================
    st.markdown("<div id='section-e-ask-questions'></div>", unsafe_allow_html=True)
    st.subheader("Section E — Ask Questions")
    st.caption("Ask questions with verifiable citations. Synthesized strictly from retrieved passages with physical page numbers and verbatim quotes.")

    with st.container(border=True):
        qa_c1, qa_c2 = st.columns([3, 1])
        with qa_c1:
            qa_bid = st.selectbox("Target Bid Scope", options=["All"] + query_bids, key="qa_bid_target")
        with qa_c2:
            st.write("")
            st.write("")
            if st.button("🗑️ Clear Chat", use_container_width=True):
                st.session_state.messages = []
                st.rerun()

        # Quick sample prompt buttons
        st.markdown("**Sample Questions:**")
        cols = st.columns(len(SAMPLE_QUESTIONS))
        selected_sample = None
        for i, q_text in enumerate(SAMPLE_QUESTIONS):
            with cols[i]:
                btn_label = q_text.split("?")[0][:25] + "..."
                if st.button(btn_label, key=f"btn_sq_{i}", help=q_text, use_container_width=True):
                    selected_sample = q_text

        # Render conversation history
        for msg in st.session_state.messages:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg.get("sources"):
                    render_citations_expander(msg["sources"], title="Supporting Document Citations")
                elif msg["role"] == "assistant":
                    st.caption("⚠️ *No supporting citations were found for this answer.*")
                if msg.get("metadata"):
                    m = msg["metadata"]
                    timings = m.get("timings") or {}
                    total_time = m.get("execution_time_ms") or timings.get("total_ms") or 0.0
                    prov = m.get("provider_used") or "LLM"
                    fb = " (Fallback)" if m.get("fallback_triggered") else ""
                    cached_tag = " • ⚡ [Cached Response]" if m.get("cached") else ""
                    st.caption(f"⚡ Provider: `{prov}{fb}`{cached_tag} • Latency: `{total_time:.1f}ms` (Retrieval: `{timings.get('retrieval_ms', 0):.0f}ms`, LLM: `{timings.get('llm_ms', 0):.0f}ms`)")

        user_input = st.chat_input("Ask a question about submission deadlines, warranties, affidavits, or specs...", key="qa_chat_input")
        prompt_to_send = selected_sample or user_input

        if prompt_to_send:
            if not is_connected:
                st.error("Cannot query assistant: Backend is offline.")
            else:
                st.session_state.messages.append({"role": "user", "content": prompt_to_send})
                with st.chat_message("user"):
                    st.markdown(prompt_to_send)

                with st.chat_message("assistant"):
                    with st.spinner("Synthesizing evidence-backed answer..."):
                        try:
                            resp = client.ask(question=prompt_to_send, bid_id=qa_bid)
                            answer_text = resp.get("answer", "No answer generated.")
                            sources = resp.get("sources", [])
                            metadata = {
                                "execution_time_ms": resp.get("execution_time_ms"),
                                "provider_used": resp.get("provider_used"),
                                "fallback_triggered": resp.get("fallback_triggered"),
                                "timings": resp.get("timings"),
                                "run_id": resp.get("run_id"),
                                "cached": resp.get("cached", False),
                                "cache_hit_type": resp.get("cache_hit_type"),
                            }

                            st.markdown(answer_text)
                            if sources:
                                render_citations_expander(sources, title="Supporting Document Citations")
                            else:
                                st.caption("⚠️ *No supporting citations were found for this answer.*")

                            timings = metadata.get("timings") or {}
                            total_time = metadata.get("execution_time_ms") or 0.0
                            prov = metadata.get("provider_used") or "LLM"
                            cached_badge = " • ⚡ [Cached Response - 0 LLM Calls]" if metadata.get("cached") else ""
                            st.caption(f"⚡ Provider: `{prov}`{cached_badge} • Latency: `{total_time:.1f}ms`")

                            st.session_state.messages.append({
                                "role": "assistant",
                                "content": answer_text,
                                "sources": sources,
                                "metadata": metadata,
                            })
                            st.session_state.last_diagnostics = client.last_operation
                        except APIError as e:
                            st.error(f"Q&A Error: {e.message}")
                            st.session_state.last_diagnostics = client.last_operation

    st.markdown("---")

    # =========================================================================
    # Section F — Extract Bid Information
    # =========================================================================
    st.markdown("<div id='section-f-extract-bid-information'></div>", unsafe_allow_html=True)
    st.subheader("Section F — Extract Bid Information")
    st.caption("Multi-agent LangGraph extraction of 20 procurement fields, addendum reconciliation, and citation validation.")

    with st.container(border=True):
        ext_col1, ext_col2 = st.columns([3, 1])
        with ext_col1:
            extract_bid_id = st.selectbox("Select Target Bid for Extraction", options=selectable_bids, key="ext_bid_sel")
            force_extract = st.checkbox("Force re-extraction (bypasses saved cache)", value=False, help="Unchecked: Loads saved extraction from disk in ~5ms. Checked: Re-runs multi-agent extraction with LLM.")
        with ext_col2:
            st.write("")
            st.write("")
            run_extract_btn = st.button("🚀 Extract Bid Fields", type="primary", use_container_width=True)

        # Check local cache first or session state
        existing_data = st.session_state.extraction_results.get(extract_bid_id) or client.load_local_extraction(extract_bid_id)

        if run_extract_btn:
            if not is_connected:
                st.error("Cannot extract: Backend is offline.")
            elif not extract_bid_id:
                st.warning("Please select a target bid.")
            else:
                if extract_bid_id not in indexed_bids:
                    with st.spinner(f"Indexing newly uploaded bid '{extract_bid_id}' before extraction..."):
                        try:
                            client.index(input_dir=f"data/raw/{extract_bid_id}", force=False)
                        except Exception:
                            pass
                spinner_msg = f"Re-extracting fields for {extract_bid_id}..." if force_extract else f"Loading/extracting fields for {extract_bid_id}..."
                with st.spinner(spinner_msg):
                    try:
                        ext_res = client.extract(bid_id=extract_bid_id, save_output=True, force=force_extract)
                        st.session_state.extraction_results[extract_bid_id] = ext_res
                        existing_data = ext_res
                        if ext_res.get("cached"):
                            st.success(f"⚡ Loaded saved extraction for {extract_bid_id} from disk (0 LLM calls, <10ms)!")
                        else:
                            st.success(f"✅ Successfully extracted all 20 fields for {extract_bid_id}!")
                        st.session_state.last_diagnostics = client.last_operation
                    except APIError as e:
                        st.error(f"Extraction Error: {e.message}")
                        st.session_state.last_diagnostics = client.last_operation

        if existing_data:
            fields_data = existing_data.get("fields", {})
            val = existing_data.get("validation", {})
            changes = existing_data.get("addendum_changes", [])

            # Summary badges
            st.markdown(
                f"**Validation Summary:** &nbsp; "
                f"✅ `{val.get('passed', 0)} Verified` &nbsp;•&nbsp; "
                f"⚠️ `{val.get('not_found', 0)} Not Found` &nbsp;•&nbsp; "
                f"❌ `{val.get('failed', 0)} Rule Failures` &nbsp;•&nbsp; "
                f"📝 `{len(changes)} Addendum Overrides`"
            )

            # JSON Download button
            json_str = json.dumps(existing_data, indent=2)
            st.download_button(
                label=f"📥 Download {extract_bid_id} Extraction JSON",
                data=json_str,
                file_name=f"{extract_bid_id}.json",
                mime="application/json",
                use_container_width=True,
            )

            # 20 Fields Table
            table_rows = []
            for f_name, f_val in fields_data.items():
                val_text = f_val.get("value") or "*Not found in documents*"
                conf = f_val.get("confidence", 0.0)
                sources = f_val.get("sources", [])
                source_str = ", ".join([f"{s.get('file', '')} p.{s.get('page', '')}" for s in sources[:2]]) if sources else "None"
                table_rows.append({
                    "Field Name": f_name,
                    "Extracted Value": val_text,
                    "Confidence": get_confidence_badge(conf),
                    "Primary Citation": source_str,
                    "Notes": f_val.get("notes", ""),
                })
            st.dataframe(table_rows, use_container_width=True, hide_index=True)

            if changes:
                with st.expander(f"📝 Reconciled Addendum Changes ({len(changes)} entries)", expanded=False):
                    for c in changes:
                        st.markdown(f"• **{c.get('field_name')}**: Changed from `{c.get('original_value')}` ➡️ `{c.get('new_value')}` via `{c.get('source_file')} p.{c.get('source_page')}` ({c.get('reason')})")

    st.markdown("---")

    # =========================================================================
    # Section G — Compare Bids
    # =========================================================================
    st.markdown("<div id='section-g-compare-bids'></div>", unsafe_allow_html=True)
    st.subheader("Section G — Compare Bids")
    st.caption("Deterministic comparison matrix across bids using actual verified extraction records.")

    with st.container(border=True):
        comp_c1, comp_c2 = st.columns(2)
        with comp_c1:
            idx1 = 0 if len(selectable_bids) > 0 else 0
            comp_bid1 = st.selectbox("First Bid to Compare", options=selectable_bids, index=idx1, key="comp_bid1_sel")
        with comp_c2:
            idx2 = 1 if len(selectable_bids) > 1 else (0 if len(selectable_bids) > 0 else 0)
            comp_bid2 = st.selectbox("Second Bid to Compare", options=selectable_bids, index=idx2, key="comp_bid2_sel")

        bid1_comp = st.session_state.extraction_results.get(comp_bid1) or client.load_local_extraction(comp_bid1)
        bid2_comp = st.session_state.extraction_results.get(comp_bid2) or client.load_local_extraction(comp_bid2)

        if not bid1_comp or not bid2_comp:
            needed = []
            if not bid1_comp:
                needed.append(comp_bid1)
            if not bid2_comp and comp_bid2 != comp_bid1:
                needed.append(comp_bid2)
            st.warning(f"Both '{comp_bid1}' and '{comp_bid2}' must be extracted to display the side-by-side comparison. Missing: {', '.join(needed)}")
            if st.button(f"Run Extractions for {', '.join(needed)}", key="btn_run_comp_extractions"):
                if is_connected:
                    with st.spinner(f"Extracting {', '.join(needed)}..."):
                        try:
                            for b_to_ext in needed:
                                res = client.extract(b_to_ext, save_output=True)
                                st.session_state.extraction_results[b_to_ext] = res
                            st.rerun()
                        except Exception as e:
                            st.error(f"Failed extraction: {e}")
                else:
                    st.error("Backend is offline. Cannot extract.")
        else:
            f1 = bid1_comp.get("fields", {})
            f2 = bid2_comp.get("fields", {})

            matrix_rows = []
            for field in COMPARISON_KEY_FIELDS:
                v1 = f1.get(field, {}).get("value")
                v2 = f2.get(field, {}).get("value")
                status = determine_match_status(v1, v2)

                if status == "match":
                    status_badge = "🟢 Matching"
                elif status == "differ":
                    status_badge = "🟡 Different"
                else:
                    status_badge = "⚪ Unavailable"

                matrix_rows.append({
                    "Requirement Parameter": field,
                    f"{comp_bid1} Value": v1 or "Not found",
                    f"{comp_bid2} Value": v2 or "Not found",
                    "Status": status_badge,
                })

            st.dataframe(matrix_rows, use_container_width=True, hide_index=True)

    st.markdown("---")

    # =========================================================================
    # Section H — Go/No-Go Suitability Assessment
    # =========================================================================
    st.markdown("<div id='section-h-go-no-go-suitability'></div>", unsafe_allow_html=True)
    st.subheader("Section H — Go/No-Go Procurement Suitability Assessment")
    st.caption("Deterministic suitability engine evaluating extracted bid requirements against configured company capabilities.")

    with st.container(border=True):
        gng_col1, gng_col2, gng_col3 = st.columns([2, 3, 2])
        with gng_col1:
            gng_bid = st.selectbox("Select Target Bid for Assessment", options=selectable_bids, key="gng_bid_sel")
        with gng_col2:
            custom_profile = st.text_input("Company Profile YAML Path", value="config/company_profile.yaml", help="Path to company capability profile YAML file.")
        with gng_col3:
            st.write("")
            st.write("")
            run_gng_btn = st.button("⚖️ Evaluate Go / No-Go", type="primary", use_container_width=True)

        # Check if selected bid has extraction datasheet
        existing_gng_extract = client.load_local_extraction(gng_bid)
        if not existing_gng_extract:
            st.info(f"ℹ️ Extraction datasheet for `{gng_bid}` not found. Please extract `{gng_bid}` in Section F or click below.")
            if st.button(f"🚀 Extract {gng_bid} for Suitability Assessment", key=f"btn_extract_for_gng_{gng_bid}"):
                if is_connected:
                    with st.spinner(f"Extracting {gng_bid}..."):
                        try:
                            ext_res = client.extract(gng_bid, save_output=True)
                            st.session_state.extraction_results[gng_bid] = ext_res
                            st.success(f"Extraction complete for {gng_bid}! Click 'Evaluate Go / No-Go' above.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Extraction failed: {e}")

        if run_gng_btn:
            if not is_connected:
                st.error("Backend is offline. Cannot run assessment.")
            else:
                with st.spinner(f"Evaluating Go/No-Go for {gng_bid}..."):
                    try:
                        gng_res = client.evaluate_go_no_go(bid_id=gng_bid, company_profile_path=custom_profile)
                        st.session_state["gng_result"] = gng_res
                        st.session_state["gng_target_bid"] = gng_bid
                    except APIError as e:
                        st.error(f"Go/No-Go Evaluation Error: {e.message}")

        gng_data = st.session_state.get("gng_result")
        if gng_data and st.session_state.get("gng_target_bid") == gng_bid:
            rec = gng_data.get("recommendation", "REVIEW REQUIRED")
            summary = gng_data.get("summary", "")
            crit = gng_data.get("criteria", [])
            unmet = [
                f"{c.get('criterion') or c.get('requirement')}: {c.get('explanation')}"
                for c in crit
                if (c.get("status") or c.get("evaluation_status")) == "UNMET" and c.get("is_mandatory", True)
            ]
            missing = [
                f"{c.get('criterion') or c.get('requirement')}: {c.get('explanation')}"
                for c in crit
                if (c.get("status") or c.get("evaluation_status")) == "UNKNOWN" and c.get("is_mandatory", True)
            ]

            # Recommendation Banner
            if rec == "GO":
                st.success(f"### 🟢 RECOMMENDATION: GO\n{summary}")
            elif rec == "NO-GO":
                st.error(f"### 🔴 RECOMMENDATION: NO-GO\n{summary}")
            else:
                st.warning(f"### 🟡 RECOMMENDATION: REVIEW REQUIRED\n{summary}")

            # Counts
            passed_c = sum(1 for c in crit if (c.get("status") or c.get("evaluation_status")) == "MET")
            unmet_c = sum(1 for c in crit if (c.get("status") or c.get("evaluation_status")) == "UNMET")
            unknown_c = sum(1 for c in crit if (c.get("status") or c.get("evaluation_status")) == "UNKNOWN")
            st.markdown(
                f"**Criteria Breakdown:** &nbsp; "
                f"✅ `{passed_c} Met` &nbsp;•&nbsp; "
                f"❌ `{unmet_c} Unmet` &nbsp;•&nbsp; "
                f"❓ `{unknown_c} Unknown/Missing Info` &nbsp;•&nbsp; "
                f"📋 `{len(crit)} Evaluated Criteria`"
            )

            if unmet:
                with st.expander("❌ Disqualifying Unmet Requirements", expanded=True):
                    for u in unmet:
                        st.markdown(f"• **{u}**")

            if missing:
                with st.expander("🔍 Missing Facts & Evidence Needed for Review", expanded=True):
                    for m in missing:
                        st.markdown(f"• {m}")

            # Criteria Table
            crit_rows = []
            for c in crit:
                stat = c.get("status") or c.get("evaluation_status")
                stat_badge = "🟢 MET" if stat == "MET" else ("🔴 UNMET" if stat == "UNMET" else "🟡 UNKNOWN")
                crit_rows.append({
                    "Requirement": c.get("criterion") or c.get("requirement"),
                    "Bid Value": str(c.get("extracted_bid_value") or "Not found")[:40],
                    "Company Capability": str(c.get("company_capability_value") or "None")[:40],
                    "Status": stat_badge,
                    "Mandatory": "Yes" if c.get("is_mandatory") else "No",
                    "Risk": c.get("risk_severity", "LOW"),
                    "Citation": c.get("citation") or c.get("evidence_citation") or "None",
                    "Explanation": c.get("explanation", ""),
                })
            st.dataframe(crit_rows, use_container_width=True, hide_index=True)

    st.markdown("---")

    # =========================================================================
    # Section I — Diagnostics, Unified Telemetry & Cache Management
    # =========================================================================
    st.markdown("<div id='section-i-diagnostics-and-telemetry'></div>", unsafe_allow_html=True)
    st.subheader("Section I — Unified Telemetry & Cache Diagnostics")
    st.caption("Real-time execution telemetry, verified Gemini API cost tracking, and semantic QA cache controls.")

    with st.container(border=True):
        col_tel_hdr1, col_tel_hdr2 = st.columns([3, 1])
        with col_tel_hdr1:
            st.markdown("##### ⚡ Semantic QA Cache Control")
            st.caption("Normalized query and cosine similarity caching (threshold 0.88) with strict bid isolation.")
        with col_tel_hdr2:
            if st.button("🧹 Clear Semantic Cache", use_container_width=True):
                if is_connected:
                    try:
                        res = client.clear_cache()
                        st.success(f"Cache cleared: {res.get('cleared_count', 0)} entries removed.")
                    except APIError as e:
                        st.error(f"Error clearing cache: {e.message}")
                else:
                    st.error("Backend offline.")

        st.markdown("---")
        st.markdown("##### 📊 Recent Execution Telemetry Runs (`data/telemetry.db`)")

        if is_connected:
            try:
                records = client.get_telemetry_latest(limit=10)
                if records:
                    tel_table = []
                    for r in records:
                        c_hit = "🟢 Hit" if r.get("cache_hit") else "⚪ Miss"
                        cost_val = r.get("estimated_cost_usd")
                        cost_str = f"${cost_val:.6f}" if cost_val is not None else "N/A"
                        tel_table.append({
                            "Run ID": r.get("run_id", "")[:12] + "...",
                            "Operation": r.get("operation_type"),
                            "Bid": r.get("bid_scope") or "All",
                            "Total Latency": f"{r.get('total_latency_ms', 0):.1f} ms",
                            "Retrieval": f"{r.get('retrieval_latency_ms', 0):.1f} ms",
                            "Cache": c_hit,
                            "Gemini Calls": r.get("llm_call_count", 0),
                            "Tokens (In/Out)": f"{r.get('input_tokens', 0)} / {r.get('output_tokens', 0)}",
                            "Est. Cost": cost_str,
                            "Status": r.get("final_status"),
                        })
                    st.dataframe(tel_table, use_container_width=True, hide_index=True)

                    # Export Telemetry
                    st.markdown("###### Export Telemetry Records")
                    exp_col1, exp_col2 = st.columns(2)
                    with exp_col1:
                        try:
                            csv_data = client.export_telemetry("csv")
                            st.download_button(
                                "📥 Download Telemetry CSV",
                                data=csv_data,
                                file_name="telemetry_runs.csv",
                                mime="text/csv",
                                use_container_width=True,
                            )
                        except Exception:
                            st.caption("CSV export unavailable")
                    with exp_col2:
                        try:
                            json_data = client.export_telemetry("json")
                            st.download_button(
                                "📥 Download Telemetry JSON",
                                data=json_data,
                                file_name="telemetry_runs.json",
                                mime="application/json",
                                use_container_width=True,
                            )
                        except Exception:
                            st.caption("JSON export unavailable")
                else:
                    st.info("No telemetry records logged yet. Run Q&A or Extraction to record execution metrics.")
            except Exception as e:
                st.caption(f"Could not load telemetry records: {e}")

        # Diagnostics expander
        with st.expander("🛠️ View Last Operation Diagnostics", expanded=False):
            diag = st.session_state.last_diagnostics or client.last_operation
            c_diag1, c_diag2, c_diag3 = st.columns(3)
            with c_diag1:
                st.markdown(f"**Last Action:** `{diag.get('name', 'None')}`")
                st.markdown(f"**Status:** `{diag.get('status', 'idle')}`")
            with c_diag2:
                st.markdown(f"**Operation Duration:** `{diag.get('duration_ms', 0.0):.1f} ms`")
                st.markdown(f"**Correlation ID:** `{diag.get('correlation_id') or 'N/A'}`")
            with c_diag3:
                st.markdown(f"**Provider Used:** `{diag.get('provider_used') or 'N/A'}`")
                st.markdown(f"**Fallback Triggered:** `{'Yes' if diag.get('fallback_triggered') else 'No'}`")

            if diag.get("error"):
                st.error(f"Last Error Detail: {diag['error']}")

            st.markdown("---")
            st.markdown(
                f"**Log File Locations:**\n"
                f"- Application & Server Log: `{os.path.abspath('logs/app.log')}`\n"
                f"- Agent Execution Traces: `{os.path.abspath('logs/agents.jsonl')}`\n"
                f"- Persistent Telemetry DB: `{os.path.abspath('data/telemetry.db')}`\n"
            )


if __name__ == "__main__":
    main()
