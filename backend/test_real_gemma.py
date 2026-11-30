"""Real Local Gemma 2 Integration Verification Script.

This script executes an end-to-end integration test against the LIVE Ollama daemon
and running Gemma model (gemma2:2b) via the FastAPI /api/model/test endpoint.

It does NOT use mocks. It verifies that real local Gemma AI inference works on this machine.
"""

import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def run_real_gemma_verification():
    print("=" * 65)
    print("SLOTHOS — REAL LOCAL GEMMA 2 INTEGRATION VERIFICATION")
    print("=" * 65)

    # 1. Verify Model Status
    print("\n1. Probing model status via GET /api/model/status...")
    status_res = client.get("/api/model/status?model=gemma2:2b")
    if status_res.status_code != 200:
        print(f"❌ Failed to reach status endpoint. HTTP {status_res.status_code}")
        sys.exit(1)

    status_data = status_res.json()
    print(f"   • Runtime reachable: {status_data.get('runtime_reachable')}")
    print(f"   • Base URL:          {status_data.get('base_url')}")
    print(f"   • Model available:   {status_data.get('model_available')} ({status_data.get('target_model')})")
    print(f"   • Installed models:  {status_data.get('installed_models')}")

    if not status_data.get("runtime_reachable") or not status_data.get("model_available"):
        print(f"❌ Ollama or gemma2:2b not ready: {status_data.get('instructions')}")
        sys.exit(1)

    # 2. Test Real Inference
    test_prompt = "Extract the deadline date and task in one short sentence: Pay electricity bill of $75.00 before November 10, 2026."
    print(f"\n2. Sending real inference prompt to local gemma2:2b:")
    print(f"   Prompt: \"{test_prompt}\"")

    start_time = time.time()
    response = client.post(
        "/api/model/test",
        json={
            "prompt": test_prompt,
            "model": "gemma2:2b"
        }
    )
    elapsed = time.time() - start_time

    if response.status_code != 200:
        print(f"❌ Real inference failed with HTTP {response.status_code}: {response.text}")
        sys.exit(1)

    result = response.json()
    print(f"\n3. Genuine Gemma 2 Response Received ({elapsed:.2f}s total roundtrip):")
    print("-" * 65)
    print(result.get("response"))
    print("-" * 65)
    print(f"   • Model:             {result.get('model')}")
    print(f"   • Total Duration:    {result.get('total_duration_ms')} ms")
    print(f"   • Prompt Eval Toks:  {result.get('prompt_eval_count')}")
    print(f"   • Output Tokens:     {result.get('eval_count')}")
    print(f"   • Eval Speed:        {result.get('eval_rate_tok_per_sec')} tokens/sec")
    print("\n✅ Real local Gemma AI inference verified successfully!")

if __name__ == "__main__":
    run_real_gemma_verification()
