"""HTTP API client for RFP Intelligence Platform with correlation tracking and timeout management."""
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000"

# Specific timeout profiles (seconds)
TIMEOUT_HEALTH = 5.0
TIMEOUT_SEARCH = 15.0
TIMEOUT_UPLOAD = 35.0
TIMEOUT_QA = 45.0
TIMEOUT_INDEX = 60.0
TIMEOUT_EXTRACT = 180.0


class APIError(Exception):
    """Base exception for API communication errors."""
    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        details: Optional[Any] = None,
        correlation_id: Optional[str] = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details
        self.correlation_id = correlation_id


class _HybridBidList:
    """Descriptor enabling list_available_bids to work dynamically on instance or statically on class."""
    def __get__(self, instance, owner):
        if instance is not None:
            def _instance_bound(raw_dir: str = "data/raw", outputs_dir: str = "outputs", status: str = "indexed"):
                return instance._list_available_bids_impl(raw_dir=raw_dir, outputs_dir=outputs_dir, status=status)
            return _instance_bound
        else:
            def _class_bound(raw_dir: str = "data/raw", outputs_dir: str = "outputs", status: str = "indexed"):
                return owner._list_available_bids_static(raw_dir=raw_dir, outputs_dir=outputs_dir, status=status)
            return _class_bound


