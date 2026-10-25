"""FastAPI routes exposing search, extraction, Q&A, indexing, and secure ZIP upload endpoints."""
import io
import json
import logging
import os
import re
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from rfp_intelligence.agents.graph import run_extraction, run_qa
from rfp_intelligence.config import settings
from rfp_intelligence.ingestion.bid_registry import bid_registry, BidLifecycleStatus
from rfp_intelligence.ingestion.pipeline import IngestionPipeline
from rfp_intelligence.llm.client import LLMService
from rfp_intelligence.observability import get_correlation_id, set_correlation_id
from rfp_intelligence.schemas import BidExtractionResult, QAResponse, SearchResultItem
from rfp_intelligence.search.hybrid_retriever import HybridRetriever

logger = logging.getLogger("rfp_intelligence.api")

app = FastAPI(
    title="RFP Intelligence Platform API",
    description="Intelligent search, multi-agent structured extraction, and cited question answering over RFP documents.",
    version="0.2.0",
)

# Reusable service singletons
retriever = HybridRetriever()
pipeline = IngestionPipeline()
llm = LLMService()

# Limits for secure upload
MAX_ZIP_BYTES = 50 * 1024 * 1024  # 50 MB
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024  # 100 MB
MAX_FILE_COUNT = 500
ALLOWED_EXTENSIONS = {".pdf", ".html", ".htm"}


@app.middleware("http")
async def correlation_and_logging_middleware(request: Request, call_next):
    # Extract or generate correlation ID
    cid = request.headers.get("X-Correlation-ID") or request.headers.get("X-Request-ID") or str(uuid.uuid4())
    set_correlation_id(cid)

    start_time = time.time()
    logger.info(f"Started {request.method} {request.url.path}")

    try:
        response: Response = await call_next(request)
        duration_ms = round((time.time() - start_time) * 1000, 2)
        response.headers["X-Correlation-ID"] = cid
        logger.info(f"Completed {request.method} {request.url.path} status={response.status_code} in {duration_ms}ms")
        return response
    except Exception as exc:
        duration_ms = round((time.time() - start_time) * 1000, 2)
        logger.exception(f"Unhandled error during {request.method} {request.url.path} after {duration_ms}ms: {exc}")
        return JSONResponse(
            status_code=500,
            content={
                "detail": "An internal server error occurred while processing the request.",
                "error_message": str(exc),
                "correlation_id": cid,
                "error_category": type(exc).__name__,
            },
            headers={"X-Correlation-ID": cid},
        )


class IndexRequest(BaseModel):
    input_dir: str = Field(default="data/raw", description="Directory path containing bid folders")
    force: bool = Field(default=False, description="Force re-indexing even if file hash matches")


class ExtractRequest(BaseModel):
    bid_id: str = Field(..., description="ID of the bid to extract (e.g. Bid1, Bid2)")
    save_output: bool = Field(default=True, description="Save extracted JSON to outputs/<bid_id>.json")
    force: bool = Field(default=False, description="Force re-extraction even if cached output exists")
    run_id: Optional[str] = Field(default=None, description="Optional correlation run ID")


class AskRequest(BaseModel):
    question: str = Field(..., description="Natural language question")
    bid_id: Optional[str] = Field(default=None, description="Optional target bid ID")
    run_id: Optional[str] = Field(default=None, description="Optional correlation run ID")


@app.get("/health", tags=["System"])
def health_check():
    """Health check endpoint providing sanitized system and provider status."""
    cid = get_correlation_id()
    manifest = pipeline._load_manifest()
    total_docs = len(manifest)
    total_chunks = sum(m.get("chunk_count", 0) for m in manifest.values())

    # Safely query provider status
    provider_configured = llm.is_configured()
    primary_active = bool(llm.gemini_client)

    return {
        "status": "healthy",
        "service": "rfp-intelligence-platform",
        "version": "0.2.0",
        "correlation_id": cid,
        "primary_model": settings.GEMINI_MODEL,
        "fallback_model": settings.GROQ_MODEL if llm.groq_client else None,
        "embedding_model": settings.EMBEDDING_MODEL,
        "llm_configured": provider_configured,
        "primary_active": primary_active,
        "fallback_active": bool(llm.groq_client),
        "indexed_documents_count": total_docs,
        "indexed_chunks_count": total_chunks,
    }


