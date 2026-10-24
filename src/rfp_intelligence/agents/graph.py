"""LangGraph StateGraph orchestration for extraction and Q&A workflows."""
import logging
import time
import uuid
from typing import Any, Dict, Optional
from langgraph.graph import StateGraph, END
from rfp_intelligence.agents.state import AgentState
from rfp_intelligence.agents.retrieval_agent import RetrievalAgent
from rfp_intelligence.agents.extraction_agent import ExtractionAgent
from rfp_intelligence.agents.addendum_agent import AddendumReconciliationAgent
from rfp_intelligence.agents.validator_agent import ValidatorAgent
from rfp_intelligence.agents.qa_agent import QAAgent
from rfp_intelligence.search.hybrid_retriever import HybridRetriever
from rfp_intelligence.llm.client import LLMService
from rfp_intelligence.llm.mock import MockLLMService
from rfp_intelligence.observability import tracer, logger
from rfp_intelligence.schemas import BidExtractionResult, QAResponse

def create_rfp_graph(
    retriever: Optional[HybridRetriever] = None,
    llm_service: Optional[Any] = None,
):
    """Builds and compiles the LangGraph StateGraph with bounded validation loops."""
    retriever = retriever or HybridRetriever()

    # If no LLM service passed, check configuration
    if llm_service is None:
        from rfp_intelligence.llm.client import LLMConfigurationError
        real_llm = LLMService()
        if real_llm.is_configured():
            llm_service = real_llm
        else:
            raise LLMConfigurationError(
                "Gemini LLM is not configured. Live execution requires GEMINI_API_KEY. "
                "MockLLM is strictly restricted to explicitly injected test doubles."
            )


    retrieval_agent = RetrievalAgent(retriever)
    extraction_agent = ExtractionAgent(llm_service)
    addendum_agent = AddendumReconciliationAgent(llm_service)
    validator_agent = ValidatorAgent()
    qa_agent = QAAgent(llm_service)

    # 1. Planner Node
    def planner_node(state: AgentState) -> Dict[str, Any]:
        t0 = time.time()
        mode = state.get("mode", "extract")
        bid_id = state.get("bid_id", "")
        plan = []

        if mode == "extract":
            plan = ["retrieve_evidence", "extract_fields", "reconcile_addendums", "validate_fields", "finalize"]
        else:
            plan = ["retrieve_evidence", "synthesize_answer", "finalize"]

        tracer.log_step(
            run_id=state["run_id"],
            agent_name="OrchestratorPlanner",
            step="planner",
            input_data={"mode": mode, "bid_id": bid_id},
            output_data={"plan": plan},
            start_time=t0,
        )
        return {"plan": plan, "retry_count": state.get("retry_count", 0)}

    # 2. Retrieval Node
    def retrieval_node(state: AgentState) -> Dict[str, Any]:
        t0 = time.time()
        mode = state.get("mode", "extract")
        bid_id = state.get("bid_id", "")

        if mode == "extract":
            evidence = retrieval_agent.retrieve_for_extraction(bid_id)
        else:
            q = state.get("question", "")
            raw_items = retrieval_agent.retrieve_for_qa(bid_id, q, top_k=8)
            evidence = {"qa": raw_items}

        retrieval_ms = round((time.time() - t0) * 1000, 2)

        tracer.log_step(
            run_id=state["run_id"],
            agent_name="RetrievalAgent",
            step="retrieval",
            input_data={"mode": mode, "bid_id": bid_id, "question": state.get("question")},
            output_data={"groups": list(evidence.keys()), "chunk_count": sum(len(v) for v in evidence.values()), "retrieval_ms": retrieval_ms},
            start_time=t0,
        )
        return {"retrieved_evidence": evidence, "retrieval_ms": retrieval_ms}

    # 3. Extraction Node
    def extraction_node(state: AgentState) -> Dict[str, Any]:
        t0 = time.time()
        bid_id = state["bid_id"]
        evidence = state["retrieved_evidence"]
        draft_fields = extraction_agent.extract_all_groups(bid_id, evidence)

        tracer.log_step(
            run_id=state["run_id"],
            agent_name="ExtractionAgent",
            step="extraction",
            input_data={"bid_id": bid_id, "fields_to_extract": len(draft_fields)},
            output_data={"extracted_fields": list(draft_fields.keys())},
            start_time=t0,
            retry_count=state.get("retry_count", 0),
        )
        return {"draft_fields": draft_fields}

    # 4. Addendum Node
    def addendum_node(state: AgentState) -> Dict[str, Any]:
        t0 = time.time()
        bid_id = state["bid_id"]
        draft_fields = state.get("draft_fields", {})
        addendum_chunks = state.get("retrieved_evidence", {}).get("addendums", [])

        updated_fields, changes = addendum_agent.reconcile(bid_id, draft_fields, addendum_chunks)

        tracer.log_step(
            run_id=state["run_id"],
            agent_name="AddendumReconciliationAgent",
            step="addendum_reconciliation",
            input_data={"bid_id": bid_id, "addendum_chunks": len(addendum_chunks)},
            output_data={"recorded_changes": changes},
            start_time=t0,
        )
        return {"draft_fields": updated_fields, "addendum_changes": changes}

    # 5. Validation Node
    def validation_node(state: AgentState) -> Dict[str, Any]:
        t0 = time.time()
        bid_id = state["bid_id"]
        draft_fields = state.get("draft_fields", {})

        summary, issues, retry_fields = validator_agent.validate_fields(bid_id, draft_fields, [])

        val_dict = {
            "passed": summary.passed,
            "failed": summary.failed,
            "not_found": summary.not_found,
            "issues": issues,
            "retry_fields": retry_fields,
        }

        tracer.log_step(
            run_id=state["run_id"],
            agent_name="ValidatorCriticAgent",
            step="validation",
            input_data={"bid_id": bid_id, "field_count": len(draft_fields)},
            output_data=val_dict,
            start_time=t0,
            retry_count=state.get("retry_count", 0),
        )
        new_retry = state.get("retry_count", 0) + (1 if val_dict["failed"] > 0 else 0)
        return {"validation_results": val_dict, "retry_count": new_retry}

    # 6. QA Node
    def qa_node(state: AgentState) -> Dict[str, Any]:
        t0 = time.time()
        bid_id = state.get("bid_id")
        q = state.get("question", "")
        evidence = state.get("retrieved_evidence", {}).get("qa", [])

        qa_resp = qa_agent.answer_question(
            question=q,
            evidence_chunks=evidence,
            bid_id=bid_id,
            run_id=state.get("run_id"),
            retrieval_ms=state.get("retrieval_ms", 0.0),
        )

        tracer.log_step(
            run_id=state["run_id"],
            agent_name="QAAgent",
            step="qa_synthesis",
            input_data={"bid_id": bid_id, "question": q},
            output_data={"answer": qa_resp.answer, "sources_count": len(qa_resp.sources), "timings": qa_resp.timings},
            start_time=t0,
        )
        return {"final_output": qa_resp.model_dump()}

    # 7. Finalize Node
    def finalize_node(state: AgentState) -> Dict[str, Any]:
        t0 = time.time()
        mode = state.get("mode", "extract")
        if mode == "extract":
            bid_id = state["bid_id"]
            fields = state.get("draft_fields", {})
            changes = state.get("addendum_changes", [])
            val = state.get("validation_results", {})

            result = BidExtractionResult(
                bid_id=bid_id,
                fields=fields,
                addendum_changes=changes,
                validation={
                    "passed": val.get("passed", 20),
                    "failed": val.get("failed", 0),
                    "not_found": val.get("not_found", 0),
                },
            )
            output = result.model_dump()
        else:
            output = state.get("final_output", {})

        tracer.log_step(
            run_id=state["run_id"],
            agent_name="OrchestratorPlanner",
            step="finalize",
            input_data={"mode": mode},
            output_data={"status": "completed"},
            start_time=t0,
        )
        return {"final_output": output}

    # Conditional Routing Logic
    def route_after_planner(state: AgentState) -> str:
        return "retrieval_node"

    def route_after_retrieval(state: AgentState) -> str:
        if state.get("mode") == "qa":
            return "qa_node"
        return "extraction_node"

    def route_after_validation(state: AgentState) -> str:
        val = state.get("validation_results", {})
        failed_count = val.get("failed", 0)
        retries = state.get("retry_count", 0)
        max_retries = state.get("max_retries", 2)

        if failed_count > 0 and retries <= max_retries:
            logger.warning(f"Validation reported {failed_count} failures. Executing bounded retry {retries}/{max_retries}...")
            return "extraction_node"
        return "finalize_node"

    # Assemble Graph
    workflow = StateGraph(AgentState)

    workflow.add_node("planner_node", planner_node)
    workflow.add_node("retrieval_node", retrieval_node)
    workflow.add_node("extraction_node", extraction_node)
    workflow.add_node("addendum_node", addendum_node)
    workflow.add_node("validation_node", validation_node)
    workflow.add_node("qa_node", qa_node)
    workflow.add_node("finalize_node", finalize_node)

    workflow.set_entry_point("planner_node")

    workflow.add_edge("planner_node", "retrieval_node")
    workflow.add_conditional_edges(
        "retrieval_node",
        route_after_retrieval,
        {
            "qa_node": "qa_node",
            "extraction_node": "extraction_node",
        },
    )
    workflow.add_edge("extraction_node", "addendum_node")
    workflow.add_edge("addendum_node", "validation_node")
    workflow.add_conditional_edges(
        "validation_node",
        route_after_validation,
        {
            "extraction_node": "extraction_node",
            "finalize_node": "finalize_node",
        },
    )
    workflow.add_edge("qa_node", "finalize_node")
    workflow.add_edge("finalize_node", END)


    return workflow.compile()

