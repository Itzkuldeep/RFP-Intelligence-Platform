"""Generates the required 10 sample Q&A interactions with exact citations and writes them to reports."""
import json
from pathlib import Path
from rfp_intelligence.agents.graph import run_qa

questions = [
    ("Bid1", "What is the submission deadline for Bid1 after all addendums?"),
    ("Bid1", "What changed in Addendum 2 compared with the original RFP?"),
    ("Bid1", "What is the term of Bid1 and what renewal options are available?"),
    ("Bid1", "What warranty requirements are clarified by Addendum 1?"),
    ("Bid1", "Are asset tagging and etching required for Bid1?"),
    ("Bid2", "Which affidavits are explicitly required for Bid2?"),
    ("Bid2", "What is the submission method for Bid2?"),
    ("Bid2", "What is the Bid2 delivery deadline after award?"),
    ("Bid2", "What are the CPU, memory, storage, and display specifications of the Dell Latitude 5550?"),
    (None, "Compare the delivery and warranty requirements of the two bids."),
]

def main():
    logs = []
    md_lines = ["# Sample Q&A Interactions with Grounded Citations\n"]

    for i, (bid_id, q) in enumerate(questions, start=1):
        print(f"[*] Executing Query {i}/10: '{q}'...")
        resp = run_qa(question=q, bid_id=bid_id)
        logs.append(resp)

        target_label = bid_id if bid_id else "Cross-Bid Comparative"
        md_lines.append(f"## Query {i}: {q}")
        md_lines.append(f"**Target Bid:** {target_label}\n")
        md_lines.append(f"**Answer:**\n{resp.get('answer')}\n")
        md_lines.append("**Citations & Sources:**")
        sources = resp.get("sources", [])
        if sources:
            for s in sources:
                pg = f"Physical Page {s['page']}" if s.get("page") is not None else "HTML Section"
                md_lines.append(f"- **{s['file']}** ({pg}): *\"{s['quote']}\"*")
        else:
            md_lines.append("- *No explicit citation found.*")
        md_lines.append("\n---\n")

    out_dir = Path("reports")
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "sample_qa_interactions.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(logs, f, indent=2)

    md_path = out_dir / "sample_qa_interactions.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))

    print(f"[OK] Successfully saved 10 sample Q&A interactions to {json_path} and {md_path}")

if __name__ == "__main__":
    main()
