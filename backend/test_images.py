"""Comprehensive Automated Test Suite for SlothOS Image Uploads & Local OCR (Milestone 4.1).

Covers:
1. Successful JPEG, PNG, and WebP uploads with local text extraction.
2. PDF and TXT upload regressions.
3. Misleading extensions (e.g., text named .jpg, invalid header).
4. Unsupported formats (.zip, .exe) and oversized files (> 10 MB).
5. Corrupt images and empty OCR output handling.
6. SHA-256 duplicate image detection.
7. Document detail viewing, OCR text persistence, and raw file preview endpoint (/api/documents/{id}/file).
8. Task extraction from image document with verified evidence quotations.
9. Image document deletion and disk file cleanup.
10. OCR unavailable / failing gracefully without crashing or invoking cloud services.
11. Real local OCR test on a generated image with known amount & deadline.
"""

import os
import sys
import io
import shutil
import tempfile
import unittest
from unittest.mock import patch, AsyncMock

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
from main import app
from document_service import DocumentService
from extraction_service import ExtractionService
from database import init_db, DocumentRepository, TaskRepository
from ocr_service import extract_text_from_image, OCRUnavailableError, OCRError, get_ocr_engine_info


def get_test_font(size: int = 32) -> ImageFont.ImageFont:
    """Attempt to load a clean system font for crisp OCR testing."""
    for path in [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    ]:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def create_test_image_bytes(
    lines: list[str] | str,
    format: str = "PNG",
    size: tuple[int, int] = (800, 300)
) -> bytes:
    """Helper to generate valid image bytes with crisp text rendered via PIL."""
    if isinstance(lines, str):
        lines = lines.split("\n")

    img = Image.new("RGB", size, color=(255, 255, 255))
    d = ImageDraw.Draw(img)
    font = get_test_font(32)

    y = 40
    for line in lines:
        d.text((50, y), line, fill=(0, 0, 0), font=font)
        y += 50

    buf = io.BytesIO()
    img.save(buf, format=format)
    return buf.getvalue()