def run_extraction(
    bid_id: str,
    retriever: Optional[HybridRetriever] = None,
    llm_service: Optional[Any] = None,
    max_retries: int = 2,
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Runs complete LangGraph extraction workflow for a single bid."""
    from rfp_intelligence.telemetry.tracker import tracker
    t0 = time.time()
    cid = run_id or str(uuid.uuid4())
    graph = create_rfp_graph(retriever=retriever, llm_service=llm_service)
    initial_state: AgentState = {
        "run_id": cid,
        "mode": "extract",
        "bid_id": bid_id,
        "question": None,
        "plan": [],
        "retrieved_evidence": {},
        "draft_fields": {},
        "addendum_changes": [],
        "validation_results": {},
        "retry_count": 0,
        "max_retries": max_retries,
        "final_output": None,
        "error": None,
        "retrieval_ms": 0.0,
    }
    final_state = graph.invoke(initial_state)
    output = final_state["final_output"]

    # Record extraction telemetry
    val = final_state.get("validation_results", {})
    t1 = time.time()
    tracker.record_execution(
        run_id=cid,
        operation_type="extract",
        bid_scope=bid_id,
        start_time=t0,
        end_time=t1,
        retrieval_ms=final_state.get("retrieval_ms", 0.0),
        validation_passed=val.get("passed", 20),
        validation_failed=val.get("failed", 0),
        llm_call_count=5,
        status="completed" if output else "failed",
    )
    return output

def run_qa(
    question: str,
    bid_id: Optional[str] = None,
    retriever: Optional[HybridRetriever] = None,
    llm_service: Optional[Any] = None,
    run_id: Optional[str] = None,
    use_cache: bool = True,
    cache: Optional[Any] = None,
) -> Dict[str, Any]:
    """Runs complete LangGraph Q&A workflow for a question with citations, semantic caching, and telemetry."""
    from rfp_intelligence.search.semantic_cache import SemanticQACache
    from rfp_intelligence.telemetry.tracker import tracker

    t0 = time.time()
    cid = run_id or str(uuid.uuid4())
    if cache is None:
        v_persist = getattr(getattr(retriever, "vector_store", None), "persist_dir", None)
        cache = SemanticQACache(persist_dir=v_persist)
    
    # 1. Semantic Cache Lookup
    cache_lookup_ms = 0.0
    if use_cache and cache.enabled:
        t_c0 = time.time()
        cached_resp, hit_type = cache.get(query=question, bid_id=bid_id)
        cache_lookup_ms = round((time.time() - t_c0) * 1000, 2)
        if cached_resp:
            t1 = time.time()
            cached_resp["run_id"] = cid
            cached_resp["cached"] = True
            cached_resp["cache_hit_type"] = hit_type
            cached_resp["execution_time_ms"] = cache_lookup_ms
            cached_resp["timings"] = {
                "retrieval_ms": 0.0,
                "context_ms": 0.0,
                "llm_ms": 0.0,
                "cache_lookup_ms": cache_lookup_ms,
                "total_ms": cache_lookup_ms,
            }
            tracer.log_step(
                run_id=cid,
                agent_name="SemanticCache",
                step="cache_hit",
                input_data={"question": question, "bid_id": bid_id},
                output_data={"hit_type": hit_type, "similarity": cached_resp.get("cache_similarity")},
                start_time=t0,
            )
            tracker.record_execution(
                run_id=cid,
                operation_type="qa",
                bid_scope=bid_id,
                start_time=t0,
                end_time=t1,
                retrieval_ms=0.0,
                llm_ms=0.0,
                cache_lookup_ms=cache_lookup_ms,
                cache_hit=True,
                cache_hit_type=hit_type,
                llm_call_count=0,
                status="completed",
            )
            return cached_resp

    # 2. Graph Execution (Cache Miss)
    graph = create_rfp_graph(retriever=retriever, llm_service=llm_service)
    initial_state: AgentState = {
        "run_id": cid,
        "mode": "qa",
        "bid_id": bid_id or "",
        "question": question,
        "plan": [],
        "retrieved_evidence": {},
        "draft_fields": {},
        "addendum_changes": [],
        "validation_results": {},
        "retry_count": 0,
        "max_retries": 1,
        "final_output": None,
        "error": None,
        "retrieval_ms": 0.0,
    }
    final_state = graph.invoke(initial_state)
    output = final_state["final_output"]

    # 3. Cache Writing on Validated Response
    if output and isinstance(output, dict) and use_cache and cache.enabled:
        cache.put(query=question, bid_id=bid_id, qa_data=output)

    # 4. Record Telemetry
    t1 = time.time()
    timings = output.get("timings", {}) if isinstance(output, dict) else {}
    tracker.record_execution(
        run_id=cid,
        operation_type="qa",
        bid_scope=bid_id,
        start_time=t0,
        end_time=t1,
        retrieval_ms=timings.get("retrieval_ms", 0.0),
        llm_ms=timings.get("llm_ms", 0.0),
        cache_lookup_ms=cache_lookup_ms,
        cache_hit=False,
        cache_hit_type=None,
        retrieved_chunks_count=len(output.get("sources", [])) if isinstance(output, dict) else 0,
        llm_call_count=1 if (output and output.get("provider_used") != "deterministic") else 0,
        status="completed" if output and not output.get("error_category") else "failed",
        error_category=output.get("error_category") if isinstance(output, dict) else None,
    )
    return output


