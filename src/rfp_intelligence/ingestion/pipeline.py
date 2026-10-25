"""End-to-end ingestion pipeline with recursive discovery, incremental hashing, and manifest tracking."""
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from rfp_intelligence.ingestion.parser import DocumentParser, ParsedPage
from rfp_intelligence.ingestion.chunker import DocumentChunker
from rfp_intelligence.schemas import DocumentChunk
from rfp_intelligence.config import settings

logger = logging.getLogger("rfp_intelligence.ingestion.pipeline")

class IngestionPipeline:
    """Discovers bid files, handles incremental indexing via hashes, and yields DocumentChunks."""

    def __init__(self, manifest_path: Optional[str] = None):
        if manifest_path:
            self.manifest_path = Path(manifest_path)
        else:
            self.manifest_path = Path(settings.CHROMA_PERSIST_DIR).parent / "manifest.json"
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.parser = DocumentParser()
        self.chunker = DocumentChunker()
        self.manifest = self._load_manifest()

    def _load_manifest(self) -> Dict[str, Dict]:
        """Manifest format: {file_path_str: {'file_hash': ..., 'bid_id': ..., 'chunk_count': ..., 'mtime': ...}}"""
        if self.manifest_path.exists():
            try:
                with open(self.manifest_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Error loading manifest from {self.manifest_path}: {e}")
        return {}

    def _save_manifest(self):
        try:
            with open(self.manifest_path, "w", encoding="utf-8") as f:
                json.dump(self.manifest, f, indent=2)
        except Exception as e:
            logger.warning(f"Error saving manifest to {self.manifest_path}: {e}")

    def discover_bid_folders(self, input_dir: Path) -> List[Tuple[str, Path]]:
        """Discovers bid folders. If input_dir contains files directly, treats it as one bid."""
        bid_folders = []
        if not input_dir.exists():
            logger.warning(f"Input directory does not exist: {input_dir}")
            return []

        # Check subdirectories
        subdirs = [p for p in input_dir.iterdir() if p.is_dir() and not p.name.startswith(".")]
        if subdirs:
            for d in sorted(subdirs):
                bid_folders.append((d.name, d))
        else:
            bid_folders.append((input_dir.name, input_dir))
        return bid_folders

    def process_bid_folder(
        self,
        bid_id: str,
        folder_path: Path,
        force: bool = False,
        retriever: Optional[Any] = None,
    ) -> List[DocumentChunk]:
        """Processes all PDF and HTML documents within a bid folder, purging stale chunks on updates."""
        logger.info(f"Processing bid '{bid_id}' in {folder_path} (force={force})...")
        files = []
        for ext in ["*.pdf", "*.PDF", "*.html", "*.HTML", "*.htm", "*.HTM"]:
            files.extend(folder_path.rglob(ext))

        # Sort files deterministically (main RFPs first, then addendums, then others)
        files = sorted(list(set(files)), key=lambda p: (
            0 if "rfp" in p.name.lower() or "porfp" in p.name.lower() else
            1 if "addendum" in p.name.lower() else
            2 if "spec" in p.name.lower() else
            3,
            p.name
        ))

        # Check for files in manifest for this bid that no longer exist on disk
        tracked_keys = [k for k, v in self.manifest.items() if v.get("bid_id") == bid_id]
        for tracked_key in tracked_keys:
            if not Path(tracked_key).exists():
                orphan_fn = self.manifest[tracked_key].get("file_name")
                logger.info(f"Source file {orphan_fn} removed from disk. Deleting stale chunks...")
                if retriever:
                    retriever.delete_by_file(orphan_fn, bid_id=bid_id)
                del self.manifest[tracked_key]

        all_chunks: List[DocumentChunk] = []
        files_processed = 0
        files_skipped = 0

        for file_path in files:
            path_key = str(file_path.resolve())
            current_hash = self.parser.compute_file_hash(file_path)

            if not force and path_key in self.manifest:
                if self.manifest[path_key].get("file_hash") == current_hash:
                    logger.debug(f"Skipping unchanged file: {file_path.name}")
                    files_skipped += 1
                    continue

            # File is being updated or force re-indexed: purge stale chunks first
            if retriever:
                retriever.delete_by_file(file_path.name, bid_id=bid_id)

            logger.info(f"Parsing & chunking {file_path.name}...")
            pages = self.parser.parse_file(file_path)
            file_chunks = []
            for p in pages:
                file_chunks.extend(self.chunker.chunk_page(p, bid_id))

            all_chunks.extend(file_chunks)
            files_processed += 1

            self.manifest[path_key] = {
                "file_name": file_path.name,
                "file_hash": current_hash,
                "bid_id": bid_id,
                "chunk_count": len(file_chunks),
            }

        self._save_manifest()
        logger.info(f"Bid '{bid_id}' processed: {files_processed} files processed, {files_skipped} skipped, {len(all_chunks)} chunks generated.")
        return all_chunks

    def process_all_bids(
        self,
        root_dir: Path,
        force: bool = False,
        retriever: Optional[Any] = None,
    ) -> Dict[str, List[DocumentChunk]]:
        """Processes all bids under root_dir with stale-chunk prevention."""
        results: Dict[str, List[DocumentChunk]] = {}
        bid_folders = self.discover_bid_folders(root_dir)
        for bid_id, folder_path in bid_folders:
            chunks = self.process_bid_folder(bid_id, folder_path, force=force, retriever=retriever)
            results[bid_id] = chunks
        return results

