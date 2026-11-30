"""Automated Test Suite for SlothOS Backend (Mocked Suite).

This test suite uses mocks to deterministically test:
1. Root & Health endpoints
2. Ollama connection states (Online, Offline)
3. Model status endpoint
4. Model test endpoint (Success, Validation errors, Missing model, Offline runtime, Timeout)

NOTE: Real model verification against the live Ollama daemon is handled in `test_real_gemma.py`.
"""

import sys
import os
import unittest
from unittest.mock import patch, AsyncMock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
from main import app
from ollama_client import (
    OllamaConnectionError,
    OllamaModelNotFoundError,
    OllamaTimeoutError,
    OllamaError
)

client = TestClient(app)



class TestBackendMocked(unittest.TestCase):

    def test_root_endpoint(self):
        """Test root metadata endpoint."""
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["app"], "SlothOS API")
        self.assertEqual(data["status"], "online")
        self.assertEqual(data["version"], app.version)

    @patch("main.ollama_client.get_status", new_callable=AsyncMock)
    def test_health_when_ollama_online(self, mock_status):
        """Test health endpoint when local Ollama is fully available."""
        mock_status.return_value = {
            "runtime_reachable": True,
            "base_url": "http://localhost:11434",
            "target_model": "gemma2:2b",
            "model_available": True,
            "installed_models": ["gemma2:2b"],
            "details": {"format": "gguf", "parameter_size": "2.6B"},
            "instructions": None
        }

        response = client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "healthy")
        self.assertTrue(data["inference"]["runtime_reachable"])
        self.assertTrue(data["inference"]["model_available"])
        self.assertEqual(data["inference"]["status"], "ready")

    @patch("main.ollama_client.get_status", new_callable=AsyncMock)
    def test_health_when_ollama_offline(self, mock_status):
        """Test health endpoint degrades gracefully when Ollama is offline."""
        mock_status.return_value = {
            "runtime_reachable": False,
            "base_url": "http://localhost:11434",
            "target_model": "gemma2:2b",
            "model_available": False,
            "installed_models": [],
            "error": "Connection refused",
            "instructions": "Run `ollama serve`."
        }

        response = client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        # Backend itself remains healthy even if inference is offline
        self.assertEqual(data["status"], "healthy")
        self.assertFalse(data["inference"]["runtime_reachable"])
        self.assertFalse(data["inference"]["model_available"])
        self.assertEqual(data["inference"]["status"], "unreachable")
        self.assertIn("ollama serve", data["inference"]["instructions"])

    @patch("main.ollama_client.get_status", new_callable=AsyncMock)
    def test_model_status_installed(self, mock_status):
        """Test model status endpoint when gemma2:2b is installed."""
        mock_status.return_value = {
            "runtime_reachable": True,
            "base_url": "http://localhost:11434",
            "target_model": "gemma2:2b",
            "model_available": True,
            "installed_models": ["gemma2:2b"],
            "details": {"parameter_size": "2.6B"},
            "instructions": None
        }

        response = client.get("/api/model/status?model=gemma2:2b")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["runtime_reachable"])
        self.assertTrue(data["model_available"])
        self.assertIn("gemma2:2b", data["installed_models"])

    @patch("main.ollama_client.get_status", new_callable=AsyncMock)
    def test_model_status_missing(self, mock_status):
        """Test model status endpoint when model is not installed."""
        mock_status.return_value = {
            "runtime_reachable": True,
            "base_url": "http://localhost:11434",
            "target_model": "nonexistent:latest",
            "model_available": False,
            "installed_models": ["gemma2:2b"],
            "details": None,
            "instructions": "Model 'nonexistent:latest' is not installed. Run `ollama pull nonexistent:latest`."
        }

        response = client.get("/api/model/status?model=nonexistent:latest")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["runtime_reachable"])
        self.assertFalse(data["model_available"])
        self.assertIn("ollama pull", data["instructions"])

    @patch("main.ollama_client.generate", new_callable=AsyncMock)
    def test_model_test_success_mocked(self, mock_generate):
        """Test successful model test request (mocked)."""
        mock_generate.return_value = {
            "response": "SlothOS is a local AI assistant that handles life-admin.",
            "model": "gemma2:2b",
            "done": True,
            "total_duration_ms": 120.5,
            "prompt_eval_count": 14,
            "eval_count": 12,
            "eval_rate_tok_per_sec": 75.0
        }

        response = client.post(
            "/api/model/test",
            json={"prompt": "What is SlothOS?"}
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("SlothOS is a local AI assistant", data["response"])
        self.assertEqual(data["model"], "gemma2:2b")
        self.assertEqual(data["total_duration_ms"], 120.5)
        self.assertEqual(data["eval_count"], 12)

    def test_model_test_empty_prompt_validation(self):
        """Test validation error on empty prompt."""
        response = client.post("/api/model/test", json={"prompt": ""})
        self.assertEqual(response.status_code, 422)

    def test_model_test_whitespace_prompt_validation(self):
        """Test validation error on whitespace-only prompt."""
        response = client.post("/api/model/test", json={"prompt": "    \n   "})
        self.assertEqual(response.status_code, 422)

    def test_model_test_prompt_exceeding_max_length(self):
        """Test validation error when prompt exceeds 2000 characters."""
        long_prompt = "a" * 2001
        response = client.post("/api/model/test", json={"prompt": long_prompt})
        self.assertEqual(response.status_code, 422)

    @patch("main.ollama_client.generate", new_callable=AsyncMock)
    def test_model_test_ollama_unavailable(self, mock_generate):
        """Test 503 error when Ollama daemon is unreachable."""
        mock_generate.side_effect = OllamaConnectionError(
            "Cannot connect to Ollama at http://localhost:11434"
        )

        response = client.post(
            "/api/model/test",
            json={"prompt": "Hello"}
        )
        self.assertEqual(response.status_code, 503)
        data = response.json()
        self.assertEqual(data["detail"]["error"], "Ollama Service Unavailable")
        self.assertIn("ollama serve", data["detail"]["resolution"])

    @patch("main.ollama_client.generate", new_callable=AsyncMock)
    def test_model_test_model_not_found(self, mock_generate):
        """Test 404 error when requested model is not found in Ollama."""
        mock_generate.side_effect = OllamaModelNotFoundError(
            "Model 'gemma2:2b' not found in Ollama."
        )

        response = client.post(
            "/api/model/test",
            json={"prompt": "Hello", "model": "gemma2:2b"}
        )
        self.assertEqual(response.status_code, 404)
        data = response.json()
        self.assertEqual(data["detail"]["error"], "Model Not Found")
        self.assertIn("ollama pull", data["detail"]["resolution"])

    @patch("main.ollama_client.generate", new_callable=AsyncMock)
    def test_model_test_timeout(self, mock_generate):
        """Test 504 error when Ollama inference times out."""
        mock_generate.side_effect = OllamaTimeoutError(
            "Inference request timed out after 60 seconds."
        )

        response = client.post(
            "/api/model/test",
            json={"prompt": "Heavy query"}
        )
        self.assertEqual(response.status_code, 504)
        data = response.json()
        self.assertEqual(data["detail"]["error"], "Inference Timeout")


if __name__ == "__main__":
    unittest.main()