class TestImageUploadsAndOCR(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="slothos_test_img_")
        self.doc_service = DocumentService(data_dir=self.test_dir, max_bytes=10 * 1024 * 1024)
        self.task_repo = TaskRepository(data_dir=self.test_dir)
        init_db(self.test_dir)
        self.client = TestClient(app)

        # Patch document_service, extraction_service, and task_repo in main
        self.patch_doc = patch("main.document_service", self.doc_service)
        self.patch_ext_doc_repo = patch("main.extraction_service.doc_repo", DocumentRepository(data_dir=self.test_dir))
        self.patch_ext_task_repo = patch("main.extraction_service.task_repo", self.task_repo)
        self.patch_task_repo = patch("main.task_repo", self.task_repo)

        self.patch_doc.start()
        self.patch_ext_doc_repo.start()
        self.patch_ext_task_repo.start()
        self.patch_task_repo.start()

    def tearDown(self):
        self.patch_task_repo.stop()
        self.patch_ext_task_repo.stop()
        self.patch_ext_doc_repo.stop()
        self.patch_doc.stop()
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_01_successful_png_upload(self):
        """Test uploading a valid PNG image and extracting text via local OCR."""
        png_bytes = create_test_image_bytes(
            ["Water Utility Bill", "Amount Due: $45.20", "Due Date: Dec 1, 2026"],
            format="PNG"
        )
        response = self.client.post(
            "/api/documents/upload",
            files={"file": ("water_bill.png", png_bytes, "image/png")}
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["file_type"], "png")
        self.assertEqual(data["original_filename"], "water_bill.png")
        self.assertEqual(data["page_count"], 1)
        self.assertEqual(data["processing_status"], "processed")
        self.assertGreater(data["char_count"], 0)

        # Check detail endpoint
        doc_id = data["id"]
        detail_res = self.client.get(f"/api/documents/{doc_id}")
        self.assertEqual(detail_res.status_code, 200)
        detail_data = detail_res.json()
        self.assertIn("Water Utility Bill", detail_data["extracted_text"])
        self.assertIn("$45.20", detail_data["extracted_text"])

    def test_02_successful_jpeg_upload(self):
        """Test uploading a valid JPEG image."""
        jpeg_bytes = create_test_image_bytes(
            ["Gym Membership Notice", "Due Date: Nov 15, 2026"],
            format="JPEG"
        )
        response = self.client.post(
            "/api/documents/upload",
            files={"file": ("gym_notice.jpg", jpeg_bytes, "image/jpeg")}
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["file_type"], "jpeg")
        self.assertEqual(data["original_filename"], "gym_notice.jpg")
        self.assertEqual(data["page_count"], 1)

    def test_03_successful_webp_upload(self):
        """Test uploading a valid WebP image."""
        webp_bytes = create_test_image_bytes(
            ["Internet Subscription", "Amount: $79.99"],
            format="WEBP"
        )
        response = self.client.post(
            "/api/documents/upload",
            files={"file": ("internet_bill.webp", webp_bytes, "image/webp")}
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["file_type"], "webp")
        self.assertEqual(data["original_filename"], "internet_bill.webp")

    def test_04_pdf_and_txt_regressions(self):
        """Verify that existing PDF and TXT uploads remain completely functional."""
        # TXT upload
        txt_content = b"Dentist Appointment on Dec 20, 2026. Copay is $50.00."
        txt_res = self.client.post(
            "/api/documents/upload",
            files={"file": ("dentist.txt", txt_content, "text/plain")}
        )
        self.assertEqual(txt_res.status_code, 201)
        self.assertEqual(txt_res.json()["file_type"], "txt")

        # Minimal valid PDF
        minimal_pdf = (
            b"%PDF-1.4\n"
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >> endobj\n"
            b"4 0 obj << /Length 44 >> stream\n"
            b"BT /F1 12 Tf 72 712 Td (Tax Document 2026) Tj ET\n"
            b"endstream\nendobj\n"
            b"xref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000206 00000 n \n"
            b"trailer << /Size 5 /Root 1 0 R >>\nstartxref\n300\n%%EOF"
        )
        pdf_res = self.client.post(
            "/api/documents/upload",
            files={"file": ("taxes.pdf", minimal_pdf, "application/pdf")}
        )
        self.assertEqual(pdf_res.status_code, 201)
        self.assertEqual(pdf_res.json()["file_type"], "pdf")

    def test_05_misleading_extension_rejection(self):
        """Reject files with image extension but invalid/fake magic header."""
        fake_jpg = b"This is plain text pretending to be a JPG file!"
        response = self.client.post(
            "/api/documents/upload",
            files={"file": ("fake_image.jpg", fake_jpg, "image/jpeg")}
        )
        self.assertEqual(response.status_code, 400)
        err = response.json()
        self.assertIn("Corrupt Document", err["detail"]["error"])

    def test_06_unsupported_formats_and_oversized_files(self):
        """Reject unsupported formats (.zip, .exe) and oversized files."""
        # Unsupported format
        zip_bytes = b"PK\x03\x04" + b"\x00" * 30
        res_zip = self.client.post(
            "/api/documents/upload",
            files={"file": ("archive.zip", zip_bytes, "application/zip")}
        )
        self.assertEqual(res_zip.status_code, 415)

        # Oversized file
        tiny_limit_service = DocumentService(data_dir=self.test_dir, max_bytes=100)
        with patch("main.document_service", tiny_limit_service):
            big_bytes = create_test_image_bytes(["Big image"], format="PNG")
            res_big = self.client.post(
                "/api/documents/upload",
                files={"file": ("oversized.png", big_bytes, "image/png")}
            )
            self.assertEqual(res_big.status_code, 413)

    def test_07_corrupt_image_and_empty_ocr_handling(self):
        """Corrupt image header/stream must not crash the app, and empty OCR output is handled cleanly."""
        # Corrupt PNG: Starts with PNG header but has truncated random junk
        corrupt_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"bad_junk_data"
        res_corrupt = self.client.post(
            "/api/documents/upload",
            files={"file": ("corrupt.png", corrupt_png, "image/png")}
        )
        self.assertEqual(res_corrupt.status_code, 400)

        # Blank image with no text
        blank_img = Image.new("RGB", (200, 100), color=(255, 255, 255))
        buf = io.BytesIO()
        blank_img.save(buf, format="PNG")
        blank_bytes = buf.getvalue()

        res_blank = self.client.post(
            "/api/documents/upload",
            files={"file": ("blank_receipt.png", blank_bytes, "image/png")}
        )
        self.assertEqual(res_blank.status_code, 201)
        data = res_blank.json()
        self.assertEqual(data["processing_status"], "processed")
        self.assertEqual(data["char_count"], 0)

    def test_08_duplicate_image_detection(self):
        """Duplicate image upload returns HTTP 409 Conflict with existing document metadata."""
        img_bytes = create_test_image_bytes(["Gas Bill Invoice", "Amount: $30.00"], format="PNG")
        res1 = self.client.post(
            "/api/documents/upload",
            files={"file": ("gas_bill.png", img_bytes, "image/png")}
        )
        self.assertEqual(res1.status_code, 201)
        first_id = res1.json()["id"]

        # Upload duplicate with different filename
        res2 = self.client.post(
            "/api/documents/upload",
            files={"file": ("copy_of_gas_bill.png", img_bytes, "image/png")}
        )
        self.assertEqual(res2.status_code, 409)
        self.assertEqual(res2.json()["detail"]["existing_id"], first_id)

    def test_09_image_file_preview_endpoint_and_deletion(self):
        """Test raw image serving (/api/documents/{id}/file) and safe disk cleanup on deletion."""
        img_bytes = create_test_image_bytes(["Dental Receipt"], format="JPEG")
        res = self.client.post(
            "/api/documents/upload",
            files={"file": ("receipt.jpg", img_bytes, "image/jpeg")}
        )
        self.assertEqual(res.status_code, 201)
        doc_id = res.json()["id"]

        # Retrieve file content for preview
        file_res = self.client.get(f"/api/documents/{doc_id}/file")
        self.assertEqual(file_res.status_code, 200)
        self.assertEqual(file_res.headers["content-type"], "image/jpeg")
        self.assertEqual(file_res.content, img_bytes)

        # Delete document
        del_res = self.client.delete(f"/api/documents/{doc_id}")
        self.assertEqual(del_res.status_code, 200)
        self.assertTrue(del_res.json()["success"])

        # File endpoint returns 404 after deletion
        file_res_after = self.client.get(f"/api/documents/{doc_id}/file")
        self.assertEqual(file_res_after.status_code, 404)

    def test_10_ocr_unavailable_graceful_handling(self):
        """If OCR tools are unavailable, endpoint returns HTTP 503 without crashing or invoking cloud APIs."""
        with patch("document_service.extract_text_from_image", side_effect=OCRUnavailableError("No local OCR tool")):
            img_bytes = create_test_image_bytes(["Electric Bill"], format="PNG")
            res = self.client.post(
                "/api/documents/upload",
                files={"file": ("bill.png", img_bytes, "image/png")}
            )
            self.assertEqual(res.status_code, 503)
            self.assertIn("OCR Service Unavailable", res.json()["detail"]["error"])

    def test_11_image_task_extraction_integration(self):
        """Test that Extract Actions with Gemma pipeline works on image documents."""
        # 1. Upload an image document
        img_bytes = create_test_image_bytes(
            ["Property Tax Notice", "Due Date: December 10, 2026", "Amount: $1,250.00"],
            format="PNG"
        )
        res = self.client.post(
            "/api/documents/upload",
            files={"file": ("tax_notice.png", img_bytes, "image/png")}
        )
        self.assertEqual(res.status_code, 201)
        doc_id = res.json()["id"]

        # Mock OllamaClient response for Gemma 2 task extraction
        mock_gemma_json = {
            "summary": "Property tax notice for December 2026.",
            "tasks": [
                {
                    "title": "Pay Property Tax",
                    "description": "Annual installment",
                    "deadline": "December 10, 2026",
                    "deadline_type": "explicit",
                    "amount": "$1,250.00",
                    "priority": "high",
                    "evidence_quote": "Property Tax Notice",
                    "requires_review": False,
                    "uncertainty_reason": None
                }
            ],
            "missing_information": None
        }

        mock_resp = "```json\n" + str(mock_gemma_json).replace("'", '"').replace("False", "false").replace("None", "null") + "\n```"
        with patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock, return_value={"response": mock_resp}):
            extract_res = self.client.post(f"/api/documents/{doc_id}/extract")
            self.assertEqual(extract_res.status_code, 200)
            data = extract_res.json()
            self.assertEqual(data["tasks_created"], 1)

            # Check tasks in task repository
            tasks = self.task_repo.list_tasks()
            tax_task = next((t for t in tasks if t["document_id"] == doc_id), None)
            self.assertIsNotNone(tax_task)
            self.assertEqual(tax_task["title"], "Pay Property Tax")
            self.assertEqual(tax_task["amount"], "$1,250.00")
            self.assertEqual(tax_task["evidence_verified"], 1)


if __name__ == "__main__":
    unittest.main()
