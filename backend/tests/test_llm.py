"""The OpenAI side of llm.py. The HTTP layer is faked, so nothing is billed."""

import json
from types import SimpleNamespace

import anthropic
import httpx
import openai
import pytest

import llm
import routes.ask as ask_module
import routes.triage as triage_module
from conftest import VALID_TRIAGE_JSON, sample_intake


def openai_body(text, status="completed"):
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "model": llm.OPENAI_MODEL,
        "status": status,
        "error": None,
        "incomplete_details": None if status == "completed" else {"reason": "max_output_tokens"},
        "instructions": None,
        "metadata": {},
        "parallel_tool_calls": True,
        "temperature": 1,
        "top_p": 1,
        "tool_choice": "auto",
        "tools": [],
        "output": [
            {"type": "reasoning", "id": "rs_1", "summary": []},
            {
                "type": "message",
                "id": "msg_1",
                "role": "assistant",
                "status": status,
                "content": [{"type": "output_text", "text": text, "annotations": []}],
            },
        ],
        "usage": {
            "input_tokens": 1500,
            "input_tokens_details": {"cached_tokens": 1000, "cache_write_tokens": 200},
            "output_tokens": 400,
            "output_tokens_details": {"reasoning_tokens": 100},
            "total_tokens": 1900,
        },
    }


@pytest.fixture
def fake_openai(monkeypatch):
    """The real SDK over a fake transport, so request and response shapes are checked."""

    def _install(text=VALID_TRIAGE_JSON, status="completed", code=200):
        sent = []

        def handler(request):
            sent.append(json.loads(request.content))
            if code != 200:
                return httpx.Response(code, json={"error": {"message": "no quota", "type": "x"}})
            return httpx.Response(200, json=openai_body(text, status))

        sdk = openai.OpenAI(
            api_key="test",
            max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        fake = SimpleNamespace(messages=llm.OpenAIMessages(sdk))
        for module in (triage_module, ask_module):
            monkeypatch.setattr(module, "client", fake)
            monkeypatch.setattr(module, "MODEL", llm.OPENAI_MODEL)
        return sent

    return _install


def test_openai_is_used_only_when_its_key_is_set(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "  ")
    client, model = llm.make_client()
    assert isinstance(client, anthropic.Anthropic) and model == llm.ANTHROPIC_MODEL

    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    client, model = llm.make_client()
    assert isinstance(client.messages, llm.OpenAIMessages) and model == llm.OPENAI_MODEL


def test_triage_works_through_openai(client, fake_openai):
    sent = fake_openai()
    response = client.post("/triage", json=sample_intake(owner_experience="First-time owner"))
    assert response.status_code == 200
    assert response.json()["severity"] == "yellow"
    body = sent[0]
    assert body["model"] == "gpt-6.2-sol"
    assert body["store"] is False
    assert body["reasoning"] == {"effort": "low"}
    assert body["max_output_tokens"] == triage_module.MAX_TOKENS + llm.REASONING_ROOM
    # The safety rules and the owner's details both have to arrive.
    assert triage_module.SYSTEM_PROMPT in body["instructions"]
    assert "First-time owner" in body["instructions"]
    assert body["input"][0]["role"] == "user"


def test_high_stakes_triage_reasons_harder(client, fake_openai):
    sent = fake_openai()
    client.post("/triage", json=sample_intake(behavior_type="Aggression"))
    assert sent[0]["reasoning"] == {"effort": "medium"}


def test_cut_off_answer_is_refused(client, fake_openai):
    fake_openai(text='{"severity": "green"', status="incomplete")
    assert client.post("/triage", json=sample_intake()).status_code == 502


@pytest.mark.parametrize("path,body", [("/triage", None), ("/ask", {"question": "Why bark?"})])
def test_openai_error_becomes_a_502_without_details(client, fake_openai, path, body):
    fake_openai(code=429)
    response = client.post(path, json=body or sample_intake())
    assert response.status_code == 502
    assert "quota" not in response.text


def test_ask_sends_its_plain_system_prompt(client, fake_openai):
    sent = fake_openai(text="Try a treat.")
    assert client.post("/ask", json={"question": "Why bark?"}).json() == {"answer": "Try a treat."}
    assert sent[0]["instructions"] == ask_module.SYSTEM_PROMPT


def test_usage_counts_each_token_once(fake_openai):
    fake_openai()
    response = triage_module.client.messages.create(
        model=llm.OPENAI_MODEL, max_tokens=10, messages=[{"role": "user", "content": "hi"}]
    )
    u = response.usage
    assert (u.input_tokens, u.cache_read_input_tokens, u.cache_creation_input_tokens) == (300, 1000, 200)
    assert u.output_tokens == 400
