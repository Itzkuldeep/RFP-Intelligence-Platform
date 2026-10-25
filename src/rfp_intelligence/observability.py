"""Structured logging, correlation tracking, and execution trace observability."""
import json
import logging
from logging.handlers import RotatingFileHandler
import sys
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from rfp_intelligence.config import settings

# Context variable for tracking request/correlation ID across asynchronous and sync calls
correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="-")

def get_correlation_id() -> str:
    return correlation_id_ctx.get()

def set_correlation_id(cid: str) -> None:
    correlation_id_ctx.set(cid)

class CorrelationFilter(logging.Filter):
    """Injects current correlation_id into LogRecord attributes."""
    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = get_correlation_id()
        return True

# Ensure log directory exists
logs_dir = Path(settings.LOGS_DIR)
logs_dir.mkdir(parents=True, exist_ok=True)
app_log_path = logs_dir / "app.log"

# Setup root logger with console and rotating file handler
log_level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
root_logger = logging.getLogger()
root_logger.setLevel(log_level)

# Format with correlation ID
log_format = "%(asctime)s [%(levelname)s] [%(name)s] [%(correlation_id)s] %(message)s"
formatter = logging.Formatter(log_format)
corr_filter = CorrelationFilter()

# Avoid duplicate handlers if reloaded
if not any(isinstance(h, RotatingFileHandler) and Path(getattr(h, "baseFilename", "")) == app_log_path.resolve() for h in root_logger.handlers):
    file_handler = RotatingFileHandler(app_log_path, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8")
    file_handler.setLevel(log_level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(corr_filter)
    root_logger.addHandler(file_handler)

# Ensure console handler also has filter and formatter
has_stream = any(isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler) for h in root_logger.handlers)
if not has_stream:
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(corr_filter)
    root_logger.addHandler(console_handler)
else:
    for h in root_logger.handlers:
        if isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler):
            h.setFormatter(formatter)
            h.addFilter(corr_filter)

logger = logging.getLogger("rfp_intelligence")


class ExecutionTracer:
    """Records structured JSONL execution traces for workflow runs to logs/agents.jsonl."""

    def __init__(self, trace_file: Optional[str] = None):
        if trace_file:
            self.trace_file = Path(trace_file)
        else:
            self.trace_file = Path(settings.LOGS_DIR) / "agents.jsonl"
        self.trace_file.parent.mkdir(parents=True, exist_ok=True)

    def log_step(
        self,
        run_id: str,
        agent_name: str,
        step: str,
        input_data: Any,
        output_data: Any,
        start_time: float,
        retry_count: int = 0,
        error: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None,
    ):
        duration_ms = round((time.time() - start_time) * 1000, 2)
        
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "run_id": run_id,
            "agent_name": agent_name,
            "step": step,
            "duration_ms": duration_ms,
            "retry_count": retry_count,
            "error": error,
            "input_summary": self._summarize(input_data),
            "output_summary": self._summarize(output_data),
        }
        if extra:
            record["extra"] = extra

        try:
            with open(self.trace_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, default=str) + "\n")
        except Exception as e:
            logger.warning(f"Failed to append to trace file {self.trace_file}: {e}")

    def _summarize(self, obj: Any) -> Any:
        if obj is None:
            return None
        if isinstance(obj, (int, float, bool)):
            return obj
        if isinstance(obj, str):
            if len(obj) > 300:
                return obj[:300] + f"... [truncated {len(obj)} chars]"
            return obj
        if isinstance(obj, list):
            return [self._summarize(x) for x in obj[:5]]
        if isinstance(obj, dict):
            return {k: self._summarize(v) for k, v in list(obj.items())[:10]}
        return str(obj)[:300]

tracer = ExecutionTracer()
