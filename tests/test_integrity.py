"""Tab-switch flag: counted per session and visible to the panel."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from fake_db import FakeDatabase
from mock_llm import install_fake_llm


@pytest.fixture()
def client(monkeypatch):
    install_fake_llm(monkeypatch)
    return TestClient(create_app(FakeDatabase()))


def test_tab_switches_counted_and_flagged_in_panel(client):
    res = client.post("/api/sessions", json={
        "candidate_name": "Test Candidate",
        "email": "switcher@example.com",
        "college": "Test College",
    })
    session_id = res.json()["session_id"]
    assert client.post(
        f"/api/sessions/{session_id}/tab-switch", json={}
    ).json()["tab_switches"] == 1
    assert client.post(
        f"/api/sessions/{session_id}/tab-switch", json={}
    ).json()["tab_switches"] == 2
    rows = client.get("/api/panel/sessions").json()["sessions"]
    row = next(r for r in rows if r["session_id"] == session_id)
    assert row["tab_switches"] == 2
