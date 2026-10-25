"""Tests that an unseen bid folder is processed without code changes and without re-indexing unchanged files."""
import shutil
from pathlib import Path
from rfp_intelligence.ingestion.pipeline import IngestionPipeline
from rfp_intelligence.search.hybrid_retriever import HybridRetriever

def test_unseen_bid_folder_processing(tmp_path):
    # Create an unseen mock bid folder
    unseen_dir = tmp_path / "Bid3_Unseen"
    unseen_dir.mkdir(parents=True, exist_ok=True)

    html_file = unseen_dir / "Unseen_Bid_Info.html"
    html_file.write_text(
        "<html><body><h1>Basic Information</h1><p>Solicitation Number: UNSEEN-999</p><h2>Dates</h2><p>Due Date: August 15, 2024</p></body></html>",
        encoding="utf-8",
    )

    manifest_file = tmp_path / "manifest_test.json"
    pipeline = IngestionPipeline(manifest_path=str(manifest_file))

    # Process first time
    discovered = pipeline.discover_bid_folders(tmp_path)
    assert any(b[0] == "Bid3_Unseen" for b in discovered)

    chunks = pipeline.process_bid_folder("Bid3_Unseen", unseen_dir)
    assert len(chunks) > 0
    assert any("UNSEEN-999" in c.chunk_text for c in chunks)

    # Re-process with incremental manifest: should return 0 new chunks
    chunks_second = pipeline.process_bid_folder("Bid3_Unseen", unseen_dir)
    assert len(chunks_second) == 0, "Unchanged files should be skipped incrementally"
