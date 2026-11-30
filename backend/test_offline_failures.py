import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
from main import app, document_service
from ollama_client import OllamaConnectionError, OllamaModelNotFoundError
from datetime import datetime, timezone

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_test_doc():
    if not document_service.get_document("test_doc"):
        document_service.repository.insert_document({
            "id": "test_doc",
            "original_filename": "test.txt",
            "file_type": "txt",
            "file_size": 100,
            "sha256_hash": "test_hash_offline",
            "storage_path": "none",
            "extracted_text": "Water Utility Bill. Amount Due: $50. Due Date: 30 October 2026",
            "page_count": 1,
            "char_count": 50,
            "processing_status": "done",
            "error_message": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat()
        })

def test_graceful_failure_ollama_down():
    with patch("extraction_service.OllamaClient.generate", side_effect=OllamaConnectionError("Connection refused")):
        response = client.post("/api/documents/test_doc/extract")
        assert response.status_code == 503
        data = response.json()
        assert data["detail"]["error"] == "Ollama Service Unavailable"
        assert "Start the Ollama daemon" in data["detail"]["resolution"]

def test_graceful_failure_model_missing():
    with patch("extraction_service.OllamaClient.generate", side_effect=OllamaModelNotFoundError("Model not found")):
        response = client.post("/api/documents/test_doc/extract?model=missing_model")
        assert response.status_code == 404
        data = response.json()
        assert data["detail"]["error"] == "Model Not Found"
        assert "ollama pull" in data["detail"]["resolution"]
