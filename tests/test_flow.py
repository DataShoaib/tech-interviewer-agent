import pytest
from fastapi.testclient import TestClient

from app import questions
from app.db import normalize_database_url
from app.main import create_app
from fake_db import FakeDatabase
from mock_llm import install_fake_llm

# Correct solutions for the two coding problems in the fixed plan.
SOLUTIONS = {
    "code-easy-1": (
        "import sys\n"
        "data = list(map(int, sys.stdin.read().split()))\n"
        "print(sum(data[1:]))\n"
    ),
    "code-medium-1": (
        "import sys\n"
        "data = list(map(int, sys.stdin.read().split()))\n"
        "vals = sorted(set(data[1:]), reverse=True)\n"
        "print(vals[1] if len(vals) > 1 else -1)\n"
    ),
}


@pytest.fixture()
def client(monkeypatch):
    install_fake_llm(monkeypatch)
    # In-memory fake DB: the suite needs no real PostgreSQL.
    return TestClient(create_app(FakeDatabase()))


def start(client, email="test@example.com"):
    res = client.post("/api/sessions", json={
        "candidate_name": "Test Candidate",
        "email": email,
        "college": "Test College",
    })
    assert res.status_code == 200
    return res.json()


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    # A pasted "DATABASE_URL=..." line is cleaned, not an error.
    cleaned = normalize_database_url(
        "DATABASE_URL=postgresql+psycopg://u:p@host:5432/postgres")
    assert cleaned.startswith("postgresql://u:p@host:5432/postgres")


def test_full_flow_in_stage_order(client):
    data = start(client)
    session_id = data["session_id"]
    plan = questions.build_round_plan()
    seen_stages = []

    question = data["question"]
    for expected_id in plan:
        assert question["id"] == expected_id
        seen_stages.append(question["stage"])
        if question["is_coding"]:
            res = client.post(f"/api/sessions/{session_id}/coding/submit",
                              json={"code": SOLUTIONS[question["id"]]})
            assert res.status_code == 200
            assert res.json()["coding_result"]["passed"] == 3
            data = res.json()
        else:
            res = client.post(f"/api/sessions/{session_id}/answer",
                              json={"answer": "A reasonable answer."})
            assert res.status_code == 200
            assert res.json()["follow_up"]
            res = client.post(f"/api/sessions/{session_id}/followup",
                              json={"answer": "Follow-up answer."})
            assert res.status_code == 200
            data = res.json()
        if not data["done"]:
            question = data["question"]

    assert data["done"] is True
    # Stages run in spec order: DSA, then DBMS & core CS, then coding.
    assert seen_stages == (["DSA"] * 3 + ["DBMS & Core CS"] * 5
                           + ["Coding"] * 2)

    card = client.get(f"/api/panel/sessions/{session_id}/scorecard").json()
    assert card["status"] == "completed"
    assert set(card["skills"]) == {"DSA", "DBMS", "Core CS", "Coding"}
    assert card["skills"]["Coding"]["percent"] == 100
    assert card["recommendation"] in ("Hire", "Hold", "Reject")






def test_same_plan_for_every_candidate(client):
    first = start(client, "one@example.com")["question"]["id"]
    second = start(client, "two@example.com")["question"]["id"]
    assert first == second == questions.build_round_plan()[0]
