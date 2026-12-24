"""One client for every model call, whichever company serves it.

Routes call `client.messages.create(...)` in the Anthropic format. When
OPENAI_API_KEY is set, the same call goes to OpenAI instead, and the answer
comes back in the shape the routes already read. With no OpenAI key, calls go
to Anthropic as before.
"""

import os
from types import SimpleNamespace

import anthropic
import openai

ANTHROPIC_MODEL = "claude-sonnet-5"
OPENAI_MODEL = "gpt-6.2-sol"

# Every error a model call can raise, from either company.
APIError = (anthropic.APIError, openai.APIError)

# OpenAI counts reasoning tokens against the output cap, and this model always
# reasons. The routes set their caps for the visible answer, so add room for it.
REASONING_ROOM = 8000


def _text(system) -> str:
    if isinstance(system, str):
        return system
    return "\n\n".join(block["text"] for block in system)


class OpenAIMessages:
    def __init__(self, inner) -> None:
        self._inner = inner

    def create(self, *, model, max_tokens, messages, system="", thinking=None):
        deeper = (thinking or {}).get("type") == "adaptive"
        kwargs = {"instructions": _text(system)} if system else {}
        response = self._inner.responses.create(
            model=model,
            input=messages,
            reasoning={"effort": "medium" if deeper else "low"},
            max_output_tokens=max_tokens + REASONING_ROOM,
            # Owners write about their homes and families. Do not keep a copy.
            store=False,
            **kwargs,
        )
        # A response cut off by the cap holds half an answer, so return none.
        text = response.output_text if response.status == "completed" else ""
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)] if text else [],
            usage=_usage(response.usage),
        )


def _usage(usage):
    """Token counts under Anthropic's names, where input excludes cached tokens."""
    if usage is None:
        return None
    details = usage.input_tokens_details
    read = details.cached_tokens or 0
    write = getattr(details, "cache_write_tokens", 0) or 0
    return SimpleNamespace(
        input_tokens=usage.input_tokens - read - write,
        output_tokens=usage.output_tokens,
        cache_read_input_tokens=read,
        cache_creation_input_tokens=write,
    )


def make_client():
    """The client and the model name to use with it."""
    if os.environ.get("OPENAI_API_KEY", "").strip():
        return SimpleNamespace(messages=OpenAIMessages(openai.OpenAI())), OPENAI_MODEL
    return anthropic.Anthropic(), ANTHROPIC_MODEL


client, MODEL = make_client()
