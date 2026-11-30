"""Comprehensive Regression Test Suite for Revised Deadline & Extension Extraction (SlothOS).

Covers all 8 scenarios specified in the Milestone 4 Critical Bug Fix:
1. An original deadline followed by an explicit extension to a new date.
2. Multiple dates in a notice, where only one is the revised submission deadline.
3. An extension announced without a clearly identifiable year (ambiguous, never invents year).
4. Conflicting extension statements that require human review.
5. A notice that mentions an old deadline but contains no extension.
6. A scanned/image-based extension notice processed through OCR text.
7. A model response that incorrectly selects the original date, corrected by validation layer.
8. Verification that final persisted task and daily briefing use the corrected deadline.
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
from database import init_db, DocumentRepository, TaskRepository
from extraction_service import ExtractionService, resolve_deadline_extensions


def create_notice_image(text: str) -> bytes:
    """Helper to generate an image file with text for OCR extension tests."""
    img = Image.new("RGB", (1400, 350), color=(255, 255, 255))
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
    img.save(buf, format="PNG")
    return buf.getvalue()


class TestDeadlineExtension(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="slothos_test_ext_")
        init_db(self.test_dir)
        self.doc_service = DocumentService(data_dir=self.test_dir)
        self.task_repo = TaskRepository(data_dir=self.test_dir)
        self.doc_repo = DocumentRepository(data_dir=self.test_dir)
        self.extraction_service = ExtractionService(data_dir=self.test_dir)
        self.client = TestClient(app)

        self.patch_doc = patch("main.document_service", self.doc_service)
        self.patch_ext_doc_repo = patch("main.extraction_service.doc_repo", self.doc_repo)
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

    def test_01_original_deadline_followed_by_explicit_extension(self):
        """Scenario 1: Original deadline followed by an explicit extension to a new date."""
        doc_text = (
            "SCHOLARSHIP COMMITTEE NOTICE\n"
            "The original deadline for scholarship document submission was October 15, 2026.\n"
            "In view of student requests, the last date for submitting scholarship applications "
            "has been extended up to November 20, 2026.\n"
            "Late submissions will not be processed."
        )

        analysis = resolve_deadline_extensions(doc_text)
        self.assertTrue(analysis["has_extension"])
        self.assertEqual(analysis["revised_deadline"], "November 20, 2026")
        self.assertEqual(analysis["original_deadline"], "October 15, 2026")
        self.assertEqual(analysis["deadline_type"], "explicit")
        self.assertFalse(analysis["requires_review"])

        # End-to-end extraction test with mock
        doc_record = self.client.post(
            "/api/documents/upload",
            files={"file": ("notice.txt", doc_text.encode("utf-8"), "text/plain")}
        ).json()

        mock_resp = {
            "summary": "Notice extending scholarship deadline from Oct 15 to Nov 20, 2026.",
            "tasks": [
                {
                    "title": "Submit scholarship applications",
                    "description": "Scholarship documents",
                    "deadline": "November 20, 2026",
                    "deadline_type": "explicit",
                    "original_deadline": "October 15, 2026",
                    "revised_deadline": "November 20, 2026",
                    "amount": None,
                    "priority": "high",
                    "evidence_quote": "has been extended up to November 20, 2026",
                    "requires_review": False,
                    "uncertainty_reason": None
                }
            ],
            "missing_information": None
        }

        with patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock, return_value={"response": str(mock_resp).replace("'", '"').replace("False", "false").replace("None", "null")}):
            res = self.client.post(f"/api/documents/{doc_record['id']}/extract")
            self.assertEqual(res.status_code, 200)

            tasks = self.task_repo.list_tasks()
            task = next(t for t in tasks if t["document_id"] == doc_record["id"])
            self.assertEqual(task["deadline"], "November 20, 2026")
            self.assertEqual(task["deadline_type"], "explicit")
            self.assertIn("October 15, 2026", task["description"])

    def test_02_multiple_dates_in_notice_only_one_revised_deadline(self):
        """Scenario 2: Multiple dates in a notice, where only one is the revised submission deadline."""
        doc_text = (
            "DEEN DAYAL UPADHYAYA COLLEGE\n"
            "Dated: 08.02.2021\n"
            "NOTICE\n"
            "Reference: Notice Dated 15.01.2021\n"
            "This is for information all those Students admitted during Session 2020-21, "
            "the last date for submitting the Complete/Proper documents via return mail "
            "has been extended upto 15th February, 2021, failing which admission will stand cancelled."
        )

        analysis = resolve_deadline_extensions(doc_text)
        self.assertTrue(analysis["has_extension"])
        self.assertEqual(analysis["revised_deadline"], "15th February, 2021")
        self.assertEqual(analysis["deadline_type"], "explicit")

        # Ensure publication date (08.02.2021) and reference date (15.01.2021) were NOT selected
        self.assertNotEqual(analysis["revised_deadline"], "08.02.2021")
        self.assertNotEqual(analysis["revised_deadline"], "15.01.2021")

    def test_03_extension_without_identifiable_year(self):
        """Scenario 3: An extension announced without a clearly identifiable year (ambiguous, never invents year)."""
        doc_text = (
            "ADMISSION COMMITTEE NOTICE\n"
            "Due to technical maintenance, applications will now be accepted until 10th October."
        )

        analysis = resolve_deadline_extensions(doc_text)
        self.assertTrue(analysis["has_extension"])
        self.assertEqual(analysis["revised_deadline"], "10th October")
        self.assertEqual(analysis["deadline_type"], "ambiguous")
        self.assertTrue(analysis["requires_review"])
        self.assertIn("lacks explicit year", analysis["uncertainty_reason"])

    def test_04_conflicting_extension_statements_require_review(self):
        """Scenario 4: Conflicting extension statements that require human review."""
        doc_text = (
            "CORRIGENDUM NOTICE\n"
            "Paragraph 1: The submission deadline has been extended to November 15, 2026.\n"
            "Paragraph 4: In case of international applicants, deadline extended to November 25, 2026."
        )

        analysis = resolve_deadline_extensions(doc_text)
        self.assertTrue(analysis["has_extension"])
        self.assertTrue(analysis["has_conflict"])
        self.assertTrue(analysis["requires_review"])
        self.assertIn("Conflicting revised deadlines", analysis["uncertainty_reason"])

    def test_05_notice_mentions_old_deadline_with_no_extension(self):
        """Scenario 5: A notice that mentions an old deadline but contains no extension."""
        doc_text = (
            "FINAL REMINDER\n"
            "The submission deadline was January 15, 2026.\n"
            "Please note that no extensions have been granted, and submissions are now closed."
        )

        analysis = resolve_deadline_extensions(doc_text)
        self.assertFalse(analysis["has_extension"])
        self.assertIsNone(analysis.get("revised_deadline"))

    def test_06_scanned_image_extension_notice_via_ocr(self):
        """Scenario 6: A scanned/image-based extension notice processed through OCR text."""
        image_text = (
            "College Administration\n"
            "Notice: Submission Deadline Extended\n"
            "The last date for submission has been extended upto 28th February, 2026."
        )
        img_bytes = create_notice_image(image_text)

        # Upload image to document service
        doc_record = self.client.post(
            "/api/documents/upload",
            files={"file": ("extension_notice.png", img_bytes, "image/png")}
        ).json()
        self.assertEqual(doc_record["file_type"], "png")

        # Verify OCR extracted text contains the extension
        doc_detail = self.client.get(f"/api/documents/{doc_record['id']}").json()
        self.assertIn("extended", doc_detail["extracted_text"].lower())

        # Run extraction service
        mock_resp = {
            "summary": "Submission deadline extended to 28th February, 2026.",
            "tasks": [
                {
                    "title": "Submit documents",
                    "description": "Extended deadline",
                    "deadline": "28th February, 2026",
                    "deadline_type": "explicit",
                    "amount": None,
                    "priority": "high",
                    "evidence_quote": "The last date for submission has been extended upto 28th February, 2026.",
                    "requires_review": False,
                    "uncertainty_reason": None
                }
            ],
            "missing_information": None
        }

        with patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock, return_value={"response": str(mock_resp).replace("'", '"').replace("False", "false").replace("None", "null")}):
            res = self.client.post(f"/api/documents/{doc_record['id']}/extract")
            self.assertEqual(res.status_code, 200)

            tasks = self.task_repo.list_tasks()
            task = next(t for t in tasks if t["document_id"] == doc_record["id"])
            self.assertEqual(task["deadline"], "28th February, 2026")
            self.assertEqual(task["evidence_verified"], 1)

    def test_07_model_incorrectly_selects_original_date_corrected(self):
        """Scenario 7: Model response incorrectly selects the original date, corrected by validation layer."""
        doc_text = (
            "NOTICE: Project Proposal Extension\n"
            "The initial proposal deadline of March 1, 2026 has been officially extended to April 15, 2026.\n"
            "Proposals submitted after April 15, 2026 will not be accepted."
        )

        doc_record = self.client.post(
            "/api/documents/upload",
            files={"file": ("proposal_notice.txt", doc_text.encode("utf-8"), "text/plain")}
        ).json()

        # The model INCORRECTLY selects the original date "March 1, 2026"
        flawed_model_resp = {
            "summary": "Project proposal deadline notice.",
            "tasks": [
                {
                    "title": "Submit project proposal",
                    "description": "Initial deadline mentioned in text",
                    "deadline": "March 1, 2026",  # <--- WRONG (old date)
                    "deadline_type": "explicit",
                    "amount": None,
                    "priority": "high",
                    "evidence_quote": "The initial proposal deadline of March 1, 2026",
                    "requires_review": False,
                    "uncertainty_reason": None
                }
            ],
            "missing_information": None
        }

        with patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock, return_value={"response": str(flawed_model_resp).replace("'", '"').replace("False", "false").replace("None", "null")}):
            res = self.client.post(f"/api/documents/{doc_record['id']}/extract")
            self.assertEqual(res.status_code, 200)

            tasks = self.task_repo.list_tasks()
            task = next(t for t in tasks if t["document_id"] == doc_record["id"])

            # Verify deterministic validation layer CORRECTED the deadline to April 15, 2026!
            self.assertEqual(task["deadline"], "April 15, 2026")
            self.assertEqual(task["deadline_type"], "explicit")
            self.assertIn("March 1, 2026", task["description"])
            self.assertEqual(task["evidence_verified"], 1)

    def test_08_persisted_task_and_daily_briefing_use_corrected_deadline(self):
        """Scenario 8: Verification that final persisted task and daily briefing use the corrected deadline."""
        doc_text = (
            "TAX FILING EXTENSION NOTICE\n"
            "The regular tax filing deadline of April 15, 2026 is extended till June 30, 2026 for state residents."
        )

        doc_record = self.client.post(
            "/api/documents/upload",
            files={"file": ("tax_extension.txt", doc_text.encode("utf-8"), "text/plain")}
        ).json()

        # Model returns null deadline
        model_resp_missing_deadline = {
            "summary": "State tax filing extension notice.",
            "tasks": [
                {
                    "title": "File state tax return",
                    "description": "Annual state tax filing",
                    "deadline": None,  # <--- Model failed to extract deadline
                    "deadline_type": "none",
                    "amount": None,
                    "priority": "high",
                    "evidence_quote": None,
                    "requires_review": False,
                    "uncertainty_reason": None
                }
            ],
            "missing_information": None
        }

        with patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock, return_value={"response": str(model_resp_missing_deadline).replace("'", '"').replace("False", "false").replace("None", "null")}):
            res = self.client.post(f"/api/documents/{doc_record['id']}/extract")
            self.assertEqual(res.status_code, 200)

            # Check Task directly in API
            tasks_res = self.client.get("/api/tasks")
            self.assertEqual(tasks_res.status_code, 200)
            task = next(t for t in tasks_res.json()["tasks"] if t["document_id"] == doc_record["id"])
            self.assertEqual(task["deadline"], "June 30, 2026")
            self.assertEqual(task["deadline_type"], "explicit")

            # Check Daily Briefing uses the corrected deadline
            briefing_res = self.client.get("/api/briefing")
            self.assertEqual(briefing_res.status_code, 200)
            briefing = briefing_res.json()
            highlight = next(h for h in briefing["task_highlights"] if h["id"] == task["id"])
            self.assertEqual(highlight["deadline"], "June 30, 2026")
            self.assertIn("June 30, 2026", briefing["summary"])


if __name__ == "__main__":
    unittest.main()
