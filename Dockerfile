# Multi-stage Dockerfile for RFP Intelligence Platform
# Stage 1: Base image with shared system dependencies and Python packages
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH="/app/src:/app"

# Install system dependencies (including poppler and tesseract for PDF/OCR processing)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    tesseract-ocr \
    tesseract-ocr-eng \
    libmupdf-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy dependency specifications first for layer caching
COPY requirements.txt pyproject.toml ./
RUN pip install --upgrade pip && \
    pip install -r requirements.txt && \
    pip install -e .

# Copy application source code and configuration
COPY src/ /app/src/
COPY ui/ /app/ui/
COPY config/ /app/config/
COPY eval/ /app/eval/
COPY scripts/ /app/scripts/
COPY main.py streamlit_app.py BRAIN.md README.md ./

# Create runtime directories (will be mounted as persistent volumes)
RUN mkdir -p /app/data/raw /app/data/index/chroma /app/data/index/bm25 \
             /app/outputs /app/reports /app/logs

# -------------------------------------------------------------
# Stage 2: FastAPI Backend API Service
# -------------------------------------------------------------
FROM base AS api

ENV API_HOST=0.0.0.0 \
    API_PORT=8000

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["python", "main.py", "serve"]

# -------------------------------------------------------------
# Stage 3: Streamlit Frontend UI Service
# -------------------------------------------------------------
FROM base AS ui

ENV RFP_API_BASE_URL="http://api:8000" \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_HEADLESS=true

EXPOSE 8501

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0"]
