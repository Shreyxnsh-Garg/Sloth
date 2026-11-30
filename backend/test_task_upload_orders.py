import pytest
import asyncio
from unittest.mock import MagicMock
from extraction_service import ExtractionService
from database import TaskRepository, DocumentRepository
from datetime import datetime, timezone

BILL_TEXT = """
WATER UTILITY BILL
Account: TEST-1042
Amount Due: ₹850
Payment Deadline: 30 October 2026
Status: Unpaid
"""

RECEIPT_TEXT = """
PAYMENT RECEIPT
Account: TEST-1042
Amount Paid: ₹850
Payment Date: 23 October 2026
Reference: TEST-PAY-01
"""

@pytest.fixture
def temp_db(tmp_path):
    return str(tmp_path / "data")

@pytest.mark.asyncio
async def test_both_upload_orders_prevent_duplicates(temp_db):
    doc_repo = DocumentRepository(data_dir=temp_db)
    task_repo = TaskRepository(data_dir=temp_db)
    
    mock_ollama = MagicMock()
    async def mock_generate(*args, **kwargs):
        prompt = kwargs.get("prompt", "")
        if "BILL" in prompt:
            res = '{"document_type": "bill", "summary": "Bill", "tasks": [{"title": "Pay water utility bill", "deadline": "30 October 2026", "deadline_type": "explicit", "amount": "₹850", "priority": "high", "evidence_quote": "Payment Deadline: 30 October 2026", "requires_review": false, "date_semantic_type": "due_date"}]}'
        else:
            res = '{"document_type": "payment_receipt", "summary": "Receipt", "tasks": [{"title": "Pay water utility bill", "deadline": "23 October 2026", "deadline_type": "explicit", "amount": "₹850", "priority": "low", "evidence_quote": "Payment Date: 23 October 2026", "requires_review": false, "date_semantic_type": "payment_date"}]}'
        return {"response": res, "model": "test", "done": True, "total_duration_ms": 100, "prompt_eval_count": 10, "eval_count": 10, "eval_rate_tok_per_sec": 10.0}
    
    mock_ollama.generate = mock_generate
    service = ExtractionService(data_dir=temp_db, ollama_client=mock_ollama)

    now = datetime.now(timezone.utc).isoformat()
    doc_repo.insert_document({"id": "doc_bill", "original_filename": "bill.txt", "file_type": "txt", "file_size": 100, "sha256_hash": "hash1", "storage_path": "path1", "extracted_text": BILL_TEXT, "page_count": 1, "char_count": 100, "processing_status": "done", "error_message": None, "created_at": now, "updated_at": now})
    doc_repo.insert_document({"id": "doc_receipt", "original_filename": "receipt.txt", "file_type": "txt", "file_size": 100, "sha256_hash": "hash2", "storage_path": "path2", "extracted_text": RECEIPT_TEXT, "page_count": 1, "char_count": 100, "processing_status": "done", "error_message": None, "created_at": now, "updated_at": now})

    await service.extract_actions_from_document("doc_bill")
    await service.extract_actions_from_document("doc_receipt")
    
    tasks = task_repo.list_tasks(status="pending")
    assert len(tasks) == 1
    assert tasks[0]["deadline"] == "30 October 2026"
    assert "⚠ Receipt 'receipt.txt' claims payment was received" in tasks[0]["notes"]

    task_repo.delete_task(tasks[0]["id"])

    await service.extract_actions_from_document("doc_receipt")
    await service.extract_actions_from_document("doc_bill")
    
    tasks_order2 = task_repo.list_tasks(status="pending")
    assert len(tasks_order2) == 1
    assert tasks_order2[0]["deadline"] == "30 October 2026"
    assert "⚠ Previously uploaded receipt 'receipt.txt' claims payment was received" in tasks_order2[0]["notes"]
