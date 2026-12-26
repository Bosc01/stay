"""Routes that take no auth must not hand out owner data. No network, no Supabase."""

import json
from pathlib import Path

import pytest

import routes.followup as followup
import routes.profile as profile
import routes.stories as stories

STORED_SESSION = {
    "id": "abc-123",
    "created_at": "2026-10-01T12:00:00+00:00",
    "dog_name": "Rosie",
    "photo_url": None,
    "intake": {"dog_name": "Rosie", "email": "owner@example.com"},
    "result": {"severity": "yellow"},
    "email": "owner@example.com",
    "follow_up_send_at": "2026-10-31T12:00:00",
}


class SessionQuery:
    """Returns only the selected columns, the way PostgREST does."""

    def __init__(self):
        self._columns = "*"
        self._single = False

    def select(self, columns):
        self._columns = columns
        return self

    def single(self):
        self._single = True
        return self

    def __getattr__(self, _name):
        return lambda *a, **k: self

    def execute(self):
        names = [c.strip() for c in self._columns.split(",")]
        row = dict(STORED_SESSION) if names == ["*"] else {c: STORED_SESSION[c] for c in names}
        return type("Res", (), {"data": row if self._single else [row]})()


class SessionDB:
    def table(self, _name):
        return SessionQuery()


@pytest.mark.parametrize("intake_as_json_string", [False, True])
@pytest.mark.parametrize(
    "path, module",
    [("/profile/session/abc-123", profile), ("/followup/abc-123", followup)],
)
def test_session_reads_never_return_the_owner_email(
    client, monkeypatch, path, module, intake_as_json_string
):
    if intake_as_json_string:
        monkeypatch.setitem(STORED_SESSION, "intake", json.dumps(STORED_SESSION["intake"]))
    monkeypatch.setattr(module, "get_supabase", SessionDB)

    res = client.get(path)

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["dog_name"] == "Rosie" and body["intake"]["dog_name"] == "Rosie"
    assert "owner@example.com" not in json.dumps(body)


def test_admin_stats_with_a_ref_still_needs_the_admin_password(client):
    """?ref= used to skip auth. Public shelter stats live at /impact/shelter/{ref}."""
    res = client.get("/admin/stats", params={"ref": "austin-pets-alive"})

    assert res.status_code == 401


def test_cors_answers_only_listed_origins(client, monkeypatch):
    from main import allowed_origins

    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers

    # The app reads the list at import, so check the default through the function.
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    assert "https://www.trystay.org" in allowed_origins() and "*" not in allowed_origins()

    monkeypatch.setenv("ALLOWED_ORIGINS", " https://preview.example/ , https://www.trystay.org")
    assert allowed_origins() == ["https://preview.example", "https://www.trystay.org"]


def test_a_story_that_is_not_public_stays_private(client, monkeypatch):
    filters = []

    class StoryQuery:
        data = []

        def eq(self, column, value):
            filters.append((column, value))
            return self

        def __getattr__(self, _name):
            return lambda *a, **k: self

    monkeypatch.setattr(stories, "get_supabase", lambda: type("DB", (), {"table": lambda s, n: StoryQuery()})())

    for path in ("/stories/recent", "/stories/similar?behavior_classification=Barking"):
        filters.clear()
        assert client.get(path).status_code == 200
        assert ("is_public", True) in filters


def test_the_site_may_only_talk_to_its_own_server():
    """The content policy and the build have to name the same server."""
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    server = (frontend / ".env.production").read_text().split("=", 1)[1].strip()
    headers = json.loads((frontend / "vercel.json").read_text())["headers"][0]["headers"]
    policy = next(h["value"] for h in headers if h["key"] == "Content-Security-Policy")
    rules = {rule.split()[0]: rule.split()[1:] for rule in policy.split("; ")}
    assert rules["connect-src"] == ["'self'", "data:", server]
    assert rules["script-src"] == ["'self'"]
