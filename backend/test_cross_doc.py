"""Regression Test Suite for SlothOS Milestone 5: Cross-Document Intelligence.

Validates:
1. Analysis of two related documents (account numbers, invoice references).
2. Unrelated documents must not be falsely linked.
3. Matching invoice and receipt evidence.
4. Missing receipt must not be treated as proof of nonpayment ("Payment evidence was not found in the selected documents").
5. Conflicting amounts and deadlines across documents.
6. Explicit revised deadline across multiple documents.
7. Evidence quotations attributed to the correct source document.
8. Unsupported or hallucinated quotations flagged (verified=False, requires_review=True).
9. Malformed model output handled gracefully with fallback.
10. Empty OCR text handled gracefully without hallucinating content.
11. Ollama service unavailable returns HTTP 503.
12. Duplicate analysis behavior (reusing cached or forcing refresh).
13. Source document deletion marks historical analyses as incomplete/partial.
14. Document count limits (minimum 2, maximum 8) and text size limits (> 25k chars).
15. Full API lifecycle (create, list, get by ID, delete).
"""

import os
import json
import shutil
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from main import app
from database import DocumentRepository, AnalysisRepository, init_db, db_session
from cross_doc_service import CrossDocAnalysisService, CrossDocFinding, MIN_DOCUMENTS, MAX_DOCUMENTS, MAX_TOTAL_CHARS
from ollama_client import OllamaConnectionError


