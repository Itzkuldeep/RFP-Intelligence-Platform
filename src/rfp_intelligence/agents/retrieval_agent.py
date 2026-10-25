"""Retrieval Agent: query expansion, targeted hybrid retrieval, and evidence formatting."""
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from rfp_intelligence.search.hybrid_retriever import HybridRetriever
from rfp_intelligence.schemas import SearchResultItem

logger = logging.getLogger("rfp_intelligence.agents.retrieval")

FIELD_GROUP_QUERIES = {
    "identity": [
        "bid solicitation number RFP PORFP title",
        "bid submission type electronic portal method",
        "contact info procurement officer email phone",
        "company name issuing organization school district agency",
    ],
    "dates_and_terms": [
        "due date closing deadline submission date time",
        "term of bid contract duration renewal options years",
        "pre-bid meeting conference date time pre-proposal",
        "delivery date delivery days timeline schedule",
        "payment terms net days invoicing payment",
    ],
    "legal_and_commercial": [
        "bid bond proposal guaranty requirement",
        "installation deployment white glove asset tagging etching services",
        "additional documentation required affidavits forms certifications",
        "manufacturer registration authorized partner reseller letter of authorization",
        "contract or cooperative purchasing agreement BPO master contract",
    ],
    "products_and_specs": [
        "product model number part number laptop chromebook dock",
        "product specification CPU processor RAM memory storage SSD display",
        "bid summary overview scope of work purchase order",
    ],
    "addendums": [
        "addendum revision extension changes clarify new due date",
    ],
}