@app.get("/bids", tags=["Ingestion"])
def list_bids():
    """Retrieve authoritative list of all bids with lifecycle status."""
    cid = get_correlation_id()
    bids_list = bid_registry.list_bids()
    indexed = [b.bid_id for b in bids_list if b.is_ready_for_query]
    valid = [b.bid_id for b in bids_list if b.status != "failed"]
    uploaded = [b.bid_id for b in bids_list if b.status == "uploaded"]
    failed = [b.bid_id for b in bids_list if b.status == "failed"]
    return {
        "status": "success",
        "correlation_id": cid,
        "bids": [b.model_dump() for b in bids_list],
        "indexed_bids": sorted(indexed),
        "valid_bids": sorted(valid),
        "uploaded_bids": sorted(uploaded),
        "failed_bids": sorted(failed),
        "all_bids": [b.bid_id for b in bids_list],
    }


@app.post("/upload", tags=["Ingestion"])
async def upload_bid_zip(
    file: UploadFile = File(..., description="ZIP archive containing bid PDF or HTML documents"),
    bid_id: Optional[str] = Form(None, description="Explicit target bid identifier (e.g. Bid1, Bid2)"),
    overwrite: bool = Form(False, description="Overwrite destination if directory already exists"),
):
    """Securely uploads and extracts a bid ZIP archive into the server data/raw directory."""
    cid = get_correlation_id()
    logger.info(f"Processing upload for file='{file.filename}', bid_id='{bid_id}', overwrite={overwrite}")

    if not file.filename.lower().endswith(".zip"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file format. Only .zip archives are supported.",
        )

    # 1. Read archive bytes with size check
    zip_bytes = bytearray()
    while chunk := await file.read(1024 * 64):
        zip_bytes.extend(chunk)
        if len(zip_bytes) > MAX_ZIP_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Uploaded ZIP exceeds maximum allowed size of {MAX_ZIP_BYTES // (1024 * 1024)}MB.",
            )

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Malformed or corrupted ZIP archive: {e}",
        )

    # 2. Inspect members for security: Zip Bomb & Zip Slip checks
    infolist = zf.infolist()
    if len(infolist) > MAX_FILE_COUNT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Archive contains {len(infolist)} entries, exceeding maximum limit of {MAX_FILE_COUNT}.",
        )

    total_uncompressed = sum(info.file_size for info in infolist)
    if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Uncompressed archive size ({total_uncompressed // (1024 * 1024)}MB) exceeds limit of {MAX_UNCOMPRESSED_BYTES // (1024 * 1024)}MB.",
        )

    # 3. Detect root directory structure
    # Check if all files share a common single root folder (e.g. "Bid1/doc.pdf")
    valid_members = [
        info for info in infolist 
        if not info.is_dir() 
        and not Path(info.filename).name.startswith(".") 
        and "__MACOSX" not in info.filename
    ]

    if not valid_members:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded ZIP archive contains no supported files.",
        )

    # Infer or normalize bid_id canonically
    first_parts = [Path(m.filename).parts[0] for m in valid_members if len(Path(m.filename).parts) > 1]
    common_root = None
    if first_parts and len(set(first_parts)) == 1:
        common_root = first_parts[0]

    # Explicit bid_id wins; otherwise canonical identifier comes from archive filename stem
    if bid_id and bid_id.strip():
        final_bid_id = bid_id.strip()
    else:
        final_bid_id = Path(file.filename).stem

    # Sanitize bid identifier
    final_bid_id = re.sub(r"[^\w\-.]", "_", final_bid_id)

    raw_dir = Path(settings.DATA_RAW_DIR).resolve()
    target_dir = (raw_dir / final_bid_id).resolve()

    # Verify target directory is safely inside raw_dir
    if not str(target_dir).startswith(str(raw_dir)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target destination escapes the allowed raw data directory.",
        )

    if target_dir.exists() and any(target_dir.iterdir()) and not overwrite:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Destination directory for bid '{final_bid_id}' already exists and contains files. Set overwrite=true to replace.",
        )

    target_dir.mkdir(parents=True, exist_ok=True)

    extracted_files = []
    warnings = []

    for info in valid_members:
        member_path = Path(info.filename)
        # Check allowed file extensions
        if member_path.suffix.lower() not in ALLOWED_EXTENSIONS:
            warnings.append(f"Skipped unsupported file: {member_path.name}")
            continue

        # Strip common root directory if present to avoid nested Bid1/Bid1 paths
        rel_parts = list(member_path.parts)
        if common_root and rel_parts[0] == common_root:
            rel_parts = rel_parts[1:]

        if not rel_parts:
            continue

        dest_file = target_dir.joinpath(*rel_parts).resolve()

        # Path traversal guard (Zip Slip)
        if not str(dest_file).startswith(str(target_dir)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Path traversal detected in archive entry: {info.filename}",
            )

        dest_file.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(dest_file, "wb") as dst:
            while chunk := src.read(1024 * 64):
                dst.write(chunk)

        extracted_files.append(str(dest_file.relative_to(target_dir)))

    if not extracted_files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No supported PDF or HTML files were found in the archive. Warnings: {warnings}",
        )

    logger.info(f"Successfully extracted {len(extracted_files)} files into {target_dir}")
    return {
        "status": "success",
        "correlation_id": cid,
        "bid_id": final_bid_id,
        "destination": str(target_dir),
        "files_extracted": extracted_files,
        "total_files": len(extracted_files),
        "total_uncompressed_bytes": total_uncompressed,
        "warnings": warnings,
    }


