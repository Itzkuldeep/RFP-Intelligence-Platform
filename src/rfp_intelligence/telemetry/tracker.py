"""Unified execution record and cost/latency tracking per run using persistent SQLite."""
import csv
import io
import json
import logging
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from rfp_intelligence.config import settings

logger = logging.getLogger("rfp_intelligence.telemetry.tracker")

# Verified pricing per 1,000,000 tokens (USD)
MODEL_PRICING = {
    "gemini-3.5-flash": {"input_per_m": 0.075, "output_per_m": 0.30},
    "gemini-1.5-flash": {"input_per_m": 0.075, "output_per_m": 0.30},
    "gemini-1.5-pro": {"input_per_m": 1.25, "output_per_m": 5.00},
    "gemini-2.0-flash": {"input_per_m": 0.10, "output_per_m": 0.40},
}

class TelemetryTracker:
    """Records unified execution telemetry across API, LangGraph, LLM, search, and caching."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or settings.TELEMETRY_DB_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._lock:
            with self._get_connection() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS execution_records (
                        run_id TEXT PRIMARY KEY,
                        request_id TEXT,
                        operation_type TEXT NOT NULL,
                        bid_scope TEXT,
                        start_time TEXT NOT NULL,
                        end_time TEXT NOT NULL,
                        total_elapsed_ms REAL NOT NULL,
                        retrieval_ms REAL DEFAULT 0.0,
                        llm_ms REAL DEFAULT 0.0,
                        cache_lookup_ms REAL DEFAULT 0.0,
                        cache_hit INTEGER DEFAULT 0,
                        cache_hit_type TEXT,
                        retrieved_chunks_count INTEGER DEFAULT 0,
                        llm_call_count INTEGER DEFAULT 0,
                        provider TEXT,
                        model TEXT,
                        input_tokens INTEGER,
                        output_tokens INTEGER,
                        estimated_cost_usd REAL,
                        cost_status TEXT,
                        validation_passed INTEGER,
                        validation_failed INTEGER,
                        status TEXT NOT NULL,
                        error_category TEXT,
                        details_json TEXT,
                        created_at REAL NOT NULL
                    )
                """)
                conn.execute("CREATE INDEX IF NOT EXISTS idx_records_created ON execution_records(created_at)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_records_op ON execution_records(operation_type)")
                conn.commit()

    @staticmethod
    def calculate_cost(
        model: str,
        input_tokens: Optional[int],
        output_tokens: Optional[int],
        is_cache_hit: bool = False,
    ) -> Tuple[Optional[float], str]:
        """Calculates verified estimated cost in USD. Returns (cost, status_explanation)."""
        if is_cache_hit:
            return 0.0, "Zero cost (cache hit, 0 LLM calls)"

        if input_tokens is None and output_tokens is None:
            return None, "Token counts not reported by provider"

        pricing = MODEL_PRICING.get(model.lower())
        if not pricing:
            return None, f"No verified pricing schedule for model '{model}'"

        in_cost = ((input_tokens or 0) / 1_000_000.0) * pricing["input_per_m"]
        out_cost = ((output_tokens or 0) / 1_000_000.0) * pricing["output_per_m"]
        total = round(in_cost + out_cost, 6)
        return total, "Estimated based on verified provider pricing"

    def record_execution(
        self,
        run_id: str,
        operation_type: str,
        start_time: float,
        end_time: float,
        bid_scope: Optional[str] = None,
        request_id: Optional[str] = None,
        retrieval_ms: float = 0.0,
        llm_ms: float = 0.0,
        cache_lookup_ms: float = 0.0,
        cache_hit: bool = False,
        cache_hit_type: Optional[str] = None,
        retrieved_chunks_count: int = 0,
        llm_call_count: int = 1,
        provider: str = "gemini",
        model: Optional[str] = None,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        validation_passed: Optional[int] = None,
        validation_failed: Optional[int] = None,
        status: str = "completed",
        error_category: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Record execution run with correlated timing, cost, and validation metrics."""
        model_name = model or settings.GEMINI_MODEL
        total_elapsed_ms = round((end_time - start_time) * 1000, 2)
        start_iso = datetime.fromtimestamp(start_time, timezone.utc).isoformat()
        end_iso = datetime.fromtimestamp(end_time, timezone.utc).isoformat()

        if cache_hit:
            llm_call_count = 0

        cost, cost_status = self.calculate_cost(
            model=model_name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            is_cache_hit=cache_hit,
        )

        record = {
            "run_id": run_id,
            "request_id": request_id or run_id,
            "operation_type": operation_type,
            "bid_scope": bid_scope or "ALL",
            "start_time": start_iso,
            "end_time": end_iso,
            "total_elapsed_ms": total_elapsed_ms,
            "retrieval_ms": round(retrieval_ms, 2),
            "llm_ms": round(llm_ms, 2),
            "cache_lookup_ms": round(cache_lookup_ms, 2),
            "cache_hit": 1 if cache_hit else 0,
            "cache_hit_type": cache_hit_type,
            "retrieved_chunks_count": retrieved_chunks_count,
            "llm_call_count": llm_call_count,
            "provider": provider,
            "model": model_name,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_cost_usd": cost,
            "cost_status": cost_status,
            "validation_passed": validation_passed,
            "validation_failed": validation_failed,
            "status": status,
            "error_category": error_category,
            "details_json": json.dumps(details or {}),
            "created_at": end_time,
        }

        with self._lock:
            with self._get_connection() as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO execution_records (
                        run_id, request_id, operation_type, bid_scope, start_time, end_time,
                        total_elapsed_ms, retrieval_ms, llm_ms, cache_lookup_ms, cache_hit,
                        cache_hit_type, retrieved_chunks_count, llm_call_count, provider,
                        model, input_tokens, output_tokens, estimated_cost_usd, cost_status,
                        validation_passed, validation_failed, status, error_category, details_json, created_at
                    ) VALUES (
                        :run_id, :request_id, :operation_type, :bid_scope, :start_time, :end_time,
                        :total_elapsed_ms, :retrieval_ms, :llm_ms, :cache_lookup_ms, :cache_hit,
                        :cache_hit_type, :retrieved_chunks_count, :llm_call_count, :provider,
                        :model, :input_tokens, :output_tokens, :estimated_cost_usd, :cost_status,
                        :validation_passed, :validation_failed, :status, :error_category, :details_json, :created_at
                    )
                """, record)
                conn.commit()

            self._enforce_retention()

        return record

    def _enforce_retention(self):
        """Trim old records exceeding configured maximum retention."""
        max_records = settings.TELEMETRY_RETENTION_MAX_RECORDS
        try:
            with self._get_connection() as conn:
                conn.execute("""
                    DELETE FROM execution_records
                    WHERE run_id NOT IN (
                        SELECT run_id FROM execution_records
                        ORDER BY created_at DESC
                        LIMIT ?
                    )
                """, (max_records,))
                conn.commit()
        except Exception as e:
            logger.debug(f"Retention enforcement non-critical error: {e}")

    def get_latest(self, limit: int = 15) -> List[Dict[str, Any]]:
        """Fetch latest execution records."""
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute("""
                    SELECT * FROM execution_records
                    ORDER BY created_at DESC
                    LIMIT ?
                """, (limit,))
                return [dict(row) for row in cursor.fetchall()]

    def get_by_run_id(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a specific execution record by run ID."""
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute("SELECT * FROM execution_records WHERE run_id = ?", (run_id,))
                row = cursor.fetchone()
                return dict(row) if row else None

    def export_json(self, file_path: Optional[str] = None) -> str:
        """Export all telemetry records to JSON."""
        records = self.get_latest(limit=settings.TELEMETRY_RETENTION_MAX_RECORDS)
        content = json.dumps(records, indent=2)
        if file_path:
            p = Path(file_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        return content

    def export_csv(self, file_path: Optional[str] = None) -> str:
        """Export all telemetry records to CSV."""
        records = self.get_latest(limit=settings.TELEMETRY_RETENTION_MAX_RECORDS)
        if not records:
            return ""

        output = io.StringIO()
        fieldnames = list(records[0].keys())
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            writer.writerow(r)

        csv_str = output.getvalue()
        if file_path:
            p = Path(file_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(csv_str, encoding="utf-8")
        return csv_str


# Global singleton instance
tracker = TelemetryTracker()
