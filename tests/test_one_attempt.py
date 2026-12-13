"""One attempt per email: the same email cannot interview twice."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from fake_db import FakeDatabase
from mock_llm import install_fake_llm


@pytest.fixture()
def client(monkeypatch):
    install_fake_llm(monkeypatch)
    return TestClient(create_app(FakeDatabase()))


def start(client, email):
    return client.post("/api/sessions", json={
        "candidate_name": "Test Candidate",
        "email": email,
        "college": "Test College",
    })


def test_same_email_second_attempt_blocked(client):
    assert start(client, "candidate@example.com").status_code == 200
    res = start(client, "candidate@example.com")
    assert res.status_code == 409
    assert "already taken" in res.json()["detail"]




def test_different_email_allowed(client):
    assert start(client, "one@example.com").status_code == 200
    assert start(client, "two@example.com").status_code == 200
