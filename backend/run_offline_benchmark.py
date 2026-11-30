import asyncio
import time
import platform
from ollama_client import OllamaClient, DEFAULT_MODEL
from extraction_service import ExtractionService
from database import DocumentRepository
from datetime import datetime, timezone

BILL_TEXT = """
WATER UTILITY BILL
Account: TEST-1042
Amount Due: ₹850
Payment Deadline: 30 October 2026
Status: Unpaid
"""

async def run_benchmark():
    print(f"--- SlothOS Offline Benchmark ---")
    print(f"Hardware: {platform.platform()} on {platform.machine()}")
    print(f"Model: {DEFAULT_MODEL}")
    print("-" * 50)
    
    # Setup minimal local context
    doc_repo = DocumentRepository(data_dir="./data")
    doc_id = "bench_doc_1"
    if not doc_repo.get_document_by_id(doc_id):
        try:
            doc_repo.insert_document({
                "id": doc_id, "original_filename": "bench.txt", "file_type": "txt",
                "file_size": 100, "sha256_hash": "bench_hash", "storage_path": "none",
                "extracted_text": BILL_TEXT, "page_count": 1, "char_count": len(BILL_TEXT),
                "processing_status": "done", "error_message": None, 
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat()
            })
        except Exception:
            pass
    
    service = ExtractionService(data_dir="./data")
    
    for i in range(1, 4):
        print(f"Trial {i} starting...")
        start = time.perf_counter()
        try:
            result = await service.extract_actions_from_document(doc_id)
            latency = time.perf_counter() - start
            
            tasks = result.get("tasks", [])
            task = tasks[0] if tasks else {}
            
            correct = (task.get("deadline") == "30 October 2026" and task.get("amount") == "₹850")
            print(f"  Latency: {latency:.2f}s")
            print(f"  Correct Extraction: {correct} (Deadline: {task.get('deadline')}, Amount: {task.get('amount')})")
            
            # Cleanup task to reset state for next trial
            if tasks:
                service.task_repo.delete_task(task.get("id"))
                
        except Exception as e:
            print(f"  Failed: {e}")
        print("-" * 50)

if __name__ == "__main__":
    asyncio.run(run_benchmark())
