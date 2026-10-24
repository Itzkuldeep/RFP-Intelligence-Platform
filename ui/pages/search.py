"""Hybrid Search page for RFP Intelligence Platform."""
import streamlit as st
from ui.api_client import RFPClient, APIError
from ui.components import render_header, render_connection_banner


def render_search(client: RFPClient):
    render_header(
        title="Hybrid Document Retrieval",
        subtitle="Reciprocal Rank Fusion (RRF) combining dense semantic embeddings and BM25 sparse keyword matching",
    )

    is_connected = client.is_connected()
    render_connection_banner(is_connected, client.base_url)

    with st.form("search_form"):
        query = st.text_input(
            "Search Query",
            placeholder="e.g., submission deadline, liquidated damages, warranty, Dell Latitude 5550...",
            help="Enter any keyword or semantic concept to retrieve across RFP documents and addenda.",
        )

        with col1:
            bids_list = client.list_available_bids()
            bid_filter = st.selectbox("Target Bid", options=["All"] + bids_list, index=0)
        with col2:
            doc_type_filter = st.selectbox(
                "Document Type",
                options=["All", "rfp", "addendum", "specs", "bid_page", "affidavit"],
                index=0,
            )
        with col3:
            top_k = st.slider("Result Count (top_k)", min_value=1, max_value=20, value=5)
        with col4:
            mode = st.selectbox("Retrieval Mode", options=["hybrid", "vector", "keyword"], index=0)

        submitted = st.form_submit_button("Search Solicitations", type="primary", use_container_width=True)

    if submitted:
        if not query.strip():
            st.warning("Please enter a query string before searching.")
            return

        if not is_connected:
            st.error("Cannot perform search while backend is disconnected. Please start the backend.")
            return

        with st.spinner("Executing hybrid retrieval with RRF ranking..."):
            try:
                results = client.search(
                    query=query.strip(),
                    bid_id=bid_filter if bid_filter != "All" else None,
                    doc_type=doc_type_filter if doc_type_filter != "All" else None,
                    top_k=top_k,
                    mode=mode,
                )
                st.session_state["last_search_results"] = results
                st.session_state["last_search_query"] = query
            except APIError as e:
                st.error(f"Search failed: {e.message}")
                return
            except Exception as e:
                st.error(f"Unexpected search error: {e}")
                return

    # Render previous or new search results
    results = st.session_state.get("last_search_results")
    last_query = st.session_state.get("last_search_query")

    if results is not None:
        st.markdown(f"### Results for *'{last_query}'* ({len(results)} matches)")

        if not results:
            st.info("No matching documents found. Try adjusting keywords, selecting 'All' bids, or using 'hybrid' mode.")
            return

        for r in results:
            rank = r.get("rank", 0)
            score = r.get("score", 0.0)
            file_name = r.get("file_name", "Unknown File")
            page_num = r.get("page_number")
            section = r.get("section")
            doc_type = r.get("doc_type", "unknown")
            bid_id = r.get("bid_id", "Unknown")
            chunk_text = r.get("chunk_text", "").strip()

            location_tag = f"Page {page_num}" if page_num is not None else f"Section: {section or 'HTML'}"

            with st.container(border=True):
                top_cols = st.columns([1, 6, 2, 2])
                with top_cols[0]:
                    st.markdown(f"**#{rank}**")
                with top_cols[1]:
                    st.markdown(f"**{file_name}**")
                with top_cols[2]:
                    st.caption(f"🎯 Score: `{score:.4f}`")
                with top_cols[3]:
                    st.caption(f"🏷️ `{bid_id}` • `{doc_type}`")

                st.caption(f"📍 Location: {location_tag}")

                # Display preview with expander for long passages
                if len(chunk_text) > 300:
                    st.write(chunk_text[:300] + "...")
                    with st.expander("Show full passage text"):
                        st.markdown(f"```text\n{chunk_text}\n```")
                else:
                    st.markdown(f"```text\n{chunk_text}\n```")
