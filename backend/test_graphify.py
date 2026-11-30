import pytest
import os
import json
from fastapi.testclient import TestClient
from main import app
from graphify_service import GraphifyService

client = TestClient(app)

def test_graph_endpoints_and_service(tmp_path):
    service = GraphifyService(data_dir=str(tmp_path))
    assert service.get_graph_json() is None

    # Test build via API
    res_build = client.post("/api/graph/build")
    assert res_build.status_code == 200
    assert "successfully" in res_build.json()["message"]

    # Test view via API
    res_view = client.get("/api/graph/view")
    assert res_view.status_code == 200
    assert "text/html" in res_view.headers.get("content-type", "")
    assert "SlothOS Knowledge Graph" in res_view.text

    # Test get_graph_json
    graph_json = service.get_graph_json()
    # tmp_path service hasn't built yet, so it is None or string
    service.build_graph()
    built_json = service.get_graph_json()
    assert built_json is not None
    data = json.loads(built_json)
    assert "nodes" in data
    assert "edges" in data
