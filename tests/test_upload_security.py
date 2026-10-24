"""Unit and security tests for ZIP upload, extraction, and validation endpoint."""
import io
import zipfile
import shutil
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from rfp_intelligence.api.routes import app
from rfp_intelligence.config import settings

client = TestClient(app)


@pytest.fixture(autouse=True)
def cleanup_temp_bids():
    """Clean up any temporary test bids in data/raw."""
    yield
    for test_dir in ["TestUploadBid", "TestSlipBid", "TestUnseenBid"]:
        p = Path(settings.DATA_RAW_DIR) / test_dir
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)


def test_upload_valid_zip_normalizes_root():
    """A valid zip containing Bid/doc.pdf extracts cleanly without redundant nested folders."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("TestUploadBid/document.pdf", b"%PDF-1.4 sample content")
        zf.writestr("TestUploadBid/subfolder/spec.html", b"<html><body>Spec</body></html>")

    buf.seek(0)
    response = client.post(
        "/upload",
        files={"file": ("TestUploadBid.zip", buf.getvalue(), "application/zip")},
        data={"overwrite": "true"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "success"
    assert data["bid_id"] == "TestUploadBid"
    assert data["total_files"] == 2

    dest_dir = Path(data["destination"])
    assert (dest_dir / "document.pdf").exists()
    assert (dest_dir / "subfolder" / "spec.html").exists()
    # Confirm it was NOT extracted to TestUploadBid/TestUploadBid/document.pdf
    assert not (dest_dir / "TestUploadBid" / "document.pdf").exists()


def test_upload_non_zip_rejected():
    """Non-zip files must be rejected with 400 Bad Request."""
    response = client.post(
        "/upload",
        files={"file": ("malicious.exe", b"not a zip", "application/octet-stream")},
    )
    assert response.status_code == 400
    assert "Invalid file format" in response.json()["detail"]


def test_upload_zip_slip_attack_rejected():
    """Path traversal sequences (Zip Slip) must be rejected."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        # Create an entry with ../ path traversal
        zf.writestr("../../evil.pdf", b"%PDF-1.4 malicious content")

    buf.seek(0)
    response = client.post(
        "/upload",
        files={"file": ("TestSlipBid.zip", buf.getvalue(), "application/zip")},
    )
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "Path traversal detected" in detail or "escapes the allowed raw data directory" in detail


def test_upload_overwrite_protection():
    """Existing bid folder must not be silently overwritten without overwrite=true."""
    # First upload
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("TestUploadBid/doc.pdf", b"%PDF-1.4 file1")
    buf.seek(0)

    res1 = client.post(
        "/upload",
        files={"file": ("TestUploadBid.zip", buf.getvalue(), "application/zip")},
        data={"overwrite": "true"},
    )
    assert res1.status_code == 200

    # Second upload without overwrite -> must fail with 409 Conflict
    buf2 = io.BytesIO()
    with zipfile.ZipFile(buf2, "w") as zf:
        zf.writestr("TestUploadBid/doc2.pdf", b"%PDF-1.4 file2")
    buf2.seek(0)

    res2 = client.post(
        "/upload",
        files={"file": ("TestUploadBid.zip", buf2.getvalue(), "application/zip")},
        data={"overwrite": "false"},
    )
    assert res2.status_code == 409
    assert "already exists" in res2.json()["detail"]


def test_upload_unsupported_extensions_filtered():
    """Executables or scripts inside zip must be filtered with warnings."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("TestUploadBid/good.pdf", b"%PDF-1.4 sample")
        zf.writestr("TestUploadBid/script.sh", b"#!/bin/bash echo bad")
        zf.writestr("TestUploadBid/binary.exe", b"MZbad")
    buf.seek(0)

    res = client.post(
        "/upload",
        files={"file": ("TestUploadBid.zip", buf.getvalue(), "application/zip")},
        data={"overwrite": "true"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total_files"] == 1
    assert len(data["warnings"]) >= 2
