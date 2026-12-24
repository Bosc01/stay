"""Pilot totals: who counts, who is left out, and nothing personal in the output."""

import pytest

from scripts import pilot_metrics as pm


def row(id, **kw):
    return {"id": id, "email": None, "dog_name": "Rosie", "result": {"severity": "green"}, **kw}


ROWS = [
    row("1", email="Ana@mail.com", dog_still_home=True, dog_still_home_30_day=True, follow_up_30_day_sent=True),
    row("2", email="ana@mail.com ", week1_improvement_score=4),  # the same owner again
    row("3", email="bo@mail.com", dog_still_home=False, dog_still_home_30_day=False, follow_up_30_day_sent=True),
    row("4"),  # no email: a possible third owner
    row("5", result=None, email="only-saved-an-email@mail.com"),
    row("6", email="me@school.edu"),
    row("7", email="test+1@mail.com"),
    row("8", email="x@example.com"),
    row("9", dog_name=" Test "),
    row("10", referral_source="demo"),
    row("11", email="hi@trystay.org"),
    row("12", email="contestwinner@mail.com"),  # contains "test" inside a word, so it is real
]


def metrics(**kw):
    args = {"rows": ROWS, "week_one_ids": {"4"}, "internal": pm.INTERNAL | {"me@school.edu"}, "has_30_day": True}
    return pm.compute(**{**args, **kw})


def test_totals():
    m = metrics()
    assert m["completed_triages"] == 5
    assert (m["owners_at_least"], m["owners_at_most"]) == (3, 4)
    assert m["day_7_replies"] == 4
    assert m["day_7_still_home"] == {"replies": 2, "still_home": 1, "share_of_replies": 0.5}
    assert m["day_30_emails_sent"] == 2 and m["day_30_still_home"]["replies"] == 2
    assert m["left_out"] == {
        "internal email": 2, "no triage result": 1, "test dog name": 1, "test email": 2, "test referral": 1,
    }


def test_day_30_is_not_measured_until_its_columns_exist():
    m = metrics(has_30_day=False)
    assert m["day_30_still_home"] is None
    assert "not measured" in pm.format_metrics(m, "2026-12-22")


def test_output_holds_no_personal_data():
    text = pm.format_metrics(metrics(), "2026-12-22")
    assert "between 3 and 4" in text and "1 of 2 replies (50.0%)" in text
    for secret in ("ana", "bo@", "Rosie", "school.edu", "@"):
        assert secret not in text


class FakeQuery:
    def __init__(self, db, table):
        self.db, self.name = db, table

    def select(self, columns):
        self.columns = columns
        return self

    def order(self, _):
        return self

    def range(self, a, b):
        self.window = slice(a, b + 1)
        return self

    def execute(self):
        if self.name == "triage_sessions" and "30_day" in self.columns and not self.db.migrated:
            raise RuntimeError("{'code': '42703', 'message': 'column does not exist'}")
        return type("Res", (), {"data": self.db.tables[self.name][self.window]})()


class FakeDB:
    """Has select and nothing else, so any write would raise."""

    def __init__(self, migrated):
        self.migrated = migrated
        self.tables = {
            "triage_sessions": ROWS,
            "weekly_checkins": [{"session_id": "4", "week_number": 1}, {"session_id": "1", "week_number": 2}],
        }

    def table(self, name):
        return FakeQuery(self, name)


@pytest.mark.parametrize("migrated", [True, False])
def test_fetch_pages_through_and_survives_a_missing_migration(migrated, monkeypatch):
    monkeypatch.setattr(pm, "PAGE_SIZE", 5)
    rows, week_one, has_30_day = pm.fetch(FakeDB(migrated))
    assert len(rows) == len(ROWS) and week_one == {"4"} and has_30_day is migrated
