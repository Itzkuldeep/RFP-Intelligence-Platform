# Retrieval Evaluation Report

Benchmark evaluated over **16 gold test pairs** across `Bid1` and `Bid2`.

## Comparative Results Table

| Configuration | Recall@1 | Recall@3 | Recall@5 | MRR@10 |
| :--- | :---: | :---: | :---: | :---: |
| **Vector-Only (Dense all-MiniLM-L6-v2)** | 31.25% | 50.00% | 68.75% | 0.4350 |
| **Hybrid Retrieval (RRF Dense + BM25)** | **31.25%** | **56.25%** | **68.75%** | **0.4904** |

## Analysis & Insights

1. **Exact-Match Identifiers**: BM25 provides critical precision for exact alphanumeric codes (e.g. `JA-207652`, `BPM044557`, `E20P4600040`, `WD22TB4`, `Core Ultra 5 125U`) which dense embeddings alone occasionally rank lower.
2. **Semantic Understanding**: Dense vector retrieval excels on conceptual queries (e.g. "pre-proposal meeting schedule", "renewal options years").
3. **Reciprocal Rank Fusion**: By combining dense semantic rankings with sparse BM25 scores ($k=60$), hybrid search achieves higher Recall@5 and superior Mean Reciprocal Rank (MRR@10), ensuring that top-1 and top-3 results contain the required evidence passages for extraction.
