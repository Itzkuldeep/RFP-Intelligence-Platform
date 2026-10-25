"""Bid Extraction and Validation page."""
import json
import streamlit as st
from ui.api_client import RFPClient, APIError
from ui.components import render_header, render_connection_banner, get_confidence_badge, render_citations_expander


def render_extraction(client: RFPClient):
    render_header(
        title="Structured Extraction & Validation",
        subtitle="Multi-agent extraction across 20 required procurement parameters with addendum override reconciliation",
    )

    is_connected = client.is_connected()
    render_connection_banner(is_connected, client.base_url)

    # Pre-select bid if coming from dashboard
    default_idx = 0
    if st.session_state.get("selected_bid") == "Bid2":
        default_idx = 1

    col_select, col_source = st.columns([2, 3])
    options = client.list_available_bids(status="valid") or client.list_available_bids(status="all") or ["Bid1", "Bid2"]
    chosen_idx = default_idx if default_idx < len(options) else 0
    with col_select:
        bid_id = st.selectbox("Select Target Bid", options=options, index=chosen_idx)
    with col_source:
        st.write("")
        st.caption("You can inspect the locally generated JSON record instantly, or trigger a full live extraction via the backend.")

    # Action buttons
    btn_col1, btn_col2 = st.columns(2)
    with btn_col1:
        run_live = st.button("🚀 Run Live Extraction via API (/extract)", type="primary", use_container_width=True)
    with btn_col2:
        load_cached = st.button("📂 Load Saved JSON (Instant)", use_container_width=True)

    session_key = f"extraction_data_{bid_id}"

    if run_live:
        if not is_connected:
            st.error("Backend is offline. Cannot execute live `/extract`. Loading saved local record if available...")
            local_rec = client.load_local_extraction(bid_id)
            if local_rec:
                st.session_state[session_key] = local_rec
        else:
            with st.spinner(f"Running multi-agent extraction workflow for {bid_id}... This may take 30-90 seconds."):
                try:
                    result = client.extract(bid_id=bid_id, save_output=True)
                    st.session_state[session_key] = result
                    st.success(f"Successfully extracted {bid_id} via API!")
                except APIError as e:
                    st.error(f"Live extraction failed: {e.message}")
                except Exception as e:
                    st.error(f"Failed to complete extraction: {e}")

    if load_cached or session_key not in st.session_state:
        local_rec = client.load_local_extraction(bid_id)
        if local_rec:
            st.session_state[session_key] = local_rec

    data = st.session_state.get(session_key)

    if not data:
        st.info(f"No extraction record currently loaded for {bid_id}. Click 'Run Live Extraction' or ensure `outputs/{bid_id}.json` exists.")
        return

    # Validation Summary Cards
    val = data.get("validation", {})
    passed = val.get("passed", 0)
    failed = val.get("failed", 0)
    not_found = val.get("not_found", 0)
    addendum_changes = data.get("addendum_changes", [])

    st.markdown("### 📊 Validation & Reconciliation Summary")
    val_c1, val_c2, val_c3, val_c4 = st.columns(4)
    with val_c1:
        st.metric("Total Fields", "20")
    with val_c2:
        st.metric("Verified Valid", f"{passed}", delta="Passed", delta_color="normal")
    with val_c3:
        st.metric("Failed Validation", f"{failed}", delta="-Issues" if failed > 0 else "0", delta_color="inverse" if failed > 0 else "off")
    with val_c4:
        st.metric("Missing / Null", f"{not_found}", delta="Absent", delta_color="off")

    st.markdown("---")

    # Addendum Changes Section
    st.subheader(f"🔄 Addendum Overrides & Reconciliations ({len(addendum_changes)})")
    if addendum_changes:
        st.caption("Chronological overrides extracted from subsequent addenda modifying base solicitation terms.")
        addendum_rows = []
        for chg in addendum_changes:
            page_str = f"Page {chg.get('source_page')}" if chg.get('source_page') is not None else "N/A"
            addendum_rows.append({
                "Parameter": chg.get("field_name"),
                "Original Value": chg.get("original_value") or "Not Specified",
                "Overriding New Value": chg.get("new_value"),
                "Source Addendum": f"{chg.get('source_file')} ({page_str})",
                "Reconciliation Rationale": chg.get("reason"),
            })
        st.dataframe(addendum_rows, use_container_width=True, hide_index=True)
    else:
        st.info("No overriding addendum modifications recorded for this solicitation.")

    st.markdown("---")

    # 20 Structured Fields Table & Details
    st.subheader("📋 20 Required Extraction Fields")

    # Filter/Search inside the fields
    search_field = st.text_input("Filter Fields", placeholder="Search by field name, value, or notes...", key=f"field_search_{bid_id}")

    fields_dict = data.get("fields", {})

    # Build table view
    table_rows = []
    for fname, fval in fields_dict.items():
        val_text = fval.get("value")
        conf = fval.get("confidence", 0.0)
        sources = fval.get("sources", [])
        notes = fval.get("notes", "")

        # Status determination
        if val_text is None or val_text == "null" or "not found" in str(val_text).lower():
            status = "❌ Missing / Null"
        elif conf >= 0.85:
            status = "✅ Verified"
        elif conf >= 0.50:
            status = "⚠️ Moderate Confidence"
        else:
            status = "⚠️ Low Confidence"

        # Citation preview
        if sources:
            src0 = sources[0]
            pg = f"p.{src0.get('page')}" if src0.get('page') is not None else "HTML"
            citation_str = f"{src0.get('file')} ({pg})"
            if len(sources) > 1:
                citation_str += f" +{len(sources)-1} more"
        else:
            citation_str = "None cited"

        # Apply search filter
        match = True
        if search_field:
            q = search_field.lower()
            match = q in fname.lower() or (val_text and q in str(val_text).lower()) or (notes and q in notes.lower())

        if match:
            table_rows.append({
                "Field Name": fname,
                "Extracted Value": val_text if val_text is not None else "null",
                "Status": status,
                "Confidence": f"{int(conf * 100)}%",
                "Primary Citation": citation_str,
                "Notes": notes,
            })

    st.dataframe(table_rows, use_container_width=True, hide_index=True)

    # Detailed expandable view for each field with full citations
    with st.expander("🔍 Deep-Dive: Inspect Individual Evidence Passages & Quotes"):
        for fname, fval in fields_dict.items():
            val_text = fval.get("value")
            conf = fval.get("confidence", 0.0)
            sources = fval.get("sources", [])
            notes = fval.get("notes", "")

            with st.container(border=True):
                hcol1, hcol2 = st.columns([3, 1])
                with hcol1:
                    st.markdown(f"#### {fname}")
                with hcol2:
                    st.caption(get_confidence_badge(conf))

                st.markdown(f"**Value:** `{val_text}`" if val_text else "**Value:** *None (null)*")
                if notes:
                    st.caption(f"📝 Notes: {notes}")

                if sources:
                    render_citations_expander(sources, title=f"Citations for {fname}")
                else:
                    st.caption("No supporting quotes cited.")

    # JSON Download Button
    st.markdown("---")
    st.download_button(
        label=f"💾 Download {bid_id} Extraction JSON",
        data=json.dumps(data, indent=2),
        file_name=f"{bid_id}_extraction.json",
        mime="application/json",
        use_container_width=True,
    )
