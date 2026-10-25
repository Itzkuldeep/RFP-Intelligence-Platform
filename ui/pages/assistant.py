"""Ask the Bid Assistant conversational Q&A page."""
import streamlit as st
from ui.api_client import RFPClient, APIError
from ui.components import render_header, render_connection_banner, render_citations_expander

SAMPLE_QUESTIONS = [
    "What is the final submission deadline for Bid1 after all addendums?",
    "Which affidavits are required for Bid2?",
    "What are the main technical specifications of the Dell laptops?",
    "What changed in Addendum 2?",
    "Compare the warranty requirements of both bids.",
]


def render_assistant(client: RFPClient):
    render_header(
        title="Ask the Bid Assistant",
        subtitle="Conversational procurement intelligence grounded with physical page numbers and verbatim quotations",
    )

    is_connected = client.is_connected()
    render_connection_banner(is_connected, client.base_url)

    # Initialize chat history
    if "messages" not in st.session_state:
        st.session_state.messages = []

    # Controls row
    ctrl_col1, ctrl_col2, ctrl_col3 = st.columns([3, 2, 1])
    available_bids = client.list_available_bids()
    target_options = ["All Bids"] + available_bids
    with ctrl_col1:
        bid_target = st.selectbox(
            "Target Bid Scope",
            options=target_options,
            index=0,
            help="Direct your question to a specific bid or search across all indexed solicitations.",
        )
    with ctrl_col2:
        st.write("")  # alignment spacer
        st.caption("Answers are synthesized with Gemini citing verified RAG passages.")
    with ctrl_col3:
        st.write("")
        if st.button("🗑️ Clear Chat", use_container_width=True):
            st.session_state.messages = []
            st.rerun()

    # Normalize bid_id
    bid_id = None if bid_target == "All Bids" else bid_target

    # Suggested Prompts
    st.markdown("##### 💡 Suggested Questions")
    cols = st.columns(len(SAMPLE_QUESTIONS))
    selected_sample = None
    for idx, prompt_text in enumerate(SAMPLE_QUESTIONS):
        with cols[idx]:
            # Compact button label
            label = prompt_text.split("?")[0][:28] + "..."
            if st.button(label, key=f"sample_{idx}", help=prompt_text, use_container_width=True):
                selected_sample = prompt_text

    st.markdown("---")

    # Render Chat History
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("sources"):
                render_citations_expander(msg["sources"], title="Supporting Document Citations")
            if msg.get("metadata"):
                meta = msg["metadata"]
                prov = meta.get("provider_used") or "LLM"
                ms = meta.get("execution_time_ms")
                time_str = f" • {ms:.0f}ms" if ms else ""
                st.caption(f"⚡ Provider: `{prov}`{time_str}")

    # Handle Input from sample question or user input
    user_query = st.chat_input("Ask any question regarding specifications, addenda, or submission criteria...")
    prompt_to_send = selected_sample or user_query

    if prompt_to_send:
        if not is_connected:
            st.error("Cannot query assistant: backend service is offline. Please launch `python main.py serve`.")
            return

        # Add user prompt to history
        st.session_state.messages.append({"role": "user", "content": prompt_to_send})
        with st.chat_message("user"):
            st.markdown(prompt_to_send)

        # Assistant response
        with st.chat_message("assistant"):
            with st.spinner("Synthesizing answer from retrieved bid documents..."):
                try:
                    resp = client.ask(question=prompt_to_send, bid_id=bid_id)
                    answer = resp.get("answer", "No response generated.")
                    sources = resp.get("sources", [])
                    metadata = {
                        "provider_used": resp.get("provider_used"),
                        "execution_time_ms": resp.get("execution_time_ms"),
                        "fallback_triggered": resp.get("fallback_triggered", False),
                    }

                    st.markdown(answer)
                    if sources:
                        render_citations_expander(sources)
                    else:
                        st.info("ℹ️ No specific citations returned for this query.")

                    if metadata.get("provider_used"):
                        st.caption(f"⚡ Provider: `{metadata['provider_used']}`")

                    # Record in session state
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": answer,
                        "sources": sources,
                        "metadata": metadata,
                    })
                except APIError as e:
                    err_msg = f"API Error: {e.message}"
                    st.error(err_msg)
                    st.session_state.messages.append({"role": "assistant", "content": f"⚠️ {err_msg}"})
                except Exception as e:
                    err_msg = f"Communication failure: {e}"
                    st.error(err_msg)
                    st.session_state.messages.append({"role": "assistant", "content": f"⚠️ {err_msg}"})
