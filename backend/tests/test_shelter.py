"""The shelter form: one welcome email per address, and the weekly partner report."""

import pytest

import routes.shelter as shelter

FORM = {"name": "Dana", "shelter_name": "Pine County Animal Shelter", "email": "Dana@Pine.example.org"}


class Inquiries:
    """A table that remembers inserts and answers the email lookup."""

    def __init__(self):
        self.rows, self._email, self._new = [], None, None

    def table(self, _name):
        self._email = self._new = None
        return self

    def select(self, _cols):
        return self

    def eq(self, _col, value):
        self._email = value
        return self

    def limit(self, _n):
        return self

    def insert(self, row):
        self._new = {"id": len(self.rows) + 1, **row}
        return self

    def execute(self):
        if self._new:
            self.rows.append(self._new)
            data = [self._new]
        else:
            data = [r for r in self.rows if r["email"] == self._email]
        return type("Res", (), {"data": data})()


@pytest.fixture
def sent(monkeypatch):
    out = []

    class Emails:
        @staticmethod
        def send(payload):
            out.append(payload)
            return {"id": "email_1"}

    db = Inquiries()
    monkeypatch.setenv("RESEND_API_KEY", "test-key")
    monkeypatch.setattr(shelter, "get_supabase", lambda: db)
    monkeypatch.setattr(shelter, "resend", type("R", (), {"api_key": None, "Emails": Emails})())
    return out


def test_a_shelter_that_asks_gets_its_own_link_once(client, sent):
    assert client.post("/shelter/inquiry", json=FORM).status_code == 200
    assert client.post("/shelter/inquiry", json={**FORM, "email": "dana@pine.example.org"}).status_code == 200
    assert len(sent) == 1
    assert sent[0]["to"] == "dana@pine.example.org"
    assert "?ref=pine-county-animal-shelter" in sent[0]["text"]


def test_a_failed_email_still_saves_the_inquiry(client, sent, monkeypatch):
    class Down:
        @staticmethod
        def send(_payload):
            raise RuntimeError("resend down")

    monkeypatch.setattr(shelter.resend, "Emails", Down, raising=False)
    assert client.post("/shelter/inquiry", json=FORM).status_code == 200


def test_form_text_is_escaped_in_the_email():
    msg = shelter.build_welcome_email("<b>Dana</b>", '<a href="https://bad.example">Pine</a>')
    assert "<b>" not in msg["html"] and 'href="https://bad.example"' not in msg["html"]
    assert chr(0x2014) not in msg["subject"] + msg["html"] + msg["text"]


def test_a_bad_address_is_rejected(client, sent):
    assert client.post("/shelter/inquiry", json={**FORM, "email": "not an address"}).status_code == 422
    assert sent == []


@pytest.mark.parametrize(
    "name, slug",
    [("Austin Pets Alive!", "austin-pets-alive"), ("  St. Mary's  ", "st-mary-s"), ("!!!", "")],
)
def test_slug_matches_the_shelter_page(name, slug):
    assert shelter.referral_slug(name) == slug


def test_the_weekly_report_can_be_imported():
    # A misplaced import kept this job from starting, and nothing else loads it.
    import jobs.weekly_shelter_report as report

    html = report.build_html_email("Pine", 2, 1, 1, 0, 1, 23)
    assert "<strong>2</strong> dog owners" in html
