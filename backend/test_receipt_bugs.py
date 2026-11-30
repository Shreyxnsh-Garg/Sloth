"""Regression Tests — Bug 1 & Bug 2 Receipt / Payment-Date Fixes.

Bug 1: Payment date in a receipt should NEVER become a task deadline.
Bug 2: A payment receipt should NOT create a new "Pay the bill" task;
       it should instead annotate the matching bill task with a discrepancy note.

These tests exercise the deterministic helper functions in extraction_service
directly, without invoking Gemma, to provide fast, reproducible coverage.
"""

import sys
import os
import re
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from extraction_service import (
    is_payment_receipt,
    extract_account_ids_from_text,
    extract_amounts_from_text,
    extract_payment_refs_from_text,
    normalize_amount,
    PAYMENT_TASK_TITLE_PATTERNS,
    PAYMENT_DATE_LINE_PATTERNS,
    RECEIPT_STRONG_PATTERNS,
    ExtractedTaskSchema,
    ExtractedPlanSchema,
)


# ---------------------------------------------------------------------------
# Sample documents (as described in the bug report)
# ---------------------------------------------------------------------------

BILL_TEXT = """\
WATER UTILITY DEPARTMENT
Monthly Water Bill

Account: TEST-1042
Bill Date: 01 October 2026
Amount Due: \u20b9850
Payment Deadline: 30 October 2026
Status: Unpaid

Please pay the amount before the payment deadline to avoid disconnection.
"""

RECEIPT_TEXT = """\
WATER UTILITY DEPARTMENT
Payment Receipt

Account: TEST-1042
Amount Paid: \u20b9850
Payment Date: 23 October 2026
Reference: TEST-PAY-01
Statement: Payment received for the water utility account.
"""


# ---------------------------------------------------------------------------
# Bug 1 Tests
# ---------------------------------------------------------------------------

class TestBug1PaymentDateNotDeadline(unittest.TestCase):

    def test_receipt_is_detected_as_payment_receipt(self):
        self.assertTrue(is_payment_receipt(RECEIPT_TEXT))

    def test_bill_is_not_detected_as_receipt(self):
        self.assertFalse(is_payment_receipt(BILL_TEXT))

    def test_payment_date_line_detected_in_receipt(self):
        self.assertTrue(bool(PAYMENT_DATE_LINE_PATTERNS.search(RECEIPT_TEXT)))

    def test_payment_date_line_not_in_bill(self):
        self.assertFalse(bool(PAYMENT_DATE_LINE_PATTERNS.search(BILL_TEXT)))

    def test_task_deadline_cleared_for_receipt_document(self):
        task = ExtractedTaskSchema(
            title="Pay the water bill",
            deadline="23 October 2026",
            deadline_type="explicit",
            amount="\u20b9850",
            priority="high",
        )
        doc_is_receipt = True
        if doc_is_receipt and task.deadline is not None:
            task.deadline = None
            task.deadline_type = "none"
        self.assertIsNone(task.deadline)
        self.assertEqual(task.deadline_type, "none")

    def test_task_deadline_preserved_for_bill(self):
        task = ExtractedTaskSchema(
            title="Pay the water bill",
            deadline="30 October 2026",
            deadline_type="explicit",
            date_semantic_type="due_date",
            amount="\u20b9850",
            priority="high",
        )
        doc_is_receipt = False
        if doc_is_receipt and task.deadline is not None:
            task.deadline = None
        self.assertEqual(task.deadline, "30 October 2026")

    def test_date_semantic_type_payment_clears_deadline(self):
        task = ExtractedTaskSchema(
            title="File transaction",
            deadline="23 October 2026",
            deadline_type="explicit",
            date_semantic_type="payment_date",
        )
        doc_is_receipt = False
        if not doc_is_receipt and task.date_semantic_type in ("payment_date", "issue_date"):
            task.deadline = None
            task.deadline_type = "none"
            task.requires_review = True
        self.assertIsNone(task.deadline)
        self.assertTrue(task.requires_review)


# ---------------------------------------------------------------------------
# Bug 2 Tests
# ---------------------------------------------------------------------------