class TestCrossDocumentIntelligence(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        os.environ["SLOTHOS_DATA_DIR"] = self.temp_dir
        init_db(self.temp_dir)
        self.doc_repo = DocumentRepository(self.temp_dir)
        self.analysis_repo = AnalysisRepository(self.temp_dir)
        self.client = TestClient(app)

        # Patch singletons in main
        import main
        main.document_service.repo = self.doc_repo
        main.cross_doc_service.doc_repo = self.doc_repo
        main.cross_doc_service.analysis_repo = self.analysis_repo
        main.cross_doc_service.data_dir = self.temp_dir
        main.analysis_repo = self.analysis_repo

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_doc(self, doc_id: str, filename: str, text: str, file_type: str = "pdf") -> dict:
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
            "processing_status": "ready",
            "error_message": None,
            "created_at": "2026-10-22T00:00:00Z",
            "updated_at": "2026-10-22T00:00:00Z"
        }
        return self.doc_repo.insert_document(doc_data)

    def test_01_two_related_documents_linked_with_evidence(self):
        """Scenario 1: Analysis of two related documents (utility bill + reminder) with verified evidence."""
        doc1 = self._create_doc(
            "doc-bill",
            "Electric_Bill_Oct.pdf",
            "Metro Power Utility. Account Number: AC-99482. Total Due: $145.50. Due Date: November 15, 2026."
        )
        doc2 = self._create_doc(
            "doc-reminder",
            "Electric_Reminder.txt",
            "Metro Power Utility Reminder. Reference Account: AC-99482. Amount Due: $145.50. Please pay by Nov 15, 2026."
        )

        mock_response = json.dumps({
            "summary": "Both documents represent the October billing and subsequent reminder for Metro Power Account AC-99482.",
            "missing_information": None,
            "findings": [
                {
                    "title": "Matching Utility Account AC-99482",
                    "category": "related_documents",
                    "explanation": "Both documents share the same utility provider (Metro Power Utility) and account number AC-99482.",
                    "document_ids": ["doc-bill", "doc-reminder"],
                    "evidence": [
                        {"document_id": "doc-bill", "quote": "Account Number: AC-99482. Total Due: $145.50."},
                        {"document_id": "doc-reminder", "quote": "Reference Account: AC-99482. Amount Due: $145.50."}
                    ],
                    "confidence": "high",
                    "requires_review": False,
                    "suggested_action": "Verify bill against statement."
                }
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-bill", "doc-reminder"]))

        self.assertEqual(len(result.findings), 1)
        finding = result.findings[0]
        self.assertEqual(finding.category, "related_documents")
        self.assertEqual(len(finding.evidence), 2)
        # Verify quotes were validated verbatim
        self.assertTrue(finding.evidence[0].verified)
        self.assertTrue(finding.evidence[1].verified)
        self.assertFalse(finding.requires_review)

    def test_02_unrelated_documents_not_falsely_linked(self):
        """Scenario 2: Unrelated documents must not be falsely linked together."""
        doc1 = self._create_doc(
            "doc-gym",
            "Gym_Agreement.pdf",
            "Apex Fitness Club Membership. Monthly fee: $45.00. Member ID: 1044."
        )
        doc2 = self._create_doc(
            "doc-college",
            "Exam_Notice.pdf",
            "State University Department of Mathematics. Final examination schedule for Fall semester 2026."
        )

        mock_response = json.dumps({
            "summary": "The selected documents are completely unrelated obligations (fitness membership vs university exam schedule).",
            "missing_information": None,
            "findings": [
                {
                    "title": "No Shared Obligation or Account",
                    "category": "related_documents",
                    "explanation": "No matching organizations, account references, or shared subjects were identified between Apex Fitness Club and State University.",
                    "document_ids": ["doc-gym", "doc-college"],
                    "evidence": [
                        {"document_id": "doc-gym", "quote": "Apex Fitness Club Membership."},
                        {"document_id": "doc-college", "quote": "State University Department of Mathematics."}
                    ],
                    "confidence": "high",
                    "requires_review": False,
                    "suggested_action": None
                }
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-gym", "doc-college"]))

        self.assertEqual(len(result.findings), 1)
        self.assertIn("No Shared Obligation", result.findings[0].title)
        self.assertTrue(result.findings[0].evidence[0].verified)
        self.assertTrue(result.findings[0].evidence[1].verified)

    def test_03_matching_invoice_and_receipt_evidence(self):
        """Scenario 3: Matching invoice and receipt evidence confirming payment found."""
        self._create_doc(
            "doc-inv",
            "Dental_Invoice.pdf",
            "Bright Dental Clinic. Invoice #D-4012. Patient: Jane Doe. Total: $280.00."
        )
        self._create_doc(
            "doc-rec",
            "Dental_Receipt.png",
            "Bright Dental Clinic Receipt. Payment Received for Invoice #D-4012: $280.00. Paid via Visa on Oct 20, 2026."
        )

        mock_response = json.dumps({
            "summary": "Invoice #D-4012 is matched with a corresponding full payment receipt of $280.00.",
            "missing_information": None,
            "findings": [
                {
                    "title": "Payment Confirmed for Invoice #D-4012",
                    "category": "amount_discrepancy",
                    "explanation": "The receipt confirms full payment of $280.00 matching Invoice #D-4012 from Bright Dental Clinic.",
                    "document_ids": ["doc-inv", "doc-rec"],
                    "evidence": [
                        {"document_id": "doc-inv", "quote": "Invoice #D-4012. Patient: Jane Doe. Total: $280.00."},
                        {"document_id": "doc-rec", "quote": "Payment Received for Invoice #D-4012: $280.00."}
                    ],
                    "confidence": "high",
                    "requires_review": False,
                    "suggested_action": "File for tax or insurance reimbursement."
                }
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-inv", "doc-rec"]))

        self.assertEqual(len(result.findings), 1)
        self.assertEqual(result.findings[0].category, "amount_discrepancy")
        self.assertTrue(result.findings[0].evidence[0].verified)
        self.assertTrue(result.findings[0].evidence[1].verified)

    def test_04_missing_receipt_not_treated_as_proof_of_nonpayment(self):
        """Scenario 4: Missing receipt must be stated as 'payment evidence not found' rather than claiming nonpayment or fraud."""
        self._create_doc(
            "doc-water-bill",
            "Water_Bill.pdf",
            "City Water Dept. Bill #W-900. Total Due: $62.30. Due Date: November 1, 2026."
        )
        self._create_doc(
            "doc-water-notice",
            "Water_Reminder.pdf",
            "City Water Dept. Friendly Reminder for Bill #W-900: $62.30 is due soon."
        )

        mock_response = json.dumps({
            "summary": "Water billing notice and reminder for Bill #W-900 totaling $62.30.",
            "missing_information": "Payment confirmation receipt.",
            "findings": [
                {
                    "title": "Payment evidence was not found in the selected documents",
                    "category": "amount_discrepancy",
                    "explanation": "Payment evidence was not found in the selected documents for Water Bill #W-900 ($62.30).",
                    "document_ids": ["doc-water-bill", "doc-water-notice"],
                    "evidence": [
                        {"document_id": "doc-water-bill", "quote": "Total Due: $62.30. Due Date: November 1, 2026."}
                    ],
                    "confidence": "moderate",
                    "requires_review": False,
                    "suggested_action": "Check bank statement or upload payment receipt if already paid."
                }
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-water-bill", "doc-water-notice"]))

        self.assertEqual(len(result.findings), 1)
        explanation = result.findings[0].explanation
        self.assertIn("Payment evidence was not found in the selected documents", explanation)
        # Ensure it does NOT accuse user of fraud or assert definitive default
        self.assertNotIn("fraud", explanation.lower())

    def test_05_conflicting_amounts_and_deadlines(self):
        """Scenario 5: Detect conflicting amounts and flag for human review."""
        self._create_doc(
            "doc-contract",
            "Service_Contract.pdf",
            "Cloud Hosting Services Agreement. Monthly Fee: $120.00 payable by the 1st of each month."
        )
        self._create_doc(
            "doc-statement",
            "Monthly_Statement.pdf",
            "Cloud Hosting Services Monthly Statement. Monthly Fee Charged: $150.00 due on 1st."
        )

        mock_response = json.dumps({
            "summary": "Discrepancy detected between service contract amount and billing statement.",
            "missing_information": "Reason for $30 price increase.",
            "findings": [
                {
                    "title": "Amount Discrepancy: $120.00 vs $150.00",
                    "category": "amount_discrepancy",
                    "explanation": "Contract stipulates $120.00 monthly fee, but monthly statement charges $150.00.",
                    "document_ids": ["doc-contract", "doc-statement"],
                    "evidence": [
                        {"document_id": "doc-contract", "quote": "Monthly Fee: $120.00 payable"},
                        {"document_id": "doc-statement", "quote": "Monthly Fee Charged: $150.00 due"}
                    ],
                    "confidence": "high",
                    "requires_review": True,
                    "suggested_action": "Contact billing department to query the $30 discrepancy."
                }
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-contract", "doc-statement"]))

        self.assertEqual(len(result.findings), 1)
        finding = result.findings[0]
        self.assertEqual(finding.category, "amount_discrepancy")
        self.assertTrue(finding.requires_review)
        self.assertTrue(finding.evidence[0].verified)
        self.assertTrue(finding.evidence[1].verified)

    def test_06_explicit_revised_deadline_across_documents(self):
        """Scenario 6: Document 1 gives original deadline, Document 2 announces extension to new date."""
        self._create_doc(
            "doc-notice1",
            "Admission_Original.pdf",
            "College Admission 2026. Submit documents by October 15, 2026."
        )
        self._create_doc(
            "doc-notice2",
            "Admission_Extension.pdf",
            "College Admission 2026. The submission deadline has been extended to November 10, 2026."
        )

        mock_response = json.dumps({
            "summary": "College admission documents with initial deadline superseded by extension notice.",
            "missing_information": None,
            "findings": [
                {
                    "title": "College Admission Deadline Revised",
                    "category": "deadline_conflict",
                    "explanation": "Document 2 announces that the submission deadline has been extended to November 10, 2026.",
                    "document_ids": ["doc-notice1", "doc-notice2"],
                    "evidence": [
                        {"document_id": "doc-notice1", "quote": "Submit documents by October 15, 2026."},
                        {"document_id": "doc-notice2", "quote": "The submission deadline has been extended to November 10, 2026."}
                    ],
                    "confidence": "high",
                    "requires_review": False,
                    "suggested_action": "Submit by November 10, 2026."
                }
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-notice1", "doc-notice2"]))

        # Check deterministic layer captures extension
        self.assertTrue(any("November 10, 2026" in f.title or "November 10, 2026" in f.explanation for f in result.findings))

    def test_07_evidence_quotations_attributed_to_correct_source(self):
        """Scenario 7: Evidence quote from Doc A verified on Doc A, but rejected if misattributed to Doc B."""
        self._create_doc(
            "doc-alpha",
            "Alpha.txt",
            "Text exclusive to alpha document with specific token XYZ-123."
        )
        self._create_doc(
            "doc-beta",
            "Beta.txt",
            "Text exclusive to beta document with different token ABC-789."
        )

        # Model claims Doc A's quote came from Doc B!
        mock_response = json.dumps({
            "summary": "Test cross attribution.",
            "missing_information": None,
            "findings": [
                {
                    "title": "Misattributed Quote Test",
                    "category": "related_documents",
                    "explanation": "Testing quotation attribution.",
                    "document_ids": ["doc-alpha", "doc-beta"],
                    "evidence": [
                        # Correct attribution
                        {"document_id": "doc-alpha", "quote": "Text exclusive to alpha document with specific token XYZ-123."},
                        # False attribution: alpha's text attributed to beta!
                        {"document_id": "doc-beta", "quote": "Text exclusive to alpha document with specific token XYZ-123."}
                    ],
                    "confidence": "moderate",
                    "requires_review": False,
                    "suggested_action": None
                }
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-alpha", "doc-beta"]))

        finding = result.findings[0]
        # Quote on alpha must be verified
        self.assertTrue(finding.evidence[0].verified)
        # Quote misattributed to beta MUST FAIL verification!
        self.assertFalse(finding.evidence[1].verified)
        # Entire finding must now require review due to unverified quote
        self.assertTrue(finding.requires_review)

    def test_08_hallucinated_or_unsupported_quotations_flagged(self):
        """Scenario 8: Hallucinated or non-existent quotes are marked verified=False and requires_review=True."""
        self._create_doc(
            "doc-doc1",
            "Doc1.txt",
            "Real text in document one."
        )
        self._create_doc(
            "doc-doc2",
            "Doc2.txt",
            "Real text in document two."
        )

        mock_response = json.dumps({
            "summary": "Test hallucination.",
            "missing_information": None,
            "findings": [
                {
                    "title": "Hallucinated Claim",
                    "category": "related_documents",
                    "explanation": "Claim not found in document.",
                    "document_ids": ["doc-doc1", "doc-doc2"],
                    "evidence": [
                        {"document_id": "doc-doc1", "quote": "This sentence was completely fabricated by the model."}
                    ],
                    "confidence": "uncertain",
                    "requires_review": False,
                    "suggested_action": None
                }
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-doc1", "doc-doc2"]))

        finding = result.findings[0]
        self.assertFalse(finding.evidence[0].verified)
        self.assertTrue(finding.requires_review)

    def test_09_malformed_model_output_handled_gracefully(self):
        """Scenario 9: Malformed model output produces structured review warning without crashing."""
        self._create_doc("doc-1", "A.txt", "Some text.")
        self._create_doc("doc-2", "B.txt", "Other text.")

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = "This is definitely not JSON { broken ... [["

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-1", "doc-2"]))

        self.assertIsNotNone(result.summary)
        self.assertTrue(len(result.findings) >= 1)
        self.assertTrue(result.findings[0].requires_review)

    def test_10_empty_ocr_text_handled_gracefully(self):
        """Scenario 10: Empty text across documents returns clean warning without fabricating content."""
        self._create_doc("doc-empty1", "Empty1.png", "   ")
        self._create_doc("doc-empty2", "Empty2.png", "")

        mock_ollama = AsyncMock()
        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-empty1", "doc-empty2"]))

        self.assertIn("No readable text", result.summary)
        self.assertEqual(len(result.findings), 0)
        # Ollama must not have even been called for empty documents
        mock_ollama.generate.assert_not_called()

    def test_11_ollama_unavailable_returns_503(self):
        """Scenario 11: When Ollama daemon is unreachable, API returns HTTP 503."""
        self._create_doc("doc-1", "A.txt", "Content 1")
        self._create_doc("doc-2", "B.txt", "Content 2")

        with patch("main.ollama_client.generate", side_effect=OllamaConnectionError("Ollama offline")):
            res = self.client.post("/api/analyses/cross-document", json={
                "document_ids": ["doc-1", "doc-2"],
                "force_refresh": True
            })
            self.assertEqual(res.status_code, 503)
            self.assertEqual(res.json()["detail"]["error"], "Ollama Unavailable")

    def test_12_duplicate_analysis_cached_and_force_refresh(self):
        """Scenario 12: Repeated analysis of same documents reuses cached analysis unless force_refresh=True."""
        self._create_doc("doc-1", "A.txt", "Content 1")
        self._create_doc("doc-2", "B.txt", "Content 2")

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = json.dumps({
            "summary": "Cached analysis test.",
            "missing_information": None,
            "findings": []
        })

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        # Run 1: Calls model
        res1 = asyncio.run(service.analyze_documents(["doc-1", "doc-2"]))
        self.assertEqual(mock_ollama.generate.call_count, 1)

        # Run 2: Reuses cached analysis without calling model again
        res2 = asyncio.run(service.analyze_documents(["doc-1", "doc-2"]))
        self.assertEqual(mock_ollama.generate.call_count, 1)
        self.assertEqual(res1.id, res2.id)

        # Run 3: force_refresh=True forces model call
        res3 = asyncio.run(service.analyze_documents(["doc-1", "doc-2"], force_refresh=True))
        self.assertEqual(mock_ollama.generate.call_count, 2)

    def test_13_source_document_deletion_marks_partial(self):
        """Scenario 13: Deleting a source document marks historical analysis with has_partial_data and warning."""
        self._create_doc("doc-del1", "DeleteMe.pdf", "Some text for deletion.")
        self._create_doc("doc-keep2", "KeepMe.pdf", "Text to keep.")

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = json.dumps({
            "summary": "Pre-deletion analysis.",
            "missing_information": None,
            "findings": []
        })

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        res = asyncio.run(service.analyze_documents(["doc-del1", "doc-keep2"]))

        # Delete doc-del1 from DocumentRepository
        deleted = self.doc_repo.delete_document("doc-del1")
        self.assertTrue(deleted)

        # Check analysis in database
        analysis = self.analysis_repo.get_analysis(res.id)
        self.assertIsNotNone(analysis)
        self.assertTrue(bool(analysis.get("has_partial_data")))
        self.assertIn("deleted from the library", analysis.get("warning", ""))

    def test_14_document_count_and_text_limits_enforced(self):
        """Scenario 14: Enforces minimum (2), maximum (8), and text size limits (> 25k chars)."""
        self._create_doc("doc-single", "Single.txt", "Lone document.")

        mock_ollama = AsyncMock()
        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio

        # < 2 documents
        with self.assertRaises(ValueError) as ctx1:
            asyncio.run(service.analyze_documents(["doc-single"]))
        self.assertIn("At least 2 documents", str(ctx1.exception))

        # > 8 documents
        doc_ids = []
        for i in range(9):
            d_id = f"doc-limit-{i}"
            self._create_doc(d_id, f"File{i}.txt", f"Text {i}")
            doc_ids.append(d_id)

        with self.assertRaises(ValueError) as ctx2:
            asyncio.run(service.analyze_documents(doc_ids))
        self.assertIn("maximum of 8", str(ctx2.exception))

        # > 25,000 chars
        self._create_doc("doc-huge1", "Huge1.txt", "A" * 15000)
        self._create_doc("doc-huge2", "Huge2.txt", "B" * 15000)

        with self.assertRaises(ValueError) as ctx3:
            asyncio.run(service.analyze_documents(["doc-huge1", "doc-huge2"]))
        self.assertIn("maximum analysis capacity", str(ctx3.exception))

    def test_15_api_crud_endpoints(self):
        """Scenario 15: Full API lifecycle: POST, GET, GET by ID, and DELETE."""
        doc1 = self._create_doc("doc-api-1", "File1.pdf", "Account ABC-101 for electricity.")
        doc2 = self._create_doc("doc-api-2", "File2.pdf", "Payment receipt for Account ABC-101.")

        mock_response = json.dumps({
            "summary": "Account ABC-101 documents.",
            "missing_information": None,
            "findings": [
                {
                    "title": "Account ABC-101 match",
                    "category": "related_documents",
                    "explanation": "Both documents reference account ABC-101.",
                    "document_ids": ["doc-api-1", "doc-api-2"],
                    "evidence": [
                        {"document_id": "doc-api-1", "quote": "Account ABC-101 for electricity."}
                    ],
                    "confidence": "high",
                    "requires_review": False,
                    "suggested_action": None
                }
            ]
        })

        with patch("main.ollama_client.generate", new_callable=AsyncMock) as mock_gen:
            mock_gen.return_value = mock_response

            # 1. POST /api/analyses/cross-document
            post_res = self.client.post("/api/analyses/cross-document", json={
                "document_ids": ["doc-api-1", "doc-api-2"],
                "force_refresh": True
            })
            self.assertEqual(post_res.status_code, 200)
            data = post_res.json()
            analysis_id = data["id"]
            self.assertEqual(data["document_count"], 2)
            self.assertEqual(len(data["findings"]), 1)

            # 2. GET /api/analyses/cross-document
            list_res = self.client.get("/api/analyses/cross-document")
            self.assertEqual(list_res.status_code, 200)
            analyses = list_res.json()["analyses"]
            self.assertTrue(any(a["id"] == analysis_id for a in analyses))

            # 3. GET /api/analyses/cross-document/{analysis_id}
            get_res = self.client.get(f"/api/analyses/cross-document/{analysis_id}")
            self.assertEqual(get_res.status_code, 200)
            self.assertEqual(get_res.json()["id"], analysis_id)

            # 4. DELETE /api/analyses/cross-document/{analysis_id}
            del_res = self.client.delete(f"/api/analyses/cross-document/{analysis_id}")
            self.assertEqual(del_res.status_code, 200)

            # Verify 404 after deletion
            get_after_del = self.client.get(f"/api/analyses/cross-document/{analysis_id}")
            self.assertEqual(get_after_del.status_code, 404)

    def test_16_three_documents_related_and_unrelated_with_extension(self):
        """Scenario 16 (Regression): 3 documents including 2 related and 1 unrelated with revised deadline extension."""
        self._create_doc("doc-water-inv", "WaterInvoice.txt", "Acme Water District\nAccount: AC-44219\nInvoice: INV-8821\nTotal Due: $45.50\nDue: November 15, 2026")
        self._create_doc("doc-water-rec", "WaterReceipt.txt", "Acme Water District\nAccount: AC-44219\nReference: INV-8821\nAmount Paid: $45.50\nStatus: Paid in Full")
        self._create_doc("doc-scholarship", "Notice.txt", "Notice: The last date for submitting documents has been extended upto 15th February, 2021, failing which admission stands cancelled.")

        mock_response = json.dumps({
            "summary": "Water utility documents and an unrelated college scholarship notice.",
            "missing_information": None,
            "findings": [
                {
                    "title": "Water bill and payment match",
                    "category": "amount_discrepancy",
                    "explanation": "Invoice and receipt both show $45.50 for account AC-44219.",
                    "document_ids": ["doc-water-inv", "doc-water-rec"],
                    "evidence": [
                        {"document_id": "doc-water-inv", "quote": "Total Due: $45.50"},
                        {"document_id": "doc-water-rec", "quote": "Amount Paid: $45.50"}
                    ],
                    "confidence": "high",
                    "requires_review": False,
                    "suggested_action": "No action needed."
                }
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(
            ["doc-water-inv", "doc-water-rec", "doc-scholarship"],
            force_refresh=True
        ))

        self.assertIsNotNone(result)
        self.assertEqual(result.document_count, 3)
        self.assertEqual(result.relationship_status, "partially_related")

        # Confirm the revised deadline from doc-scholarship was isolated under individual_observations
        revised_obs = [f for f in result.individual_observations if "15th February, 2021" in f.title or "15th February, 2021" in f.explanation]
        self.assertTrue(len(revised_obs) > 0)
        ext_obs = revised_obs[0]
        self.assertEqual(ext_obs.category, "standalone_observation")
        self.assertIn("passed", ext_obs.suggested_action.lower())

        # Confirm unrelated document is not falsely linked into the water bill finding
        water_findings = [f for f in result.findings if f.title == "Water bill and payment match" or "Payment Confirmed" in f.title]
        self.assertTrue(len(water_findings) >= 1)
        self.assertNotIn("doc-scholarship", water_findings[0].document_ids)

    def test_17_findings_represented_as_strings(self):
        """Scenario 17: Model returns findings as strings instead of structured dictionaries."""
        self._create_doc("doc-str1", "DocA.txt", "Some agreement terms.")
        self._create_doc("doc-str2", "DocB.txt", "Amendment to agreement terms.")

        mock_response = json.dumps({
            "summary": "Summary of agreement and amendment.",
            "missing_information": None,
            "findings": [
                "Discovered matching agreement terms between DocA and DocB.",
                "Possible amendment dated 2026."
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        # Must not raise AttributeError: 'str' object has no attribute 'get'
        result = asyncio.run(service.analyze_documents(["doc-str1", "doc-str2"], force_refresh=True))
        self.assertIsNotNone(result)
        self.assertEqual(len(result.findings), 2)
        for f in result.findings:
            self.assertIsInstance(f, CrossDocFinding)
            self.assertTrue(len(f.explanation) > 0)

    def test_18_evidence_fields_with_unexpected_types(self):
        """Scenario 18: Evidence fields formatted as plain strings or non-dict items."""
        self._create_doc("doc-ev1", "Doc1.txt", "Reference ID: 99100")
        self._create_doc("doc-ev2", "Doc2.txt", "Payment Reference ID: 99100")

        mock_response = json.dumps({
            "summary": "Reference match.",
            "missing_information": None,
            "findings": [
                {
                    "title": "Matching ID",
                    "category": "related_documents",
                    "explanation": "Both match Reference ID 99100.",
                    "document_ids": ["doc-ev1", "doc-ev2"],
                    "evidence": [
                        "Reference ID: 99100",  # String instead of {"document_id": ..., "quote": ...}
                        12345                   # Unexpected int
                    ],
                    "confidence": "high",
                    "requires_review": False
                }
            ]
        })

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = mock_response

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        # Must not crash when processing evidence
        result = asyncio.run(service.analyze_documents(["doc-ev1", "doc-ev2"], force_refresh=True))
        self.assertIsNotNone(result)
        self.assertEqual(len(result.findings), 1)

    def test_19_model_returns_raw_string_instead_of_json_object(self):
        """Scenario 19: Gemma returns a plain string or completely malformed text."""
        self._create_doc("doc-plain1", "Doc1.txt", "Some text.")
        self._create_doc("doc-plain2", "Doc2.txt", "Other text.")

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = "Just an unstructured textual analysis from the model without valid JSON."

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-plain1", "doc-plain2"], force_refresh=True))
        self.assertIsNotNone(result)
        self.assertTrue(result.findings[0].requires_review)

    def test_20_cached_analysis_with_malformed_findings_structure(self):
        """Scenario 20: Cache contains malformed finding records without crashing retrieval."""
        self._create_doc("doc-cache-a", "A.txt", "Document A content.")
        self._create_doc("doc-cache-b", "B.txt", "Document B content.")

        # Insert a corrupt record into database directly
        with db_session(self.temp_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO cross_document_analyses
                (id, document_ids, model_used, summary, findings_json, missing_information, has_partial_data, warning, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                "corrupt-analysis-id",
                json.dumps(["doc-cache-a", "doc-cache-b"]),
                "gemma2:2b",
                "Corrupted findings cache summary",
                json.dumps(["String finding 1", {"invalid": "missing title and category"}]),
                None,
                0,
                None,
                "2026-10-22T00:00:00Z"
            ))

        mock_ollama = AsyncMock()
        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        # Must retrieve without raising AttributeError: 'str' object has no attribute 'get'
        result = asyncio.run(service.analyze_documents(["doc-cache-a", "doc-cache-b"], force_refresh=False))
        self.assertIsNotNone(result)
        self.assertEqual(result.id, "corrupt-analysis-id")

    def test_21_ollama_unavailable_raises_http_503(self):
        """Scenario 21: Ollama unreachable raises 503 Service Unavailable."""
        self._create_doc("doc-err1", "Doc1.txt", "First text.")
        self._create_doc("doc-err2", "Doc2.txt", "Second text.")

        with patch("main.ollama_client.generate", new_callable=AsyncMock) as mock_gen:
            mock_gen.side_effect = OllamaConnectionError("Cannot connect to local Ollama.")

            res = self.client.post("/api/analyses/cross-document", json={
                "document_ids": ["doc-err1", "doc-err2"],
                "force_refresh": True
            })
            self.assertEqual(res.status_code, 503)
            data = res.json()
            self.assertIn("detail", data)
            self.assertEqual(data["detail"]["error"], "Ollama Unavailable")


    # =========================================================================
    # Milestone 5.1: Fix False Cross-Document Relationships Regression Tests
    # =========================================================================

    def test_22_m51_water_receipt_plus_college_notice_unrelated(self):
        """Scenario 1: Water receipt + college notice → unrelated, no cross-document conflicts."""
        self._create_doc(
            "doc-water-rec",
            "acme_water_receipt.txt",
            "Acme Water District\nPayment Confirmation Receipt\nReference: INV-8821\nAccount Number: AC-44219\nAmount Paid: $45.50\nTransaction Date: November 02, 2026\nStatus: Paid in Full"
        )
        self._create_doc(
            "doc-college-notice",
            "Screenshot 2026-10-22 at 9.34.07 AM.png",
            "DEEN DAYAL UPADHYAYA COLLEGE\n(UNIVERSITY OF DELHI)\nDated: 08.02.2021\nNOTICE\nReference: Notice Dated 15.01.2021\nThis is for information all those Students admitted in First Year during the current Academic Session 2020-21, who had incomplete/improper documents that the last date for submitting Complete/Proper documents has been extended upto 15th February, 2021, failing which their admission will stand cancelled automatically.\nOfficiating Principal"
        )

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = json.dumps({
            "summary": "Water bill receipt and college notice.",
            "missing_information": None,
            "findings": []
        })

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-water-rec", "doc-college-notice"]))

        # 1. Must be classified as unrelated
        self.assertEqual(result.relationship_status, "unrelated")
        # 2. Must not generate any payment discrepancies between them
        self.assertEqual(len([f for f in result.findings if f.category == "amount_discrepancy"]), 0)
        # 3. Must not generate any deadline conflicts between them
        self.assertEqual(len([f for f in result.findings if f.category == "deadline_conflict"]), 0)
        # 4. Prominent explanation matching Requirement 3
        self.assertIn("These documents appear to concern different subjects", result.relationship_explanation)
        self.assertIn("water receipt records a utility payment", result.relationship_explanation)
        self.assertIn("college notice concerns an admission-document deadline", result.relationship_explanation)
        self.assertIn("No shared account, transaction, case, or obligation was identified", result.relationship_explanation)
        # 5. College notice revised deadline must be isolated in individual_observations
        self.assertTrue(any("15th February, 2021" in obs.title or "15th February, 2021" in obs.explanation for obs in result.individual_observations))

    def test_23_m51_water_invoice_plus_matching_receipt_related(self):
        """Scenario 2: Water invoice + matching receipt → related, payment recognized without discrepancy."""
        self._create_doc(
            "doc-water-inv",
            "acme_water_invoice.txt",
            "Acme Water District\nInvoice Number: INV-8821\nAccount: AC-44219\nService Period: October 2026\nTotal Due: $45.50\nPayment Due Date: November 15, 2026"
        )
        self._create_doc(
            "doc-water-rec",
            "acme_water_receipt.txt",
            "Acme Water District\nPayment Confirmation Receipt\nReference: INV-8821\nAccount Number: AC-44219\nAmount Paid: $45.50\nTransaction Date: November 02, 2026\nStatus: Paid in Full"
        )

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = json.dumps({
            "summary": "Invoice and receipt match for Acme Water District.",
            "missing_information": None,
            "findings": []
        })

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-water-inv", "doc-water-rec"]))

        self.assertEqual(result.relationship_status, "related")
        # Must confirm payment consistency for $45.50
        payment_findings = [f for f in result.findings if "$45.50" in f.title or "$45.50" in f.explanation]
        self.assertTrue(len(payment_findings) >= 1)
        # No false nonpayment claims
        self.assertFalse(any("unpaid" in f.explanation.lower() for f in result.findings))

    def test_24_m51_three_doc_water_test_partially_related(self):
        """Scenario 3: Water invoice + matching receipt + college notice → partially related, college notice isolated."""
        self._create_doc(
            "doc-w-inv",
            "acme_water_invoice.txt",
            "Acme Water District\nInvoice Number: INV-8821\nAccount: AC-44219\nTotal Due: $45.50\nDue Date: Nov 15, 2026"
        )
        self._create_doc(
            "doc-w-rec",
            "acme_water_receipt.txt",
            "Acme Water District\nReference: INV-8821\nAccount Number: AC-44219\nAmount Paid: $45.50"
        )
        self._create_doc(
            "doc-c-notice",
            "college_admission_notice.pdf",
            "DEEN DAYAL UPADHYAYA COLLEGE\nNOTICE: submission deadline has been extended upto 15th February, 2021."
        )

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = json.dumps({
            "summary": "Water invoice and receipt consistent.",
            "missing_information": None,
            "findings": []
        })

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-w-inv", "doc-w-rec", "doc-c-notice"]))

        self.assertEqual(result.relationship_status, "partially_related")
        self.assertIn("doc-w-inv", result.related_document_ids)
        self.assertIn("doc-w-rec", result.related_document_ids)
        self.assertIn("doc-c-notice", result.unrelated_document_ids)

        # College notice isolated from findings
        for f in result.findings:
            self.assertNotIn("doc-c-notice", f.document_ids)

        # College notice revised deadline isolated in individual observations
        self.assertTrue(any("15th February, 2021" in obs.title or "15th February, 2021" in obs.explanation for obs in result.individual_observations))

    def test_25_m51_invoice_receipt_reminder_different_amount_discrepancy(self):
        """Scenario 4: Invoice + receipt + reminder with a different amount → possible discrepancy requiring review."""
        self._create_doc(
            "doc-w1",
            "acme_water_invoice.txt",
            "Acme Water District\nInvoice Number: INV-8821\nAccount: AC-44219\nTotal Due: $45.50"
        )
        self._create_doc(
            "doc-w2",
            "acme_water_receipt.txt",
            "Acme Water District\nReference: INV-8821\nAccount: AC-44219\nAmount Paid: $45.50"
        )
        self._create_doc(
            "doc-w3",
            "acme_water_reminder.txt",
            "Acme Water District Reminder\nAccount: AC-44219\nUrgent Notice: Balance Due: $49.50"
        )

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = json.dumps({
            "summary": "Water documents with reminder.",
            "missing_information": None,
            "findings": []
        })

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-w1", "doc-w2", "doc-w3"]))

        self.assertEqual(result.relationship_status, "related")
        # Possible discrepancy flagged
        discrepancies = [f for f in result.findings if "$49.50" in f.explanation]
        self.assertTrue(len(discrepancies) >= 1)
        disc = discrepancies[0]
        self.assertEqual(disc.category, "amount_discrepancy")
        self.assertTrue(disc.requires_review)
        self.assertNotIn("fraud", disc.explanation.lower())

    def test_26_m51_same_generic_date_unrelated_subjects_unrelated(self):
        """Scenario 5: Documents with the same generic date but unrelated subjects → unrelated."""
        self._create_doc(
            "doc-gym",
            "Gym_Contract.pdf",
            "PowerHouse Gym Contract. Member: 8812. Monthly fee $50. Due Date: November 15, 2026."
        )
        self._create_doc(
            "doc-tax",
            "County_Property_Tax.pdf",
            "County Tax Assessor Notice. Parcel ID: 9940. Total tax due: $1,200. Due Date: November 15, 2026."
        )

        mock_ollama = AsyncMock()
        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-gym", "doc-tax"]))

        self.assertEqual(result.relationship_status, "unrelated")
        self.assertEqual(len([f for f in result.findings if f.category == "deadline_conflict"]), 0)

    def test_27_m51_matching_invoice_and_account_id_related(self):
        """Scenario 6: Documents with a matching invoice number and account identifier → related."""
        self._create_doc(
            "doc-inv-x",
            "Billing.pdf",
            "Metro Telecom. Invoice Number: INV-7721. Account Number: AC-3030. Amount Due: $89.00."
        )
        self._create_doc(
            "doc-bank-x",
            "Bank_Statement.pdf",
            "Bank of Commerce Statement. Auto-Debit Reference: INV-7721 for Account Number: AC-3030. Amount: $89.00."
        )

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = json.dumps({
            "summary": "Telecom invoice and matching bank payment statement.",
            "missing_information": None,
            "findings": []
        })

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-inv-x", "doc-bank-x"]))

        self.assertEqual(result.relationship_status, "related")

    def test_28_m51_explicit_reference_verifiable_only(self):
        """Scenario 7: Document explicitly referencing another → relationship established only when verifiable."""
        # Case A: Verifiable reference
        self._create_doc(
            "doc-c1",
            "Insurance_Policy.pdf",
            "Zenith Insurance Company. Policy Number: POL-5544. Coverage terms."
        )
        self._create_doc(
            "doc-c2",
            "Claim_Letter.pdf",
            "Claim Letter. In reference to Policy Number: POL-5544. Claim filed for water damage."
        )

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = json.dumps({"summary": "Policy and claim.", "findings": []})
        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result_verifiable = asyncio.run(service.analyze_documents(["doc-c1", "doc-c2"]))
        self.assertEqual(result_verifiable.relationship_status, "related")

        # Case B: Unverifiable / non-matching reference
        self._create_doc(
            "doc-c3",
            "Unrelated_Notice.pdf",
            "Parking Violation Notice. Regarding citation #PARK-999. Please pay $30."
        )
        result_unrelated = asyncio.run(service.analyze_documents(["doc-c1", "doc-c3"]))
        self.assertEqual(result_unrelated.relationship_status, "unrelated")

    def test_29_m51_insufficient_ocr_text_inconclusive(self):
        """Scenario 8: Insufficient OCR text → inconclusive rather than fabricated relationships."""
        self._create_doc("doc-ocr1", "Scan1.png", "Acme Water District. Account AC-100.")
        self._create_doc("doc-ocr2", "Scan2.png", "   ..  ")  # virtually empty text

        mock_ollama = AsyncMock()
        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-ocr1", "doc-ocr2"]))

        self.assertEqual(result.relationship_status, "inconclusive")
        self.assertIn("insufficient or unreadable", result.relationship_explanation.lower())

    def test_30_m51_malformed_cached_relationship_data_graceful(self):
        """Scenario 9: Malformed or legacy cached relationship data is bypassed gracefully."""
        # Insert a legacy cached row with NULL relationship_status
        with db_session(self.temp_dir) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO cross_document_analyses (
                    id, document_ids, model_used, summary,
                    findings_json, missing_information, has_partial_data,
                    warning, created_at, relationship_status
                ) VALUES (
                    'legacy-cached-id', json_array('doc-leg1', 'doc-leg2'), 'gemma2:2b',
                    'Legacy cached summary without valid relationship.',
                    '[]', NULL, 0, NULL, '2026-10-21T00:00:00Z', NULL
                );
            """)

        self._create_doc("doc-leg1", "Leg1.pdf", "Acme Water. Account AC-500. Total due $30.")
        self._create_doc("doc-leg2", "Leg2.pdf", "Acme Water Receipt. Account AC-500. Paid $30.")

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = json.dumps({"summary": "Fresh analysis.", "findings": []})
        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        # Must bypass legacy cache and generate fresh analysis with valid relationship_status
        result = asyncio.run(service.analyze_documents(["doc-leg1", "doc-leg2"], force_refresh=False))
        self.assertNotEqual(result.id, "legacy-cached-id")
        self.assertEqual(result.relationship_status, "related")

    def test_31_m51_every_displayed_cross_doc_finding_has_valid_evidence(self):
        """Scenario 10: Every displayed cross-document finding has valid evidence from its cited source documents."""
        self._create_doc(
            "doc-e-inv",
            "Invoice.pdf",
            "Metro Water. Account: AC-1122. Total due: $55.00."
        )
        self._create_doc(
            "doc-e-rec",
            "Receipt.pdf",
            "Metro Water. Account: AC-1122. Amount paid: $55.00."
        )

        mock_ollama = AsyncMock()
        mock_ollama.generate.return_value = json.dumps({
            "summary": "Water billing.",
            "findings": [
                {
                    "title": "Payment Settlement",
                    "category": "amount_discrepancy",
                    "explanation": "Receipt confirms payment matching invoice.",
                    "document_ids": ["doc-e-inv", "doc-e-rec"],
                    "evidence": [
                        {"document_id": "doc-e-inv", "quote": "Total due: $55.00."},
                        {"document_id": "doc-e-rec", "quote": "Amount paid: $55.00."}
                    ],
                    "confidence": "high",
                    "requires_review": False
                }
            ]
        })

        service = CrossDocAnalysisService(data_dir=self.temp_dir, ollama=mock_ollama)
        import asyncio
        result = asyncio.run(service.analyze_documents(["doc-e-inv", "doc-e-rec"]))

        for finding in result.findings:
            if len(finding.document_ids) >= 2:
                for ev in finding.evidence:
                    self.assertTrue(ev.verified)
                self.assertFalse(finding.requires_review)


if __name__ == "__main__":
    unittest.main()