@app.post("/index", tags=["Ingestion"])
def index_documents(req: IndexRequest):
    """Recursively discover and index bid PDF and HTML documents incrementally."""
    cid = get_correlation_id()
    input_path = Path(req.input_dir)
    if not input_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Directory '{req.input_dir}' not found on server.",
        )

    logger.info(f"Starting document indexing for path='{req.input_dir}' (force={req.force})")
    bid_chunks = pipeline.process_all_bids(input_path, force=req.force, retriever=retriever)
    total_indexed = 0
    per_bid_counts = {}

    for b_id, chunks in bid_chunks.items():
        if chunks:
            retriever.index_chunks(chunks)
            total_indexed += len(chunks)
            per_bid_counts[b_id] = len(chunks)
        else:
            per_bid_counts[b_id] = 0

    manifest = pipeline._load_manifest()

    return {
        "status": "success",
        "correlation_id": cid,
        "bids_discovered": list(bid_chunks.keys()),
        "chunks_indexed": total_indexed,
        "per_bid_indexed": per_bid_counts,
        "total_tracked_documents": len(manifest),
    }


@app.get("/search", response_model=List[SearchResultItem], tags=["Search"])
def search_documents(
    q: str = Query(..., description="Search query string"),
    bid_id: Optional[str] = Query(None, description="Filter by bid ID"),
    doc_type: Optional[str] = Query(None, description="Filter by document type (rfp, addendum, specs, bid_page, affidavit)"),
    addendum_number: Optional[int] = Query(None, description="Filter by addendum number"),
    top_k: int = Query(5, ge=1, le=50, description="Number of results to return"),
    mode: str = Query("hybrid", pattern="^(hybrid|vector|keyword)$", description="Search mode: hybrid, vector, or keyword"),
):
    """Search indexed bid documents with semantic, keyword, or hybrid fusion ranking."""
    if bid_id and bid_id != "All":
        bid_info = bid_registry.get_bid_info(bid_id)
        if bid_info and bid_info.status == BidLifecycleStatus.UPLOADED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Bid '{bid_id}' has been uploaded but not indexed yet. Please run indexing via /index before searching.",
            )

    results = retriever.search(
        query=q,
        bid_id=bid_id,
        doc_type=doc_type,
        addendum_number=addendum_number,
        top_k=top_k,
        mode=mode,
    )
    return results


