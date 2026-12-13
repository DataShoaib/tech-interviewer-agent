"""Demo-session seeding: appears once on an empty database, never
duplicates on restart, and never interferes with real sessions."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from fake_db import FakeDatabase


@pytest.fixture()
def fake_db(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # One shared in-memory fake: passing it to create_app again
    # simulates an app restart against the same database.
    return FakeDatabase()


def panel_sessions(client):
    return client.get("/api/panel/sessions").json()["sessions"]


def test_demo_session_seeded_on_empty_database(fake_db):
    client = TestClient(create_app(fake_db))
    sessions = panel_sessions(client)
    assert len(sessions) == 1
    demo = sessions[0]
    assert demo["is_demo"] is True
    assert demo["candidate_name"] == "Demo Candidate"
    assert demo["status"] == "completed"
    assert demo["recommendation"] in ("Hire", "Hold", "Reject")
    assert demo["overall_percent"] > 0

    card = client.get(
        f"/api/panel/sessions/{demo['session_id']}/scorecard").json()
    assert card["is_demo"] is True
    assert all(block["evidence"] for block in card["skills"].values())




