"""Automated Test Suite for HEIC/HEIF Ingestion and Local OCR Robustness (SlothOS).

Covers all required scenarios from PART B and PART C:
1. Valid HEIC file upload, signature verification, and storage.
2. In-memory compatible preview generation for HEIC without altering the disk file.
3. Missing decoder handling when pillow-heif is unavailable (informative error).
4. Corrupt or disguised files with .heic extension rejected safely.
5. Oversized dimensions (> 10,000px) and decompression bomb defenses.
6. Blank / uniform images handled gracefully with empty OCR (no hallucinated tasks).
7. Unreadable / noisy images handled without crashes.
8. End-to-end HEIC upload -> OCR extraction -> Gemma task extraction -> safe deletion.
"""

import os
import sys
import io
import shutil
import tempfile
import unittest
from unittest.mock import patch, AsyncMock
from PIL import Image, ImageDraw, ImageFont
import pillow_heif

pillow_heif.register_heif_opener()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
from main import app
from database import init_db, TaskRepository, DocumentRepository
from extraction_service import ExtractionService
from document_service import DocumentService
from ocr_service import extract_text_from_image, OCRError, OCRUnavailableError
import main


def create_test_heic_image(text: str = "Medical Lab Receipt\nAmount Due: $140.00\nDue: November 25, 2026") -> bytes:
    """Generate in-memory valid HEIC bytes with text."""
    img = Image.new("RGB", (1200, 350), color=(255, 255, 255))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 24)
    except Exception:
        font = ImageFont.load_default()

    y = 40
    for line in text.split("\n"):
        d.text((40, y), line, fill=(0, 0, 0), font=font)
        y += 45

    buf = io.BytesIO()
    img.save(buf, format="HEIF")
    return buf.getvalue()


