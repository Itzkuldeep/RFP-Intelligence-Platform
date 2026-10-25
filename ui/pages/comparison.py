"""Bid Comparison page for side-by-side analysis."""
import streamlit as st
from ui.api_client import RFPClient
from ui.components import render_header, render_connection_banner

COMPARISON_FIELDS = [
    ("Bid Number", "Official Solicitation Identifier"),
    ("Title", "Solicitation Project Title"),
    ("Due Date", "Final Submission Deadline (Post-Addenda)"),
    ("Bid Submission Type", "Submission Method & Portal"),
    ("Term of Bid", "Contract Duration & Renewal Options"),
    ("Pre Bid Meeting", "Pre-Bid Conference Date / Mandatory Status"),
    ("Bid Bond Requirement", "Bid Surety / Bond Percentage"),
    ("Delivery Date", "Required Delivery Timelines"),
    ("Payment Terms", "Invoicing, Net Terms, Liquidated Damages"),
    ("Any Additional Documentation Required", "Required Affidavits, Forms, Certifications"),
    ("Product", "Core Hardware / Solution Description"),
    ("Model_no", "Manufacturer Model Designation"),
    ("Part_no", "OEM Part / SKU Numbers"),
    ("Product Specification", "Key Technical Specifications & Features"),
    ("MFG for Registration", "Manufacturer Authorized Partner Requirement"),
    ("Contract or Cooperative to use", "Procurement Vehicle or Purchasing Cooperative"),
    ("company_name", "Issuing Agency / Entity"),
    ("contact_info", "Designated Procurement Officer / Address"),
    ("Installation", "Installation, White-Glove, Tagging Services"),
    ("Bid Summary", "Executive Solicitation Synopsis"),
]


def determine_match_status(val1, val2, bid1_name: str = "Bid1", bid2_name: str = "Bid2") -> str:
    """Classifies comparative status across two extracted field values."""
    val1_str = str(val1).strip() if val1 is not None else ""
    val2_str = str(val2).strip() if val2 is not None else ""

    is_missing1 = not val1 or val1_str.lower() in ("null", "none", "not found in documents", "not found")
    is_missing2 = not val2 or val2_str.lower() in ("null", "none", "not found in documents", "not found")

    if is_missing1 and is_missing2:
        return "Missing from both"
    elif is_missing1:
        return f"Missing from {bid1_name}"
    elif is_missing2:
        return f"Missing from {bid2_name}"
    elif val1_str.lower() == val2_str.lower():
        return "Same"
    else:
        return "Different"