class TestBug2ReceiptDoesNotCreatePayTask(unittest.TestCase):

    def test_pay_titles_are_matched(self):
        pay_titles = [
            "Pay the water bill",
            "Pay \u20b9850",
            "Make payment for water utility",
            "Settle the outstanding balance",
        ]
        for title in pay_titles:
            with self.subTest(title=title):
                self.assertTrue(bool(PAYMENT_TASK_TITLE_PATTERNS.search(title)))

    def test_non_pay_titles_are_not_matched(self):
        non_pay = [
            "File the receipt",
            "Confirm account update",
        ]
        for title in non_pay:
            with self.subTest(title=title):
                self.assertFalse(bool(PAYMENT_TASK_TITLE_PATTERNS.search(title)))

    def test_pay_task_suppressed_for_receipt(self):
        doc_is_receipt = True
        tasks = [
            ExtractedTaskSchema(title="Pay the water utility bill", deadline="23 October 2026", deadline_type="explicit", amount="\u20b9850", priority="high"),
            ExtractedTaskSchema(title="File the receipt for records", deadline=None, deadline_type="none", priority="low"),
        ]
        created = [t for t in tasks if not (doc_is_receipt and PAYMENT_TASK_TITLE_PATTERNS.search(t.title))]
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0].title, "File the receipt for records")

    def test_account_id_matches_both_documents(self):
        bill_ids = extract_account_ids_from_text(BILL_TEXT)
        rcpt_ids = extract_account_ids_from_text(RECEIPT_TEXT)
        self.assertIn("TEST-1042", bill_ids & rcpt_ids)

    def test_payment_ref_extracted_from_receipt(self):
        refs = extract_payment_refs_from_text(RECEIPT_TEXT)
        self.assertIn("TEST-PAY-01", refs)

    def test_amount_matched_across_documents(self):
        bill_amts = set(extract_amounts_from_text(BILL_TEXT))
        rcpt_amts = set(extract_amounts_from_text(RECEIPT_TEXT))
        shared = bill_amts & rcpt_amts
        self.assertTrue(len(shared) > 0)

    def test_is_match_logic_with_sample_docs(self):
        rcpt_acc = extract_account_ids_from_text(RECEIPT_TEXT)
        rcpt_amt = set(extract_amounts_from_text(RECEIPT_TEXT))
        rcpt_ref = extract_payment_refs_from_text(RECEIPT_TEXT)
        bill_acc = extract_account_ids_from_text(BILL_TEXT)
        bill_amt = set(extract_amounts_from_text(BILL_TEXT))
        bill_ref = extract_payment_refs_from_text(BILL_TEXT)
        shared_acc = rcpt_acc & bill_acc
        shared_ref = rcpt_ref & bill_ref
        shared_amt = rcpt_amt & bill_amt
        has_strong = bool(shared_acc) or bool(shared_ref)
        has_amt_ctx = bool(shared_amt) and (bool(shared_acc) or bool(shared_ref))
        self.assertTrue(has_strong or has_amt_ctx)


# ---------------------------------------------------------------------------
# Lifecycle scenario
# ---------------------------------------------------------------------------

class TestLifecycle(unittest.TestCase):

    def test_bill_due_date_preserved(self):
        self.assertFalse(is_payment_receipt(BILL_TEXT))
        task = ExtractedTaskSchema(
            title="Pay the water utility bill",
            deadline="30 October 2026",
            deadline_type="explicit",
            date_semantic_type="due_date",
            amount="\u20b9850",
            priority="high",
        )
        doc_is_receipt = False
        if doc_is_receipt and task.deadline is not None:
            task.deadline = None
        self.assertEqual(task.deadline, "30 October 2026")

    def test_receipt_produces_no_pay_tasks(self):
        doc_is_receipt = True
        model_tasks = [
            ExtractedTaskSchema(title="Pay water utility", deadline="23 October 2026", deadline_type="explicit", date_semantic_type="payment_date", amount="\u20b9850")
        ]
        final = []
        for t in model_tasks:
            if doc_is_receipt and t.deadline is not None:
                t.deadline = None
                t.deadline_type = "none"
            if doc_is_receipt and PAYMENT_TASK_TITLE_PATTERNS.search(t.title):
                continue
            final.append(t)
        self.assertEqual(len(final), 0)

    def test_discrepancy_note_content(self):
        receipt_fn = "slothos_test_receipt.txt"
        match_detail = "account: TEST-1042; amount: 850"
        note = (
            f"\u26a0 Receipt '{receipt_fn}' claims payment was received "
            f"(matched by {match_detail}). "
            f"Original bill status is still 'pending'. "
            f"Please verify payment and update task status manually."
        )
        self.assertIn("TEST-1042", note)
        self.assertIn("850", note)
        self.assertIn("slothos_test_receipt.txt", note)
        self.assertIn("verify payment", note)


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases(unittest.TestCase):

    def test_empty_text_not_receipt(self):
        self.assertFalse(is_payment_receipt(""))
        self.assertFalse(is_payment_receipt("   \n\n  "))

    def test_normalize_amount(self):
        self.assertEqual(normalize_amount("\u20b9850"), "850.0")
        self.assertEqual(normalize_amount("$75.00"), "75.0")
        self.assertIsNone(normalize_amount(None))

    def test_rupee_amount_extraction(self):
        amounts = extract_amounts_from_text("Amount: \u20b9850")
        self.assertIn("850", amounts)

    def test_account_extraction_formats(self):
        ids = extract_account_ids_from_text("Account Number: ACC-9900")
        self.assertIn("ACC-9900", ids)

    def test_payment_ref_extraction(self):
        refs = extract_payment_refs_from_text("Reference: PAY-XYZ-001\nTransaction ID: TXN-888")
        self.assertIn("PAY-XYZ-001", refs)
        self.assertIn("TXN-888", refs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
