"""Single source of truth for bid discovery, metadata, and lifecycle status tracking."""
import json
import logging
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from rfp_intelligence.config import settings

logger = logging.getLogger("rfp_intelligence.ingestion.bid_registry")


class BidLifecycleStatus(str, Enum):
    """Lifecycle status of a bid in the platform."""
    UPLOADED = "uploaded"      # Raw files present in data/raw/<bid_id>, not yet indexed into vector/BM25
    INDEXED = "indexed"        # Processed and chunks indexed in ChromaDB / BM25
    EXTRACTED = "extracted"    # 20 procurement fields extracted and saved in outputs/<bid_id>.json
    FAILED = "failed"          # Ingestion, parsing, or extraction failed


class BidInfo(BaseModel):
    """Authoritative metadata and lifecycle record for a single bid."""
    bid_id: str
    status: BidLifecycleStatus
    document_count: int = 0
    chunk_count: int = 0
    has_extraction: bool = False
    is_ready_for_query: bool = False
    files: List[str] = Field(default_factory=list)
    raw_directory_exists: bool = False
    extraction_file: Optional[str] = None
    error_message: Optional[str] = None


class BidRegistry:
    """Discovers, validates, and manages bid lifecycles across raw data, index manifests, and outputs."""

    def __init__(
        self,
        raw_dir: Optional[str] = None,
        manifest_path: Optional[str] = None,
        outputs_dir: Optional[str] = None,
    ):
        self.raw_dir = Path(raw_dir or settings.DATA_RAW_DIR)
        if manifest_path:
            self.manifest_path = Path(manifest_path)
        elif raw_dir and str(Path(raw_dir).resolve()) != str(Path(settings.DATA_RAW_DIR).resolve()):
            # Isolated custom raw directory (e.g. temporary directory in tests)
            self.manifest_path = self.raw_dir.parent / "index" / "manifest.json"
        else:
            self.manifest_path = Path(settings.CHROMA_PERSIST_DIR).parent / "manifest.json"
        self.outputs_dir = Path(outputs_dir or settings.OUTPUTS_DIR)

    def _load_manifest(self) -> Dict[str, Dict[str, Any]]:
        """Safely load index manifest tracking file hashes, chunk counts, and bid_ids."""
        if self.manifest_path.exists():
            try:
                with open(self.manifest_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to read manifest from {self.manifest_path}: {e}")
        return {}

    def discover_raw_bids(self) -> Dict[str, List[str]]:
        """Discover bid folders and their supported document files under data/raw/."""
        bids: Dict[str, List[str]] = {}
        if not self.raw_dir.exists():
            return bids

        for entry in self.raw_dir.iterdir():
            if entry.is_dir() and not entry.name.startswith("."):
                files = []
                for ext in ["*.pdf", "*.PDF", "*.html", "*.HTML", "*.htm", "*.HTM"]:
                    files.extend(entry.rglob(ext))
                bids[entry.name] = sorted(list({f.name for f in files}))
        return bids

    def discover_manifest_bids(self, manifest: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Dict[str, Any]]:
        """Extract per-bid statistics (file count and total chunk count) from manifest."""
        man = manifest if manifest is not None else self._load_manifest()
        bids_meta: Dict[str, Dict[str, Any]] = {}
        for item in man.values():
            b_id = item.get("bid_id")
            if not b_id:
                continue
            if b_id not in bids_meta:
                bids_meta[b_id] = {"chunk_count": 0, "files": set()}
            bids_meta[b_id]["chunk_count"] += item.get("chunk_count", 0)
            if item.get("file_name"):
                bids_meta[b_id]["files"].add(item["file_name"])

        return {
            b_id: {
                "chunk_count": data["chunk_count"],
                "files": sorted(list(data["files"])),
            }
            for b_id, data in bids_meta.items()
        }

    def discover_extracted_bids(self) -> Dict[str, Path]:
        """Discover saved extraction outputs in outputs/<bid_id>.json."""
        extracted: Dict[str, Path] = {}
        if not self.outputs_dir.exists():
            return extracted

        for p in self.outputs_dir.glob("*.json"):
            if p.stem not in ("manifest", "comparison", "telemetry"):
                extracted[p.stem] = p
        return extracted

    def get_bid_info(self, bid_id: str) -> Optional[BidInfo]:
        """Fetch metadata and lifecycle state for a specific bid."""
        all_bids = self.list_bids()
        for b in all_bids:
            if b.bid_id == bid_id:
                return b
        return None

    def list_bids(self) -> List[BidInfo]:
        """
        Produce authoritative, unified list of all bids known to the platform with lifecycle status.
        """
        raw_bids = self.discover_raw_bids()
        manifest = self._load_manifest()
        manifest_bids = self.discover_manifest_bids(manifest)
        extracted_bids = self.discover_extracted_bids()

        all_bid_ids = sorted(list(set(raw_bids.keys()) | set(manifest_bids.keys()) | set(extracted_bids.keys())))
        bids_list: List[BidInfo] = []

        for b_id in all_bid_ids:
            raw_files = raw_bids.get(b_id, [])
            man_info = manifest_bids.get(b_id, {"chunk_count": 0, "files": []})
            chunk_count = man_info["chunk_count"]
            has_extraction = b_id in extracted_bids
            raw_exists = b_id in raw_bids

            # Combined file set
            all_files = sorted(list(set(raw_files) | set(man_info.get("files", []))))
            doc_count = len(all_files)

            # Determine lifecycle status
            if has_extraction:
                status = BidLifecycleStatus.EXTRACTED
                is_ready = True
            elif chunk_count > 0:
                status = BidLifecycleStatus.INDEXED
                is_ready = True
            elif raw_exists and len(raw_files) > 0:
                status = BidLifecycleStatus.UPLOADED
                is_ready = False
            elif raw_exists and len(raw_files) == 0:
                status = BidLifecycleStatus.FAILED
                is_ready = False
            else:
                status = BidLifecycleStatus.UPLOADED
                is_ready = False

            bids_list.append(
                BidInfo(
                    bid_id=b_id,
                    status=status,
                    document_count=doc_count,
                    chunk_count=chunk_count,
                    has_extraction=has_extraction,
                    is_ready_for_query=is_ready,
                    files=all_files,
                    raw_directory_exists=raw_exists,
                    extraction_file=str(extracted_bids[b_id]) if has_extraction else None,
                )
            )

        return bids_list

    def list_raw_bid_ids(self) -> List[str]:
        """List bid IDs that actually exist as uploaded directories under data/raw/."""
        raw_bids = self.discover_raw_bids()
        return sorted(list(raw_bids.keys()))

    def list_indexed_bid_ids(self) -> List[str]:
        """List bid IDs that are indexed and ready for querying, retrieval, or extraction."""
        raw_bids = set(self.list_raw_bid_ids())
        bids = [
            b.bid_id
            for b in self.list_bids()
            if b.is_ready_for_query and (not raw_bids or b.bid_id in raw_bids)
        ]
        return sorted(bids)

    def list_extracted_bid_ids(self) -> List[str]:
        """List bid IDs with structured extraction datasheets ready for comparison/Go-No-Go."""
        bids = [b.bid_id for b in self.list_bids() if b.has_extraction]
        return sorted(bids) if bids else self.list_indexed_bid_ids()

    def list_all_bid_ids(self) -> List[str]:
        """List all discovered bid IDs across all states (raw directories, manifest, outputs)."""
        bids = [b.bid_id for b in self.list_bids()]
        return sorted(list(set(bids)))

    def list_valid_bid_ids(self) -> List[str]:
        """List bid IDs that are valid (uploaded, indexed, or extracted; not failed)."""
        bids = [b.bid_id for b in self.list_bids() if b.status != BidLifecycleStatus.FAILED]
        return sorted(list(set(bids)))

    def list_uploaded_bid_ids(self) -> List[str]:
        """List bid IDs that are in uploaded state but not yet indexed into vector/BM25 stores."""
        bids = [b.bid_id for b in self.list_bids() if b.status == BidLifecycleStatus.UPLOADED]
        return sorted(list(set(bids)))

    def list_failed_bid_ids(self) -> List[str]:
        """List bid IDs that failed parsing, validation, or have empty raw contents."""
        bids = [b.bid_id for b in self.list_bids() if b.status == BidLifecycleStatus.FAILED]
        return sorted(list(set(bids)))


# Global registry singleton
bid_registry = BidRegistry()

