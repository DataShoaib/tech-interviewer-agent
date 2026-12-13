"""Panel is admin-only when ADMIN_PASSWORD is set; candidates unaffected."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from fake_db import FakeDatabase


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-pass")
    return TestClient(create_app(FakeDatabase()))


def test_panel_blocked_without_login(client):
    # Pages send the admin to the login page; APIs refuse outright.
    res = client.get("/panel", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/panel-login"
    assert client.get("/api/panel/sessions").status_code == 401
    res = client.get("/scorecard", follow_redirects=False)
    assert res.status_code == 303


def test_panel_open_for_admin(client):
    # Wrong password is refused; right password sets a cookie that
    # opens both the panel page and its APIs.
    bad = client.post("/api/panel/login",
                      json={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401
    ok = client.post("/api/panel/login",
                     json={"username": "admin",
                           "password": "test-admin-pass"})
    assert ok.status_code == 200
    assert client.get("/panel").status_code == 200
    assert client.get("/api/panel/sessions").status_code == 200
