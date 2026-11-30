import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_root():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["app"] == "SlothOS API"
    assert data["status"] == "online"
    print("✓ Root endpoint test passed:", data)

def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "timestamp" in data
    assert "runtime" in data
    assert "inference" in data
    print("✓ Health endpoint test passed:", data["inference"])

def test_model_status():
    response = client.get("/api/model/status?model=gemma2:2b")
    assert response.status_code == 200
    data = response.json()
    assert "runtime_reachable" in data
    assert "target_model" in data
    print("✓ Model status endpoint test passed:", data)

if __name__ == "__main__":
    test_root()
    test_health()
    test_model_status()
    print("All backend health & status smoke tests passed successfully!")
