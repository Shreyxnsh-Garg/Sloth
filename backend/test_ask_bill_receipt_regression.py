"""End-to-End Regression Tests for Ask SlothOS: Bill Deadline & Receipt Conflict.

Verifies:
1. Exact scenario: Bill (due 30 Oct 2026, Unpaid) + Receipt (paid 23 Oct 2026, Payment received).
2. The bill's payment deadline is 30 October 2026 (never overridden by receipt date).
3. The receipt's payment date is 23 October 2026 (never treated as deadline or extension).
4. The Unpaid status vs. Receipt Payment Received contradiction is explicitly disclosed.
5. "Payment is confirmed with no further action needed" is prohibited.
6. Evidence quotations and source provenance remain 100% faithful to originating documents.
7. Retrieval brings in both the bill and the receipt for dual-intent queries.
8. Deterministic tests do not rely on live LLM availability.
"""

import sys
import os
import json
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ask_service import (
    AskService,
    AskRequest,
    check_quote_relevance,
    find_deadline_evidence_quote,
    find_payment_evidence_quote,
)
from database import DocumentRepository, TaskRepository, ConversationRepository, DEFAULT_DATA_DIR
from extraction_service import is_payment_receipt, resolve_deadline_extensions


BILL_TEXT = """\
WATER UTILITY BILL
Account: TEST-1042
Bill Date: 01 October 2026
Amount Due: ₹850
Payment Deadline: 30 October 2026
Status: Unpaid

Please pay the amount before the payment deadline to avoid late fees."""

RECEIPT_TEXT = """\
WATER UTILITY DEPARTMENT
Payment Receipt

Account: TEST-1042
Amount Paid: ₹850
Payment Date: 23 October 2026
Reference: TEST-PAY-01
Statement: Payment received for the water utility account."""


