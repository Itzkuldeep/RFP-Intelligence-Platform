"""Configuration management for RFP Intelligence Platform."""
from typing import Optional
from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import Field
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    # LLM Settings (Google Gemini primary, Groq fallback)
    GEMINI_API_KEY: str = Field(default="", description="Google Gemini API key")
    GEMINI_MODEL: str = Field(default="gemini-flash-lite-latest", description="Gemini model identifier")
    GROQ_API_KEY: str = Field(default="", description="Groq API key for fast fallback")
    GROQ_MODEL: str = Field(default="qwen/qwen3.8-27b", description="Groq model identifier")
    LLM_TIMEOUT: int = Field(default=25, description="LLM call timeout in seconds")
    LLM_MAX_RETRIES: int = Field(default=1, description="Max retries before fallback")
    TEMPERATURE: float = Field(default=0.0, description="Sampling temperature")

    # Embedding & Retrieval Settings
    EMBEDDING_MODEL: str = Field(default="all-MiniLM-L6-v2", description="HuggingFace local embedding model")
    CHROMA_PERSIST_DIR: str = Field(default="data/index/chroma", description="Path to ChromaDB directory")
    BM25_PERSIST_DIR: str = Field(default="data/index/bm25", description="Path to BM25 index directory")
    CHUNK_SIZE: int = Field(default=600, description="Approximate chunk target size in tokens")
    CHUNK_OVERLAP: int = Field(default=80, description="Chunk overlap in tokens")
    TESSERACT_PATH: Optional[str] = Field(default=None, description="Optional custom path to tesseract executable")

    # Storage paths
    DATA_RAW_DIR: str = Field(default="data/raw", description="Directory containing raw bid folders")
    OUTPUTS_DIR: str = Field(default="outputs", description="Directory for extracted bid outputs")
    REPORTS_DIR: str = Field(default="reports", description="Directory for evaluation & trace reports")
    LOGS_DIR: str = Field(default="logs", description="Directory for system and agent logs")

    # API & Logging
    API_HOST: str = Field(default="0.0.0.0", description="FastAPI host")
    API_PORT: int = Field(default=8000, description="FastAPI port")
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")

    # Semantic Cache & Telemetry
    SEMANTIC_CACHE_ENABLED: bool = Field(default=True, description="Enable semantic caching for repeated queries")
    SEMANTIC_CACHE_SIMILARITY_THRESHOLD: float = Field(default=0.88, description="Conservative cosine similarity threshold")
    SEMANTIC_CACHE_TTL_SECONDS: int = Field(default=86400, description="Cache entry TTL in seconds (default 24h)")
    TELEMETRY_DB_PATH: str = Field(default="data/telemetry.db", description="SQLite telemetry storage path")
    TELEMETRY_RETENTION_MAX_RECORDS: int = Field(default=5000, description="Maximum telemetry records to retain")

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

settings = Settings()

# Ensure standard working directories exist
for p in [settings.DATA_RAW_DIR, settings.OUTPUTS_DIR, settings.REPORTS_DIR, settings.CHROMA_PERSIST_DIR, settings.BM25_PERSIST_DIR, settings.LOGS_DIR]:
    Path(p).mkdir(parents=True, exist_ok=True)

