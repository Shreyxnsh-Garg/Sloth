"""Regression Test Suite for Milestone 4.2: Time-Aware Tasks & Deadline Intelligence.

Covers all 12 required scenarios from PART A:
1. Past explicit deadline -> overdue.
2. Today's date-only deadline -> due_today.
3. Tomorrow's deadline -> upcoming.
4. Completed task with a past deadline -> completed, not overdue.
5. Dismissed task with a past deadline -> dismissed, not overdue.
6. Ambiguous year or conflicting extension -> needs_review.
7. Historical college notice with a 2021 deadline -> overdue when evaluated against the real current date, without changing the deadline.
8. Explicit deadline with a time and timezone -> correct comparison.
9. Daily briefing counts overdue, due-today, upcoming, completed, and review-needed tasks correctly.
10. Status changes correctly when the clock advances across local midnight.
11. User-edited deadlines are preserved.
12. Existing deadline-extension tests remain green.
"""

import os
import sys
import tempfile
import shutil
import unittest
from datetime import datetime, timezone, timedelta
import zoneinfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
from main import app
from database import init_db, TaskRepository, DocumentRepository
from extraction_service import ExtractionService
from document_service import DocumentService
from time_service import (
    set_injectable_clock,
    get_current_time,
    get_configured_timezone,
    calculate_deadline_status,
    parse_deadline_string
)
import main


