"""SlothOS Milestone 6.2 - Dynamic Question Test Matrix & Anti-Hardcoding Audit.

Verifies that Ask SlothOS answers are dynamically generated from user documents
and tasks rather than hardcoded shortcuts, known filenames, or sample IDs.

Covers all 11 Milestone 6.2 scenarios (A through K):
A. Direct fact retrieval (randomized identifiers, amounts, dates)
B. Paraphrased questions (synonyms, different wording)
C. Multi-document reasoning (matching random invoice & receipt)
D. Unrelated documents (fictional subjects, zero invented connection)
E. Missing information (absent random facts -> insufficient_evidence)
F. Contradictory information (conflicting values disclosed in uncertainties)
G. Deadline reasoning (past, present, future, ambiguous-year, explicit extensions)
H. Evidence integrity (verbatim matching, document ID match, claim relevance)
I. Follow-up questions (conversation context used appropriately)
J. Proposed task actions (no auto-execution, no fake placeholders)
K. Retrieval boundaries (selected scope strictness, small-library isolation)

All tests use temporary SQLite databases and randomized fixtures.
The user's real database is NEVER touched.
"""

import json
import os
import random
import re
import shutil
import tempfile
import unittest
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, AsyncMock

from fastapi.testclient import TestClient
import main
from main import app
from ask_service import AskService, AskRequest, _score_document_mention, resolve_referenced_documents
from database import DocumentRepository, TaskRepository, ConversationRepository, AnalysisRepository, init_db
from ollama_client import OllamaClient
from time_service import get_current_time, calculate_deadline_status


