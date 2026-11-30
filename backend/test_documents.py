"""Automated Test Suite for Document Ingestion, Storage & Deduplication.

Tests all required document operations:
1. Valid uploads (PDF & Plain text)
2. Invalid file types (415)
3. Empty files (400)
4. Corrupt PDFs (400)
5. Duplicate detection via SHA-256 (409)
6. Size limit enforcement (413)
7. Document listing (no text leakage in summary)
8. Document detail retrieval
9. Document deletion and disk cleanup
10. Ensuring health/status endpoints do not expose document contents

All tests use temporary directories and temporary SQLite databases.
"""

import os
import sys
import io
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
from pypdf import PdfWriter
import main
from document_service import DocumentService


class TestDocumentIngestion(unittest.TestCase):

    def setUp(self):
        # Create temporary isolated directory for data/database/storage
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = self.temp_dir.name

        # Create isolated DocumentService with a small size limit for testing (100 KB)
        self.test_service = DocumentService(
            data_dir=self.data_dir,
            max_bytes=100 * 1024  # 100 KB
        )

        # Patch main's document_service with isolated instance
        self.orig_service = main.document_service
        main.document_service = self.test_service
        self.client = TestClient(main.app)

    def tearDown(self):
        main.document_service = self.orig_service
        self.temp_dir.cleanup()

    def _create_sample_pdf(self) -> bytes:
        """Create a valid in-memory PDF."""
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        buf = io.BytesIO()
        writer.write(buf)
        return buf.getvalue()

    def test_upload_valid_text_file(self):
        """Test uploading a valid plain-text document."""
        text_content = "Lease Agreement: Rent of $1,500 due on 1st of every month."
        file_bytes = text_content.encode("utf-8")

        response = self.client.post(
            "/api/documents/upload",
            files={"file": ("lease_agreement.txt", file_bytes, "text/plain")}
        )

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["original_filename"], "lease_agreement.txt")
        self.assertEqual(data["file_type"], "txt")
        self.assertEqual(data["file_size"], len(file_bytes))
        self.assertEqual(data["char_count"], len(text_content))
        self.assertEqual(data["page_count"], 1)
        self.assertEqual(data["processing_status"], "processed")
        self.assertTrue(len(data["sha256_hash"]) == 64)

    def test_upload_valid_pdf_file(self):
        """Test uploading a valid PDF document."""
        pdf_bytes = self._create_sample_pdf()

        response = self.client.post(
            "/api/documents/upload",
            files={"file": ("invoice.pdf", pdf_bytes, "application/pdf")}
        )

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["original_filename"], "invoice.pdf")
        self.assertEqual(data["file_type"], "pdf")
        self.assertEqual(data["file_size"], len(pdf_bytes))
        self.assertEqual(data["page_count"], 1)
        self.assertEqual(data["processing_status"], "processed")

    def test_upload_empty_file(self):
        """Test 400 Bad Request when uploading empty file."""
        response = self.client.post(
            "/api/documents/upload",
            files={"file": ("empty.txt", b"", "text/plain")}
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertEqual(data["detail"]["error"], "Empty File")

    def test_upload_invalid_file_type(self):
        """Test 415 Unsupported Media Type for non-pdf/non-txt files."""
        response = self.client.post(
            "/api/documents/upload",
            files={"file": ("malicious.exe", b"\x4d\x5a\x90\x00", "application/x-msdownload")}
        )
        self.assertEqual(response.status_code, 415)
        data = response.json()
        self.assertEqual(data["detail"]["error"], "Unsupported Media Type")

    def test_upload_corrupt_pdf(self):
        """Test 400 Bad Request when PDF file has invalid or corrupt bytes."""
        corrupt_bytes = b"This is definitely not a PDF file"
        response = self.client.post(
            "/api/documents/upload",
            files={"file": ("broken.pdf", corrupt_bytes, "application/pdf")}
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertEqual(data["detail"]["error"], "Corrupt Document")

    def test_duplicate_detection(self):
        """Test 409 Conflict when uploading document with identical SHA-256 hash."""
        text_content = "Electric Bill: Account #98234, Balance: $82.40."
        file_bytes = text_content.encode("utf-8")

        # First upload - should succeed
        res1 = self.client.post(
            "/api/documents/upload",
            files={"file": ("bill_nov.txt", file_bytes, "text/plain")}
        )
        self.assertEqual(res1.status_code, 201)
        doc1 = res1.json()

        # Second upload with different filename but IDENTICAL bytes - should be detected as duplicate
        res2 = self.client.post(
            "/api/documents/upload",
            files={"file": ("duplicate_bill.txt", file_bytes, "text/plain")}
        )
        self.assertEqual(res2.status_code, 409)
        err = res2.json()
        self.assertEqual(err["detail"]["error"], "Duplicate Document")
        self.assertEqual(err["detail"]["existing_id"], doc1["id"])

    def test_upload_size_limit_exceeded(self):
        """Test 413 Payload Too Large when file exceeds configured limit."""
        # Configured max_bytes in setUp is 100 KB
        large_bytes = b"X" * (101 * 1024)

        response = self.client.post(
            "/api/documents/upload",
            files={"file": ("huge_file.txt", large_bytes, "text/plain")}
        )
        self.assertEqual(response.status_code, 413)
        data = response.json()
        self.assertEqual(data["detail"]["error"], "File Too Large")

    def test_list_documents(self):
        """Test listing documents without leaking text content in list summary."""
        self.client.post(
            "/api/documents/upload",
            files={"file": ("doc1.txt", b"Content of first doc", "text/plain")}
        )
        self.client.post(
            "/api/documents/upload",
            files={"file": ("doc2.txt", b"Content of second doc", "text/plain")}
        )

        response = self.client.get("/api/documents")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 2)
        self.assertEqual(len(data["documents"]), 2)

        # Verify extracted_text is not included in list endpoint summary
        for doc in data["documents"]:
            self.assertNotIn("extracted_text", doc)
            self.assertIn("char_count", doc)
            self.assertIn("sha256_hash", doc)

    def test_get_document_detail_and_not_found(self):
        """Test retrieving full document details including text, and 404 handling."""
        secret_text = "Doctor appointment: Cardiology on Dec 12 at 10:00 AM."
        res_upload = self.client.post(
            "/api/documents/upload",
            files={"file": ("med_note.txt", secret_text.encode("utf-8"), "text/plain")}
        )
        doc_id = res_upload.json()["id"]

        # Valid retrieval
        res_get = self.client.get(f"/api/documents/{doc_id}")
        self.assertEqual(res_get.status_code, 200)
        detail = res_get.json()
        self.assertEqual(detail["id"], doc_id)
        self.assertEqual(detail["extracted_text"], secret_text)

        # Nonexistent retrieval
        res_404 = self.client.get("/api/documents/nonexistent-doc-id")
        self.assertEqual(res_404.status_code, 404)

    def test_delete_document_and_cleanup(self):
        """Test document deletion removes SQLite record and deletes file from disk."""
        res_upload = self.client.post(
            "/api/documents/upload",
            files={"file": ("to_delete.txt", b"Temporary file to remove", "text/plain")}
        )
        doc_id = res_upload.json()["id"]

        # Verify disk file exists
        doc_record = self.test_service.get_document(doc_id)
        disk_path = doc_record["storage_path"]
        self.assertTrue(os.path.exists(disk_path))

        # Delete document
        res_del = self.client.delete(f"/api/documents/{doc_id}")
        self.assertEqual(res_del.status_code, 200)
        self.assertTrue(res_del.json()["success"])

        # Verify file is deleted from disk
        self.assertFalse(os.path.exists(disk_path))

        # Subsequent GET should return 404
        res_check = self.client.get(f"/api/documents/{doc_id}")
        self.assertEqual(res_check.status_code, 404)

        # Subsequent DELETE should return 404
        res_del2 = self.client.delete(f"/api/documents/{doc_id}")
        self.assertEqual(res_del2.status_code, 404)

    def test_health_endpoint_does_not_leak_documents(self):
        """Ensure health and status endpoints never expose private document data."""
        self.client.post(
            "/api/documents/upload",
            files={"file": ("secret_tax_form.txt", b"SSN: 000-11-2222", "text/plain")}
        )

        health_res = self.client.get("/api/health")
        self.assertEqual(health_res.status_code, 200)
        health_text = health_res.text
        self.assertNotIn("secret_tax_form", health_text)
        self.assertNotIn("000-11-2222", health_text)


if __name__ == "__main__":
    unittest.main()
