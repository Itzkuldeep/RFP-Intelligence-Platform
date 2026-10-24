"""Pytest configuration ensuring test runs do not pollute production Chroma cache."""
import pytest
from rfp_intelligence.config import settings

@pytest.fixture(autouse=True)
def isolate_test_environment(monkeypatch, request):
    """Disable semantic cache by default across test suite unless explicitly testing cache."""
    if "test_semantic_cache" not in str(request.node.fspath):
        monkeypatch.setattr(settings, "SEMANTIC_CACHE_ENABLED", False)
