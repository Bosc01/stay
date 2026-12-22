"""The public impact numbers are the stored ones, with nothing added."""

import routes.impact as impact


def test_public_impact_reports_the_counts_behind_the_rate(client, monkeypatch):
    rows = [
        {
            "email": "a@owner.net",
            "result": {"behavior_classification": "Resource guarding"},
            "dog_still_home": True,
        },
        {
            "email": "b@owner.net",
            "result": {"behavior_classification": "Resource guarding"},
            "dog_still_home": False,
        },
        {"result": {"behavior_classification": "Separation anxiety"}, "dog_still_home": None},
    ]
    monkeypatch.setattr(impact, "get_supabase", lambda: None)
    monkeypatch.setattr(impact, "_paginate_select", lambda _db, _columns: rows)

    body = client.get("/impact/public").json()

    assert (body["total_triages"], body["dogs_helped"]) == (3, 2)
    assert (body["follow_up_answered"], body["dogs_still_home"]) == (2, 1)
    assert body["retention_rate"] == 0.5


def test_public_impact_leaves_out_rows_without_a_triage_result(client, monkeypatch):
    rows = [
        {"email": "a@owner.net", "result": {"behavior_classification": "Resource guarding"}},
        {"email": None, "result": {"behavior_classification": "Resource guarding"}},
        {"email": "saved-email-only@owner.net", "result": None},
        {"email": "saved-email-only@owner.net", "result": {}},
    ]
    monkeypatch.setattr(impact, "get_supabase", lambda: None)
    monkeypatch.setattr(impact, "_paginate_select", lambda _db, _columns: rows)

    body = client.get("/impact/public").json()

    assert (body["total_triages"], body["dogs_helped"]) == (2, 1)
