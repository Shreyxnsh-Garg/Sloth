"""Automated Test Suite for Evidence-Backed Task Extraction & Management.

Tests:
1. Valid extraction with structured JSON
2. Unsupported claim detection (evidence quotation validation)
3. Ambiguous date handling (no fabricated years)
4. Duplicate task prevention on repeated extraction
5. Malformed model output handling (422)
6. Model unavailable behavior (503)
7. Manual task creation and listing
8. Task editing (PATCH)
9. Task state transitions (confirm, complete, dismiss)
10. Task deletion
11. Honest daily briefing synthesis
12. Document not found handling (404)

All tests use temporary isolated directories and SQLite databases.
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch, AsyncMock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
import main
from document_service import DocumentService
from extraction_service import ExtractionService
from database import TaskRepository, DocumentRepository
from ollama_client import OllamaConnectionError


class TestTaskExtraction(unittest.TestCase):

    def setUp(self):
        # Create temporary isolated directory
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir = self.temp_dir.name

        # Create isolated services
        self.test_doc_service = DocumentService(data_dir=self.data_dir)
        self.test_task_repo = TaskRepository(data_dir=self.data_dir)
        self.test_extraction_service = ExtractionService(
            data_dir=self.data_dir,
            ollama_client=main.ollama_client
        )

        # Patch main singletons
        self.orig_doc_service = main.document_service
        self.orig_task_repo = main.task_repo
        self.orig_extraction_service = main.extraction_service

        main.document_service = self.test_doc_service
        main.task_repo = self.test_task_repo
        main.extraction_service = self.test_extraction_service

        self.client = TestClient(main.app)

        # Upload a standard sample document for testing
        doc_content = (
            "Acme Water Utility Bill\n"
            "Account: #99482\n"
            "Amount Due: $45.50\n"
            "Due Date: November 18, 2026\n"
            "Please pay online or send check by the due date."
        )
        res = self.client.post(
            "/api/documents/upload",
            files={"file": ("water_bill.txt", doc_content.encode("utf-8"), "text/plain")}
        )
        self.sample_doc_id = res.json()["id"]

    def tearDown(self):
        main.document_service = self.orig_doc_service
        main.task_repo = self.orig_task_repo
        main.extraction_service = self.orig_extraction_service
        self.temp_dir.cleanup()

    @patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock)
    def test_valid_extraction_success(self, mock_generate):
        """Test successful extraction with verified evidence and explicit deadline."""
        mock_generate.return_value = {
            "response": """```json
            {
              "summary": "Water bill for account #99482 with $45.50 due on November 18, 2026.",
              "tasks": [
                {
                  "title": "Pay water utility bill",
                  "description": "Pay bill online or send check",
                  "deadline": "November 18, 2026",
                  "deadline_type": "explicit",
                  "amount": "$45.50",
                  "priority": "high",
                  "evidence_quote": "Amount Due: $45.50 Due Date: November 18, 2026",
                  "requires_review": false,
                  "uncertainty_reason": null
                }
              ],
              "missing_information": null
            }
            ```""",
            "model": "gemma2:2b"
        }

        res = self.client.post(f"/api/documents/{self.sample_doc_id}/extract")
        self.assertEqual(res.status_code, 200)
        data = res.json()

        self.assertEqual(data["tasks_created"], 1)
        self.assertEqual(data["duplicates_skipped"], 0)
        task = data["tasks"][0]
        self.assertEqual(task["title"], "Pay water utility bill")
        self.assertEqual(task["deadline"], "November 18, 2026")
        self.assertEqual(task["amount"], "$45.50")
        self.assertEqual(task["priority"], "high")
        self.assertEqual(task["evidence_verified"], 1)
        self.assertEqual(task["requires_review"], 0)

    @patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock)
    def test_extraction_unsupported_claim(self, mock_generate):
        """Test that hallucinated claims unverified in source text are flagged for review."""
        mock_generate.return_value = {
            "response": """```json
            {
              "summary": "Document analysis.",
              "tasks": [
                {
                  "title": "Pay mystery late penalty",
                  "description": "Penalty fee",
                  "deadline": "November 18, 2026",
                  "deadline_type": "explicit",
                  "amount": "$100.00",
                  "priority": "urgent",
                  "evidence_quote": "A late penalty of $100 will be charged immediately if unpaid",
                  "requires_review": false
                }
              ]
            }
            ```""",
            "model": "gemma2:2b"
        }

        res = self.client.post(f"/api/documents/{self.sample_doc_id}/extract")
        self.assertEqual(res.status_code, 200)
        task = res.json()["tasks"][0]

        # The quote did not exist in water_bill.txt -> must be flagged
        self.assertEqual(task["evidence_verified"], 0)
        self.assertEqual(task["requires_review"], 1)
        self.assertIn("could not be verified verbatim", task["notes"])

    @patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock)
    def test_extraction_ambiguous_date(self, mock_generate):
        """Test that date lacking explicit year is marked ambiguous and requires review."""
        mock_generate.return_value = {
            "response": """```json
            {
              "summary": "Ambiguous notice.",
              "tasks": [
                {
                  "title": "Renew subscription",
                  "deadline": "November 18",
                  "deadline_type": "explicit",
                  "evidence_quote": "Due Date: November 18, 2026"
                }
              ]
            }
            ```""",
            "model": "gemma2:2b"
        }

        res = self.client.post(f"/api/documents/{self.sample_doc_id}/extract")
        self.assertEqual(res.status_code, 200)
        task = res.json()["tasks"][0]

        self.assertEqual(task["deadline_type"], "ambiguous")
        self.assertEqual(task["requires_review"], 1)

    @patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock)
    def test_duplicate_task_prevention(self, mock_generate):
        """Test that re-extracting the same document skips creating duplicate tasks."""
        mock_generate.return_value = {
            "response": """```json
            {
              "summary": "Water bill summary",
              "tasks": [
                {
                  "title": "Pay water utility bill",
                  "deadline": "November 18, 2026",
                  "amount": "$45.50",
                  "evidence_quote": "Amount Due: $45.50"
                }
              ]
            }
            ```""",
            "model": "gemma2:2b"
        }

        # First extraction
        res1 = self.client.post(f"/api/documents/{self.sample_doc_id}/extract")
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(res1.json()["tasks_created"], 1)

        # Second extraction (same model response)
        res2 = self.client.post(f"/api/documents/{self.sample_doc_id}/extract")
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.json()["tasks_created"], 0)
        self.assertEqual(res2.json()["duplicates_skipped"], 1)

    @patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock)
    def test_malformed_model_output_error(self, mock_generate):
        """Test 422 error when model returns non-JSON garbled text."""
        mock_generate.return_value = {
            "response": "Sorry, I am unable to extract tasks from this document text.",
            "model": "gemma2:2b"
        }

        res = self.client.post(f"/api/documents/{self.sample_doc_id}/extract")
        self.assertEqual(res.status_code, 422)
        err = res.json()
        self.assertEqual(err["detail"]["error"], "Extraction Validation Error")

    @patch("extraction_service.OllamaClient.generate", new_callable=AsyncMock)
    def test_model_unavailable_error(self, mock_generate):
        """Test 503 error when local Ollama runtime is unreachable."""
        mock_generate.side_effect = OllamaConnectionError("Connection refused")

        res = self.client.post(f"/api/documents/{self.sample_doc_id}/extract")
        self.assertEqual(res.status_code, 503)
        err = res.json()
        self.assertEqual(err["detail"]["error"], "Ollama Service Unavailable")
        self.assertIn("ollama serve", err["detail"]["resolution"])

    def test_manual_task_crud_lifecycle(self):
        """Test creating, reading, updating, confirming, completing, dismissing, and deleting tasks."""
        # 1. Create task
        create_res = self.client.post(
            "/api/tasks",
            json={
                "title": "File annual tax return",
                "deadline": "2026-04-15",
                "priority": "urgent",
                "amount": "$200.00"
            }
        )
        self.assertEqual(create_res.status_code, 201)
        task = create_res.json()
        task_id = task["id"]
        self.assertEqual(task["title"], "File annual tax return")
        self.assertEqual(task["status"], "confirmed")

        # 2. Get task detail
        get_res = self.client.get(f"/api/tasks/{task_id}")
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.json()["priority"], "urgent")

        # 3. Patch task
        patch_res = self.client.patch(
            f"/api/tasks/{task_id}",
            json={"priority": "high", "amount": "$220.00"}
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["priority"], "high")
        self.assertEqual(patch_res.json()["amount"], "$220.00")

        # 4. Complete task
        comp_res = self.client.post(f"/api/tasks/{task_id}/complete")
        self.assertEqual(comp_res.status_code, 200)
        self.assertEqual(comp_res.json()["status"], "completed")

        # 5. Dismiss task
        dism_res = self.client.post(f"/api/tasks/{task_id}/dismiss")
        self.assertEqual(dism_res.status_code, 200)
        self.assertEqual(dism_res.json()["status"], "dismissed")

        # 6. Delete task
        del_res = self.client.delete(f"/api/tasks/{task_id}")
        self.assertEqual(del_res.status_code, 200)
        self.assertTrue(del_res.json()["success"])

        # 7. Check 404 after deletion
        check_404 = self.client.get(f"/api/tasks/{task_id}")
        self.assertEqual(check_404.status_code, 404)

    def test_daily_briefing_synthesis(self):
        """Test daily briefing generation from real persisted tasks."""
        # Create an urgent task with amount
        self.client.post(
            "/api/tasks",
            json={
                "title": "Pay property tax",
                "deadline": "2026-11-01",
                "amount": "$350.00",
                "priority": "urgent"
            }
        )

        res = self.client.get("/api/briefing")
        self.assertEqual(res.status_code, 200)
        briefing = res.json()

        self.assertGreaterEqual(briefing["total_pending_tasks"], 1)
        self.assertGreaterEqual(briefing["urgent_tasks_count"], 1)
        self.assertEqual(briefing["total_pending_amount"], "$350.00")
        self.assertIn("Pay property tax", briefing["summary"])

    def test_extract_nonexistent_document_returns_404(self):
        """Test 404 Not Found when extracting from invalid document ID."""
        res = self.client.post("/api/documents/nonexistent-id/extract")
        self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()
