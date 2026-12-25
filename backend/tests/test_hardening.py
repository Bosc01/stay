"""Limits on the routes that cost money or send email, and what errors reveal."""

import json

import pytest

import main
import ratelimit
import routes.ask as ask_module
import routes.followup_question as question_module
import routes.profile as profile
from conftest import FakeClaude

SECRET = "relation triage_sessions at db.internal.example"


def broken_db():
    raise RuntimeError(SECRET)


class Rows:
    """Every query returns the rows it was built with."""

    def __init__(self, rows):
        self._rows = rows

    def table(self, _name):
        return self

    def __getattr__(self, _name):
        return lambda *a, **k: self

    def execute(self):
        return type("Res", (), {"data": self._rows})()


@pytest.mark.parametrize(
    "path",
    ["/ask", "/followup", "/followup-question", "/checkin/weekly", "/shelter/inquiry"],
)
def test_costly_routes_stop_a_client_over_the_limit(client, path):
    # An empty body is rejected, but only after it has counted.
    codes = [client.post(path, json={}).status_code for _ in range(ratelimit.RATE_LIMIT + 1)]
    assert codes == [422] * ratelimit.RATE_LIMIT + [429]


def test_each_route_has_its_own_allowance(client, monkeypatch):
    calm = {"bite_broke_skin": False, "child_at_risk": False, "owner_afraid": False}
    reply = json.dumps({"safety_check": calm, "answer": "Try a treat."})
    monkeypatch.setattr(ask_module, "client", FakeClaude(reply))
    for _ in range(ratelimit.RATE_LIMIT):
        client.post("/followup", json={})
    assert client.post("/ask", json={"question": "Why does he bark?"}).json() == {
        "answer": "Try a treat."
    }


def test_database_errors_do_not_name_the_cause(client, monkeypatch, caplog):
    monkeypatch.setattr(profile, "get_supabase", broken_db)
    res = client.get("/profile/session/abc")
    assert res.status_code == 500
    assert SECRET not in res.text
    assert SECRET in caplog.text


def test_model_errors_do_not_name_the_cause(client, monkeypatch):
    class Broken:
        @property
        def messages(self):
            raise RuntimeError(SECRET)

    monkeypatch.setattr(ask_module, "client", Broken())
    res = client.post("/ask", json={"question": "Why does he bark?"})
    assert res.status_code == 502
    assert SECRET not in res.text


def test_missing_session_is_a_404(client, monkeypatch):
    monkeypatch.setattr(profile, "get_supabase", lambda: Rows([]))
    monkeypatch.setattr(question_module, "get_supabase", lambda: Rows([]))
    assert client.get("/profile/session/abc").status_code == 404
    body = {"session_id": "abc", "question": "Why?", "original_triage": {}}
    assert client.post("/followup-question", json=body).status_code == 404


def test_oversized_triage_context_is_rejected(client):
    body = {"session_id": "abc", "question": "Why?", "original_triage": {"x": "a" * 20_000}}
    assert client.post("/followup-question", json=body).status_code == 422


@pytest.mark.parametrize("email", ["nope", "a@b", "a b@c.com", "a@c.com, d@e.com"])
def test_followup_rejects_a_malformed_email(client, email):
    assert client.post("/followup", json={"session_id": "abc", "email": email}).status_code == 422


def test_db_health_check(client, monkeypatch):
    monkeypatch.setattr(main, "get_supabase", lambda: Rows([]))
    assert client.get("/health/db").status_code == 200
    monkeypatch.setattr(main, "get_supabase", broken_db)
    res = client.get("/health/db")
    assert res.status_code == 503
    assert SECRET not in res.text
    assert client.get("/health").status_code == 200