@app.post("/extract", response_model=BidExtractionResult, tags=["Agents"])
def extract_bid(req: ExtractRequest):
    """Run the multi-agent LangGraph extraction workflow for the specified bid."""
    from rfp_intelligence.llm.client import GeminiError
    cid = req.run_id or get_correlation_id()
    logger.info(f"Initiating extraction for bid='{req.bid_id}' (run_id={cid}, force={req.force})")

    # Guard: ensure bid is indexed before attempting extraction
    bid_info = bid_registry.get_bid_info(req.bid_id)
    if bid_info and bid_info.status == BidLifecycleStatus.UPLOADED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Bid '{req.bid_id}' has been uploaded but not indexed yet. Please run indexing via /index before extracting.",
        )

    out_file = Path(settings.OUTPUTS_DIR) / f"{req.bid_id}.json"

    # Check cached extraction output first unless force re-extraction is requested
    if not req.force and out_file.exists():
        try:
            with open(out_file, "r", encoding="utf-8") as f:
                cached_data = json.load(f)
            if isinstance(cached_data, dict) and cached_data.get("fields"):
                cached_data["cached"] = True
                logger.info(f"Serving cached extraction for bid='{req.bid_id}' from {out_file}")
                return cached_data
        except Exception as ce:
            logger.warning(f"Could not read cached extraction from {out_file}: {ce}")

    try:
        result_dict = run_extraction(
            bid_id=req.bid_id,
            retriever=retriever,
            llm_service=llm,
            run_id=cid,
        )
        result_dict["cached"] = False
        if req.save_output:
            out_file.parent.mkdir(parents=True, exist_ok=True)
            with open(out_file, "w", encoding="utf-8") as f:
                json.dump(result_dict, f, indent=2)
            logger.info(f"Saved extraction output to {out_file}")

        return result_dict
    except GeminiError as ge:
        logger.error(f"Extraction aborted due to Gemini [{ge.category}]: {ge.message}")
        status_code = 429 if ge.is_quota_exhausted else (503 if ge.category == "SERVICE_UNAVAILABLE" else (504 if ge.category == "DEADLINE_EXCEEDED" else 502))
        raise HTTPException(
            status_code=status_code,
            detail={
                "error": f"Extraction aborted: Gemini {ge.category}",
                "message": ge.message,
                "category": ge.category,
                "quota_exhausted": ge.is_quota_exhausted,
                "correlation_id": cid,
            },
        )
    except Exception as e:
        logger.exception(f"Extraction failed for {req.bid_id}: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": f"Extraction failed for {req.bid_id}",
                "message": str(e),
                "correlation_id": cid,
            },
        )