class TestTimeIntelligence(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="slothos_test_time_")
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

        # Fix the injectable clock to a known authoritative reference time in configured timezone:
        self.reference_tz = get_configured_timezone()
        self.frozen_now = datetime(2026, 10, 22, 12, 0, 0, tzinfo=self.reference_tz)
        set_injectable_clock(lambda: self.frozen_now)

    def tearDown(self):
        set_injectable_clock(None)
        main.task_repo = self.orig_task_repo
        main.document_service = self.orig_doc_service
        main.extraction_service = self.orig_extraction_service
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_01_past_explicit_deadline_is_overdue(self):
        """Scenario 1: Past explicit deadline -> overdue."""
        task = {
            "title": "Renew passport",
            "deadline": "October 10, 2026",
            "deadline_type": "explicit",
            "status": "pending",
            "requires_review": 0
        }
        res = calculate_deadline_status(task, now=self.frozen_now)
        self.assertEqual(res["deadline_status"], "overdue")
        self.assertTrue(res["is_overdue"])
        self.assertFalse(res["is_due_today"])
        self.assertFalse(res["is_upcoming"])
        self.assertEqual(res["days_remaining"], -12)
        self.assertIn("This deadline passed on 10 October 2026", res["human_deadline_message"])

    def test_02_todays_date_only_deadline_is_due_today(self):
        """Scenario 2: Today's date-only deadline -> due_today."""
        task = {
            "title": "Pay electric bill",
            "deadline": "October 22, 2026",
            "deadline_type": "explicit",
            "status": "pending",
            "requires_review": 0
        }
        res = calculate_deadline_status(task, now=self.frozen_now)
        self.assertEqual(res["deadline_status"], "due_today")
        self.assertFalse(res["is_overdue"])
        self.assertTrue(res["is_due_today"])
        self.assertFalse(res["is_upcoming"])
        self.assertEqual(res["days_remaining"], 0)
        self.assertEqual(res["human_deadline_message"], "Due today.")

    def test_03_tomorrows_deadline_is_upcoming(self):
        """Scenario 3: Tomorrow's deadline -> upcoming."""
        task = {
            "title": "Submit grant report",
            "deadline": "October 23, 2026",
            "deadline_type": "explicit",
            "status": "pending",
            "requires_review": 0
        }
        res = calculate_deadline_status(task, now=self.frozen_now)
        self.assertEqual(res["deadline_status"], "upcoming")
        self.assertFalse(res["is_overdue"])
        self.assertFalse(res["is_due_today"])
        self.assertTrue(res["is_upcoming"])
        self.assertEqual(res["days_remaining"], 1)
        self.assertIn("Due tomorrow (23 October 2026)", res["human_deadline_message"])

    def test_04_completed_task_with_past_deadline_is_completed(self):
        """Scenario 4: Completed task with past deadline -> completed, not overdue."""
        task = {
            "title": "File annual taxes",
            "deadline": "April 15, 2026",
            "deadline_type": "explicit",
            "status": "completed",
            "requires_review": 0
        }
        res = calculate_deadline_status(task, now=self.frozen_now)
        self.assertEqual(res["deadline_status"], "completed")
        self.assertFalse(res["is_overdue"])
        self.assertIsNone(res["days_remaining"])
        self.assertEqual(res["human_deadline_message"], "Task completed.")

    def test_05_dismissed_task_with_past_deadline_is_dismissed(self):
        """Scenario 5: Dismissed task with past deadline -> dismissed, not overdue."""
        task = {
            "title": "Expired gym promotion",
            "deadline": "September 1, 2026",
            "deadline_type": "explicit",
            "status": "dismissed",
            "requires_review": 0
        }
        res = calculate_deadline_status(task, now=self.frozen_now)
        self.assertEqual(res["deadline_status"], "dismissed")
        self.assertFalse(res["is_overdue"])
        self.assertIsNone(res["days_remaining"])
        self.assertEqual(res["human_deadline_message"], "Task dismissed.")

    def test_06_ambiguous_year_or_conflict_is_needs_review(self):
        """Scenario 6: Ambiguous year or conflicting extension -> needs_review."""
        # 6a. Ambiguous year (missing 4-digit year)
        task_no_year = {
            "title": "Submit conference abstract",
            "deadline": "10th October",
            "deadline_type": "ambiguous",
            "status": "pending",
            "requires_review": 1,
            "uncertainty_reason": "Revised deadline lacks explicit year."
        }
        res_a = calculate_deadline_status(task_no_year, now=self.frozen_now)
        self.assertEqual(res_a["deadline_status"], "needs_review")
        self.assertFalse(res_a["is_overdue"])
        self.assertIn("Needs review", res_a["human_deadline_message"])

        # 6b. Conflicting extension statements
        task_conflict = {
            "title": "Admission documentation",
            "deadline": "November 15, 2026",
            "deadline_type": "explicit",
            "status": "pending",
            "requires_review": 1,
            "uncertainty_reason": "Conflicting revised deadlines detected in document."
        }
        res_b = calculate_deadline_status(task_conflict, now=self.frozen_now)
        self.assertEqual(res_b["deadline_status"], "needs_review")
        self.assertIn("Conflicting revised deadlines", res_b["human_deadline_message"])

    def test_07_historical_notice_2021_deadline_is_overdue_not_changed(self):
        """Scenario 7: Historical college notice with 2021 deadline -> overdue when evaluated, date never changed."""
        task = {
            "title": "Submit Complete/Proper documents",
            "deadline": "15th February, 2021",
            "deadline_type": "explicit",
            "status": "pending",
            "requires_review": 0
        }
        res = calculate_deadline_status(task, now=self.frozen_now)
        self.assertEqual(res["deadline_status"], "overdue")
        self.assertTrue(res["is_overdue"])
        self.assertIn("This deadline passed on 15 February 2021", res["human_deadline_message"])
        # Ensure deadline itself is untouched
        self.assertEqual(task["deadline"], "15th February, 2021")

    def test_08_explicit_deadline_with_time_and_timezone(self):
        """Scenario 8: Explicit deadline with a time and timezone -> correct comparison."""
        # Task due at 5:00 PM UTC on reference date (12:00:00 UTC) -> 5 hours upcoming today
        task_upcoming_today = {
            "title": "Submit bid proposal",
            "deadline": "October 22, 2026 at 5:00 PM",
            "deadline_type": "explicit",
            "status": "pending",
            "requires_review": 0
        }
        res1 = calculate_deadline_status(task_upcoming_today, now=self.frozen_now)
        self.assertEqual(res1["deadline_status"], "due_today")
        self.assertIn("Due today at 05:00 PM", res1["human_deadline_message"])

        # Task due at 9:00 AM UTC on reference date (12:00:00 UTC) -> 3 hours overdue today
        task_past_today = {
            "title": "Submit morning status update",
            "deadline": "October 22, 2026 at 9:00 AM",
            "deadline_type": "explicit",
            "status": "pending",
            "requires_review": 0
        }
        res2 = calculate_deadline_status(task_past_today, now=self.frozen_now)
        self.assertEqual(res2["deadline_status"], "overdue")
        self.assertTrue(res2["is_overdue"])
        self.assertIn("This deadline passed on 22 October 2026 at 09:00 AM", res2["human_deadline_message"])

    def _insert_test_task(self, **kwargs) -> dict:
        data = {
            "id": kwargs.get("id", "task-1"),
            "document_id": kwargs.get("document_id"),
            "extraction_id": kwargs.get("extraction_id"),
            "title": kwargs.get("title", "Test Task"),
            "description": kwargs.get("description"),
            "deadline": kwargs.get("deadline"),
            "deadline_type": kwargs.get("deadline_type", "explicit"),
            "amount": kwargs.get("amount"),
            "priority": kwargs.get("priority", "medium"),
            "status": kwargs.get("status", "pending"),
            "evidence_quote": kwargs.get("evidence_quote"),
            "evidence_verified": kwargs.get("evidence_verified", 1),
            "requires_review": kwargs.get("requires_review", 0),
            "notes": kwargs.get("notes"),
            "created_at": kwargs.get("created_at", "2026-10-22T00:00:00Z"),
            "updated_at": kwargs.get("updated_at", "2026-10-22T00:00:00Z"),
        }
        return self.task_repo.insert_task(data)

    def test_09_daily_briefing_counts_all_categories_accurately(self):
        """Scenario 9: Daily briefing counts overdue, due-today, upcoming, completed, and review-needed tasks correctly."""
        # 1 overdue task
        self._insert_test_task(
            id="t-overdue",
            title="Overdue Task",
            deadline="2026-10-15",
            deadline_type="explicit",
            status="pending",
            amount="$50.00",
            priority="high",
            requires_review=0
        )
        # 1 due today task
        self._insert_test_task(
            id="t-today",
            title="Due Today Task",
            deadline="2026-10-22",
            deadline_type="explicit",
            status="pending",
            amount="$25.00",
            priority="medium",
            requires_review=0
        )
        # 1 upcoming task
        self._insert_test_task(
            id="t-upcoming",
            title="Upcoming Task",
            deadline="2026-10-30",
            deadline_type="explicit",
            status="pending",
            amount="$100.00",
            priority="high",
            requires_review=0
        )
        # 1 review needed task
        self._insert_test_task(
            id="t-review",
            title="Review Needed Task",
            deadline="10th October",
            deadline_type="ambiguous",
            status="pending",
            amount=None,
            priority="low",
            requires_review=1
        )
        # 1 completed task
        self._insert_test_task(
            id="t-completed",
            title="Completed Task",
            deadline="2026-10-10",
            deadline_type="explicit",
            status="completed",
            amount="$75.00",
            priority="medium",
            requires_review=0
        )
        # 1 dismissed task
        self._insert_test_task(
            id="t-dismissed",
            title="Dismissed Task",
            deadline="2026-10-12",
            deadline_type="explicit",
            status="dismissed",
            amount=None,
            priority="low",
            requires_review=0
        )

        briefing = self.extraction_service.generate_daily_briefing()

        self.assertEqual(briefing["total_pending_tasks"], 4)
        self.assertEqual(briefing["overdue_tasks_count"], 1)
        self.assertEqual(briefing["due_today_tasks_count"], 1)
        self.assertEqual(briefing["upcoming_tasks_count"], 1)
        self.assertEqual(briefing["review_needed_count"], 1)
        self.assertEqual(briefing["completed_tasks_count"], 1)
        self.assertEqual(briefing["dismissed_tasks_count"], 1)
        self.assertEqual(briefing["total_pending_amount"], "$175.00")

        # Overdue task must be the first highlight in briefing
        self.assertEqual(briefing["task_highlights"][0]["id"], "t-overdue")
        self.assertIn("overdue task requiring attention", briefing["headline"].lower())

    def test_10_status_changes_across_local_midnight(self):
        """Scenario 10: Status changes correctly when the clock advances across local midnight."""
        task = {
            "title": "Today submission",
            "deadline": "October 22, 2026",
            "deadline_type": "explicit",
            "status": "pending",
            "requires_review": 0
        }

        # 11:59 PM on Oct 22 in configured timezone -> Still due today
        before_midnight = datetime(2026, 10, 22, 23, 59, 50, tzinfo=self.reference_tz)
        res_before = calculate_deadline_status(task, now=before_midnight)
        self.assertEqual(res_before["deadline_status"], "due_today")
        self.assertFalse(res_before["is_overdue"])

        # 12:00:01 AM on Oct 23 in configured timezone -> Crosses midnight, becomes overdue
        after_midnight = datetime(2026, 10, 23, 0, 0, 1, tzinfo=self.reference_tz)
        res_after = calculate_deadline_status(task, now=after_midnight)
        self.assertEqual(res_after["deadline_status"], "overdue")
        self.assertTrue(res_after["is_overdue"])
        self.assertEqual(res_after["days_remaining"], -1)

    def test_11_user_edited_deadlines_are_preserved(self):
        """Scenario 11: User-edited deadlines are preserved."""
        # Create a manual task via API
        create_res = self.client.post("/api/tasks", json={
            "title": "Custom user task",
            "deadline": "November 5, 2026",
            "deadline_type": "explicit",
            "priority": "medium"
        })
        self.assertEqual(create_res.status_code, 201)
        task_id = create_res.json()["id"]

        # User patches the deadline to a custom new date
        patch_res = self.client.patch(f"/api/tasks/{task_id}", json={
            "deadline": "December 1, 2026"
        })
        self.assertEqual(patch_res.status_code, 200)

        # Retrieve and verify updated deadline is strictly preserved
        get_res = self.client.get(f"/api/tasks/{task_id}")
        self.assertEqual(get_res.status_code, 200)
        data = get_res.json()
        self.assertEqual(data["deadline"], "December 1, 2026")
        self.assertEqual(data["deadline_status"], "upcoming")
        self.assertIn("1 December 2026", data["human_deadline_message"])

    def test_12_time_api_endpoint(self):
        """Verify GET /api/time returns current timestamp, timezone, local date, and readable display time."""
        res = self.client.get("/api/time")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("iso", data)
        self.assertIn("timezone", data)
        self.assertIn("local_date", data)
        self.assertIn("formatted", data)
        self.assertIn("display_time", data)
        self.assertIn("time_str", data)
        self.assertIn("date_str", data)
        self.assertEqual(data["local_date"], "2026-10-22")
        self.assertIn("22 Oct 2026", data["display_time"])


if __name__ == "__main__":
    unittest.main()
