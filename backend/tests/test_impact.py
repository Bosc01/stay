"""The public impact numbers are the stored ones, with nothing added."""

import routes.impact as impact


def test_public_impact_reports_the_counts_behind_the_rate(client, monkeypatch):
    rows = [
        {"result": {"behavior_classification": "Resource guarding"}, "dog_still_home": True},
        {"result": {"behavior_classification": "Resource guarding"}, "dog_still_home": False},
        {"result": {"behavior_classification": "Separation anxiety"}, "dog_still_home": None},
    ]
    monkeypatch.setattr(impact, "get_supabase", lambda: None)
    monkeypatch.setattr(impact, "_count_total", lambda _db: 3)
    monkeypatch.setattr(impact, "_count_with_email", lambda _db: 2)
    monkeypatch.setattr(impact, "_paginate_select", lambda _db, _columns: rows)

    body = client.get("/impact/public").json()

    assert (body["total_triages"], body["dogs_helped"]) == (3, 2)
    assert (body["follow_up_answered"], body["dogs_still_home"]) == (2, 1)
    assert body["retention_rate"] == 0.5
