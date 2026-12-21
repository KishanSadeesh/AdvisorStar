import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import api_entry

client = TestClient(api_entry.app)


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "checkpoint_backend" in data
    assert "pgvector_rag" in data


def test_empty_question_returns_400():
    resp = client.post("/api/chat", json={"question": "   "})
    assert resp.status_code == 400


def test_unauthorized_role_returns_403():
    resp = client.post(
        "/api/chat",
        json={"question": "Find policy for customer 101", "advisor_role": "unauthorized_guest"},
    )
    assert resp.status_code == 403


def test_internal_api_key_enforced_when_configured(monkeypatch):
    monkeypatch.setenv("INTERNAL_API_KEY", "secret-test-key")
    resp = client.post("/api/chat", json={"question": "What is initial waiting period?"})
    assert resp.status_code == 401


def test_chat_returns_structured_response_with_valid_key(monkeypatch):
    monkeypatch.setenv("INTERNAL_API_KEY", "secret-test-key")
    fake_result = {
        "structured_response": {
            "answer": "Initial waiting period is 30 days.",
            "policies": [],
            "comparisons": [],
            "sources": ["SUPER_STAR_POLICY.pdf"],
            "citations": [],
            "missing_info": [],
            "follow_up_suggestions": [],
            "execution_trace": [{"tool": "calculate_waiting_period", "label": "Verifying waiting periods", "status": "ok"}],
            "human_review_required": True,
            "thread_id": "",
            "interrupt": None,
            "session_ended": False,
            "checkpoint_backend": "memory",
        }
    }
    with patch.object(api_entry.AGENT_GRAPH, "invoke", return_value=fake_result):
        resp = client.post(
            "/api/chat",
            json={"question": "What is the initial waiting period?"},
            headers={"X-Internal-Api-Key": "secret-test-key", "X-Advisor-Id": "adv1", "X-Advisor-Role": "advisor"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["thread_id"].startswith("adv1__")
    assert body["execution_trace"][0]["tool"] == "calculate_waiting_period"
    assert body["human_review_required"] is True
