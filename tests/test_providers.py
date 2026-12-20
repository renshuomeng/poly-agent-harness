import asyncio
from unittest.mock import AsyncMock
from urllib.error import HTTPError

import pytest

from poly_agent_harness import providers as p


def test_backoff_then_fallback(monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    primary = p.OpenAIProvider("primary", api_key="test")
    calls = []

    def limited(req, timeout):
        calls.append(req.full_url)
        raise HTTPError(req.full_url, 429, "limited", {"Retry-After": "3"}, None)

    monkeypatch.setattr(p, "urlopen", limited)
    reply = p.Router(primary, p.MockProvider("backup"), backoff=2).complete("hello")
    assert reply.model == "backup"
    assert len(calls) == 3
    assert reply.route == ("primary: HTTP 429",) * 3 + ("backup",)
    assert [c.args[0] for c in sleep.await_args_list] == [3, 4]


def test_bad_credentials_fail_fast(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    router = p.Router(p.OpenAIProvider("gpt"), retries=9)
    with pytest.raises(p.ProviderError, match="missing OPENAI_API_KEY") as error:
        router.complete("hello")
    assert str(error.value).count("missing") == 1


def test_openai_contract(monkeypatch):
    def post(url, headers, payload, timeout):
        assert url == "https://example.invalid/v1/chat/completions"
        assert headers["Authorization"] == "Bearer test"
        assert payload == {"model": "gpt", "messages": [{"role": "user", "content": "hi"}]}
        return {"choices": [{"message": {"content": "hello"}}],
                "usage": {"prompt_tokens": 2, "completion_tokens": 3}}

    monkeypatch.setattr(p, "_post", post)
    model = p.OpenAIProvider("gpt", base_url="https://example.invalid/v1/", api_key="test")
    assert asyncio.run(model.acomplete("hi")) == p.Reply("hello", "gpt", 2, 3)


def test_gemini_contract(monkeypatch):
    def post(url, headers, payload, timeout):
        assert url.endswith("/models/gemini:generateContent")
        assert headers["x-goog-api-key"] == "test"
        assert payload["contents"][0]["parts"] == [{"text": "hi"}]
        return {"candidates": [{"content": {"parts": [{"text": "a"}, {"text": "b"}]}}],
                "usageMetadata": {"promptTokenCount": 2, "candidatesTokenCount": 3,
                                  "thoughtsTokenCount": 4}}

    monkeypatch.setattr(p, "_post", post)
    assert p.GeminiProvider("gemini", api_key="test").complete("hi") == p.Reply("ab", "gemini", 2, 7)


def test_invalid_response_routes_to_backup(monkeypatch):
    monkeypatch.setattr(p, "_post", lambda *args: {"candidates": []})
    router = p.Router(p.GeminiProvider("bad", api_key="test"), p.MockProvider())
    assert router.complete("hi").model == "mock"
