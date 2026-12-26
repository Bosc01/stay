"""The server keeps itself awake on weekdays only, and never outside Render."""

import asyncio
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import keep_awake
import main


@pytest.mark.parametrize(
    ("day", "hour", "awake"),
    [
        (25, 12, False),  # Friday, 6 AM in Texas
        (25, 13, True),
        (25, 23, True),
        (26, 0, False),  # Friday evening in Texas, Saturday in UTC
        (26, 15, False),
        (27, 15, False),
        (28, 15, True),
    ],
)
def test_visiting_time(day, hour, awake):
    now = datetime(2026, 12, day, hour, 30, tzinfo=timezone.utc)
    assert keep_awake.is_visiting_time(now) is awake


def run_rounds(monkeypatch, visit, rounds=3):
    """Run the loop without waiting, and stop it after a few rounds."""
    waits = []

    async def no_wait(seconds):
        waits.append(seconds)
        if len(waits) > rounds:
            raise asyncio.CancelledError

    monkeypatch.setattr(keep_awake.asyncio, "sleep", no_wait)
    monkeypatch.setattr(keep_awake, "is_visiting_time", lambda now: True)
    monkeypatch.setattr(keep_awake, "visit", visit)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(keep_awake.keep_awake())
    return waits


def test_it_visits_its_own_address_and_survives_a_failed_visit(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://example.onrender.com")
    visited = []

    def visit(url):
        visited.append(url)
        raise TimeoutError

    waits = run_rounds(monkeypatch, visit)

    assert visited == ["https://example.onrender.com/health"] * 3
    assert max(waits) < 15 * 60


def test_it_does_nothing_outside_render(monkeypatch):
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    assert asyncio.run(asyncio.wait_for(keep_awake.keep_awake(), timeout=1)) is None


def test_the_server_starts_it_and_stops_it(monkeypatch):
    events = []

    async def fake():
        events.append("started")
        try:
            await asyncio.Event().wait()
        finally:
            events.append("stopped")

    monkeypatch.setattr(main, "keep_awake", fake)
    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200
        assert events == ["started"]
    assert events == ["started", "stopped"]