def render_comparison(client: RFPClient):
    render_header(
        title="Side-by-Side Bid Comparison",
        subtitle="Transparent structured matrix comparing solicitations across 20 parameters",
    )

    is_connected = client.is_connected()
    render_connection_banner(is_connected, client.base_url)

    available_bids = client.list_available_bids(status="valid") or client.list_available_bids(status="all") or ["Bid1", "Bid2"]
    b1_idx = 0
    b2_idx = min(1, len(available_bids) - 1)

    c_b1, c_b2 = st.columns(2)
    with c_b1:
        bid1_sel = st.selectbox("Primary Bid", options=available_bids, index=b1_idx)
    with c_b2:
        bid2_sel = st.selectbox("Comparison Bid", options=available_bids, index=b2_idx)

    # Load extraction data
    bid1_data = st.session_state.get(f"extraction_data_{bid1_sel}") or client.load_local_extraction(bid1_sel)
    bid2_data = st.session_state.get(f"extraction_data_{bid2_sel}") or client.load_local_extraction(bid2_sel)

    top_c1, top_c2 = st.columns([4, 1])
    with top_c1:
        st.caption("Values are retrieved directly from verified structured extractions. No speculative LLM synthesis is applied.")
    with top_c2:
        if st.button("🔄 Refresh Data", use_container_width=True):
            bid1_data = client.load_local_extraction(bid1_sel)
            bid2_data = client.load_local_extraction(bid2_sel)
            if bid1_data:
                st.session_state[f"extraction_data_{bid1_sel}"] = bid1_data
            if bid2_data:
                st.session_state[f"extraction_data_{bid2_sel}"] = bid2_data
            st.rerun()

    # If neither data is loaded
    if not bid1_data or not bid2_data:
        st.warning(f"Both {bid1_sel} and {bid2_sel} must be extracted to perform a full side-by-side comparison.")
        c_act1, c_act2 = st.columns(2)
        with c_act1:
            if not bid1_data:
                st.info(f"{bid1_sel} extraction not found. Extract via the Extraction page.")
                if st.button(f"Extract {bid1_sel}", key="btn_ext_bid1"):
                    st.session_state["nav_page"] = "Extraction"
                    st.session_state["selected_bid"] = bid1_sel
                    st.rerun()
        with c_act2:
            if not bid2_data:
                st.info(f"{bid2_sel} extraction not found. Extract via the Extraction page.")
                if st.button(f"Extract {bid2_sel}", key="btn_ext_bid2"):
                    st.session_state["nav_page"] = "Extraction"
                    st.session_state["selected_bid"] = bid2_sel
                    st.rerun()
        return

    # High-level comparison summary
    fields1 = bid1_data.get("fields", {})
    fields2 = bid2_data.get("fields", {})

    b1_due = fields1.get("Due Date", {}).get("value", "N/A")
    b2_due = fields2.get("Due Date", {}).get("value", "N/A")
    b1_prod = fields1.get("Product", {}).get("value", "N/A")
    b2_prod = fields2.get("Product", {}).get("value", "N/A")

    st.markdown("### 🏆 High-Level Solicitation Match")
    m_col1, m_col2 = st.columns(2)
    with m_col1:
        with st.container(border=True):
            st.markdown(f"#### 📘 {bid1_sel}")
            st.markdown(f"**Title:** {fields1.get('Title', {}).get('value', 'N/A')}")
            st.markdown(f"**Due Date:** `{b1_due}`")
            st.markdown(f"**Product:** {b1_prod}")
            st.markdown(f"**Method:** {fields1.get('Bid Submission Type', {}).get('value', 'N/A')}")
    with m_col2:
        with st.container(border=True):
            st.markdown(f"#### 📙 {bid2_sel}")
            st.markdown(f"**Title:** {fields2.get('Title', {}).get('value', 'N/A')}")
            st.markdown(f"**Due Date:** `{b2_due}`")
            st.markdown(f"**Product:** {b2_prod}")
            st.markdown(f"**Method:** {fields2.get('Bid Submission Type', {}).get('value', 'N/A')}")

    st.markdown("---")

    # Detailed Comparative Table
    st.subheader("📊 Comparative Specification Matrix")

    # Filter control
    filter_mode = st.radio(
        "Display Filter",
        options=["All Fields", "Differences Only", "Matching Only", "Missing in Either"],
        horizontal=True,
    )

    comp_rows = []
    for field_key, desc in COMPARISON_FIELDS:
        f1 = fields1.get(field_key, {})
        f2 = fields2.get(field_key, {})

        val1 = f1.get("value")
        val2 = f2.get("value")

        # Determine state
        val1_str = str(val1).strip() if val1 is not None else ""
        val2_str = str(val2).strip() if val2 is not None else ""

        comparison_status = determine_match_status(val1, val2, bid1_name=bid1_sel, bid2_name=bid2_sel)
        is_missing1 = f"Missing from {bid1_sel}" in comparison_status or "Missing from both" in comparison_status
        is_missing2 = f"Missing from {bid2_sel}" in comparison_status or "Missing from both" in comparison_status

        if comparison_status == "Same":
            status_display = "🟢 Same"
        elif comparison_status == "Different":
            status_display = "🔵 Different"
        elif comparison_status == "Missing from both":
            status_display = "⚪ Missing from both"
        elif comparison_status.startswith("Missing from"):
            status_display = f"⚠️ {comparison_status}"
        else:
            status_display = comparison_status

        # Apply display filter
        if filter_mode == "Differences Only" and comparison_status != "Different":
            continue
        if filter_mode == "Matching Only" and comparison_status != "Same":
            continue
        if filter_mode == "Missing in Either" and "Missing" not in comparison_status:
            continue

        comp_rows.append({
            "Specification": field_key,
            "Comparison": status_display,
            "Bid1 (Dallas ISD)": val1 if not is_missing1 else "❌ [Not Established]",
            "Bid2 (State of Maryland)": val2 if not is_missing2 else "❌ [Not Established]",
        })

    st.dataframe(comp_rows, use_container_width=True, hide_index=True)

    # Detailed field-by-field citation expander
    with st.expander("🔎 Examine Supporting Evidence & Citations for Comparison"):
        for field_key, desc in COMPARISON_FIELDS:
            f1 = fields1.get(field_key, {})
            f2 = fields2.get(field_key, {})

            with st.container(border=True):
                st.markdown(f"#### {field_key}")
                st.caption(desc)

                sc1, sc2 = st.columns(2)
                with sc1:
                    st.markdown("**Bid1 Value:**")
                    st.markdown(f"`{f1.get('value', 'null')}`")
                    if f1.get("notes"):
                        st.caption(f"Notes: {f1.get('notes')}")
                    srcs1 = f1.get("sources", [])
                    if srcs1:
                        for s in srcs1:
                            pg = f"p.{s.get('page')}" if s.get('page') is not None else "HTML"
                            st.caption(f"📄 {s.get('file')} ({pg}): \"{s.get('quote')}\"")
                with sc2:
                    st.markdown("**Bid2 Value:**")
                    st.markdown(f"`{f2.get('value', 'null')}`")
                    if f2.get("notes"):
                        st.caption(f"Notes: {f2.get('notes')}")
                    srcs2 = f2.get("sources", [])
                    if srcs2:
                        for s in srcs2:
                            pg = f"p.{s.get('page')}" if s.get('page') is not None else "HTML"
                            st.caption(f"📄 {s.get('file')} ({pg}): \"{s.get('quote')}\"")
