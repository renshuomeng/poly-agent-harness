"""Single-turn text providers. Blocking HTTP runs in worker threads."""
from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from time import time
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class Reply:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    route: tuple[str, ...] = ()


class Provider(Protocol):
    model: str

    def complete(self, prompt: str) -> Reply: ...
    async def acomplete(self, prompt: str) -> Reply: ...


class AsyncMixin:
    async def acomplete(self, prompt: str) -> Reply:
        return await asyncio.to_thread(self.complete, prompt)


class ProviderError(RuntimeError):
    def __init__(self, message, *, transient=False, retry_after=0.0):
        super().__init__(message)
        self.transient = transient
        self.retry_after = retry_after


def _delay(value):
    if not value:
        return 0.0
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time())
        except (ValueError, TypeError, OverflowError):
            return 0.0


def _post(url, headers, payload, timeout):
    request = Request(url, json.dumps(payload).encode(),
                      {"Content-Type": "application/json", **headers})
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as exc:
        exc.close()
        raise ProviderError(f"HTTP {exc.code}", transient=exc.code in (408, 429)
                            or 500 <= exc.code < 600,
                            retry_after=_delay(exc.headers.get("Retry-After"))) from exc
    except (URLError, OSError) as exc:
        raise ProviderError("transport failure", transient=True) from exc
    except ValueError as exc:
        raise ProviderError("invalid JSON") from exc


class RestProvider(AsyncMixin):
    env: str
    endpoint: str

    def __init__(self, model, *, api_key=None, base_url=None, timeout=30):
        self.model = model
        self.key = api_key or os.getenv(self.env)
        self.url = (base_url or self.endpoint).rstrip("/")
        self.timeout = timeout

    def complete(self, prompt):
        if not self.key:
            raise ProviderError(f"missing {self.env}")
        try:
            text, incoming, outgoing = self._generate(prompt)
            if not isinstance(text, str) or not text.strip():
                raise ValueError
            if any(type(n) is not int or n < 0 for n in (incoming, outgoing)):
                raise ValueError
            return Reply(text, self.model, incoming, outgoing)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError("invalid response or missing usage") from exc


class OpenAIProvider(RestProvider):
    env = "OPENAI_API_KEY"
    endpoint = "https://api.openai.com/v1"

    def _generate(self, prompt):
        data = _post(self.url + "/chat/completions",
                     {"Authorization": f"Bearer {self.key}"},
                     {"model": self.model, "messages": [{"role": "user", "content": prompt}]},
                     self.timeout)
        usage = data["usage"]
        return (data["choices"][0]["message"]["content"],
                usage["prompt_tokens"], usage["completion_tokens"])


class GeminiProvider(RestProvider):
    env = "GEMINI_API_KEY"
    endpoint = "https://generativelanguage.googleapis.com/v1beta"

    def _generate(self, prompt):
        data = _post(f"{self.url}/models/{quote(self.model, safe='')}:generateContent",
                     {"x-goog-api-key": self.key},
                     {"contents": [{"parts": [{"text": prompt}]}]}, self.timeout)
        usage = data["usageMetadata"]
        parts = data["candidates"][0]["content"]["parts"]
        return ("".join(p.get("text", "") for p in parts if not p.get("thought")),
                usage["promptTokenCount"],
                usage["candidatesTokenCount"] + usage.get("thoughtsTokenCount", 0))


class Router:
    def __init__(self, primary: Provider, *fallbacks: Provider, retries=2, backoff=0.5):
        if retries < 0 or backoff < 0:
            raise ValueError("retry settings must be nonnegative")
        self.providers = (primary, *fallbacks)
        self.model = primary.model
        self.retries, self.backoff = retries, backoff

    def complete(self, prompt):
        return asyncio.run(self.acomplete(prompt))

    async def acomplete(self, prompt):
        route = []
        for provider in self.providers:
            for attempt in range(self.retries + 1):
                try:
                    reply = await provider.acomplete(prompt)
                except ProviderError as exc:
                    route.append(f"{provider.model}: {exc}")
                    if not exc.transient or attempt == self.retries:
                        break
                    await asyncio.sleep(max(exc.retry_after, self.backoff * 2**attempt))
                else:
                    return Reply(reply.text, reply.model, reply.input_tokens,
                                 reply.output_tokens, (*route, *reply.route, reply.model))
        raise ProviderError(" | ".join(route))


class MockProvider(AsyncMixin):
    """Stateless fixtures for the demo's role prompts. Usage is whitespace-based."""
    def __init__(self, model="mock", response=None):
        self.model, self.response = model, response

    def complete(self, prompt):
        role = prompt.partition("\n")[0]
        outputs = {
            "code": "Pin dependencies and add a replay test with a frozen dataset.",
            "research": "Use paired seeds, a fixed split and a baseline.",
            "draft": "Compare the patch to baseline on a fixed split with paired seeds.",
            "revise": "Pin dependencies. Replay baseline and patch on the frozen split "
                      "for seeds 1–10. Report paired accuracy deltas and a 95% bootstrap CI.",
            "critic": "APPROVED" if "95% bootstrap CI" in prompt.split("DRAFT\n")[-1]
                      else "REVISE: Specify the uncertainty estimate and seed count.",
        }
        text = self.response if self.response is not None else outputs.get(role, "OK")
        return Reply(text, self.model, len(prompt.split()), len(text.split()))