class TestAskBillReceiptRegression(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.temp_dir = os.path.join(os.path.dirname(__file__), "data_test_ask_regression")
        os.makedirs(self.temp_dir, exist_ok=True)
        self.doc_repo = DocumentRepository(self.temp_dir)
        self.task_repo = TaskRepository(self.temp_dir)
        self.conv_repo = ConversationRepository(self.temp_dir)

        # Mock OllamaClient for deterministic CI execution
        self.mock_ollama = AsyncMock()
        self.ask_service = AskService(ollama_client=self.mock_ollama, data_dir=self.temp_dir)

    def tearDown(self):
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)

    def _create_doc(self, doc_id: str, filename: str, text: str, file_type: str = "txt") -> dict:
        doc_data = {
            "id": doc_id,
            "original_filename": filename,
            "file_type": file_type,
            "file_size": len(text.encode("utf-8")),
            "sha256_hash": f"hash_{doc_id}_{filename}",
            "storage_path": f"/tmp/{filename}",
            "extracted_text": text,
            "page_count": 1,
            "char_count": len(text),
            "processing_status": "completed",
            "error_message": None,
            "created_at": "2026-10-22T10:00:00Z",
            "updated_at": "2026-10-22T10:00:00Z"
        }
        return self.doc_repo.insert_document(doc_data)

    async def test_01_exact_scenario_bill_deadline_and_receipt_conflict(self):
        """Test exact scenario: bill deadline is 30 Oct, receipt paid 23 Oct, conflict disclosed."""
        self._create_doc("doc_bill", "slothos_test.txt", BILL_TEXT)
        self._create_doc("doc_rcpt", "slothos_test_receipt.txt", RECEIPT_TEXT)

        # Mock model response that might be somewhat naive or accurate
        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "The water bill payment deadline is 30 October 2026. The receipt confirms the payment was made on 23 October 2026.",
                "answer_status": "answered",
                "sources": [
                    {
                        "document_id": "doc_bill",
                        "document_name": "slothos_test.txt",
                        "quote": "Payment Deadline: 30 October 2026",
                        "context": "Payment deadline from bill"
                    },
                    {
                        "document_id": "doc_rcpt",
                        "document_name": "slothos_test_receipt.txt",
                        "quote": "Payment received for the water utility account.",
                        "context": "Receipt payment statement"
                    }
                ],
                "uncertainties": [],
                "suggested_actions": ["Verify payment status with the water utility provider."],
                "proposed_task_changes": []
            })
        }

        req = AskRequest(question="What is the water bill payment deadline, and does the receipt prove the bill was paid?")
        res = await self.ask_service.ask(req)

        # 1. Payment deadline from bill (30 October 2026)
        self.assertIn("30 October 2026", res.answer)
        self.assertNotIn("revised deadline extension", res.answer.lower())

        # 2. Receipt reports payment on 23 October 2026
        self.assertIn("23 October 2026", res.answer)

        # 3. Conflict / contradiction between Unpaid status and Receipt
        self.assertIn("unpaid", res.answer.lower())
        self.assertTrue(
            any(w in res.answer.lower() for w in ["conflict", "contradiction", "discrepancy", "review", "verification"]),
            f"Answer must report the conflict: {res.answer}"
        )
        self.assertNotIn("no further action is required", res.answer.lower())
        self.assertNotIn("payment is confirmed with no further action", res.answer.lower())

        # 4. Sources verification
        bill_sources = [s for s in res.sources if s.document_id == "doc_bill"]
        rcpt_sources = [s for s in res.sources if s.document_id == "doc_rcpt"]
        self.assertTrue(len(bill_sources) >= 1)
        self.assertTrue(len(rcpt_sources) >= 1)

        # Check provenance: bill source has deadline, receipt source has payment evidence
        self.assertIn("30 October 2026", bill_sources[0].quote)
        self.assertNotIn("deadline", rcpt_sources[0].quote.lower())
        self.assertNotIn("deadline extension", rcpt_sources[0].context.lower())
        self.assertTrue(all(s.verified for s in res.sources))

        # 5. Uncertainties and suggested actions
        self.assertTrue(any("conflict" in u.lower() or "unpaid" in u.lower() for u in res.uncertainties))
        self.assertTrue(any("verify" in a.lower() for a in res.suggested_actions))

    async def test_02_reconciles_model_hallucination_of_payment_date_as_deadline(self):
        """If model hallucinates that receipt date is a revised deadline, pipeline corrects it."""
        self._create_doc("doc_bill", "slothos_test.txt", BILL_TEXT)
        self._create_doc("doc_rcpt", "slothos_test_receipt.txt", RECEIPT_TEXT)

        # Model output containing the hallucination
        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "The water bill payment deadline is 23 October 2026. The receipt confirms payment in full. No further action is required.",
                "answer_status": "answered",
                "sources": [
                    {
                        "document_id": "doc_rcpt",
                        "document_name": "slothos_test_receipt.txt",
                        "quote": "Payment Date: 23 October 2026",
                        "context": "Payment deadline"
                    }
                ],
                "uncertainties": [],
                "suggested_actions": ["No further action is required."],
                "proposed_task_changes": []
            })
        }

        req = AskRequest(question="What is the water bill payment deadline, and does the receipt prove the bill was paid?")
        res = await self.ask_service.ask(req)

        # The deadline must be corrected to 30 October 2026
        self.assertIn("30 October 2026", res.answer)
        # 23 October must be identified as payment date from the receipt
        self.assertIn("23 October 2026", res.answer)
        # Conflict must be disclosed
        self.assertIn("unpaid", res.answer.lower())
        self.assertNotIn("no further action is required", res.answer.lower())
        # Naive action must be removed
        for a in res.suggested_actions:
            self.assertNotIn("no further action", a.lower())

    def test_03_quote_relevance_multi_intent_and_payment_date_exclusion(self):
        """Test check_quote_relevance accepts both intents in dual queries, but rejects payment date as deadline."""
        dual_q = "What is the water bill payment deadline, and does the receipt prove the bill was paid?"

        # Receipt payment quote is relevant for the payment intent
        is_rel, err = check_quote_relevance(dual_q, "Payment received for the water utility account.", RECEIPT_TEXT)
        self.assertTrue(is_rel, f"Payment quote should be relevant: {err}")

        # Receipt payment date is relevant for payment intent
        is_rel, err = check_quote_relevance(dual_q, "Payment Date: 23 October 2026", RECEIPT_TEXT)
        self.assertTrue(is_rel, f"Payment date should be relevant for payment: {err}")

        # Bill deadline quote is relevant for deadline intent
        is_rel, err = check_quote_relevance(dual_q, "Payment Deadline: 30 October 2026", BILL_TEXT)
        self.assertTrue(is_rel, f"Deadline quote should be relevant: {err}")

        # For a pure deadline question, payment date line must NOT be accepted as deadline evidence
        pure_dl_q = "What is the deadline for this bill?"
        is_rel, err = check_quote_relevance(pure_dl_q, "Payment Date: 23 October 2026", RECEIPT_TEXT)
        self.assertFalse(is_rel, "Payment date must not be accepted as a deadline quote")

    def test_04_find_deadline_evidence_quote_ignores_receipts(self):
        """find_deadline_evidence_quote must return None for receipts."""
        self.assertTrue(is_payment_receipt(RECEIPT_TEXT))
        self.assertIsNone(find_deadline_evidence_quote(RECEIPT_TEXT))

        # Bill has deadline quote
        dl_quote = find_deadline_evidence_quote(BILL_TEXT)
        self.assertIsNotNone(dl_quote)
        self.assertIn("30 October 2026", dl_quote)

    def test_05_receipt_not_treated_as_deadline_extension(self):
        """resolve_deadline_extensions must return has_extension=False for receipts."""
        ext = resolve_deadline_extensions(RECEIPT_TEXT)
        self.assertFalse(ext["has_extension"])

    async def test_06_retrieval_includes_both_bill_and_receipt(self):
        """Retrieval must include both bill and receipt when question mentions both in multi-doc library."""
        self._create_doc("d_bill", "slothos_test.txt", BILL_TEXT)
        self._create_doc("d_rcpt", "slothos_test_receipt.txt", RECEIPT_TEXT)
        self._create_doc("d_other1", "notes.txt", "Random meeting notes about quarterly projections.")
        self._create_doc("d_other2", "schedule.txt", "Gym workout schedule for November.")

        ctx = self.ask_service.retrieve_context("What is the water bill payment deadline, and does the receipt prove the bill was paid?")
        retrieved_ids = [d["id"] for d in ctx["documents"]]
        self.assertIn("d_bill", retrieved_ids, "Bill must be retrieved")
        self.assertIn("d_rcpt", retrieved_ids, "Receipt must be retrieved")

    async def test_07_unsupported_deadline_update_is_omitted(self):
        """Issue 1: Proposed action update_deadline must be dropped when no extension exists."""
        self._create_doc("doc_bill", "slothos_test.txt", BILL_TEXT)
        self._create_doc("doc_rcpt", "slothos_test_receipt.txt", RECEIPT_TEXT)

        # Model naively proposes update_deadline reflecting the bill's original deadline
        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "The water bill payment deadline is 30 October 2026. The receipt indicates payment of ₹850 on 23 October 2026.",
                "answer_status": "answered",
                "sources": [
                    {
                        "document_id": "doc_bill",
                        "document_name": "slothos_test.txt",
                        "quote": "Payment Deadline: 30 October 2026",
                        "context": "Bill deadline"
                    }
                ],
                "uncertainties": ["Document conflict"],
                "suggested_actions": ["Verify payment status with water utility provider."],
                "proposed_task_changes": [
                    {
                        "action_type": "update_deadline",
                        "title": "Update Water Bill Deadline",
                        "deadline": "2026-10-30",
                        "reason": "To reflect the updated payment deadline."
                    }
                ]
            })
        }

        req = AskRequest(question="What is the water bill payment deadline, and does the receipt prove the bill was paid?")
        res = await self.ask_service.ask(req)

        # Proposed update_deadline action MUST be omitted because no revised extension exists
        self.assertEqual(len(res.proposed_task_changes), 0, "Unsupported update_deadline action must be omitted")

    async def test_08_currency_fidelity_preserved_in_proposed_actions(self):
        """Issue 2: Proposed task actions must preserve source currency (₹) and never default to USD ($)."""
        self._create_doc("doc_bill", "slothos_test.txt", BILL_TEXT)

        # Model proposes a new task with amount: 850 or $850
        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "The water bill deadline is 30 October 2026 for ₹850.",
                "answer_status": "answered",
                "sources": [
                    {
                        "document_id": "doc_bill",
                        "document_name": "slothos_test.txt",
                        "quote": "Payment Deadline: 30 October 2026",
                        "context": "Bill deadline"
                    }
                ],
                "uncertainties": [],
                "suggested_actions": ["Pay the bill before 30 October."],
                "proposed_task_changes": [
                    {
                        "action_type": "create",
                        "title": "Pay Water Utility Bill",
                        "deadline": "2026-10-30",
                        "amount": "$850",
                        "currency": "$",
                        "reason": "To pay the upcoming utility bill."
                    }
                ]
            })
        }

        req = AskRequest(question="What is due on my water bill?")
        res = await self.ask_service.ask(req)

        self.assertEqual(len(res.proposed_task_changes), 1)
        change = res.proposed_task_changes[0]
        self.assertEqual(change.action_type, "create")
        # Currency must be converted/retained as ₹, not $
        self.assertEqual(change.currency, "₹")
        self.assertIn("₹", str(change.amount))
        self.assertNotIn("$", str(change.amount))
        self.assertIn("850", str(change.amount))

    async def test_09_legitimate_deadline_extension_permits_update_deadline(self):
        """When an explicit extension notice exists in source documents, update_deadline is permitted."""
        extension_text = """\
WATER UTILITY NOTICE
Account: TEST-1042
Subject: Payment Deadline Extension
Notice: Due to maintenance, the payment deadline for your water utility account has been extended to 15 November 2026."""
        self._create_doc("doc_bill", "slothos_test.txt", BILL_TEXT)
        self._create_doc("doc_ext", "extension_notice.txt", extension_text)

        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "The water bill payment deadline has been extended to 15 November 2026.",
                "answer_status": "answered",
                "sources": [
                    {
                        "document_id": "doc_ext",
                        "document_name": "extension_notice.txt",
                        "quote": "payment deadline for your water utility account has been extended to 15 November 2026",
                        "context": "Extension notice"
                    }
                ],
                "uncertainties": [],
                "suggested_actions": ["Pay the bill before 15 November."],
                "proposed_task_changes": [
                    {
                        "action_type": "update_deadline",
                        "title": "Update Water Bill Deadline",
                        "deadline": "15 November 2026",
                        "reason": "Official extension granted to 15 November 2026."
                    }
                ]
            })
        }

        req = AskRequest(question="Was the water bill deadline extended?")
        res = await self.ask_service.ask(req)

        self.assertEqual(len(res.proposed_task_changes), 1)
        self.assertEqual(res.proposed_task_changes[0].action_type, "update_deadline")
        self.assertEqual(res.proposed_task_changes[0].deadline, "15 November 2026")

    def test_10_daily_briefing_pending_amount_preserves_currency(self):
        """Daily briefing formatting must use ₹ when tasks or documents are denominated in INR."""
        from extraction_service import ExtractionService

        extraction_service = ExtractionService(
            data_dir=self.temp_dir,
            ollama_client=self.mock_ollama
        )
        self._create_doc("doc_bill", "slothos_test.txt", BILL_TEXT)
        self.task_repo.create_task({
            "id": "t1",
            "title": "Water Utility Bill",
            "amount": "₹850",
            "deadline": "2026-10-30",
            "status": "pending",
            "priority": "high",
            "document_id": "doc_bill",
            "created_at": "2026-10-22T10:00:00Z"
        })

        briefing = extraction_service.generate_daily_briefing()
        self.assertIsNotNone(briefing["total_pending_amount"])
        self.assertTrue(briefing["total_pending_amount"].startswith("₹"))
        self.assertIn("850.00", briefing["total_pending_amount"])
        self.assertNotIn("$", briefing["total_pending_amount"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