class RFPClient:
    """Client for interacting with the RFP Intelligence Platform FastAPI backend."""

    def __init__(self, base_url: Optional[str] = None, timeout: Optional[float] = None):
        self.base_url = (base_url or os.getenv("RFP_API_BASE_URL", DEFAULT_BASE_URL)).rstrip("/")
        self.default_timeout = timeout
        self.last_operation: Dict[str, Any] = {
            "name": "None",
            "duration_ms": 0.0,
            "status": "idle",
            "correlation_id": None,
            "provider_used": None,
            "fallback_triggered": False,
            "error": None,
        }

    def _client(self, timeout: float) -> httpx.Client:
        eff_timeout = self.default_timeout if self.default_timeout is not None else timeout
        return httpx.Client(base_url=self.base_url, timeout=eff_timeout)

    def _parse_correlation_id(self, res: httpx.Response, body_data: Optional[Dict] = None) -> str:
        cid = res.headers.get("X-Correlation-ID")
        if not cid and isinstance(body_data, dict):
            cid = body_data.get("correlation_id") or body_data.get("run_id")
        return cid or str(uuid.uuid4())

    def check_health(self) -> Dict[str, Any]:
        """Check backend health and configuration status."""
        cid = str(uuid.uuid4())
        t0 = time.time()
        try:
            with self._client(TIMEOUT_HEALTH) as client:
                res = client.get("/health", headers={"X-Correlation-ID": cid})
                duration_ms = round((time.time() - t0) * 1000, 2)
                if res.status_code == 200:
                    data = res.json()
                    cid = self._parse_correlation_id(res, data)
                    self.last_operation = {
                        "name": "Health Check",
                        "duration_ms": duration_ms,
                        "status": "success",
                        "correlation_id": cid,
                        "provider_used": data.get("primary_model"),
                        "fallback_triggered": False,
                        "error": None,
                    }
                    return data
                raise APIError(
                    f"Health check failed with status {res.status_code}",
                    status_code=res.status_code,
                    correlation_id=cid,
                )
        except httpx.RequestError as e:
            self.last_operation = {
                "name": "Health Check",
                "duration_ms": round((time.time() - t0) * 1000, 2),
                "status": "error",
                "correlation_id": cid,
                "provider_used": None,
                "fallback_triggered": False,
                "error": str(e),
            }
            raise APIError(f"Cannot connect to backend at {self.base_url}: {e}", correlation_id=cid)

    def is_connected(self) -> bool:
        """Quick boolean connection check."""
        try:
            data = self.check_health()
            return data.get("status") == "healthy"
        except Exception:
            return False

    def upload_bid_zip(
        self,
        file_bytes: bytes,
        filename: str,
        bid_id: Optional[str] = None,
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """Securely upload and extract a bid ZIP archive via the backend."""
        cid = str(uuid.uuid4())
        t0 = time.time()
        files = {"file": (filename, file_bytes, "application/zip")}
        data: Dict[str, Any] = {"overwrite": "true" if overwrite else "false"}
        if bid_id and bid_id.strip():
            data["bid_id"] = bid_id.strip()

        try:
            with self._client(TIMEOUT_UPLOAD) as client:
                res = client.post("/upload", files=files, data=data, headers={"X-Correlation-ID": cid})
                duration_ms = round((time.time() - t0) * 1000, 2)
                body = {}
                try:
                    body = res.json()
                except Exception:
                    body = {"raw": res.text}

                cid = self._parse_correlation_id(res, body if isinstance(body, dict) else None)

                if res.status_code == 200:
                    self.last_operation = {
                        "name": f"Upload ZIP ({filename})",
                        "duration_ms": duration_ms,
                        "status": "success",
                        "correlation_id": cid,
                        "provider_used": None,
                        "fallback_triggered": False,
                        "error": None,
                    }
                    return body

                err_detail = body.get("detail", res.text) if isinstance(body, dict) else res.text
                self.last_operation = {
                    "name": f"Upload ZIP ({filename})",
                    "duration_ms": duration_ms,
                    "status": "error",
                    "correlation_id": cid,
                    "provider_used": None,
                    "fallback_triggered": False,
                    "error": err_detail,
                }
                raise APIError(
                    f"Upload failed ({res.status_code}): {err_detail}",
                    status_code=res.status_code,
                    details=err_detail,
                    correlation_id=cid,
                )
        except httpx.TimeoutException:
            self.last_operation = {
                "name": f"Upload ZIP ({filename})",
                "duration_ms": round((time.time() - t0) * 1000, 2),
                "status": "timeout",
                "correlation_id": cid,
                "provider_used": None,
                "fallback_triggered": False,
                "error": "Upload operation timed out",
            }
            raise APIError("Upload timed out on backend.", correlation_id=cid)
        except httpx.RequestError as e:
            self.last_operation = {
                "name": f"Upload ZIP ({filename})",
                "duration_ms": round((time.time() - t0) * 1000, 2),
                "status": "error",
                "correlation_id": cid,
                "provider_used": None,
                "fallback_triggered": False,
                "error": str(e),
            }
            raise APIError(f"Network error during upload: {e}", correlation_id=cid)

    def search(
        self,
        query: str,
        bid_id: Optional[str] = None,
        doc_type: Optional[str] = None,
        addendum_number: Optional[int] = None,
        top_k: int = 5,
        mode: str = "hybrid",
    ) -> List[Dict[str, Any]]:
        """Search indexed bid documents."""
        cid = str(uuid.uuid4())
        t0 = time.time()
        params: Dict[str, Any] = {"q": query, "top_k": top_k, "mode": mode}
        if bid_id and bid_id != "All":
            params["bid_id"] = bid_id
        if doc_type and doc_type != "All":
            params["doc_type"] = doc_type
        if addendum_number is not None:
            params["addendum_number"] = addendum_number

        try:
            with self._client(TIMEOUT_SEARCH) as client:
                res = client.get("/search", params=params, headers={"X-Correlation-ID": cid})
                duration_ms = round((time.time() - t0) * 1000, 2)
                cid = self._parse_correlation_id(res)

                if res.status_code == 200:
                    results = res.json()
                    self.last_operation = {
                        "name": f"Search: '{query[:25]}...'",
                        "duration_ms": duration_ms,
                        "status": "success",
                        "correlation_id": cid,
                        "provider_used": "Local RRF",
                        "fallback_triggered": False,
                        "error": None,
                    }
                    return results

                raise APIError(
                    f"Search failed with status {res.status_code}: {res.text}",
                    status_code=res.status_code,
                    details=res.text,
                    correlation_id=cid,
                )
        except httpx.TimeoutException:
            raise APIError("Search timed out.", correlation_id=cid)
        except httpx.RequestError as e:
            raise APIError(f"Network error during search: {e}", correlation_id=cid)

    def ask(self, question: str, bid_id: Optional[str] = None) -> Dict[str, Any]:
        """Ask a natural-language question over bid documents with citations."""
        cid = str(uuid.uuid4())
        t0 = time.time()
        payload: Dict[str, Any] = {"question": question, "run_id": cid}
        if bid_id and bid_id != "All":
            payload["bid_id"] = bid_id

        try:
            with self._client(TIMEOUT_QA) as client:
                res = client.post("/ask", json=payload, headers={"X-Correlation-ID": cid})
                duration_ms = round((time.time() - t0) * 1000, 2)

                body = {}
                try:
                    body = res.json()
                except Exception:
                    body = {"raw": res.text}

                cid = self._parse_correlation_id(res, body if isinstance(body, dict) else None)

                if res.status_code == 200:
                    self.last_operation = {
                        "name": f"Ask Q&A: '{question[:25]}...'",
                        "duration_ms": duration_ms,
                        "status": "success",
                        "correlation_id": cid,
                        "provider_used": body.get("provider_used"),
                        "fallback_triggered": body.get("fallback_triggered", False),
                        "error": None,
                    }
                    return body

                err_detail = body.get("detail", res.text) if isinstance(body, dict) else res.text
                self.last_operation = {
                    "name": f"Ask Q&A: '{question[:25]}...'",
                    "duration_ms": duration_ms,
                    "status": "error",
                    "correlation_id": cid,
                    "provider_used": None,
                    "fallback_triggered": False,
                    "error": err_detail,
                }
                raise APIError(
                    f"Q&A failed ({res.status_code}): {err_detail}",
                    status_code=res.status_code,
                    details=err_detail,
                    correlation_id=cid,
                )
        except httpx.TimeoutException:
            self.last_operation = {
                "name": f"Ask Q&A: '{question[:25]}...'",
                "duration_ms": round((time.time() - t0) * 1000, 2),
                "status": "timeout",
                "correlation_id": cid,
                "provider_used": None,
                "fallback_triggered": False,
                "error": f"Q&A timed out after {TIMEOUT_QA}s",
            }
            raise APIError(f"Network error during Q&A: operation timed out after {TIMEOUT_QA}s.", correlation_id=cid)
        except httpx.RequestError as e:
            self.last_operation = {
                "name": f"Ask Q&A: '{question[:25]}...'",
                "duration_ms": round((time.time() - t0) * 1000, 2),
                "status": "error",
                "correlation_id": cid,
                "provider_used": None,
                "fallback_triggered": False,
                "error": str(e),
            }
            raise APIError(f"Network error during Q&A: {e}", correlation_id=cid)

    def extract(self, bid_id: str, save_output: bool = True, force: bool = False, run_id: Optional[str] = None) -> Dict[str, Any]:
        """Run structured 20-field extraction workflow for a bid."""
        cid = run_id or str(uuid.uuid4())
        t0 = time.time()
        payload = {"bid_id": bid_id, "save_output": save_output, "force": force, "run_id": cid}

        try:
            with self._client(TIMEOUT_EXTRACT) as client:
                res = client.post("/extract", json=payload, headers={"X-Correlation-ID": cid})
                duration_ms = round((time.time() - t0) * 1000, 2)

                body = {}
                try:
                    body = res.json()
                except Exception:
                    body = {"raw": res.text}

                cid = self._parse_correlation_id(res, body if isinstance(body, dict) else None)

                if res.status_code == 200:
                    is_cached = bool(isinstance(body, dict) and body.get("cached"))
                    self.last_operation = {
                        "name": f"Extraction: {bid_id}" + (" (Cached)" if is_cached else ""),
                        "duration_ms": duration_ms,
                        "status": "success",
                        "correlation_id": cid,
                        "provider_used": "Cache" if is_cached else "Gemini/Groq",
                        "fallback_triggered": False,
                        "error": None,
                    }
                    return body

                err_detail = body.get("detail", res.text) if isinstance(body, dict) else res.text
                self.last_operation = {
                    "name": f"Extraction: {bid_id}",
                    "duration_ms": duration_ms,
                    "status": "error",
                    "correlation_id": cid,
                    "provider_used": None,
                    "fallback_triggered": False,
                    "error": err_detail,
                }
                raise APIError(
                    f"Extraction failed ({res.status_code}): {err_detail}",
                    status_code=res.status_code,
                    details=err_detail,
                    correlation_id=cid,
                )
        except httpx.TimeoutException:
            raise APIError(f"Extraction timed out after {TIMEOUT_EXTRACT}s.", correlation_id=cid)
        except httpx.RequestError as e:
            raise APIError(f"Network error during extraction: {e}", correlation_id=cid)

    def index(self, input_dir: str = "data/raw", force: bool = False) -> Dict[str, Any]:
        """Trigger document indexing on backend."""
        cid = str(uuid.uuid4())
        t0 = time.time()
        payload = {"input_dir": input_dir, "force": force}

        try:
            with self._client(TIMEOUT_INDEX) as client:
                res = client.post("/index", json=payload, headers={"X-Correlation-ID": cid})
                duration_ms = round((time.time() - t0) * 1000, 2)

                body = {}
                try:
                    body = res.json()
                except Exception:
                    body = {"raw": res.text}

                cid = self._parse_correlation_id(res, body if isinstance(body, dict) else None)

                if res.status_code == 200:
                    self.last_operation = {
                        "name": "Index Documents",
                        "duration_ms": duration_ms,
                        "status": "success",
                        "correlation_id": cid,
                        "provider_used": None,
                        "fallback_triggered": False,
                        "error": None,
                    }
                    return body

                err_detail = body.get("detail", res.text) if isinstance(body, dict) else res.text
                self.last_operation = {
                    "name": "Index Documents",
                    "duration_ms": duration_ms,
                    "status": "error",
                    "correlation_id": cid,
                    "provider_used": None,
                    "fallback_triggered": False,
                    "error": err_detail,
                }
                raise APIError(
                    f"Indexing failed ({res.status_code}): {err_detail}",
                    status_code=res.status_code,
                    details=err_detail,
                    correlation_id=cid,
                )
        except httpx.TimeoutException:
            raise APIError(f"Indexing timed out after {TIMEOUT_INDEX}s.", correlation_id=cid)
        except httpx.RequestError as e:
            raise APIError(f"Network error during indexing: {e}", correlation_id=cid)

    @staticmethod
    def load_local_extraction(bid_id: str, outputs_dir: str = "outputs") -> Optional[Dict[str, Any]]:
        """Load locally cached extraction output if available."""
        file_path = Path(outputs_dir) / f"{bid_id}.json"
        if file_path.exists():
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return None
        return None

    @staticmethod
    def load_manifest(manifest_path: str = "data/index/manifest.json") -> Optional[Dict[str, Any]]:
        """Load index manifest metadata if present on disk."""
        path = Path(manifest_path)
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return None
        return None

    def get_bids(self) -> Dict[str, Any]:
        """Fetch authoritative bid registry records from backend with local fallback."""
        try:
            with self._client(TIMEOUT_HEALTH) as client:
                res = client.get("/bids")
                if res.status_code == 200:
                    return res.json()
        except Exception:
            pass
        # Local fallback using BidRegistry
        try:
            from rfp_intelligence.ingestion.bid_registry import bid_registry
            bids_list = bid_registry.list_bids()
            indexed = [b.bid_id for b in bids_list if b.is_ready_for_query]
            return {
                "status": "success",
                "bids": [b.model_dump() for b in bids_list],
                "indexed_bids": sorted(indexed),
                "all_bids": [b.bid_id for b in bids_list],
            }
        except Exception:
            p_raw = Path(raw_dir)
            raw_bids = (
                [d.name for d in p_raw.iterdir() if d.is_dir() and not d.name.startswith(".")]
                if p_raw.exists()
                else []
            )
            return {
                "status": "fallback",
                "bids": [],
                "indexed_bids": sorted(raw_bids),
                "all_bids": sorted(raw_bids),
            }

    @staticmethod
    def _list_bids_from_registry(raw_dir: str, outputs_dir: str, status: str) -> List[str]:
        try:
            from rfp_intelligence.ingestion.bid_registry import BidRegistry
            registry = BidRegistry(raw_dir=raw_dir, outputs_dir=outputs_dir)
            if not registry.manifest_path.exists() or status == "all":
                return registry.list_all_bid_ids()
            if status == "indexed":
                return registry.list_indexed_bid_ids()
            elif status == "extracted":
                return registry.list_extracted_bid_ids()
            elif status == "valid":
                return registry.list_valid_bid_ids()
            elif status == "uploaded":
                return registry.list_uploaded_bid_ids()
            elif status == "failed":
                return registry.list_failed_bid_ids()
            return registry.list_all_bid_ids()
        except Exception:
            pass

        # Direct directory discovery fallback
        bids = set()
        p_raw = Path(raw_dir)
        if p_raw.exists():
            for d in p_raw.iterdir():
                if d.is_dir() and not d.name.startswith("."):
                    bids.add(d.name)
        if status in ("all", "valid", "uploaded") and bids:
            return sorted(list(bids))
        p_out = Path(outputs_dir)
        if p_out.exists():
            for f in p_out.glob("*.json"):
                if f.stem not in ("comparison", "manifest", "telemetry"):
                    bids.add(f.stem)
        return sorted(list(bids))

    def _list_available_bids_impl(
        self,
        raw_dir: str = "data/raw",
        outputs_dir: str = "outputs",
        status: str = "indexed",
    ) -> List[str]:
        # If custom paths are supplied (e.g. isolated unit tests), query registry directly
        if raw_dir != "data/raw" or outputs_dir != "outputs":
            return RFPClient._list_bids_from_registry(raw_dir, outputs_dir, status)

        # Attempt to fetch authoritative state from live backend
        try:
            payload = self.get_bids()
            if payload and payload.get("status") == "success":
                bids_info = payload.get("bids", [])
                if status == "indexed":
                    if "indexed_bids" in payload:
                        return payload["indexed_bids"]
                    return sorted([b["bid_id"] for b in bids_info if b.get("is_ready_for_query")])
                elif status == "extracted":
                    return sorted([b["bid_id"] for b in bids_info if b.get("has_extraction")])
                elif status == "valid":
                    if "valid_bids" in payload:
                        return payload["valid_bids"]
                    return sorted([b["bid_id"] for b in bids_info if b.get("status") != "failed"])
                elif status == "uploaded":
                    if "uploaded_bids" in payload:
                        return payload["uploaded_bids"]
                    return sorted([b["bid_id"] for b in bids_info if b.get("status") == "uploaded"])
                elif status == "failed":
                    if "failed_bids" in payload:
                        return payload["failed_bids"]
                    return sorted([b["bid_id"] for b in bids_info if b.get("status") == "failed"])
                elif status == "all":
                    if "all_bids" in payload:
                        return payload["all_bids"]
                    return sorted([b["bid_id"] for b in bids_info])
        except Exception:
            pass

        return RFPClient._list_bids_from_registry(raw_dir, outputs_dir, status)

    @staticmethod
    def _list_available_bids_static(
        raw_dir: str = "data/raw",
        outputs_dir: str = "outputs",
        status: str = "indexed",
    ) -> List[str]:
        if raw_dir == "data/raw" and outputs_dir == "outputs":
            try:
                temp_client = RFPClient()
                payload = temp_client.get_bids()
                if payload and payload.get("status") == "success":
                    bids_info = payload.get("bids", [])
                    if status == "indexed":
                        if "indexed_bids" in payload:
                            return payload["indexed_bids"]
                        return sorted([b["bid_id"] for b in bids_info if b.get("is_ready_for_query")])
                    elif status == "valid":
                        if "valid_bids" in payload:
                            return payload["valid_bids"]
                        return sorted([b["bid_id"] for b in bids_info if b.get("status") != "failed"])
                    elif status == "extracted":
                        return sorted([b["bid_id"] for b in bids_info if b.get("has_extraction")])
                    elif status == "uploaded":
                        if "uploaded_bids" in payload:
                            return payload["uploaded_bids"]
                        return sorted([b["bid_id"] for b in bids_info if b.get("status") == "uploaded"])
                    elif status == "failed":
                        if "failed_bids" in payload:
                            return payload["failed_bids"]
                        return sorted([b["bid_id"] for b in bids_info if b.get("status") == "failed"])
                    elif status == "all":
                        if "all_bids" in payload:
                            return payload["all_bids"]
                        return sorted([b["bid_id"] for b in bids_info])
            except Exception:
                pass
        return RFPClient._list_bids_from_registry(raw_dir, outputs_dir, status)

    list_available_bids = _HybridBidList()

    def get_telemetry_latest(self, limit: int = 15) -> Dict[str, Any]:
        """Fetch latest telemetry records from backend."""
        try:
            with self._client(10) as client:
                res = client.get(f"/telemetry/latest?limit={limit}")
                if res.status_code == 200:
                    return res.json()
        except Exception:
            pass
        # Fallback to local SQLite if backend not accessible directly
        try:
            from rfp_intelligence.telemetry.tracker import tracker
            records = tracker.get_latest(limit=limit)
            return {"total": len(records), "records": records}
        except Exception:
            return {"total": 0, "records": []}

    def clear_cache(self) -> Dict[str, Any]:
        """Clear the semantic Q&A cache."""
        try:
            with self._client(10) as client:
                res = client.post("/cache/clear")
                if res.status_code == 200:
                    return res.json()
        except Exception:
            pass
        try:
            from rfp_intelligence.search.semantic_cache import SemanticQACache
            cache = SemanticQACache()
            cache.clear()
            return {"status": "success", "message": "Local cache cleared"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def evaluate_go_no_go(
        self,
        bid_id: str,
        profile_path: Optional[str] = None,
        company_profile_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Evaluate procurement suitability for a given bid."""
        effective_profile = company_profile_path or profile_path
        try:
            with self._client(15) as client:
                res = client.post("/compliance/go-no-go", json={"bid_id": bid_id, "profile_path": effective_profile})
                if res.status_code == 200:
                    return res.json()
        except Exception:
            pass
        # Fallback to direct library evaluation
        from rfp_intelligence.compliance.go_no_go import evaluate_bid_suitability
        data = self.load_local_extraction(bid_id)
        if not data:
            raise APIError(f"Extraction for {bid_id} not found. Please extract first.")
        rec = evaluate_bid_suitability(bid_data=data, profile_path=effective_profile)
        return rec.model_dump()

