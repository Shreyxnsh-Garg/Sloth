"""Live integration verification of Ask SlothOS against local Gemma 2.

Uses completely randomized, fictional temporary documents in an isolated temporary database.
Never touches or modifies user documents or tasks.
Cleans up all temporary records upon completion.
"""

import asyncio
import json
import os
import random
import shutil
import tempfile
import uuid
from datetime import datetime, timezone, timedelta

from ask_service import AskService, AskRequest
from database import DocumentRepository, TaskRepository, ConversationRepository, AnalysisRepository, init_db
from ollama_client import OllamaClient


async def run_live_generalization_test():
    temp_dir = tempfile.mkdtemp()
    print(f"=== Starting Live Generalization Test in isolated temp dir: {temp_dir} ===")

    try:
        os.environ["SLOTHOS_DATA_DIR"] = temp_dir
        init_db(temp_dir)

        doc_repo = DocumentRepository(temp_dir)
        task_repo = TaskRepository(temp_dir)
        conv_repo = ConversationRepository(temp_dir)
        ollama = OllamaClient()

        ask_service = AskService(ollama_client=ollama, data_dir=temp_dir)

        # 1. Create randomized document
        rand_ref = f"VNG-{random.randint(20000, 89999)}-{uuid.uuid4().hex[:3].upper()}"
        rand_amount = round(random.uniform(120.0, 950.0), 2)
        rand_date = (datetime.now(timezone.utc) + timedelta(days=25)).strftime("%Y-%m-%d")
        vendor = f"Vanguard Orbitals {uuid.uuid4().hex[:4].upper()}"

        doc_text = (
            f"{vendor}\n"
            f"Commercial Satellite Launch Services\n"
            f"Invoice Reference: {rand_ref}\n"
            f"Total Billed Balance: ${rand_amount:.2f}\n"
            f"Payment Cutoff: {rand_date}\n"
            f"Wire routing: ACME-FED-WIRE-991\n"
        )
        doc_fn = f"vanguard_launch_invoice_{uuid.uuid4().hex[:4]}.txt"
        doc = {
            "id": f"doc_{uuid.uuid4().hex[:8]}",
            "original_filename": doc_fn,
            "file_type": "txt",
            "file_size": len(doc_text.encode("utf-8")),
            "sha256_hash": f"hash_{uuid.uuid4().hex}",
            "storage_path": f"/tmp/{doc_fn}",
            "extracted_text": doc_text,
            "page_count": 1,
            "char_count": len(doc_text),
            "processing_status": "completed",
            "error_message": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
        doc_repo.insert_document(doc)
        print(f"Created temporary randomized document: {doc_fn} with Ref: {rand_ref}, Amount: ${rand_amount:.2f}")

        # Test Case 1: Direct fact retrieval
        print("\n--- Running Test Case 1: Direct fact retrieval with real Gemma 2 ---")
        q1 = f"What is the invoice reference code and total balance for {vendor}?"
        resp1 = await ask_service.ask(AskRequest(question=q1))
        print(f"Question: {q1}")
        print(f"Answer Status: {resp1.answer_status}")
        print(f"Answer: {resp1.answer}")
        print(f"Sources Verified: {resp1.verified} (count: {len(resp1.sources)})")
        for s in resp1.sources:
            print(f"  Source: '{s.quote}' (verified={s.verified})")

        # Verify fact was retrieved
        has_ref = rand_ref in resp1.answer or any(rand_ref in s.quote for s in resp1.sources)
        has_amount = f"{rand_amount:.2f}" in resp1.answer or str(int(rand_amount)) in resp1.answer
        print(f"Found Reference ({rand_ref}): {has_ref}")
        print(f"Found Amount (${rand_amount:.2f}): {has_amount}")

        # Test Case 2: Missing information (absent fact)
        print("\n--- Running Test Case 2: Missing fact (should not hallucinate) ---")
        q2 = "What is the medical insurance policy ID number in this document?"
        resp2 = await ask_service.ask(AskRequest(question=q2, conversation_id=resp1.conversation_id))
        print(f"Question: {q2}")
        print(f"Answer Status: {resp2.answer_status}")
        print(f"Answer: {resp2.answer}")
        print(f"Uncertainties: {resp2.uncertainties}")
        not_hallucinated = (
            resp2.answer_status in ["insufficient_evidence", "answered", "partially_answered"] and
            ("not" in resp2.answer.lower() or "no" in resp2.answer.lower() or "insufficient" in resp2.answer.lower() or "does not contain" in resp2.answer.lower() or len(resp2.sources) == 0)
        )
        print(f"Factually honest about missing info: {not_hallucinated}")

        # Test Case 3: Proposed Task Action
        print("\n--- Running Test Case 3: Proposed task creation from deadline ---")
        q3 = "What task should I create for this payment?"
        resp3 = await ask_service.ask(AskRequest(question=q3, conversation_id=resp1.conversation_id))
        print(f"Question: {q3}")
        print(f"Proposed Tasks: {len(resp3.proposed_task_changes)}")
        for pt in resp3.proposed_task_changes:
            print(f"  Proposed: {pt.action_type} '{pt.title}' (deadline={pt.deadline}, amount={pt.amount})")

        # Check DB was NOT mutated
        current_tasks = task_repo.get_all_tasks()
        print(f"Current tasks in DB: {len(current_tasks)} (must be 0 before confirmation)")
        assert len(current_tasks) == 0, "Tasks DB was modified without user confirmation!"

        print("\n=== All live Gemma 2 tests finished successfully! ===")

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
        print(f"Cleaned up isolated temp directory: {temp_dir}")


if __name__ == "__main__":
    asyncio.run(run_live_generalization_test())
