"""SlothOS Milestone 6.3 - Regression Test Suite.

Verifies:
1. College notice is retrieved for paraphrased deadline questions.
2. Revised deadline is extracted as 15 February 2021 and evaluated as past relative to 2026-10-22.
3. Unrelated documents are not included merely because the library is small.
4. Selected-document scope is strictly enforced.
5. Randomized new document with new vendor/amount/deadline is dynamically retrieved without hardcoding.
6. Relevant evidence is cited for payment and deadline claims.
7. Irrelevant verbatim quotes are rejected or rescued.
8. No-match early returns are distinguishable from model-generated answers.
9. Fast deterministic answers are not misreported as model inference.
10. Conversation and task-confirmation safeguards remain fully functional.
"""

import json
import os
import random
import shutil
import tempfile
import unittest
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

from ask_service import AskService, AskRequest, AskSource, check_quote_relevance
from database import DocumentRepository, TaskRepository, AnalysisRepository, ConversationRepository, init_db
from extraction_service import resolve_deadline_extensions
from time_service import set_injectable_clock, calculate_deadline_status
from ollama_client import OllamaClient


class TestAskAudit63(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="slothos_audit63_")
        self.data_dir = os.path.join(self.temp_dir, "data")
        os.makedirs(self.data_dir, exist_ok=True)
        init_db(self.data_dir)

        self.doc_repo = DocumentRepository(self.data_dir)
        self.task_repo = TaskRepository(self.data_dir)
        self.analysis_repo = AnalysisRepository(self.data_dir)
        self.conv_repo = ConversationRepository(self.data_dir)

        self.mock_ollama = MagicMock(spec=OllamaClient)
        self.mock_ollama.generate = AsyncMock()

        self.ask_service = AskService(
            ollama_client=self.mock_ollama,
            data_dir=self.data_dir
        )

        # Freeze clock at 2026-10-22 for deterministic temporal evaluation
        self.frozen_time = datetime(2026, 10, 22, 11, 0, 0, tzinfo=timezone.utc)
        set_injectable_clock(lambda: self.frozen_time)

    def tearDown(self):
        set_injectable_clock(None)
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_doc(self, id: str, filename: str, extracted_text: str) -> dict:
        doc_data = {
            "id": id,
            "original_filename": filename,
            "file_type": os.path.splitext(filename)[1].lstrip("."),
            "file_size": len(extracted_text.encode("utf-8")),
            "sha256_hash": f"hash_{id}_{filename}",
            "storage_path": f"/tmp/{filename}",
            "extracted_text": extracted_text,
            "page_count": 1,
            "char_count": len(extracted_text),
            "processing_status": "completed",
            "error_message": None,
            "created_at": "2026-10-22T08:00:00Z",
            "updated_at": "2026-10-22T08:00:00Z"
        }
        return self.doc_repo.insert_document(doc_data)

    # 1. College notice retrieved for paraphrased deadline questions
    async def test_1_college_notice_retrieved_for_paraphrased_deadline_question(self):
        college_text = (
            "DEEN DAYAL UPADHYAYA COLLEGE\n"
            "(University of Delhi)\n"
            "ADMISSION NOTICE\n"
            "This is to inform that the last date for admission is extended.\n"
            "Revised deadline: The last date for submission of application is extended upto 15.02.2021.\n"
            "Candidates are advised to complete all requirements.\n"
        )
        college_doc = self._create_doc("doc_college", "Screenshot 2026-10-22 at 9.34.07 AM.png", college_text)
        water_doc = self._create_doc(
            "doc_water",
            "acme_water_receipt.txt",
            "ACME Water Utility\nReceipt #9912\nAmount Paid: $45.50\nBalance: $0.00\nPayment settled on Oct 14, 2026."
        )

        query = "What was the revised college admission deadline, and is it already in the past?"
        context = self.ask_service.retrieve_context(query)

        retrieved_ids = [d["id"] for d in context["documents"]]
        self.assertIn("doc_college", retrieved_ids, "College notice must be retrieved for paraphrased query.")
        self.assertNotIn("doc_water", retrieved_ids, "Unrelated water document must not be retrieved.")

    # 2. Revised deadline extracted as 15 Feb 2021 and evaluated as past relative to 22 Oct 2026
    async def test_2_revised_deadline_extracted_and_evaluated_as_past(self):
        college_text = (
            "DEEN DAYAL UPADHYAYA COLLEGE\n"
            "Notice for Admission Process 2020-21\n"
            "The competent authority has extended the schedule.\n"
            "The last date for submitting documents has been extended upto 15th February, 2021.\n"
        )
        self._create_doc("doc_col", "college_notice.pdf", college_text)

        ext = resolve_deadline_extensions(college_text)
        self.assertTrue(ext["has_extension"])
        self.assertIn("15", ext["revised_deadline"])
        self.assertIn("February", ext["revised_deadline"])
        self.assertIn("2021", ext["revised_deadline"])

        # Evaluate status relative to authoritative frozen clock (2026-10-22)
        dl_status = calculate_deadline_status({"deadline": ext["revised_deadline"]})
        self.assertEqual(dl_status["deadline_status"], "overdue")
        self.assertLess(dl_status["days_remaining"], -2000, "15 Feb 2021 must be over 2000 days in the past relative to 2026.")

        # Test through ask service
        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "The revised college admission deadline was 15th February, 2021, and it has already passed.",
                "answer_status": "answered",
                "sources": [{
                    "document_id": "doc_col",
                    "document_name": "college_notice.pdf",
                    "quote": ext["evidence_quote"],
                    "context": "Deadline notice"
                }],
                "uncertainties": [],
                "suggested_actions": []
            })
        }

        req = AskRequest(question="What was the revised college admission deadline, and is it already in the past?")
        resp = await self.ask_service.ask(req)

        self.assertEqual(resp.answer_status, "answered")
        self.assertTrue(resp.verified)
        self.assertIn("15", resp.answer)
        self.assertIn("February", resp.answer)
        self.assertIn("2021", resp.answer)

    # 3. Unrelated document is not included merely because the library is small
    async def test_3_unrelated_document_excluded_in_small_library(self):
        self._create_doc("doc_water", "water_bill.txt", "City Water Authority\nAccount #4401\nTotal Due: $35.00")
        self._create_doc("doc_vet", "vet_clinic.txt", "Oakridge Vet Care\nPatient: Bella (Canine)\nVaccine: Rabies booster")

        query = "What vaccination did Bella receive at the vet clinic?"
        ctx = self.ask_service.retrieve_context(query)

        retrieved_ids = [d["id"] for d in ctx["documents"]]
        self.assertIn("doc_vet", retrieved_ids)
        self.assertNotIn("doc_water", retrieved_ids, "Water bill must not be included merely because library is small.")

    # 4. Selected-document scope is strictly enforced
    async def test_4_selected_document_scope_strictly_enforced(self):
        doc_a = self._create_doc("doc_a", "electricity.txt", "Power Co Bill: $120 due Nov 1, 2026")
        doc_b = self._create_doc("doc_b", "gym.txt", "Fitness Club Membership: $50 monthly")

        # Explicitly scope to doc_a only
        ctx = self.ask_service.retrieve_context(
            question="What is the monthly cost of my gym membership?",
            scope="selected",
            selected_document_ids=["doc_a"]
        )

        retrieved_ids = [d["id"] for d in ctx["documents"]]
        self.assertEqual(retrieved_ids, ["doc_a"], "Selected scope must never retrieve documents outside selected IDs.")
        self.assertNotIn("doc_b", retrieved_ids)

    # 5. Randomized document with new vendor/ref/amount/deadline is dynamically retrieved
    async def test_5_randomized_document_generalization(self):
        rand_suffix = uuid.uuid4().hex[:6]
        vendor = f"Solaris Energy {rand_suffix}"
        inv_ref = f"SOL-{random.randint(10000, 99999)}"
        amount = 418.75
        deadline = "2026-11-28"

        doc_text = (
            f"{vendor}\n"
            f"Commercial Service Invoice\n"
            f"Reference: {inv_ref}\n"
            f"Total Outstanding: ${amount:.2f}\n"
            f"Payment Due By: {deadline}\n"
        )
        rand_doc = self._create_doc(f"doc_{rand_suffix}", f"solaris_{rand_suffix}.txt", doc_text)

        # Ingest other unrelated docs
        self._create_doc("other_1", "notes.txt", "Meeting notes from project sprint planning.")
        self._create_doc("other_2", "dentist.txt", "Dental cleaning appointment confirmation.")

        query = f"When is the payment due for {vendor} invoice {inv_ref}?"
        ctx = self.ask_service.retrieve_context(query)

        retrieved_ids = [d["id"] for d in ctx["documents"]]
        self.assertIn(rand_doc["id"], retrieved_ids, "Randomized document must be retrieved without special-casing.")
        self.assertNotIn("other_1", retrieved_ids)
        self.assertNotIn("other_2", retrieved_ids)

    # 6. Relevant evidence is cited for payment and deadline claims
    async def test_6_relevant_evidence_cited_for_payment_and_deadline_claims(self):
        water_text = (
            "Acme Water Utility\n"
            "Payment Receipt\n"
            "Customer Account: 99482\n"
            "Payment received on Oct 14, 2026. Total Amount Paid: $45.50.\n"
            "Your account balance is $0.00.\n"
        )
        self._create_doc("doc_w_receipt", "acme_water_receipt.txt", water_text)

        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "Yes, your water bill of $45.50 has been settled in full.",
                "answer_status": "answered",
                "sources": [{
                    "document_id": "doc_w_receipt",
                    "document_name": "acme_water_receipt.txt",
                    "quote": "Payment received on Oct 14, 2026. Total Amount Paid: $45.50.",
                    "context": "Settlement proof"
                }],
                "uncertainties": [],
                "suggested_actions": []
            })
        }

        req = AskRequest(question="Was the water bill paid?")
        resp = await self.ask_service.ask(req)

        self.assertEqual(resp.answer_status, "answered")
        self.assertTrue(resp.verified)
        self.assertEqual(len(resp.sources), 1)
        self.assertTrue(resp.sources[0].is_authentic)
        self.assertTrue(resp.sources[0].is_relevant)
        self.assertIn("$45.50", resp.sources[0].quote)

    # 7. Irrelevant but verbatim quotations are rejected or rescued
    async def test_7_irrelevant_verbatim_quote_rejected_or_rescued(self):
        doc_text = (
            "Springfield Community Hospital\n"
            "Patient Billing Department\n"
            "123 Healthcare Blvd, Springfield, IL\n"
            "Copay Due: $25.00 by 2026-11-15\n"
        )
        self._create_doc("doc_hosp", "hospital_bill.txt", doc_text)

        # Case A: Model quotes the address line for a payment question -> rescued with the Copay Due line
        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "You have a copay due of $25.00 by 2026-11-15.",
                "answer_status": "answered",
                "sources": [{
                    "document_id": "doc_hosp",
                    "document_name": "hospital_bill.txt",
                    "quote": "123 Healthcare Blvd, Springfield, IL",
                    "context": "Location"
                }],
                "uncertainties": [],
                "suggested_actions": []
            })
        }

        req = AskRequest(question="How much is the hospital payment?")
        resp = await self.ask_service.ask(req)

        self.assertTrue(resp.verified)
        # Source was rescued with the authentic payment line
        self.assertTrue(any("$25.00" in s.quote for s in resp.sources))

        # Case B: Document text has NO payment information at all, but model returns a verbatim line
        self._create_doc("doc_flyer", "gym_flyer.txt", "Join our community yoga class on Saturdays at 9 AM.")
        is_rel, err = check_quote_relevance("How much was paid for the water bill?", "Join our community yoga class on Saturdays at 9 AM.", "Join our community yoga class on Saturdays at 9 AM.")
        self.assertFalse(is_rel, "Quote about yoga must be deemed irrelevant to payment claim.")

    # 8. No-match early returns are distinguishable from actual model-generated answers
    async def test_8_no_match_early_return_distinguishable_from_model_answer(self):
        self._create_doc("doc_lib1", "recipes.txt", "Grandma's secret sourdough recipe with whole wheat flour.")

        req = AskRequest(question="What is the interest rate on my car loan?")
        resp = await self.ask_service.ask(req)

        self.assertEqual(resp.answer_status, "insufficient_evidence")
        self.assertTrue(resp.early_return, "Early return flag must be True for no-match library queries.")
        self.assertFalse(resp.model_invoked, "Model must NOT be invoked when no relevant documents exist.")
        self.assertIsNone(resp.model_duration_ms)
        self.assertIsNotNone(resp.total_duration_ms)
        self.mock_ollama.generate.assert_not_called()

    # 9. Fast deterministic answers are not misreported as model inference
    async def test_9_fast_deterministic_answers_not_misreported_as_inference(self):
        doc_water = self._create_doc("doc_w", "water_receipt.txt", "Acme Water Receipt #101 Amount $45.50")
        doc_college = self._create_doc("doc_c", "college_notice.png", "Deen Dayal Upadhyaya College Admission Notice 2021")

        req = AskRequest(
            question="Are my water receipt and college notice related?",
            selected_document_ids=["doc_w", "doc_c"]
        )
        resp = await self.ask_service.ask(req)

        self.assertEqual(resp.answer_status, "answered")
        self.assertIn("No meaningful relationship was found", resp.answer)
        self.assertTrue(resp.early_return)
        self.assertFalse(resp.model_invoked, "Relationship evaluation must use deterministic gate, not LLM inference.")
        self.assertIsNone(resp.model_duration_ms)
        self.assertLess(resp.total_duration_ms, 500, "Deterministic gate must respond in under 500ms.")
        self.mock_ollama.generate.assert_not_called()

    # 10. Conversation and task-confirmation safeguards continue to work
    async def test_10_conversation_and_task_confirmation_safeguards(self):
        self._create_doc("doc_bill", "electric_bill.txt", "Apex Electric: $88.20 due 2026-11-10.")

        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "Your electric bill of $88.20 is due on 2026-11-10.",
                "answer_status": "answered",
                "sources": [{
                    "document_id": "doc_bill",
                    "document_name": "electric_bill.txt",
                    "quote": "Apex Electric: $88.20 due 2026-11-10.",
                    "context": "Bill details"
                }],
                "uncertainties": [],
                "suggested_actions": ["Pay before due date"],
                "proposed_task_changes": [{
                    "action_type": "create",
                    "title": "Pay Apex Electric Bill",
                    "deadline": "2026-11-10",
                    "amount": 88.20,
                    "priority": "medium",
                    "reason": "Upcoming electricity bill obligation"
                }]
            })
        }

        req = AskRequest(question="What is my electric bill?")
        resp = await self.ask_service.ask(req)

        # 1. Proposed task is returned for user confirmation, NOT automatically inserted into tasks table
        self.assertEqual(len(resp.proposed_task_changes), 1)
        self.assertEqual(resp.proposed_task_changes[0].title, "Pay Apex Electric Bill")
        tasks_in_db = self.task_repo.get_all_tasks()
        self.assertEqual(len(tasks_in_db), 0, "Proposed task must NOT be auto-inserted into DB without user confirmation.")

        # 2. Conversation messages are persisted with audit metrics
        messages = self.conv_repo.get_messages(resp.conversation_id)
        self.assertEqual(len(messages), 2, "User message and Assistant message must be saved.")
        assistant_msg = messages[1]
        self.assertEqual(assistant_msg["role"], "assistant")
        self.assertTrue(assistant_msg["model_invoked"])
        self.assertFalse(assistant_msg["early_return"])
        self.assertIsNotNone(assistant_msg["total_duration_ms"])


if __name__ == "__main__":
    unittest.main()