@app.post("/ask", response_model=QAResponse, tags=["Agents"])
def ask_question(req: AskRequest):
    """Answer natural language questions citing evidence passages with full latency tracking."""
    from rfp_intelligence.llm.client import GeminiError
    cid = req.run_id or get_correlation_id()
    logger.info(f"Initiating Q&A for question='{req.question}' target_bid='{req.bid_id}' (run_id={cid})")

    # Guard: ensure bid is indexed if specific bid was requested
    if req.bid_id and req.bid_id != "All":
        bid_info = bid_registry.get_bid_info(req.bid_id)
        if bid_info and bid_info.status == BidLifecycleStatus.UPLOADED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Bid '{req.bid_id}' has been uploaded but not indexed yet. Please run indexing via /index before querying.",
            )

    try:
        response_dict = run_qa(
            question=req.question,
            bid_id=req.bid_id,
            retriever=retriever,
            llm_service=llm,
            run_id=cid,
        )
        if isinstance(response_dict, dict) and response_dict.get("provider_used") == "gemini_error":
            err_cat = response_dict.get("error_category", "UNKNOWN")
            err_msg = response_dict.get("error_details", response_dict.get("answer"))
            is_quota = "quota" in str(err_msg).lower() or err_cat == "QUOTA_EXHAUSTED"
            status_code = 429 if is_quota else (503 if err_cat == "SERVICE_UNAVAILABLE" else (504 if err_cat == "DEADLINE_EXCEEDED" else 502))
            raise HTTPException(
                status_code=status_code,
                detail={
                    "error": f"Gemini provider error ({err_cat})",
                    "message": err_msg,
                    "category": err_cat,
                    "quota_exhausted": is_quota,
                    "correlation_id": cid,
                },
            )
        return response_dict
    except HTTPException:
        raise
    except GeminiError as ge:
        logger.error(f"Q&A aborted due to Gemini [{ge.category}]: {ge.message}")
        status_code = 429 if ge.is_quota_exhausted else (503 if ge.category == "SERVICE_UNAVAILABLE" else (504 if ge.category == "DEADLINE_EXCEEDED" else 502))
        raise HTTPException(
            status_code=status_code,
            detail={
                "error": f"Q&A failed: Gemini {ge.category}",
                "message": ge.message,
                "category": ge.category,
                "quota_exhausted": ge.is_quota_exhausted,
                "correlation_id": cid,
            },
        )
    except Exception as e:
        logger.exception(f"Q&A failed for question '{req.question}': {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": f"Q&A failed for question '{req.question}'",
                "message": str(e),
                "correlation_id": cid,
            },
        )


@app.post("/cache/clear", tags=["Cache"])
def clear_cache():
    """Clear semantic Q&A cache."""
    from rfp_intelligence.search.semantic_cache import SemanticQACache
    cache = SemanticQACache()
    cache.clear()
    return {"status": "success", "message": "Semantic cache cleared successfully"}


@app.get("/telemetry/latest", tags=["Observability"])
def get_latest_telemetry(limit: int = 15):
    """Retrieve recent execution records across all platform operations."""
    from rfp_intelligence.telemetry.tracker import tracker
    records = tracker.get_latest(limit=limit)
    return {"total": len(records), "records": records}


@app.get("/telemetry/export", tags=["Observability"])
def export_telemetry(format: str = "json"):
    """Export execution telemetry records in JSON or CSV format."""
    from fastapi.responses import PlainTextResponse
    from rfp_intelligence.telemetry.tracker import tracker
    if format.lower() == "csv":
        csv_data = tracker.export_csv()
        return PlainTextResponse(csv_data, media_type="text/csv")
    json_data = tracker.export_json()
    return PlainTextResponse(json_data, media_type="application/json")


class GoNoGoRequest(BaseModel):
    bid_id: str
    profile_path: Optional[str] = None


@app.post("/compliance/go-no-go", tags=["Compliance"])
def evaluate_go_no_go(req: GoNoGoRequest):
    """Evaluate procurement suitability (Go/No-Go) for an extracted bid against company capabilities."""
    from rfp_intelligence.compliance.go_no_go import evaluate_bid_suitability
    output_path = Path(settings.OUTPUTS_DIR) / f"{req.bid_id}.json"
    if not output_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Extraction datasheet for '{req.bid_id}' not found. Please extract the bid first.",
        )
    try:
        bid_data = json.loads(output_path.read_text(encoding="utf-8"))
        rec = evaluate_bid_suitability(bid_data=bid_data, profile_path=req.profile_path)
        return rec.model_dump()
    except Exception as e:
        logger.exception(f"Go/No-Go evaluation failed for {req.bid_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