class RetrievalAgent:
    """Dispatches targeted queries to HybridRetriever to gather grounding evidence."""

    def __init__(self, retriever: HybridRetriever):
        self.retriever = retriever

    def _indexed_bid_ids(self) -> List[str]:
        chunks = getattr(getattr(self.retriever, "keyword_store", None), "chunks_map", None) or {}
        if chunks:
            return sorted({c.bid_id for c in chunks.values()})
        try:
            from rfp_intelligence.ingestion.bid_registry import bid_registry
            return bid_registry.list_indexed_bid_ids()
        except Exception:
            return ["Bid1", "Bid2"]

    def resolve_effective_bid(self, requested_bid: Optional[str], question: str) -> Tuple[Optional[str], List[Optional[str]], bool]:
        """
        Infers effective bid target and multi-bid comparison scope from request and question.
        Returns: (effective_bid, target_bids_list, is_comparison)
        """
        q_lower = question.lower()
        known_bids = self._indexed_bid_ids()
        mentioned = [b for b in known_bids if re.search(rf"(?<!\w){re.escape(b.lower())}(?!\w)", q_lower)]
        is_comparison = any(term in q_lower for term in ["compare", "comparison", "both bids", "each bid", "between the bids", "versus", " vs "]) or len(mentioned) > 1

        # Explicit UI selector takes precedence unless question explicitly demands comparison
        if requested_bid and requested_bid not in ("All", "None", "") and not is_comparison:
            effective_bid = requested_bid
            target_bids = [requested_bid]
        elif is_comparison:
            effective_bid = None
            target_bids = mentioned if len(mentioned) > 1 else (known_bids or ["Bid1", "Bid2"])
        elif len(mentioned) == 1:
            effective_bid = mentioned[0]
            target_bids = [mentioned[0]]
        else:
            # Infer from question entities
            mentions_bid1 = any(k in q_lower for k in ["bid1", "bid 1", "dallas isd", "dallas independent school district", "ja-207652", "student and staff computing devices"])
            mentions_bid2 = any(k in q_lower for k in ["bid2", "bid 2", "maryland", "state treasurer", "e20p4600040", "bpm044557", "latitude 5550", "dell laptop", "dell laptops"])

            if mentions_bid1 and not mentions_bid2:
                effective_bid = "Bid1"
                target_bids = ["Bid1"]
            elif mentions_bid2 and not mentions_bid1:
                effective_bid = "Bid2"
                target_bids = ["Bid2"]
            else:
                effective_bid = None
                target_bids = [None]

        logger.info(
            f"Target bid resolution: requested='{requested_bid}', effective='{effective_bid}', "
            f"target_bids={target_bids}, is_comparison={is_comparison}"
        )
        return effective_bid, target_bids, is_comparison

    def retrieve_for_extraction(self, bid_id: str) -> Dict[str, List[Dict[str, Any]]]:
        evidence_by_group: Dict[str, List[Dict[str, Any]]] = {}

        for group, queries in FIELD_GROUP_QUERIES.items():
            group_results: Dict[str, SearchResultItem] = {}
            for q in queries:
                # For base groups, query without restricting to addenda; addendums group targets addenda
                doc_type_filter = "addendum" if group == "addendums" else None
                items = self.retriever.search(
                    query=q,
                    bid_id=bid_id,
                    doc_type=doc_type_filter,
                    top_k=4,
                    mode="hybrid",
                )
                for item in items:
                    group_results[item.chunk_id] = item

            # Sort by rank / score and retain top 8 chunks per group
            sorted_items = sorted(group_results.values(), key=lambda x: x.score, reverse=True)[:8]
            evidence_by_group[group] = [item.model_dump() for item in sorted_items]

        return evidence_by_group

    def retrieve_for_qa(self, bid_id: Optional[str], question: str, top_k: int = 8) -> List[Dict[str, Any]]:
        q_lower = question.lower()

        effective_bid, target_bids, is_comparison = self.resolve_effective_bid(bid_id, question)

        # 2. Reusable query-understanding variants (preserving original question as primary)
        queries = [question]
        if any(k in q_lower for k in ["delivery", "delivered", "lead time"]):
            queries.append("delivery delivery date schedule timeline shipping FOB destination inside delivery calendar days")
        if any(k in q_lower for k in ["deadline", "due date", "closing", "submission deadline", "proposal due"]):
            queries.append("submission deadline solicitation due closing date time")
            queries.append("addendum extension revised new due date deadline change")
        elif any(k in q_lower for k in ["addendum", "revision", "clarif"]):
            queries.append("addendum clarification modification changes revisions extension superseding")
        if any(k in q_lower for k in ["spec", "cpu", "memory", "storage", "display", "ram", "processor"]):
            queries.append("specifications processor CPU memory RAM storage SSD display")
        if "warranty" in q_lower:
            queries.append("warranty OEM coverage terms duration extended warranty 3-year limited hardware warranty")
        if "affidavit" in q_lower:
            queries.append("Mercury Affidavit Contract Affidavit mandatory documentation certifications required forms")
        if any(k in q_lower for k in ["payment", "invoice", "invoicing"]):
            queries.append("payment terms invoicing invoice payment schedule Net days")
        if any(k in q_lower for k in ["mfg", "manufacturer", "reseller", "partner", "authorization"]):
            queries.append("manufacturer authorization registration authorized partner reseller Letter of Authorization LOA")
        if any(k in q_lower for k in ["portal", "submission instructions"]):
            queries.append("submission electronic portal instructions destination eMMA BidNet")

        candidate_map: Dict[str, SearchResultItem] = {}

        # 3. Retrieve across target bids and query variants
        for b_id in target_bids:
            for q_var in queries:
                items = self.retriever.search(query=q_var, bid_id=b_id, top_k=top_k, mode="hybrid")
                for it in items:
                    boost = 1.2 if q_var == question else 1.0
                    if it.chunk_id not in candidate_map:
                        it.score = round(it.score * boost, 5)
                        candidate_map[it.chunk_id] = it
                    else:
                        candidate_map[it.chunk_id].score += round(it.score * 0.5, 5)

            # Ensure addendums are specifically queried if question touches addendums or dates
            needs_addenda = any(k in q_lower for k in ["addendum", "revised", "deadline", "due date", "clarif", "change", "final"])
            if needs_addenda:
                add_items = self.retriever.search(
                    query="addendum revised new due date warranty changes",
                    bid_id=b_id,
                    doc_type="addendum",
                    top_k=4,
                    mode="hybrid",
                )
                for it in add_items:
                    if it.chunk_id not in candidate_map:
                        it.score = round(it.score * 1.15, 5)
                        candidate_map[it.chunk_id] = it
                    else:
                        candidate_map[it.chunk_id].score += 0.01

        # Strict isolation: If effective_bid is resolved to a single bid, reject unrelated bid chunks
        if effective_bid is not None and not is_comparison:
            candidate_map = {cid: it for cid, it in candidate_map.items() if it.bid_id == effective_bid}

        # 4. Multi-document diversity-preserving selection
        sorted_items = sorted(candidate_map.values(), key=lambda x: (-round(x.score, 5), x.chunk_id))

        final_items: List[SearchResultItem] = []
        max_per_file = max(3, top_k // 2)
        file_counts: Dict[str, int] = {}

        for it in sorted_items:
            fn = it.file_name
            cnt = file_counts.get(fn, 0)
            if cnt >= max_per_file and len(final_items) < top_k:
                continue
            final_items.append(it)
            file_counts[fn] = cnt + 1
            if len(final_items) >= top_k:
                break

        if len(final_items) < top_k:
            seen = {it.chunk_id for it in final_items}
            for it in sorted_items:
                if it.chunk_id not in seen:
                    final_items.append(it)
                    seen.add(it.chunk_id)
                    if len(final_items) >= top_k:
                        break

        return [item.model_dump() for item in final_items]


