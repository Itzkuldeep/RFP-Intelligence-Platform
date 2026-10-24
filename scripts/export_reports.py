"""Export verified extraction data to outputs/comparison.csv and outputs/bid-info.csv."""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from ui.pages.comparison import COMPARISON_FIELDS, determine_match_status

def main():
    b1_path = Path("outputs/Bid1.json")
    b2_path = Path("outputs/Bid2.json")

    b1 = json.loads(b1_path.read_text(encoding="utf-8"))
    b2 = json.loads(b2_path.read_text(encoding="utf-8"))

    f1 = b1["fields"]
    f2 = b2["fields"]

    # 1. outputs/comparison.csv
    comp_rows = []
    for k, desc in COMPARISON_FIELDS:
        v1 = f1.get(k, {}).get("value")
        v2 = f2.get(k, {}).get("value")
        status = determine_match_status(v1, v2)
        s1 = "; ".join([f"{s.get('file')} p.{s.get('page')}" for s in f1.get(k, {}).get("sources", [])])
        s2 = "; ".join([f"{s.get('file')} p.{s.get('page')}" for s in f2.get(k, {}).get("sources", [])])
        comp_rows.append({
            "Field": k,
            "Description": desc,
            "Comparison_Status": status,
            "Bid1_Value": v1 if v1 is not None else "null",
            "Bid1_Citations": s1,
            "Bid2_Value": v2 if v2 is not None else "null",
            "Bid2_Citations": s2,
        })

    comp_csv = Path("outputs/comparison.csv")
    with open(comp_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["Field", "Description", "Comparison_Status", "Bid1_Value", "Bid1_Citations", "Bid2_Value", "Bid2_Citations"],
        )
        w.writeheader()
        w.writerows(comp_rows)

    # Also write to root comparison.csv / camparison.csv for backwards compatibility
    with open("comparison.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["Field", "Description", "Comparison_Status", "Bid1_Value", "Bid1_Citations", "Bid2_Value", "Bid2_Citations"],
        )
        w.writeheader()
        w.writerows(comp_rows)

    # 2. outputs/bid-info.csv
    bid_rows = []
    for bid_id, fields in [("Bid1", f1), ("Bid2", f2)]:
        for k, desc in COMPARISON_FIELDS:
            item = fields.get(k, {})
            s = "; ".join([f"{src.get('file')} p.{src.get('page')}: \"{src.get('quote')}\"" for src in item.get("sources", [])])
            bid_rows.append({
                "Bid_ID": bid_id,
                "Field_Name": k,
                "Field_Value": item.get("value") if item.get("value") is not None else "null",
                "Confidence": item.get("confidence", 0.0),
                "Notes": item.get("notes", ""),
                "Citations": s,
            })

    bid_csv = Path("outputs/bid-info.csv")
    with open(bid_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["Bid_ID", "Field_Name", "Field_Value", "Confidence", "Notes", "Citations"])
        w.writeheader()
        w.writerows(bid_rows)

    with open("bid-info.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["Bid_ID", "Field_Name", "Field_Value", "Confidence", "Notes", "Citations"])
        w.writeheader()
        w.writerows(bid_rows)

    print(f"Generated {comp_csv} and {bid_csv} successfully.")

if __name__ == "__main__":
    main()