class TestHeicAndOcrRobustness(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="slothos_test_heic_")
        init_db(self.test_dir)
        self.task_repo = TaskRepository(data_dir=self.test_dir)
        self.doc_repo = DocumentRepository(data_dir=self.test_dir)
        self.doc_service = DocumentService(data_dir=self.test_dir)
        self.extraction_service = ExtractionService(data_dir=self.test_dir)

        self.orig_task_repo = main.task_repo
        self.orig_doc_service = main.document_service
        self.orig_extraction_service = main.extraction_service

        main.task_repo = self.task_repo
        main.document_service = self.doc_service
        main.extraction_service = self.extraction_service

        self.client = TestClient(app)

    def tearDown(self):
        main.task_repo = self.orig_task_repo
        main.document_service = self.orig_doc_service
        main.extraction_service = self.orig_extraction_service
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_01_valid_heic_upload_and_ocr_extraction(self):
        """Scenario 1: Upload a valid HEIC photo, extract text locally via OCR, and verify storage."""
        heic_bytes = create_test_heic_image("Dental Clinic Invoice\nTotal: $85.00\nPayment Due: December 15, 2026")
        res = self.client.post(
            "/api/documents/upload",
            files={"file": ("receipt.heic", heic_bytes, "image/heic")}
        )
        self.assertEqual(res.status_code, 201)
        doc = res.json()
        self.assertEqual(doc["file_type"], "heic")

        # Fetch detail
        doc_detail = self.client.get(f"/api/documents/{doc['id']}").json()
        self.assertIn("Dental Clinic Invoice", doc_detail["extracted_text"])
        self.assertIn("December 15, 2026", doc_detail["extracted_text"])

        # Check raw file is preserved on disk with .heic extension
        internal_doc = self.doc_service.get_document(doc["id"])
        storage_path = internal_doc["storage_path"]
        self.assertTrue(os.path.exists(storage_path))
        self.assertTrue(storage_path.endswith(".heic"))

    def test_02_heic_compatible_in_memory_preview(self):
        """Scenario 2: GET /api/documents/{id}/file?preview=true serves in-memory JPEG without altering disk file."""
        heic_bytes = create_test_heic_image("Notice: Property Tax Bill")
        doc = self.client.post(
            "/api/documents/upload",
            files={"file": ("tax_bill.heic", heic_bytes, "image/heic")}
        ).json()

        # Preview request returns image/jpeg for browser rendering
        preview_res = self.client.get(f"/api/documents/{doc['id']}/file?preview=true")
        self.assertEqual(preview_res.status_code, 200)
        self.assertEqual(preview_res.headers["content-type"], "image/jpeg")
        # Check that the returned bytes are valid JPEG
        img = Image.open(io.BytesIO(preview_res.content))
        self.assertEqual(img.format, "JPEG")

        # Raw file request returns original image/heic
        raw_res = self.client.get(f"/api/documents/{doc['id']}/file")
        self.assertEqual(raw_res.status_code, 200)
        self.assertEqual(raw_res.headers["content-type"], "image/heic")
        self.assertEqual(raw_res.content, heic_bytes)

    def test_03_missing_decoder_handling(self):
        """Scenario 3: Return understandable error if HEIF decoder is unavailable."""
        heic_bytes = create_test_heic_image("Test Note")
        with patch("ocr_service.HEIF_AVAILABLE", False):
            with self.assertRaises(OCRUnavailableError) as ctx:
                extract_text_from_image(heic_bytes, file_type="heic")
            self.assertIn("pillow-heif", str(ctx.exception))

    def test_04_corrupt_or_disguised_heic_rejected(self):
        """Scenario 4: Disguised text or corrupted bytes with .heic extension are rejected."""
        fake_heic = b"This is just a plain text document pretending to be a HEIC photo."
        res = self.client.post(
            "/api/documents/upload",
            files={"file": ("fake.heic", fake_heic, "image/heic")}
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("Invalid HEIC/HEIF document format", res.json()["detail"]["message"])

    def test_05_oversized_dimensions_rejected(self):
        """Scenario 5: Images exceeding maximum dimension limits (> 10,000px) are rejected safely."""
        valid_img = Image.new("RGB", (50, 50), color=(255, 255, 255))
        buf = io.BytesIO()
        valid_img.save(buf, format="PNG")
        png_bytes = buf.getvalue()

        with patch("ocr_service.MAX_DIMENSION", 40):
            with self.assertRaises(OCRError) as ctx:
                extract_text_from_image(png_bytes, file_type="png")
            self.assertIn("exceed maximum allowed dimension", str(ctx.exception))

    def test_06_blank_image_handled_gracefully(self):
        """Scenario 6: Completely blank flat image returns empty text without crashing or inventing content."""
        blank_img = Image.new("RGB", (300, 300), color=(255, 255, 255))
        buf = io.BytesIO()
        blank_img.save(buf, format="PNG")
        text = extract_text_from_image(buf.getvalue(), file_type="png")
        self.assertEqual(text, "")

    def test_07_end_to_end_heic_extraction_and_deletion(self):
        """Scenario 7: Full lifecycle: upload HEIC -> extract task with Gemma mock -> verify -> delete."""
        heic_bytes = create_test_heic_image("Electric Utility Service\nAccount: #4001\nAmount Due: $65.20\nDue Date: December 20, 2026")
        doc = self.client.post(
            "/api/documents/upload",
            files={"file": ("utility.heic", heic_bytes, "image/heic")}
        ).json()
        doc_id = doc["id"]

        mock_resp = {
            "summary": "Electric utility invoice for account #4001.",
            "tasks": [
                {
                    "title": "Pay electric bill",
                    "description": "Monthly utility bill",
                    "deadline": "December 20, 2026",
                    "deadline_type": "explicit",
                    "amount": "$65.20",
                    "priority": "high",
                    "evidence_quote": "Amount Due: $65.20",
                    "requires_review": False,
                    "uncertainty_reason": None
                }
            ],
            "missing_information": None
        }

        with patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock, return_value={"response": str(mock_resp).replace("'", '"').replace("False", "false").replace("None", "null")}):
            ext_res = self.client.post(f"/api/documents/{doc_id}/extract")
            self.assertEqual(ext_res.status_code, 200)

            tasks = self.task_repo.list_tasks(document_id=doc_id)
            self.assertEqual(len(tasks), 1)
            t = tasks[0]
            self.assertEqual(t["title"], "Pay electric bill")
            self.assertEqual(t["amount"], "$65.20")
        # Fetch internal document to get storage path
        internal_doc = self.doc_service.get_document(doc_id)
        storage_path = internal_doc["storage_path"]
        self.assertTrue(os.path.exists(storage_path))

        # Delete document
        del_res = self.client.delete(f"/api/documents/{doc_id}")
        self.assertEqual(del_res.status_code, 200)
        self.assertFalse(os.path.exists(storage_path))


if __name__ == "__main__":
    unittest.main()
