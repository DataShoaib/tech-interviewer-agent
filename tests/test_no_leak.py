"""Guardrail test: candidate-facing responses must never contain rubric
points, follow-up bank text (before answering), or
hidden coding test inputs/expected outputs."""


import pytest
from fastapi.testclient import TestClient

from app import questions
from app.main import create_app
from fake_db import FakeDatabase
from mock_llm import install_fake_llm


@pytest.fixture()
def client(monkeypatch):
    install_fake_llm(monkeypatch)
    # In-memory fake DB: the suite needs no real PostgreSQL.
    return TestClient(create_app(FakeDatabase()))


def _secret_strings():
    secrets = []
    for q in questions.CONCEPT_QUESTIONS.values():
        for point in q["rubric"]:
            secrets.append(point["point"])
    for problem in questions.CODING_PROBLEMS.values():
        for test in problem["tests"]:
            secrets.append(test["input"].strip())
    return [s for s in secrets if len(s) > 12]  # skip tiny/common strings


def test_candidate_responses_do_not_leak_rubric_or_tests(client):
    secrets = _secret_strings()
    res = client.post("/api/sessions", json={
        "candidate_name": "Leak Tester",
        "email": "leak@example.com",
        "college": "Test College",
    })
    session_id = res.json()["session_id"]
    payloads = [res.text]

    # Walk the whole interview, collecting every candidate-facing payload.
    question = res.json()["question"]
    while True:
        payloads.append(client.get(
            f"/api/sessions/{session_id}/current").text)
        if question["is_coding"]:
            run = client.post(f"/api/sessions/{session_id}/coding/run",
                              json={"code": "print(0)"})
            payloads.append(run.text)
            res = client.post(f"/api/sessions/{session_id}/coding/submit",
                              json={"code": "print(0)"})
        else:
            res = client.post(f"/api/sessions/{session_id}/answer",
                              json={"answer": "some answer"})
            payloads.append(res.text)
            res = client.post(f"/api/sessions/{session_id}/followup",
                              json={"answer": "some follow-up"})
        payloads.append(res.text)
        data = res.json()
        if data["done"]:
            break
        question = data["question"]

    blob = "\n".join(payloads).lower()
    for secret in secrets:
        assert secret.lower() not in blob, f"Leaked to candidate: {secret!r}"