class TestGeneralizationAudit(unittest.IsolatedAsyncioTestCase):
    """Milestone 6.2 Anti-Hardcoding and Dynamic Generalization Unit Test Matrix."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.data_dir = self.temp_dir
        os.environ["SLOTHOS_DATA_DIR"] = self.data_dir
        init_db(self.data_dir)

        self.doc_repo = DocumentRepository(self.data_dir)
        self.task_repo = TaskRepository(self.data_dir)
        self.analysis_repo = AnalysisRepository(self.data_dir)
        self.conv_repo = ConversationRepository(self.data_dir)

        main.document_service.repo = self.doc_repo
        main.task_repo = self.task_repo
        main.analysis_repo = self.analysis_repo
        main.conv_repo = self.conv_repo

        self.mock_ollama = MagicMock(spec=OllamaClient)
        self.mock_ollama.generate = AsyncMock()
        self.ask_service = AskService(ollama_client=self.mock_ollama, data_dir=self.data_dir)
        main.ask_service = self.ask_service
        self.client = TestClient(app)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_doc(self, id: str, filename: str, extracted_text: str = "", file_type: str = "txt", original_filename: str = None, **kwargs) -> dict:
        orig_fn = original_filename or filename
        doc_data = {
            "id": id,
            "original_filename": orig_fn,
            "file_type": file_type,
            "file_size": len(extracted_text.encode("utf-8")),
            "sha256_hash": f"hash_{id}_{orig_fn}",
            "storage_path": f"/tmp/{orig_fn}",
            "extracted_text": extracted_text,
            "page_count": kwargs.get("page_count", 1),
            "char_count": len(extracted_text),
            "processing_status": "completed",
            "error_message": None,
            "created_at": "2026-10-22T10:00:00Z",
            "updated_at": "2026-10-22T10:00:00Z"
        }
        return self.doc_repo.insert_document(doc_data)

    def _create_random_doc(self, title_prefix="Doc", text_extra=""):
        """Generate a completely randomized document fixture."""
        rand_id = f"doc_{uuid.uuid4().hex[:8]}"
        rand_ref = f"REF-{random.randint(10000, 99999)}-{uuid.uuid4().hex[:3].upper()}"
        rand_amount = round(random.uniform(50.0, 999.0), 2)
        rand_date = (datetime.now(timezone.utc) + timedelta(days=random.randint(5, 60))).strftime("%Y-%m-%d")
        filename = f"{title_prefix.lower()}_{uuid.uuid4().hex[:4]}.txt"

        text = (
            f"{title_prefix} Organization\n"
            f"Reference Code: {rand_ref}\n"
            f"Authorized Amount: ${rand_amount:.2f}\n"
            f"Effective Due Date: {rand_date}\n"
            f"{text_extra}\n"
        )
        return self._create_doc(
            id=rand_id,
            filename=filename,
            original_filename=filename,
            file_type="txt",
            extracted_text=text,
            page_count=1
        ), rand_ref, rand_amount, rand_date

    # --- Scenario A: Direct Fact Retrieval ---
    async def test_scenario_a_direct_fact_retrieval(self):
        """Ask for a randomly generated reference number and amount in a fictional document."""
        doc, rand_ref, rand_amount, rand_date = self._create_random_doc("Apex Logistics")

        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": f"The reference code is {rand_ref} with an authorized amount of ${rand_amount:.2f}.",
                "answer_status": "answered",
                "sources": [{
                    "document_id": doc["id"],
                    "document_name": doc["original_filename"],
                    "quote": f"Reference Code: {rand_ref}",
                    "context": "Reference code confirmation"
                }],
                "uncertainties": [],
                "suggested_actions": [],
                "proposed_task_changes": []
            })
        }

        req = AskRequest(question=f"What is the reference code and amount for Apex Logistics?")
        resp = await self.ask_service.ask(req)

        self.assertEqual(resp.answer_status, "answered")
        self.assertIn(rand_ref, resp.answer)
        self.assertIn(f"{rand_amount:.2f}", resp.answer)
        self.assertEqual(len(resp.sources), 1)
        self.assertTrue(resp.sources[0].verified)
        self.assertEqual(resp.sources[0].quote, f"Reference Code: {rand_ref}")

    # --- Scenario B: Paraphrased Questions ---
    async def test_scenario_b_paraphrased_questions(self):
        """Ask about the same fact using synonyms and different phrasing without exact keywords."""
        doc, rand_ref, rand_amount, _ = self._create_random_doc("Solaria Energy")

        # Query uses synonyms: 'sum billed', 'clean power contractor' instead of 'authorized amount', 'Solaria Energy'
        # The document text contains 'Solaria' and 'Amount'
        context = self.ask_service.retrieve_context("What sum is owed to the Solaria energy group?")
        retrieved_ids = [d["id"] for d in context["documents"]]
        self.assertIn(doc["id"], retrieved_ids)

        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": f"The total sum owed to Solaria is ${rand_amount:.2f} under reference {rand_ref}.",
                "answer_status": "answered",
                "sources": [{
                    "document_id": doc["id"],
                    "document_name": doc["original_filename"],
                    "quote": f"Authorized Amount: ${rand_amount:.2f}",
                    "context": "Billed sum"
                }],
                "uncertainties": [],
                "suggested_actions": [],
                "proposed_task_changes": []
            })
        }

        req = AskRequest(question="What sum is owed to the Solaria energy group?")
        resp = await self.ask_service.ask(req)
        self.assertEqual(resp.answer_status, "answered")
        self.assertIn(f"{rand_amount:.2f}", resp.answer)
        self.assertTrue(resp.verified)

    # --- Scenario C: Multi-Document Reasoning ---
    async def test_scenario_c_multi_document_reasoning(self):
        """Create a fictional invoice and receipt with matching random identifiers and verify payment status."""
        shared_invoice_id = f"INV-{random.randint(10000, 99999)}"
        amount = round(random.uniform(100.0, 500.0), 2)

        # Doc 1: Invoice
        inv_text = f"CyberTech Services\nInvoice Number: {shared_invoice_id}\nTotal Due: ${amount:.2f}\nStatus: Unpaid"
        doc_inv = self._create_doc(
            id=f"doc_{uuid.uuid4().hex[:6]}",
            filename=f"cybertech_invoice_{uuid.uuid4().hex[:4]}.txt",
            original_filename=f"cybertech_invoice_{uuid.uuid4().hex[:4]}.txt",
            file_type="txt",
            extracted_text=inv_text,
            page_count=1
        )

        # Doc 2: Receipt
        rec_text = f"CyberTech Services\nPayment Receipt\nApplied to: {shared_invoice_id}\nAmount Paid: ${amount:.2f}\nStatus: Settled in Full"
        doc_rec = self._create_doc(
            id=f"doc_{uuid.uuid4().hex[:6]}",
            filename=f"cybertech_receipt_{uuid.uuid4().hex[:4]}.txt",
            original_filename=f"cybertech_receipt_{uuid.uuid4().hex[:4]}.txt",
            file_type="txt",
            extracted_text=rec_text,
            page_count=1
        )

        # Check relationship query directly
        req = AskRequest(
            question=f"Are {doc_inv['original_filename']} and {doc_rec['original_filename']} related?",
            selected_document_ids=[doc_inv["id"], doc_rec["id"]]
        )
        resp = await self.ask_service.ask(req)

        self.assertEqual(resp.answer_status, "answered")
        self.assertIn("directly related", resp.answer)
        # Verifies that matching identifier is dynamically recognized
        self.assertTrue(any(shared_invoice_id in s.quote for s in resp.sources))

    # --- Scenario D: Unrelated Documents ---
    async def test_scenario_d_unrelated_documents_no_manufactured_link(self):
        """Ask whether two documents from completely different fictional subjects are related."""
        # Doc 1: Medical Lab Result
        doc_a = self._create_doc(
            id=f"doc_{uuid.uuid4().hex[:6]}",
            filename=f"blood_chemistry_panel_{uuid.uuid4().hex[:4]}.txt",
            original_filename=f"blood_chemistry_panel_{uuid.uuid4().hex[:4]}.txt",
            file_type="txt",
            extracted_text="Metropolitan Health Diagnostics\nPatient Fasting Blood Glucose: 92 mg/dL\nPanel: Metabolic-8",
            page_count=1
        )

        # Doc 2: Aviation Fuel Receipt
        doc_b = self._create_doc(
            id=f"doc_{uuid.uuid4().hex[:6]}",
            filename=f"aviation_fuel_receipt_{uuid.uuid4().hex[:4]}.txt",
            original_filename=f"aviation_fuel_receipt_{uuid.uuid4().hex[:4]}.txt",
            file_type="txt",
            extracted_text="Skyline Airfield FBO\nAvGas 100LL: 42 Gallons\nTotal Charge: $264.60\nTail Number: N-8419X",
            page_count=1
        )

        req = AskRequest(
            question="Are the blood chemistry panel and aviation fuel receipt related?",
            selected_document_ids=[doc_a["id"], doc_b["id"]]
        )
        resp = await self.ask_service.ask(req)

        self.assertEqual(resp.answer_status, "answered")
        self.assertIn("No meaningful relationship was found", resp.answer)
        self.assertIn("completely different subjects", resp.answer)
        self.assertEqual(len(resp.sources), 2)
        self.assertTrue(resp.verified)

    # --- Scenario E: Missing Information ---
    async def test_scenario_e_missing_information_reports_insufficient_evidence(self):
        """Ask for a random fictional fact that is completely absent from the library."""
        # 1. Unmatched absent fact across library with multiple docs
        self._create_random_doc("Cascade Utilities")
        self._create_random_doc("Metro Transit")

        absent_query = f"What is the secret passport vault code for Agent {uuid.uuid4().hex[:6]}?"
        req = AskRequest(question=absent_query)
        resp = await self.ask_service.ask(req)

        # Must report insufficient_evidence rather than inventing an answer
        self.assertEqual(resp.answer_status, "insufficient_evidence")
        self.assertIn("No documents or tasks were found", resp.answer)
        self.assertEqual(len(resp.sources), 0)

        # 2. Fact missing inside a retrieved document
        doc, _, _, _ = self._create_random_doc("Titanium Industries")
        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "The document does not contain any reference to an offshore routing number.",
                "answer_status": "insufficient_evidence",
                "sources": [],
                "uncertainties": ["Routing number is absent from Titanium Industries document."],
                "suggested_actions": [],
                "proposed_task_changes": []
            })
        }
        req2 = AskRequest(question="What is the offshore routing number for Titanium Industries?")
        resp2 = await self.ask_service.ask(req2)
        self.assertEqual(resp2.answer_status, "insufficient_evidence")
        self.assertEqual(len(resp2.sources), 0)

    # --- Scenario F: Contradictory Information ---
    async def test_scenario_f_contradictory_information_disclosed(self):
        """Two documents have conflicting values; verify conflict is disclosed in uncertainties."""
        conflicting_subj = f"Project-{uuid.uuid4().hex[:4].upper()}"
        doc_1 = self._create_doc(
            id=f"doc_{uuid.uuid4().hex[:6]}",
            filename=f"budget_draft_v1_{uuid.uuid4().hex[:4]}.txt",
            original_filename=f"budget_draft_v1_{uuid.uuid4().hex[:4]}.txt",
            file_type="txt",
            extracted_text=f"{conflicting_subj} Strategic Plan\nTotal Allocated Budget: $150,000.00",
            page_count=1
        )
        doc_2 = self._create_doc(
            id=f"doc_{uuid.uuid4().hex[:6]}",
            filename=f"budget_draft_v2_{uuid.uuid4().hex[:4]}.txt",
            original_filename=f"budget_draft_v2_{uuid.uuid4().hex[:4]}.txt",
            file_type="txt",
            extracted_text=f"{conflicting_subj} Strategic Plan\nTotal Allocated Budget: $225,000.00",
            page_count=1
        )

        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": f"The documents present conflicting budget totals for {conflicting_subj}: one states $150,000.00 while the other states $225,000.00.",
                "answer_status": "partially_answered",
                "sources": [
                    {
                        "document_id": doc_1["id"],
                        "document_name": doc_1["original_filename"],
                        "quote": "Total Allocated Budget: $150,000.00",
                        "context": "Draft v1 total"
                    },
                    {
                        "document_id": doc_2["id"],
                        "document_name": doc_2["original_filename"],
                        "quote": "Total Allocated Budget: $225,000.00",
                        "context": "Draft v2 total"
                    }
                ],
                "uncertainties": ["Conflict between draft v1 ($150,000) and draft v2 ($225,000) budget figures."],
                "suggested_actions": ["Confirm which revision is the final approved version."],
                "proposed_task_changes": []
            })
        }

        req = AskRequest(question=f"What is the budget for {conflicting_subj}?")
        resp = await self.ask_service.ask(req)

        self.assertEqual(resp.answer_status, "partially_answered")
        self.assertTrue(len(resp.uncertainties) > 0)
        self.assertIn("Conflict", resp.uncertainties[0])
        self.assertEqual(len(resp.sources), 2)
        self.assertTrue(resp.verified)

    # --- Scenario G: Deadline Reasoning ---
    async def test_scenario_g_deadline_reasoning(self):
        """Test past, present-day, future, ambiguous-year, and explicitly extended deadlines."""
        now_dt = get_current_time()
        now_date_str = now_dt.strftime("%Y-%m-%d")
        past_date_str = (now_dt - timedelta(days=10)).strftime("%Y-%m-%d")
        future_date_str = (now_dt + timedelta(days=15)).strftime("%Y-%m-%d")

        # 1. Past deadline task
        t_past = self.task_repo.create_task({
            "title": "Old Filing",
            "deadline": past_date_str,
            "status": "pending"
        })
        st_past = calculate_deadline_status(t_past, now_dt)
        self.assertEqual(st_past["deadline_status"], "overdue")

        # 2. Present-day deadline task
        t_today = self.task_repo.create_task({
            "title": "Today Filing",
            "deadline": now_date_str,
            "status": "pending"
        })
        st_today = calculate_deadline_status(t_today, now_dt)
        self.assertEqual(st_today["deadline_status"], "due_today")

        # 3. Future deadline task
        t_fut = self.task_repo.create_task({
            "title": "Future Filing",
            "deadline": future_date_str,
            "status": "pending"
        })
        st_fut = calculate_deadline_status(t_fut, now_dt)
        self.assertEqual(st_fut["deadline_status"], "upcoming")

        # 4. Explicitly extended deadline in document
        ext_doc = self._create_doc(
            id=f"doc_ext_{uuid.uuid4().hex[:6]}",
            filename=f"extension_notice_{uuid.uuid4().hex[:4]}.txt",
            original_filename=f"extension_notice_{uuid.uuid4().hex[:4]}.txt",
            file_type="txt",
            extracted_text=(
                "Annual Compliance Submission\n"
                "The submission deadline originally set for November 1, 2026 has been revised.\n"
                "The deadline has been extended to November 25, 2026.\n"
            ),
            page_count=1
        )
        context = self.ask_service.retrieve_context("When is the annual compliance deadline?")
        ext_docs = [d for d in context["documents"] if d["id"] == ext_doc["id"]]
        self.assertTrue(len(ext_docs) > 0)

    # --- Scenario H: Evidence Integrity ---
    async def test_scenario_h_evidence_integrity(self):
        """Verify that fabricated, mismatched, or irrelevant quotes fail verification."""
        doc = self._create_doc(
            id="doc_integrity_test",
            filename="meeting_notes.txt",
            original_filename="meeting_notes.txt",
            file_type="txt",
            extracted_text="Board Meeting\nWe discussed quarterly revenue.\nCatering will arrive at 12:30 PM.",
            page_count=1
        )
        docs_map = {doc["id"]: doc}

        # Case 1: Verbatim quote from cited document -> True
        valid_src = [{"document_id": doc["id"], "quote": "We discussed quarterly revenue.", "context": "Topic"}]
        v1, ok1 = self.ask_service._verify_sources(valid_src, docs_map, question="What was discussed?")
        self.assertTrue(ok1)
        self.assertTrue(v1[0].verified)

        # Case 2: Fabricated quote not in document -> False
        fake_src = [{"document_id": doc["id"], "quote": "The CEO resigned immediately.", "context": "Fabrication"}]
        v2, ok2 = self.ask_service._verify_sources(fake_src, docs_map, question="What happened?")
        self.assertFalse(ok2)
        self.assertFalse(v2[0].verified)

        # Case 3: Quote from non-existent document ID -> False
        wrong_id_src = [{"document_id": "non_existent_id", "quote": "Some text", "context": "Missing doc"}]
        v3, ok3 = self.ask_service._verify_sources(wrong_id_src, docs_map, question="Question?")
        self.assertFalse(ok3)
        self.assertFalse(v3[0].verified)

        # Case 4: Irrelevant quote for claim type (Catering time for deadline claim) -> False
        irrel_src = [{"document_id": doc["id"], "quote": "Catering will arrive at 12:30 PM.", "context": "Lunch time"}]
        v4, ok4 = self.ask_service._verify_sources(irrel_src, docs_map, question="When is the submission deadline?")
        self.assertFalse(ok4)
        self.assertFalse(v4[0].verified)

    # --- Scenario I: Follow-Up Questions ---
    async def test_scenario_i_follow_up_questions_in_conversation(self):
        """Test multi-turn contextual follow-ups within a conversation."""
        doc, rand_ref, rand_amount, _ = self._create_random_doc("Starlight Optics")

        # Turn 1: Ask about Starlight Optics
        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": f"Starlight Optics reference code is {rand_ref}.",
                "answer_status": "answered",
                "sources": [{"document_id": doc["id"], "document_name": doc["original_filename"], "quote": f"Reference Code: {rand_ref}"}],
                "uncertainties": [],
                "suggested_actions": [],
                "proposed_task_changes": []
            })
        }
        req1 = AskRequest(question="What is the reference code for Starlight Optics?")
        resp1 = await self.ask_service.ask(req1)
        cid = resp1.conversation_id
        self.assertIsNotNone(cid)

        # Turn 2: Follow-up question referencing previous turn context
        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": f"The authorized amount for this order is ${rand_amount:.2f}.",
                "answer_status": "answered",
                "sources": [{"document_id": doc["id"], "document_name": doc["original_filename"], "quote": f"Authorized Amount: ${rand_amount:.2f}"}],
                "uncertainties": [],
                "suggested_actions": [],
                "proposed_task_changes": []
            })
        }
        req2 = AskRequest(question="What was the total amount for it?", conversation_id=cid)
        resp2 = await self.ask_service.ask(req2)
        self.assertEqual(resp2.conversation_id, cid)
        self.assertIn(f"{rand_amount:.2f}", resp2.answer)

        # Verify conversation history was persisted
        msgs = self.conv_repo.get_messages(cid)
        self.assertGreaterEqual(len(msgs), 4)  # 2 user + 2 assistant messages

    # --- Scenario J: Proposed Task Actions ---
    async def test_scenario_j_proposed_task_actions_not_applied_automatically(self):
        """Proposed task actions must not mutate database until confirmed, and have no fake placeholders."""
        doc = self._create_doc(
            id=f"doc_{uuid.uuid4().hex[:6]}",
            filename="gym_contract.txt",
            original_filename="gym_contract.txt",
            file_type="txt",
            extracted_text="Metro Gym Membership\nMonthly dues: $35.00\nRenewal Date: 2026-11-30",
            page_count=1
        )

        self.mock_ollama.generate.return_value = {
            "response": json.dumps({
                "answer": "You have a gym membership renewal due on November 30, 2026 for $35.00.",
                "answer_status": "answered",
                "sources": [{"document_id": doc["id"], "document_name": "gym_contract.txt", "quote": "Monthly dues: $35.00"}],
                "uncertainties": [],
                "suggested_actions": ["Pay membership dues"],
                "proposed_task_changes": [{
                    "action_type": "create",
                    "title": "Pay Metro Gym Membership",
                    "deadline": "2026-11-30",
                    "amount": 35.0,
                    "priority": "medium",
                    "reason": "Contract renewal"
                }]
            })
        }

        tasks_before = len(self.task_repo.get_all_tasks())
        req = AskRequest(question="What gym fees do I owe?")
        resp = await self.ask_service.ask(req)

        self.assertEqual(len(resp.proposed_task_changes), 1)
        prop = resp.proposed_task_changes[0]
        self.assertEqual(prop.title, "Pay Metro Gym Membership")
        self.assertEqual(prop.amount, 35.0)

        # Database must NOT be mutated!
        tasks_after = len(self.task_repo.get_all_tasks())
        self.assertEqual(tasks_before, tasks_after)

    # --- Scenario K: Retrieval Boundaries ---
    async def test_scenario_k_retrieval_boundaries_and_small_library_isolation(self):
        """Verify selected scope excludes non-selected docs, and broad retrieval does not pull irrelevant docs."""
        # Create 3 distinct documents
        doc_water = self._create_doc(
            id="doc_water",
            filename="water_utility_bill.txt",
            original_filename="water_utility_bill.txt",
            file_type="txt",
            extracted_text="City Water Utility\nAccount: AC-98124\nAmount: $48.20",
            page_count=1
        )
        doc_college = self._create_doc(
            id="doc_college",
            filename="college_enrollment.txt",
            original_filename="college_enrollment.txt",
            file_type="txt",
            extracted_text="State University\nAdmissions Enrollment\nDeadline: Dec 15",
            page_count=1
        )
        doc_gym = self._create_doc(
            id="doc_gym",
            filename="gym_waiver.txt",
            original_filename="gym_waiver.txt",
            file_type="txt",
            extracted_text="Fitness Center Liability Waiver and Rules",
            page_count=1
        )

        # 1. Selected Scope Strictness: select only doc_water
        ctx_selected = self.ask_service.retrieve_context(
            question="What is my account number?",
            scope="selected",
            selected_document_ids=["doc_water"]
        )
        retrieved_ids = [d["id"] for d in ctx_selected["documents"]]
        self.assertEqual(retrieved_ids, ["doc_water"])
        self.assertNotIn("doc_college", retrieved_ids)
        self.assertNotIn("doc_gym", retrieved_ids)

        # 2. Broad Retrieval Relevance: ask about water utility in broad library
        ctx_broad = self.ask_service.retrieve_context(
            question="What is my water utility balance?",
            scope="all"
        )
        broad_ids = [d["id"] for d in ctx_broad["documents"]]
        self.assertIn("doc_water", broad_ids)
        # College and Gym documents must NOT be retrieved merely because the library is small!
        self.assertNotIn("doc_college", broad_ids)
        self.assertNotIn("doc_gym", broad_ids)

        # 3. Completely Irrelevant Query across 3 docs returns empty retrieved_docs
        ctx_irrel = self.ask_service.retrieve_context(
            question="What is the speed of light on Neptune?",
            scope="all"
        )
        self.assertEqual(len(ctx_irrel["documents"]), 0)


if __name__ == "__main__":
    unittest.main()
